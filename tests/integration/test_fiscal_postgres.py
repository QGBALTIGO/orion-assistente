import asyncio
from base64 import b64encode
from datetime import date
from io import BytesIO
from zipfile import ZipFile

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from fiscal_fixtures import BUYER, certificate, incoming
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_delivery_catalog_postgres import (
    business,
    complete_delivery_setup,
    new_product,
)
from test_delivery_orders_postgres import order_payload, receipts, stock
from test_onboarding_postgres import onboarding_db  # noqa: F401, pytest fixture

from app.catalog_api import Actor, authenticate
from app.database import tenant_transaction
from app.delivery_api import router as delivery_router
from app.fiscal.api import router

pytestmark = pytest.mark.integration


def http_for(actor):
    app = FastAPI()
    app.include_router(delivery_router)
    app.include_router(router)
    app.dependency_overrides[authenticate] = lambda: actor
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://orion.test"
    )


@pytest_asyncio.fixture
async def fiscal(onboarding_db, monkeypatch):
    ctx = onboarding_db
    tenant, actor = await business(ctx, monkeypatch)
    await complete_delivery_setup(ctx, tenant)
    base = f"/api/v1/tenants/{tenant}/delivery"
    async with http_for(actor) as http:
        assert (await http.get(base + "/fiscal")).status_code == 404
        monkeypatch.setenv("ORION_FISCAL_WORKSPACE_ENABLED", "1")
        try:
            yield ctx, tenant, http, base
        finally:
            async with ctx.migration.begin() as db:
                for table in (
                    "fiscal_manifest_results",
                    "fiscal_manifest_checks",
                    "fiscal_sale_event_attempts",
                    "fiscal_sale_events",
                    "fiscal_submission_evidence",
                    "fiscal_submissions",
                    "fiscal_purchase_links",
                    "fiscal_audit",
                    "fiscal_inbox",
                    "fiscal_drafts",
                    "fiscal_variants",
                    "fiscal_profiles",
                    "fiscal_series",
                    "fiscal_certificates",
                    "fiscal_establishments",
                ):
                    await db.execute(
                        text(f"DELETE FROM {table} WHERE tenant_id=:t"), {"t": tenant}
                    )


def company():
    return {
        "revision": 0,
        "cnpj": BUYER,
        "legal_name": "Orion Empresa Sintética",
        "uf": "MS",
        "models": ["55", "65"],
    }


async def test_open_manifest_inquiry_cooldown_failure_and_tenant_scope(fiscal, monkeypatch):
    from app.fiscal import authorizer, open_manifests, submissions
    from fiscal_fixtures import ISSUER, manifest_inquiry_reply

    ctx, tenant, http, root = fiscal
    path = root + "/fiscal"
    assert (await http.put(path + "/setup", json={**company(), "cnpj": ISSUER, "models": ["58"]})).status_code == 200
    assert (await http.get(path + "/open-manifests")).status_code == 404
    _, cert, _, _ = certificate()
    monkeypatch.setattr(submissions, "get_session_factory", lambda: ctx.runtime)
    with pytest.raises(PermissionError):
        await open_manifests.consult(tenant, cert, None)
    monkeypatch.setenv("ORION_FISCAL_HOMOLOGATION_TENANTS", str(tenant))
    calls = []
    def respond(*args):
        calls.append(args[0].url)
        return manifest_inquiry_reply()
    monkeypatch.setattr(authorizer, "exchange", respond)
    results = await asyncio.gather(*(open_manifests.consult(tenant, cert, None) for _ in range(4)), return_exceptions=True)
    assert len(calls) == 1 and sum(isinstance(i, ValueError) for i in results) == 3
    current = (await http.get(path + "/open-manifests")).json()
    assert current["quantity"] == len(current["documents"]) == 1 and current["code"] == "111"
    assert "documents" not in (await http.get(path)).json()["open_manifests"]
    async with http_for(Actor("member", account_id=ctx.other)) as other:
        assert (await other.get(path + "/open-manifests")).status_code == 403
    async with ctx.migration.begin() as db:
        await db.execute(text("UPDATE fiscal_manifest_checks SET requested_at=requested_at-interval '2 hours' WHERE tenant_id=:t"), {"t":tenant})
    def offline(*args):
        raise ConnectionError("ensaio controlado")
    monkeypatch.setattr(authorizer, "exchange", offline)
    await open_manifests.consult(tenant, cert, None)
    last = (await http.get(path + "/open-manifests")).json()
    assert last["recorded_at"] and last["quantity"] is None and last["documents"] == []


async def test_setup_draft_stock_payments_and_isolation(fiscal):
    ctx, tenant, http, root = fiscal
    path = root + "/fiscal"
    assert (await http.get(path + "/setup")).json()["configured"] is False
    versions = await asyncio.gather(
        *(http.put(path + "/setup", json=company()) for _ in range(2))
    )
    assert sorted(r.status_code for r in versions) == [200, 409], [
        r.text for r in versions
    ]
    setup = (await http.get(path + "/setup")).json()
    assert not setup["production_enabled"] and not setup["official_homologation"]
    assert (
        await http.put(
            path + "/setup", json={**company(), "revision": 1, "models": ["57"]}
        )
    ).status_code == 422
    series = {"model": "55", "environment": "2", "series": 1, "next_number": 100}
    assert (await http.post(path + "/series", json=series)).status_code == 201
    assert (
        await http.post(path + "/series", json={**series, "next_number": 1})
    ).status_code == 409
    assert (
        await http.post(path + "/series", json={**series, "environment": "1"})
    ).status_code == 201
    item = (await http.post(root + "/catalog", json=new_product())).json()
    profile = (
        await http.post(
            path + "/profiles",
            json={
                "name": "Água de teste",
                "ncm": "00000000",
                "origin": "0",
                "unit": "UN",
                "tax_unit": "UN",
            },
        )
    ).json()
    assert (
        await http.put(
            path + "/variants/" + item["variant_id"], json={"profile_id": profile["id"]}
        )
    ).status_code == 200
    payload = await order_payload(http, root, item["variant_id"], 1, mode="counter")
    created = await http.post(root + "/orders", json=payload)
    assert created.status_code == 201, created.text
    order = created.json()
    readiness = (await http.get(path + "/orders/" + order["id"] + "/readiness")).json()
    assert readiness["sales_channel"] == "counter"
    assert readiness["mode"] == "counter"
    assert readiness["tax_review_required"] is True
    assert readiness["production_enabled"] is False
    assert {item["model"]: item["can_prepare"] for item in readiness["models"]} == {
        "65": False,
        "55": True,
    }
    assert readiness["missing_profiles"] == []
    before = await stock(http, root), await receipts(ctx, tenant)
    draft_path = path + "/orders/" + order["id"] + "/draft"
    drafts = await asyncio.gather(
        *(http.post(draft_path, json={"model": "55"}) for _ in range(8))
    )
    assert {r.status_code for r in drafts} == {200}, [r.text for r in drafts]
    assert len({r.json()["id"] for r in drafts}) == 1
    repeated = (await http.post(draft_path, json={"model": "55"})).json()
    assert repeated["order_id"] == order["id"] and repeated["total_cents"] == order["total_cents"]
    assert (await http.post(draft_path, json={"model": "65"})).status_code == 409
    existing = (await http.get(path + "/orders/" + order["id"] + "/readiness")).json()
    assert existing["existing_draft"]["id"] == drafts[0].json()["id"]
    assert all(not item["can_prepare"] for item in existing["models"])
    one = (await http.get(path + "/drafts/" + drafts[0].json()["id"])).json()
    assert one["snapshot"]["items"][0]["fiscal_profile"]["id"] == profile["id"]
    assert (await stock(http, root), await receipts(ctx, tenant)) == before
    assert (await http.get(path + "?period=all")).json()["draft_count"] == 1
    async with http_for(Actor("member", account_id=ctx.other)) as outsider:
        assert (await outsider.get(path + "/setup")).status_code == 403
        assert (
            await outsider.post(draft_path, json={"model": "55"})
        ).status_code == 403
    async with ctx.runtime() as db:
        async with tenant_transaction(db, ctx.b):
            assert (
                await db.execute(text("SELECT count(*) FROM fiscal_drafts"))
            ).scalar_one() == 0
        with pytest.raises(DBAPIError):
            async with tenant_transaction(db, tenant):
                await db.execute(
                    text("UPDATE fiscal_drafts SET total_cents=0 WHERE tenant_id=:t"),
                    {"t": tenant},
                )


async def test_order_readiness_blocks_unreviewed_product_profile(fiscal):
    _ctx, _tenant, http, root = fiscal
    path = root + "/fiscal"
    assert (await http.put(path + "/setup", json=company())).status_code == 200
    assert (await http.post(path + "/series", json={
        "model": "55", "environment": "2", "series": 1, "next_number": 1
    })).status_code == 201
    item = (await http.post(root + "/catalog", json=new_product())).json()
    payload = await order_payload(http, root, item["variant_id"], 1, mode="counter")
    order = (await http.post(root + "/orders", json=payload)).json()
    check = (await http.get(path + "/orders/" + order["id"] + "/readiness")).json()
    assert check["missing_profiles"][0]["variant_id"] == item["variant_id"]
    nfe = next(model for model in check["models"] if model["model"] == "55")
    assert nfe["can_prepare"] is False
    assert "product_profile" in {blocker["code"] for blocker in nfe["blockers"]}
    blocked = await http.post(path + "/orders/" + order["id"] + "/draft", json={"model": "55"})
    assert blocked.status_code == 409
    assert "perfil fiscal" in blocked.text


async def test_incoming_conflict_preserves_bytes_export_and_no_postings(fiscal):
    ctx, tenant, http, root = fiscal
    path = root + "/fiscal"
    assert (await http.put(path + "/setup", json=company())).status_code == 200
    key, cert, _, _ = certificate()
    raw = incoming(key, cert)
    body = {"xml": b64encode(raw).decode()}
    replies = await asyncio.gather(
        *(http.post(path + "/incoming", json=body) for _ in range(5))
    )
    assert {r.status_code for r in replies} == {200}, [r.text for r in replies]
    assert len({r.json()["id"] for r in replies}) == 1
    identity = replies[0].json()["id"]
    assert (await http.get(path + "/incoming/" + identity + "/xml")).content == raw
    from pypdf import PdfReader

    preview = await http.get(path + "/incoming/" + identity + "/conference.pdf")
    assert preview.status_code == 200
    doc = PdfReader(BytesIO(preview.content))
    assert all(
        "AUTORIZAÇÃO NÃO CONSULTADA" in page.extract_text() for page in doc.pages
    )
    assert "ITEM SINTETICO" in doc.pages[0].extract_text()

    assert (
        await http.post(
            path + "/incoming", json={"xml": b64encode(raw + b"\n").decode()}
        )
    ).status_code == 409
    assert (await http.get(path + "/incoming/" + identity)).json()["details"][
        "verification"
    ] == "unconfirmed"
    assert await receipts(ctx, tenant) == []
    async with ctx.runtime() as db:
        async with tenant_transaction(db, tenant):
            assert (
                await db.execute(text("SELECT count(*) FROM delivery_purchases"))
            ).scalar_one() == 0
        async with tenant_transaction(db, ctx.b):
            assert (
                await db.execute(text("SELECT count(*) FROM fiscal_inbox"))
            ).scalar_one() == 0
    today = (
        (await http.get(path + "/incoming/" + identity))
        .json()["received_at"]
        .split("T")[0]
    )
    from datetime import timedelta

    start = date.fromisoformat(today) - timedelta(days=1)
    zipped = await http.get(
        path + f"/accounting/received.zip?start={start}&end={today}"
    )
    assert zipped.status_code == 200, (
        zipped.text[:100] if zipped.status_code != 200 else ""
    )
    with ZipFile(BytesIO(zipped.content)) as z:
        assert z.read(z.namelist()[0]) == raw
    async with http_for(Actor("member", account_id=ctx.other)) as outsider:
        assert (
            await outsider.get(path + "/incoming/" + identity + "/xml")
        ).status_code == 403
    assert (
        await http.post(path + "/incoming", content=b" " * 700000)
    ).status_code == 413


async def test_certificate_password_envelope_access_and_remove(
    fiscal, monkeypatch, tmp_path
):
    import json
    import os

    from argon2 import PasswordHasher
    from cryptography.hazmat.primitives import serialization

    ctx, tenant, http, root = fiscal
    path = root + "/fiscal"
    assert (await http.put(path + "/setup", json=company())).status_code == 200
    _, _, ca, pfx = certificate(BUYER)
    trust = tmp_path / "ca.pem"
    trust.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    monkeypatch.setenv("ORION_FISCAL_CA_FILE", str(trust))
    monkeypatch.setenv(
        "ORION_FISCAL_KEYRING", json.dumps({"test": b64encode(os.urandom(32)).decode()})
    )
    monkeypatch.setenv("ORION_FISCAL_ACTIVE_KEY", "test")
    password = "conta-sintetica"
    async with ctx.migration.begin() as db:
        await db.execute(
            text("UPDATE panel_accounts SET password_hash=:hash WHERE id=:id"),
            {"hash": PasswordHasher().hash(password), "id": ctx.new_actor.account_id},
        )
    command = {
        "action": "replace",
        "password": "outra",
        "passphrase": "fixture-password",
        "pfx": b64encode(pfx).decode(),
    }
    assert (
        await http.post(path + "/certificate/manage", json=command)
    ).status_code == 403
    assert (
        await http.post(
            path + "/certificate/manage", json={**command, "password": password}
        )
    ).status_code == 200
    data = (await http.get(path + "/setup")).json()
    assert data["certificate"]["revocation"] == "unverified"
    assert set(data["certificate"]) == {"fingerprint", "expires_at", "revocation"}
    async with ctx.runtime() as db:
        with pytest.raises(DBAPIError):
            async with tenant_transaction(db, tenant):
                await db.execute(text("SELECT sealed FROM fiscal_certificates"))
    async with http_for(Actor("member", account_id=ctx.other)) as outsider:
        assert (
            await outsider.post(
                path + "/certificate/manage",
                json={"action": "remove", "password": password},
            )
        ).status_code == 403
    assert (
        await http.post(
            path + "/certificate/manage",
            json={"action": "remove", "password": password},
        )
    ).status_code == 200
    assert (await http.get(path + "/setup")).json()["certificate"] is None


async def test_reviewed_incoming_uses_existing_stock_and_payable_exactly_once(fiscal):
    from uuid import uuid4

    from fiscal_fixtures import ISSUER

    ctx, tenant, http, root = fiscal
    path = root + "/fiscal"
    await http.put(path + "/setup", json=company())
    product = (await http.post(root + "/catalog", json=new_product())).json()
    profile = (
        await http.post(
            path + "/profiles",
            json={
                "name": "Item de ensaio",
                "ncm": "00000000",
                "origin": "0",
                "unit": "UN",
                "tax_unit": "UN",
            },
        )
    ).json()
    await http.put(
        path + "/variants/" + product["variant_id"], json={"profile_id": profile["id"]}
    )
    vendor = (
        await http.post(
            root + "/suppliers",
            json={
                "name": "Fornecedor sintético",
                "cnpj": ISSUER,
                "idempotency_key": uuid4().hex,
            },
        )
    ).json()
    key, cert, _, _ = certificate()
    action = {
        "supplier_id": vendor["id"],
        "counted": True,
        "due_on": "2026-12-15",
        "items": [{"line": 1, "variant_id": product["variant_id"]}],
    }

    # Synthetic XML is processed only by this isolated test database and never sent over a network.
    async def put_doc(env):
        raw = incoming(key, cert, environment=env)
        return (
            await http.post(path + "/incoming", json={"xml": b64encode(raw).decode()})
        ).json()["id"]

    trial = await put_doc("2")
    assert (
        await http.post(f"{path}/incoming/{trial}/purchase", json=action)
    ).status_code == 409
    identity = await put_doc("1")
    route = f"{path}/incoming/{identity}/purchase"
    assert (
        await http.post(route, json={**action, "counted": False})
    ).status_code == 422
    assert (
        await http.post(route, json={**action, "supplier_id": str(uuid4())})
    ).status_code == 422
    before = await stock(http, root)
    assert before[0] == 5
    results = await asyncio.gather(*(http.post(route, json=action) for _ in range(6)))
    assert {r.status_code for r in results} == {200}, [r.text for r in results]
    purchase = results[0].json()["purchase_id"]
    assert {r.json()["purchase_id"] for r in results} == {purchase}
    assert (await stock(http, root))[0] == before[0] + 1
    assert (await http.get(f"{path}/incoming/{identity}")).json()[
        "purchase_id"
    ] == purchase
    assert (
        await http.post(route, json={**action, "due_on": "2026-12-16"})
    ).status_code == 409
    async with ctx.runtime() as db:
        async with tenant_transaction(db, tenant):
            assert (
                await db.execute(
                    text("""SELECT count(*),sum(f.amount_cents),min(f.status) FROM fiscal_purchase_links l
                JOIN delivery_purchases p ON (p.tenant_id,p.id)=(l.tenant_id,l.purchase_id)
                JOIN financial_entries f ON (f.tenant_id,f.id)=(p.tenant_id,p.financial_entry_id)""")
                )
            ).one() == (1, 100, "pending")


async def test_signed_sale_reservation_worker_loss_and_original_key_recovery(
    fiscal, monkeypatch
):
    from uuid import UUID

    from fiscal_fixtures import ISSUER, signed_sale
    from lxml import etree

    from app.fiscal import authorizer, submissions, xml
    from app.fiscal.sales_xml import NS

    ctx, tenant, http, root = fiscal
    path = root + "/fiscal"
    await http.put(path + "/setup", json={**company(), "cnpj": ISSUER})
    await http.post(
        path + "/series",
        json={"model": "55", "environment": "2", "series": 1, "next_number": 1},
    )
    item = (await http.post(root + "/catalog", json=new_product())).json()
    profile = (
        await http.post(
            path + "/profiles",
            json={
                "name": "Ensaio fiscal",
                "ncm": "00000000",
                "origin": "0",
                "unit": "UN",
                "tax_unit": "UN",
            },
        )
    ).json()
    await http.put(
        path + "/variants/" + item["variant_id"], json={"profile_id": profile["id"]}
    )
    order = (
        await http.post(
            root + "/orders",
            json=await order_payload(http, root, item["variant_id"], 1, mode="counter"),
        )
    ).json()
    draft = UUID(
        (
            await http.post(
                path + "/orders/" + order["id"] + "/draft", json={"model": "55"}
            )
        ).json()["id"]
    )
    key, cert, _, _ = certificate()
    from fiscal_fixtures import add_technical_contact, synthetic_technical_contact
    synthetic_technical_contact(monkeypatch)
    raw = add_technical_contact(signed_sale(key, cert, item["variant_id"], unit_cents=1250),key,cert)
    monkeypatch.setattr(submissions, "get_session_factory", lambda: ctx.runtime)
    with pytest.raises(PermissionError):
        await submissions.transact(tenant, submissions.stage, draft, raw, cert)
    monkeypatch.setenv("ORION_FISCAL_HOMOLOGATION_TENANTS", str(tenant))
    async with ctx.migration.begin() as db:
        await db.execute(
            text("UPDATE commercial_orders SET revision=revision+1 WHERE id=:o"),
            {"o": order["id"]},
        )
    with pytest.raises(ValueError, match="pedido mudou"):
        await submissions.transact(tenant, submissions.stage, draft, raw, cert)
    async with ctx.migration.begin() as db:
        await db.execute(
            text("UPDATE commercial_orders SET revision=revision-1 WHERE id=:o"),
            {"o": order["id"]},
        )
    assert (
        len(
            set(
                await asyncio.gather(
                    *(
                        submissions.transact(
                            tenant, submissions.stage, draft, raw, cert
                        )
                        for _ in range(5)
                    )
                )
            )
        )
        == 1
    )
    _, alternate, _, _ = certificate()
    with pytest.raises(ValueError, match="certificado não corresponde"):
        await submissions.process(tenant, draft, None, alternate)
    sent = []

    def drop_after_send(target, data, tls):
        sent.append(data)
        raise ConnectionError("synthetic")

    monkeypatch.setattr(authorizer, "exchange", drop_after_send)
    await asyncio.gather(
        *(submissions.process(tenant, draft, None, cert) for _ in range(4))
    )
    assert len(sent) == 1
    async with ctx.migration.begin() as db:
        row = (
            (
                await db.execute(
                    text(
                        "SELECT state,access_key,digest,attempts FROM fiscal_submissions WHERE tenant_id=:t"
                    ),
                    {"t": tenant},
                )
            )
            .mappings()
            .one()
        )
        assert row["state"] == "uncertain" and row["attempts"] == 1
        assert (
            await db.execute(
                text("SELECT next_number FROM fiscal_series WHERE tenant_id=:t"),
                {"t": tenant},
            )
        ).scalar_one() == 2
        await db.execute(
            text("UPDATE fiscal_submissions SET next_check=now() WHERE draft_id=:d"),
            {"d": draft},
        )
    queried = []

    def recovered(model, tls, *, key, expected_digest):
        queried.append(key)
        target = authorizer.service(model, True)
        result = etree.Element(
            NS + "retConsSitNFe", nsmap={None: NS[1:-1]}, versao="4.00"
        )
        for label, value in (
            ("tpAmb", "2"),
            ("verAplic", "TESTE"),
            ("cStat", "100"),
            ("xMotivo", "Autorizado em ensaio"),
            ("cUF", "50"),
            ("dhRecbto", "2026-11-29T14:00:00-04:00"),
            ("chNFe", key),
        ):
            etree.SubElement(result, NS + label).text = value
        proof = etree.SubElement(
            etree.SubElement(result, NS + "protNFe", versao="4.00"), NS + "infProt"
        )
        for label, value in (
            ("tpAmb", "2"),
            ("verAplic", "TESTE"),
            ("chNFe", key),
            ("dhRecbto", "2026-11-29T14:00:00-04:00"),
            ("nProt", "150000000000001"),
            ("digVal", expected_digest),
            ("cStat", "100"),
            ("xMotivo", "Resultado de ensaio"),
        ):
            etree.SubElement(proof, NS + label).text = value
        envelope = etree.Element(etree.QName(authorizer.SOAP, "Envelope"))
        wrapper = etree.SubElement(
            etree.SubElement(envelope, etree.QName(authorizer.SOAP, "Body")),
            etree.QName(target.namespace, "nfeResultMsg"),
        )
        wrapper.append(result)
        return authorizer.interpret(
            etree.tostring(envelope), model, key, expected_digest
        )

    monkeypatch.setattr(authorizer, "consult", recovered)
    await asyncio.gather(
        *(submissions.process(tenant, draft, None, cert) for _ in range(4))
    )
    assert queried == [row["access_key"]] and len(sent) == 1
    safe = await http.get(f"{path}/drafts/{draft}/homologation/xml")
    assert safe.status_code == 200 and xml.parse(safe.content).tag == NS + "nfeProc"
    assert (
        await http.get(f"{path}/drafts/{draft}/homologation/a4")
    ).content.startswith(b"%PDF-")
    async with http_for(Actor("member", account_id=ctx.other)) as stranger:
        assert (
            await stranger.get(f"{path}/drafts/{draft}/homologation/xml")
        ).status_code == 403

    async with ctx.migration.begin() as db:
        assert (
            await db.execute(
                text("SELECT state,protocol FROM fiscal_submissions WHERE draft_id=:d"),
                {"d": draft},
            )
        ).one() == ("authorized", "150000000000001")
        assert (
            await db.execute(
                text(
                    "SELECT count(*) FROM fiscal_submission_evidence WHERE draft_id=:d"
                ),
                {"d": draft},
            )
        ).scalar_one() == 2

    from datetime import datetime
    from app.fiscal import event_store, events
    from fiscal_fixtures import event_reply

    when = datetime.fromisoformat("2026-11-29T14:12:00-04:00")
    monkeypatch.setattr(event_store, "now", lambda: when)
    reason = "Cancelamento de ensaio antes da circulação"
    with pytest.raises(ValueError, match="requisitos legais"):
        await submissions.transact(
            tenant, event_store.stage, draft, "cancel", 1, reason, key, cert
        )
    await asyncio.gather(
        *(
            submissions.transact(
                tenant, event_store.stage, draft, "cancel", 1, reason, key, cert, True
            )
            for _ in range(3)
        )
    )
    with pytest.raises(ValueError, match="outro texto"):
        await submissions.transact(
            tenant,
            event_store.stage,
            draft,
            "cancel",
            1,
            "Outro texto completo de ensaio",
            key,
            cert,
            True,
        )
    captured = []

    def lost_event(target, data, tls):
        envelope = xml.parse(data)
        captured.append(etree.tostring(envelope.find(".//" + NS + "envEvento")))
        raise ConnectionError("Resposta de ensaio perdida.")

    monkeypatch.setattr(authorizer, "exchange", lost_event)
    await asyncio.gather(
        *(event_store.process(tenant, draft, "cancel", 1, None, cert) for _ in range(3))
    )
    assert len(captured) == 1
    assert (
        await http.get(f"{path}/drafts/{draft}/events/cancel/1.xml")
    ).status_code == 404
    async with ctx.migration.begin() as db:
        await db.execute(
            text("UPDATE fiscal_sale_events SET next_check=now() WHERE draft_id=:d"),
            {"d": draft},
        )

    def found_event(model, tls, *, key, expected_digest):
        original = recovered(model, tls, key=key, expected_digest=expected_digest)
        root = xml.parse(original.proof)
        root.find(NS + "cStat").text = "101"
        root.find(NS + "xMotivo").text = "Cancelamento de ensaio homologado"
        request = captured[0]
        reply = events.interpret(
            model, "cancel", request, event_reply(model, "cancel", request)
        )
        root.append(xml.parse(reply.processed))
        xml.validate(model, "response", root)
        return authorizer.Reply(
            "101", "Cancelamento de ensaio", None, etree.tostring(root), False
        )

    simulated = found_event(
        "55", None, key=row["access_key"], expected_digest=row["digest"]
    )
    assert (
        events.recover("55", "cancel", captured[0], simulated.proof).protocol
        == "150000000000002"
    )
    monkeypatch.setattr(authorizer, "consult", found_event)
    await asyncio.gather(
        *(event_store.process(tenant, draft, "cancel", 1, None, cert) for _ in range(3))
    )
    status = (await http.get(f"{path}/drafts/{draft}")).json()["homologation"]["events"]
    assert len(captured) == 1 and [(e["state"], e["protocol"]) for e in status] == [
        ("registered", "150000000000002")
    ]
    metrics = (await http.get(path + "?period=all")).json()["homologation_metrics"]
    assert metrics == [{"state": "cancelled", "quantity": 1, "total_cents": 1250}]
    assert (
        await http.get(f"{path}/drafts/{draft}/events/cancel/1.xml")
    ).status_code == 200
    assert (await http.get(f"{path}/drafts/{draft}/homologation/a4")).status_code == 409
    assert (
        await http.get(f"{path}/drafts/{draft}/homologation/xml")
    ).status_code == 200
    import json
    from hashlib import sha256

    async with ctx.migration.begin() as db:
        archived_day = await db.scalar(text("SELECT (now() AT TIME ZONE timezone)::date FROM tenants WHERE id=:t"), {"t": tenant})
    export_url = f"{path}/accounting/homologation.zip?start={archived_day}&end={archived_day}"
    package = await http.get(export_url)
    assert package.status_code == 200
    assert package.headers["cache-control"] == "no-store"
    with ZipFile(BytesIO(package.content)) as files:
        manifest = json.loads(files.read("indice.json"))
        assert {entry["registro"] for entry in manifest} == {"sale", "cancel"}
        assert len(files.namelist()) == 5
        for entry in manifest:
            assert entry["ambiente"] == "homologacao" and entry["chave"] == row["access_key"]
            assert sha256(files.read(entry["arquivo"])).hexdigest() == entry["sha256"]
            proof = files.read(entry["arquivo_protocolo"])
            assert sha256(proof).hexdigest() == entry["sha256_protocolo"]
            assert xml.parse(proof).findtext(".//" + NS + "nProt") == entry["protocolo"]
    assert (await http.get(f"{path}/accounting/homologation.zip?start=2000-01-01&end=2000-01-01")).status_code == 404
    assert (await http.get(f"{path}/accounting/homologation.zip?start=2026-01-01&end=2026-12-31")).status_code == 422
    async with http_for(Actor("member", account_id=ctx.other)) as stranger:
        assert (await stranger.get(export_url)).status_code == 403
        assert (
            await stranger.get(f"{path}/drafts/{draft}/events/cancel/1.xml")
        ).status_code == 403

    async with ctx.runtime() as db:
        with pytest.raises(DBAPIError):
            async with tenant_transaction(db, tenant):
                await db.execute(
                    text(
                        "UPDATE fiscal_sale_events SET protocol='000000000000000' WHERE tenant_id=:t AND draft_id=:d"
                    ),
                    {"t": tenant, "d": draft},
                )
