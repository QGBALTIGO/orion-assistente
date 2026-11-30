"""Delivery media through the authenticated broker, real PostgreSQL, Redis, and actual file decoding.

The paid provider is substituted at its HTTP boundary. Nothing is sent to a real number.
"""

import asyncio
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import text
from test_delivery_catalog_postgres import complete_delivery_setup, new_product
from test_subscription_devices_postgres import (
    action,
    create,
    device_case,  # noqa: F401 - pytest fixture
    disposable_environment,  # noqa: F401 - fixture checks loopback/migration roles
    event,
    finish,
    new_owner_http,  # noqa: F401 - dependent fixture
    onboarding_db,  # noqa: F401 - dependent fixture
    permit,
    scope,
)

from app import (
    delivery_catalog as catalog,
)
from app import (
    delivery_storefront as storefront,
)
from app import (
    subscription_device_audio,
)
from app.database import tenant_transaction
from app.tenant_access import TenantAccess

pytestmark = pytest.mark.integration
PHONE = "5567999999901"


@pytest_asyncio.fixture
async def media_device(device_case):  # noqa: F811 - imported pytest fixture
    try:
        yield device_case
    finally:
        async with device_case.ctx.migration.begin() as db:
            for table in (
                "inbox_control_events",
                "inbox_reads",
                "inbox_messages",
                "inbox_controls",
                "inbox_channel_links",
                "contact_consents",
            ):
                await db.execute(
                    text(f"DELETE FROM {table} WHERE tenant_id=:t"),
                    {"t": device_case.tenant},
                )


@pytest.mark.parametrize(
    "local_voice",
    [
        False,
        pytest.param(
            True,
            marks=pytest.mark.skipif(
                not os.getenv("ORION_QA_ASR_MODEL"),
                reason="Requer pesos locais de reconhecimento",
            ),
        ),
    ],
    ids=["provider-contract", "offline-speech-model"],
)
@pytest.mark.asyncio
async def test_authenticated_delivery_media_permission_ocr_voice_and_durable_state(
    media_device,
    monkeypatch,
    local_voice,
):
    case = media_device
    async with case.ctx.migration.begin() as db:
        await db.execute(
            text("""UPDATE business_onboarding SET configuration=configuration ||
            '{"niche":"delivery_distribuicao","delivery_offering":"gas_agua","activity":"products","modality":"online"}'::jsonb WHERE tenant_id=:t"""),
            {"t": case.tenant},
        )
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS", str(case.tenant))
    monkeypatch.setenv("PUBLIC_SITE_SIGNING_KEY", uuid4().hex + uuid4().hex)
    await complete_delivery_setup(case.ctx, case.tenant)
    await create(case)
    await action(case, "connect")
    access = TenantAccess("owner", case.ctx.actor.account_id)
    async with case.ctx.runtime() as db, tenant_transaction(db, case.tenant):
        await catalog.create_item(
            db,
            case.tenant,
            access,
            catalog.ProductCreate.model_validate(new_product("Água mineral 20 L")),
        )
        await storefront.save_store(
            db,
            case.tenant,
            access,
            storefront.Storefront(
                revision=0,
                slug="media-" + uuid4().hex[:12],
                title="Distribuidora de QA",
                enabled=False,
                allow_pickup=True,
                pickup_details="Depósito",
                payment_methods=["cash", "pix"],
                items=[],
            ),
        )

    async def setting(audio):
        path = case.prefix + "/delivery-assistant"
        current = (await case.client.get(path)).json()
        saved = await case.client.put(
            path,
            json={
                "enabled": True,
                "audio_enabled": audio,
                "expected_revision": current["revision"],
            },
        )
        assert saved.status_code == 200, saved.text
        case.device["revision"] = saved.json()["revision"]
        assert saved.json()["audio_enabled"] is audio

    async def upload(path, body, mime, additional=None):
        identity = scope(case)
        h = {
            **case.bridge.headers(case.row, live=True),
            "x-orion-device-id": identity["device_id"],
            "x-orion-device-generation": identity["generation"],
            "x-orion-device-revision": str(identity["settings_revision"]),
            "x-orion-phone": PHONE,
            "content-type": mime,
            **(additional or {}),
        }
        return await case.private.post(
            f"/internal/qr/channels/{case.row['id']}/device/{path}",
            headers=h,
            content=body,
        )

    async def sent(result):
        item = result["effects"][0]
        assert item["type"] == "send_text"
        allowed = await permit(case, item)
        assert allowed["authorized"] and allowed["payload"]["phone"] == PHONE
        await finish(case, item, "accepted", provider_id="synth-out-" + str(uuid4()))
        return allowed["payload"]["text"]

    await setting(False)
    fixture = (
        Path(__file__).resolve().parents[1]
        / "fixtures/audio"
        / ("delivery-piper" if local_voice else "delivery")
        / "correcao.ogg"
    )
    source = fixture.read_bytes()
    voice = {
        "kind": "audio",
        "audio": {"media_type": "audio/ogg", "seconds": 4, "size": len(source)},
        "delivery_media": {"type": "audio"},
    }
    unavailable = await event(case, message_id="voice-off", **voice)
    assert "transcrever" in await sent(unavailable)
    out = io.BytesIO()
    doc = Canvas(out, invariant=1)
    doc.drawString(10, 750, "Comprovante de pagamento Pix")
    doc.showPage()
    doc.save()
    response = await upload("delivery-attachment", out.getvalue(), "application/pdf")
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "readable", "subject": "receipt"}
    reply = await event(
        case,
        message_id="pdf",
        delivery_media={"type": "document", "caption": "confirmo", **response.json()},
    )
    assert "confer" in (await sent(reply)).casefold()
    assert (
        await upload(
            "delivery-attachment",
            out.getvalue(),
            "application/pdf",
            {"x-orion-device-generation": str(uuid4())},
        )
    ).status_code in {401, 403, 409}
    pin = await event(
        case,
        message_id="pin",
        delivery_media={"type": "location", "latitude": 0, "longitude": 0},
    )
    assert "ponto fixo" in await sent(pin)
    moving = await event(
        case, message_id="moving", delivery_media={"type": "live_location"}
    )
    assert "movimento" in await sent(moving)
    assert (
        await event(
            case, message_id="moving-next", delivery_media={"type": "live_location"}
        )
    )["effects"] == []
    await setting(True)
    monkeypatch.setenv("INBOX_CONTROL_ENABLED", "1")
    transcript = "Quero dois botijões. Na verdade um só."
    seen = []

    async def provider(audio, duration, limit):
        nonlocal transcript
        assert audio.startswith(b"OggS") and 1 < duration < 10 and limit == 300
        seen.append(duration)
        if local_voice:
            # Same privacy/quantity checks and real audio upload as the paid path. Only the provider boundary changes.
            runner = "import importlib.util,sys; s=importlib.util.spec_from_file_location('recognizer','qr-transcriber/app.py'); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); m._model=m._create_model(); print(m._recognize(sys.stdin.buffer.read(),'pt'))"
            reply = await asyncio.to_thread(
                subprocess.run,
                [os.environ.get("ORION_QA_ASR_PYTHON", sys.executable), "-c", runner],
                input=bytes(audio),
                capture_output=True,
                check=True,
                timeout=70,
                env={**os.environ, "QR_ASR_MODEL": os.environ["ORION_QA_ASR_MODEL"]},
            )
            transcript = reply.stdout.decode().strip().splitlines()[-1]
            assert (
                len(transcript) > 8
                and "dois" in transcript.lower()
                and ("um" in transcript.lower() or "1" in transcript)
            )
        return transcript

    monkeypatch.setattr(subscription_device_audio, "_provider_transcribe", provider)
    incoming = await event(case, message_id="voice-1", **voice)
    op = incoming["effects"][0]
    assert op["type"] == "transcribe"
    allowed = await permit(case, op)
    assert allowed["authorized"] and allowed["payload"]["max_seconds"] == 300
    response = await upload(
        "audio", source, "audio/ogg", {"x-orion-device-effect": op["operation_id"]}
    )
    assert response.status_code == 200, response.text
    assert response.json()["text"] == "processado" and len(seen) == 1
    assert transcript in (await sent(response.json()))
    idem = await event(case, message_id="voice-1", **voice)
    assert idem["duplicate"] is True
    assert len(seen) == 1
    if not local_voice:
        # A second ASR result could have misheard a denial. Only an independent written
        # acknowledgment may apply an operational interpretation to the customer’s draft.
        async def affirmative_voice(audio, duration, limit):
            seen.append(duration)
            return "Isso mesmo."

        monkeypatch.setattr(
            subscription_device_audio, "_provider_transcribe", affirmative_voice
        )
        ack = await event(case, message_id="voice-ack", **voice)
        authorize = ack["effects"][0]
        await permit(case, authorize)
        confirmed = await upload(
            "audio",
            source,
            "audio/ogg",
            {"x-orion-device-effect": authorize["operation_id"]},
        )
        assert confirmed.status_code == 200, confirmed.text
        reply = await sent(confirmed.json())
        assert transcript in reply and "por escrito" in reply

        async def draft():
            from app.qr_channels import _cipher

            async with case.ctx.migration.connect() as db:
                encrypted = await db.scalar(
                    text("""SELECT payload->>'delivery_state' FROM subscription_device_events
                    WHERE tenant_id=:t AND payload->>'phone'=:phone AND payload->>'delivery'='true'
                    ORDER BY received_at DESC,id DESC LIMIT 1"""),
                    {"t": case.tenant, "phone": PHONE},
                )
            return (
                json.loads(_cipher().decrypt(encrypted.encode())) if encrypted else {}
            )

        waiting = await draft()
        assert waiting["delivery_voice_review"] == transcript and not waiting.get(
            "items"
        )
        written = await event(
            case, message_id="independent-typed-ack", text="Isso mesmo!"
        )
        assert transcript not in await sent(written)
        before_price = await draft()
        assert "delivery_voice_review" not in before_price

        async def price_voice(audio, duration, limit):
            seen.append(duration)
            return "Qual é o preço da água de vinte litros?"

        monkeypatch.setattr(
            subscription_device_audio, "_provider_transcribe", price_voice
        )
        query = await event(case, message_id="voice-price", **voice)
        price_operation = query["effects"][0]
        await permit(case, price_operation)
        estimate = await upload(
            "audio",
            source,
            "audio/ogg",
            {"x-orion-device-effect": price_operation["operation_id"]},
        )
        assert estimate.status_code == 200, estimate.text
        assert "12,50" in await sent(estimate.json())
        assert await draft() == before_price

        async def contact_consent():
            async with case.ctx.migration.connect() as db:
                result = await db.execute(
                    text("""SELECT marketing_opt_in,operational_opt_in,birthday_opt_in,updated_at
                    FROM contact_consents WHERE tenant_id=:t AND contact_e164=:phone"""),
                    {"t": case.tenant, "phone": "+" + PHONE},
                )
                return result.one_or_none()

        original_consent = await contact_consent()

        async def preference_voice(audio, duration, limit):
            seen.append(duration)
            return "Não quero mensagens promocionais."

        monkeypatch.setattr(
            subscription_device_audio, "_provider_transcribe", preference_voice
        )
        preference = (await event(case, message_id="voice-preference", **voice))[
            "effects"
        ][0]
        await permit(case, preference)
        reading = await upload(
            "audio",
            source,
            "audio/ogg",
            {"x-orion-device-effect": preference["operation_id"]},
        )
        assert reading.status_code == 200, reading.text
        assert "por escrito" in await sent(reading.json())
        assert await contact_consent() == original_consent
        acknowledged = await event(
            case, message_id="independent-preference-confirmation", text="Sim"
        )
        assert "Interrompi as mensagens promocionais" in await sent(acknowledged)
        committed = await contact_consent()
        assert committed is not None and committed.marketing_opt_in is False
    broken = await event(case, message_id="voice-broken", **voice)
    bad = broken["effects"][0]
    await permit(case, bad)
    problem = await upload(
        "audio",
        b"OggSbroken",
        "audio/ogg",
        {"x-orion-device-effect": bad["operation_id"]},
    )
    assert problem.status_code in {415, 422}
    persisted = await finish(case, bad, "not_sent", error_code="DEVICE_AUDIO_FAILED")
    assert "transcrever" in await sent(persisted)
    async with case.ctx.migration.connect() as db:
        assert (
            await db.scalar(
                text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"),
                {"t": case.tenant},
            )
            == 0
        )
        assert (
            await db.scalar(
                text(
                    "SELECT count(*) FROM delivery_storefront_orders WHERE tenant_id=:t"
                ),
                {"t": case.tenant},
            )
            == 0
        )
        assert await db.scalar(
            text(
                "SELECT sum(attempts) FROM subscription_device_audio_usage WHERE tenant_id=:t"
            ),
            {"t": case.tenant},
        ) == (1 if local_voice else 4)
        origin = (
            (
                await db.execute(
                    text("""SELECT i.kind,i.body,i.envelope FROM inbox_messages i
                JOIN inbox_controls c ON (c.tenant_id,c.id)=(i.tenant_id,i.control_id)
               WHERE i.tenant_id=:t AND c.contact_e164=:phone AND i.direction='in'
                 AND i.envelope->>'source_message_id'='voice-1'"""),
                    {"t": case.tenant, "phone": "+" + PHONE},
                )
            )
            .mappings()
            .one()
        )
        assert (
            origin["kind"] == "audio"
            and origin["envelope"]["source"] == "speech_recognition"
        )
        assert origin["body"] == "[Transcrição automática do áudio] " + transcript
        records = (
            await db.scalars(
                text(
                    "SELECT payload::text FROM subscription_device_events WHERE tenant_id=:t"
                ),
                {"t": case.tenant},
            )
        ).all()
        assert all(
            transcript not in row and "Comprovante de pagamento" not in row
            for row in records
        )
