"""Production HTTP handlers and PostgreSQL, with an in-process WhatsApp peer."""

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import text

from app import delivery_catalog, delivery_storefront
from app.database import tenant_transaction
from app.tenant_access import TenantAccess
from test_delivery_catalog_postgres import complete_delivery_setup, new_product
from test_subscription_devices_postgres import (
    action, create, device_case, disposable_environment, event, finish, internal,
    new_owner_http, onboarding_db, permit, scope,
)

pytestmark = pytest.mark.integration


async def prepare_shop(case, actor_id, *, index=0):
    async with case.ctx.migration.begin() as conn:
        await conn.execute(text("""UPDATE business_onboarding SET configuration=configuration ||
          '{"niche":"delivery_distribuicao","delivery_offering":"distribuidora",
             "activity":"products","modality":"online"}'::jsonb WHERE tenant_id=:t"""), {"t": case.tenant})
    await complete_delivery_setup(case.ctx, case.tenant)
    await create(case)
    await action(case, "connect")
    access = TenantAccess("owner", actor_id)
    case.price = 1190 + 300 * index
    async with case.ctx.runtime() as db, tenant_transaction(db, case.tenant):
        for name, slug, price in (("Água mineral 20 L", "agua20", case.price),
                                  ("Gelo em cubos 5 kg", "gelo", 550 + index * 100)):
            product = new_product(name)
            product["product"]["synonyms"] = []
            product["variant"].update(sku=slug, unit_price_cents=price)
            product["details"].update(barcode=None, category="Água" if slug == "agua20" else "Gelo")
            product["initial_quantity"] = 2000
            result = await delivery_catalog.create_item(
                db, case.tenant, access, delivery_catalog.ProductCreate.model_validate(product))
            if slug == "agua20":
                case.water = result["variant_id"]
        await delivery_storefront.save_store(db, case.tenant, access, delivery_storefront.Storefront(
            revision=0, slug="broker-qa-" + case.tenant.hex[:12], title=f"Distribuidora QA {index}",
            enabled=False, allow_pickup=True, max_open_orders=300, pickup_details="Depósito de testes",
            payment_methods=["cash", "pix"], items=[]))
    path = case.prefix + "/delivery-assistant"
    state = (await case.client.get(path)).json()
    active = await case.client.put(path, json={"enabled": True, "expected_revision": state["revision"]})
    assert active.status_code == 200, active.text
    case.device["revision"] = active.json()["revision"]


@pytest_asyncio.fixture
async def delivery_device(device_case, monkeypatch):
    c = device_case
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS", str(c.tenant))
    monkeypatch.setenv("PUBLIC_SITE_SIGNING_KEY", uuid4().hex + uuid4().hex)
    await prepare_shop(c, c.ctx.actor.account_id)
    return c


async def send(case, phone, phrase, *, acknowledge=True, **other):
    other.setdefault("message_id", uuid4().hex)
    result = await event(case, phone=phone, text=phrase, **other)
    assert len(result["effects"]) == 1, result
    effect = result["effects"][0]
    if not acknowledge:
        return effect
    grant = await permit(case, effect)
    assert grant["authorized"] and grant["payload"]["phone"] == phone, grant
    complete = await finish(case, effect, "accepted", provider_id=uuid4().hex)
    assert complete["state"] == "accepted", complete
    return grant["payload"]["text"]


async def to_confirmation(case, phone):
    await send(case, phone, "Quero uma água de 20 litros para retirar")
    await send(case, phone, "Cliente da Simulação")
    reply = await send(case, phone, "dinheiro sem troco")
    assert "Para confirmar," in reply


@pytest.mark.parametrize("confirmation,acknowledge", [("text", True), ("button", True), ("button", False)])
async def test_information_preserves_only_the_accepted_current_review(delivery_device, confirmation, acknowledge):
    case = delivery_device
    phone = "5567900000693"
    await send(case, phone, "Quero uma água de 20 litros para retirar")
    await send(case, phone, "Cliente da Simulação")
    effect = await send(case, phone, "dinheiro sem troco", acknowledge=False)
    grant = await permit(case, effect)
    assert grant["authorized"]
    button = grant["payload"]["delivery_presentation"]["action"]["buttons"][0]["id"]
    provider = uuid4().hex
    if acknowledge:
        await finish(case, effect, "accepted", provider_id=provider)

    for phrase, expected in (("Quanto custa a água de 20 litros?", "R$ 11,90"),
                             ("Qual o horário de retirada?", "horário"),
                             ("Aceita Pix?", "Formas de pagamento")):
        answer = await send(case, phone, phrase)
        assert expected in answer and "Seu pedido*" not in answer

    if confirmation == "button":
        result = await event(case, phone=phone, message_id=uuid4().hex,
                            selection_id=button, quoted_message_id=provider)
        receipt = await permit(case, result["effects"][0])
        assert receipt["authorized"]
        answer = receipt["payload"]["text"]
    else:
        answer = await send(case, phone, "sim")
    assert ("registrado!" if acknowledge else "não corresponde") in answer
    async with case.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"),
                               {"t": case.tenant}) == int(acknowledge)


async def test_shop_at_capacity_preserves_cart_until_explicit_retry(delivery_device):
    case = delivery_device
    first, second = "5567900000691", "5567900000692"

    async def capacity(limit, revision):
        async with case.ctx.runtime() as db, tenant_transaction(db, case.tenant):
            await delivery_storefront.save_store(db, case.tenant,
                TenantAccess("owner", case.ctx.actor.account_id), delivery_storefront.Storefront(
                    revision=revision, slug="broker-qa-" + case.tenant.hex[:12], title="Distribuidora QA",
                    enabled=False, allow_pickup=True, max_open_orders=limit,
                    pickup_details="Depósito de testes", payment_methods=["cash", "pix"], items=[]))

    async def ledger():
        async with case.ctx.migration.connect() as db:
            return (await db.execute(text("""SELECT (SELECT count(*) FROM commercial_orders
                WHERE tenant_id=:t),reserved_quantity FROM commercial_inventory
                WHERE tenant_id=:t AND variant_id=:v"""), {"t":case.tenant,"v":case.water})).one()

    await capacity(1, 1)
    await to_confirmation(case, first)
    await to_confirmation(case, second)
    assert "registrado" in (await send(case, first, "confirmo")).lower()
    saturated = await send(case, second, "confirmo")
    assert "limite de pedidos" in saturated and "rever resumo" in saturated, saturated
    assert await ledger() == (1, 1)
    still_full = await send(case, second, "rever resumo")
    assert "Para confirmar," not in still_full and "vaga" in still_full.lower(), still_full
    assert await ledger() == (1, 1)
    await capacity(2, 2)
    review = await send(case, second, "rever resumo")
    assert "Para confirmar," in review and "11,90" in review and "dinheiro" in review.lower(), review
    assert await ledger() == (1, 1)
    ids = {"message_id": "capacity-resumed", "event_id": "capacity-resumed"}
    assert "registrado" in (await send(case, second, "confirmo", **ids)).lower()
    retry = await event(case, phone=second, text="confirmo", **ids)
    assert retry["duplicate"] and not retry["effects"]
    assert await ledger() == (2, 2)


async def test_contact_local_provider_ids_do_not_suppress_another_customer(delivery_device):
    c = delivery_device
    ids = dict(message_id="shared-by-two-conversations", event_id="shared-event-id")
    await send(c, "5567900000601", "Quero água para retirar", **ids)
    await send(c, "5567900000602", "Quero gelo para retirar", **ids)
    for phone in ("5567900000601", "5567900000602"):
        repeated = await event(c, phone=phone, text="retransmissão", **ids)
        assert repeated["duplicate"] and not repeated["effects"]


async def test_delivery_oversize_wire_marker_is_rejected_on_subscription_device(device_case):
    c = device_case
    await create(c)
    await action(c, "connect")
    envelope = {**scope(c), "kind": "text", "event_id": "non-delivery-overflow", "message_id":"wire-limit",
                "occurred_at":datetime.now(timezone.utc).isoformat(), "phone":"5567900000622",
                "delivery_text_overflow":True}
    assert (await internal(c, "/event", envelope)).status_code == 403
    await event(c, text="oi", phone=envelope["phone"], message_id="normal-subscription")
    async with c.ctx.migration.connect() as db:
        row = await db.scalar(text("""SELECT payload FROM subscription_device_events
            WHERE tenant_id=:t AND payload->>'message_id'='normal-subscription'"""), {"t":c.tenant})
        assert row and "delivery_text_overflow" not in row


async def test_same_second_out_of_order_is_audited_without_changing_draft(delivery_device):
    c = delivery_device
    phone = "5567900000603"
    timestamp = datetime.now(timezone.utc).replace(microsecond=0)
    await send(c, phone, "Quero água para retirar", occurred_at=timestamp.isoformat(), ingress_order=12)
    for offset, order in ((0, 11), (-1, 13)):
        inbound = dict(phone=phone, text="cancelar", message_id=f"late-{order}", event_id=f"event-{order}",
                       occurred_at=(timestamp + timedelta(seconds=offset)).isoformat(), ingress_order=order)
        first = await event(c, **inbound)
        assert first.get("ignored") == "out_of_order" and not first["effects"]
        repeat = await event(c, **inbound)
        assert repeat["duplicate"]
    assert "pagar" in (await send(c, phone, "Cliente da Simulação")).lower()
    async with c.ctx.migration.connect() as db:
        markers = (await db.execute(text("""SELECT payload FROM subscription_device_events
            WHERE tenant_id=:t AND payload->>'delivery_ignored'='out_of_order'"""),
            {"t": c.tenant})).scalars().all()
        assert len(markers) == 2 and not any("text" in item or "delivery_state" in item for item in markers)


async def test_confirmed_receipt_survives_followup_and_uncertain_result_is_reconciled(delivery_device):
    c = delivery_device
    phone = "5567900000604"
    await to_confirmation(c, phone)
    receipt = await send(c, phone, "CONFIRMO", acknowledge=False)
    await send(c, phone, "meu pedido")
    grants = await asyncio.gather(permit(c, receipt), permit(c, receipt))
    eligible = [grant for grant in grants if grant["authorized"]]
    assert len(eligible) == 1 and "registrado" in eligible[0]["payload"]["text"]
    await finish(c, receipt, "uncertain", error_code="synthetic_network_timeout")
    assert not (await permit(c, receipt))["authorized"]
    reconciled = await finish(c, receipt, "accepted", reconcile=True, provider_id="synthetic-wa-ack")
    assert reconciled["state"] == "accepted"
    async with c.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t": c.tenant}) == 1
        assert await db.scalar(text("""SELECT reserved_quantity FROM commercial_inventory
            WHERE tenant_id=:t AND variant_id=:v"""), {"t": c.tenant, "v": c.water}) == 1


async def test_uncertain_admission_after_checkout_reuses_order_key(delivery_device, monkeypatch):
    from app import subscription_devices as devices
    c = delivery_device
    phone = "5567900000605"
    await to_confirmation(c, phone)
    key = dict(message_id="confirm-replayed-after-interruption", event_id="lost-confirmation")
    original = devices._insert_effect
    async def unavailable(*args, **kwargs):
        raise ConnectionError("synthetic interruption before durable reply")
    with monkeypatch.context() as patch:
        patch.setattr(devices, "_insert_effect", unavailable)
        with pytest.raises(ConnectionError, match="synthetic interruption"):
            await event(c, phone=phone, text="confirmo", **key)
    assert devices._insert_effect is original
    assert "registrado" in (await send(c, phone, "confirmo", **key)).lower()
    assert (await event(c, phone=phone, text="confirmo", **key))["duplicate"]
    async with c.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t": c.tenant}) == 1
        assert await db.scalar(text("""SELECT reserved_quantity FROM commercial_inventory
            WHERE tenant_id=:t AND variant_id=:v"""), {"t": c.tenant, "v": c.water}) == 1


async def test_concurrent_worker_replays_and_customer_double_confirmation_have_one_effect(delivery_device):
    c = delivery_device
    phone = "5567900000618"
    await to_confirmation(c, phone)
    at = datetime.now(timezone.utc).isoformat()
    fields = dict(phone=phone, text="confirmo", occurred_at=at, message_id="same-wire-confirm")
    copies = await asyncio.gather(*(event(c, **fields, event_id=f"relay-{i % 2}") for i in range(10)))
    assert sum(len(r["effects"]) for r in copies) == 1 and sum(r["duplicate"] for r in copies) == 9
    receipt = next(r["effects"][0] for r in copies if r["effects"])
    # The customer then taps twice in earnest. These are distinct provider
    # messages, so the conversational state must prevent a second sale.
    await asyncio.gather(*(event(c, phone=phone, text="confirmo", message_id=f"second-tap-{i}")
                           for i in range(2)))
    grant = await permit(c, receipt)
    assert grant["authorized"] and "registrado" in grant["payload"]["text"].lower()
    await finish(c, receipt, "accepted", provider_id="simulated-ack")
    async with c.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t":c.tenant}) == 1
        assert await db.scalar(text("""SELECT count(*) FROM subscription_device_effects
            WHERE tenant_id=:t AND payload->>'delivery_order_receipt'='true'"""), {"t":c.tenant}) == 1
        assert await db.scalar(text("""SELECT reserved_quantity FROM commercial_inventory
            WHERE tenant_id=:t AND variant_id=:v"""), {"t":c.tenant, "v":c.water}) == 1


async def test_two_valid_quotes_for_same_stock_survive_unrelated_reservation(delivery_device):
    c = delivery_device
    phones = ("5567900000610", "5567900000611")
    for phone in phones:
        await to_confirmation(c, phone)
    responses = await asyncio.gather(*(send(c, phone, "confirmo") for phone in phones))
    assert all("registrado" in reply.lower() for reply in responses), responses
    async with c.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t":c.tenant}) == 2
        assert await db.scalar(text("""SELECT reserved_quantity FROM commercial_inventory
            WHERE tenant_id=:t AND variant_id=:v"""), {"t":c.tenant, "v":c.water}) == 2


async def test_unexpired_whatsapp_summary_from_previous_release_can_still_confirm(delivery_device, monkeypatch):
    c = delivery_device
    phone = "5567900000615"
    original = delivery_storefront.quote_signature
    with monkeypatch.context() as patch:
        # The previous WhatsApp implementation used the public signature inputs.
        def previous_release(*args, source="storefront"):
            return original(*args)
        patch.setattr(delivery_storefront, "quote_signature", previous_release)
        await to_confirmation(c, phone)
    assert "registrado" in (await send(c, phone, "confirmo")).lower()
    async with c.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t": c.tenant}) == 1


async def test_long_unparsed_turn_preserves_draft_privacy_and_pause(delivery_device):
    c = delivery_device
    phone = "5567900000619"
    await to_confirmation(c, phone)
    private_text = "frase privada de teste. " * 80 + "confirmo"
    peer_msg = dict(event_id="long-before-confirm", message_id="long-01")
    response = await send(c, phone, private_text, **peer_msg)
    assert "curta" in response.lower() and "registrado" not in response.lower()
    assert (await event(c, phone=phone, text=private_text, **peer_msg))["duplicate"]
    followup = await event(c, phone=phone, text=private_text, message_id="long-02")
    assert not followup["effects"]
    async with c.ctx.migration.connect() as db:
        assert not await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t":c.tenant})
        marker = await db.scalar(text("""SELECT payload FROM subscription_device_events
            WHERE tenant_id=:t AND payload->>'message_id'='long-01'"""), {"t":c.tenant})
        assert marker["delivery_text_over_limit"] and "frase privada" not in str(marker)
    # The unparsed turn could contain requested changes. Show the summary
    # again before acting, even though an older summary had been delivered.
    repeat = await send(c, phone, "confirmo")
    assert "Para confirmar," in repeat and "11,90" in repeat
    assert "registrado" in (await send(c, phone, "confirmo")).lower()
    await send(c, phone, "atendente")
    assert not (await event(c, phone=phone, text=private_text, message_id="long-paused"))["effects"]
    other = "5567900000621"
    overflow = dict(phone=other, message_id="wire-limit", event_id="wire-limit", delivery_text_overflow=True)
    oversized = await event(c, **overflow)
    effect, = oversized["effects"]
    grant = await permit(c, effect)
    assert grant["authorized"] and "curta" in grant["payload"]["text"].lower()
    await finish(c, effect, "accepted", provider_id="synthetic-limit-ack")
    assert (await event(c, **overflow))["duplicate"]


async def test_whatsapp_checkout_revalidates_last_unit_and_new_price(delivery_device):
    c = delivery_device
    phones = ("5567900000612", "5567900000613", "5567900000614")
    for phone in phones:
        await to_confirmation(c, phone)
    # An independent commercial operator changes price after the third summary.
    # Two simultaneous confirmations then compete for a single replacement unit.
    async with c.ctx.migration.begin() as db:
        await db.execute(text("""UPDATE commercial_variants SET unit_price_cents=unit_price_cents+100,
            revision=revision+1 WHERE tenant_id=:t AND id=:v"""), {"t":c.tenant, "v":c.water})
    changed = await send(c, phones[2], "confirmo")
    assert "registrado" not in changed.lower() and "confirm" in changed.lower()
    for phone in phones[:2]:
        await send(c, phone, "desistir")
        await to_confirmation(c, phone)
    async with c.ctx.migration.begin() as db:
        await db.execute(text("""UPDATE commercial_inventory SET quantity_on_hand=1,revision=revision+1
            WHERE tenant_id=:t AND variant_id=:v"""), {"t": c.tenant, "v": c.water})
    responses = await asyncio.gather(*(send(c, phone, "confirmo") for phone in phones[:2]))
    assert sum("registrado" in r.lower() for r in responses) == 1, responses
    async with c.ctx.migration.connect() as db:
        balance = (await db.execute(text("""SELECT quantity_on_hand,reserved_quantity FROM commercial_inventory
            WHERE tenant_id=:t AND variant_id=:v"""), {"t":c.tenant, "v":c.water})).one()
        assert balance == (1,1)
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t":c.tenant}) == 1
