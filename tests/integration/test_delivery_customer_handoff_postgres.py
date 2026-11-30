"""Financial claims and operator handoff through authenticated synthetic Delivery events."""
from datetime import datetime, timezone
from uuid import uuid4
import asyncio

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text

from app import inbox_control as control, delivery_manual_pix, inbox_conversations
from app.tenant_access import TenantAccess
from app.database import tenant_transaction
from test_subscription_devices_postgres import internal, scope
from test_delivery_broker_resilience import (
    delivery_device, device_case, disposable_environment, new_owner_http, onboarding_db,
    event, finish, permit, send, to_confirmation,
)

pytestmark = pytest.mark.integration


@pytest_asyncio.fixture
async def central_device(delivery_device, monkeypatch):
    c = delivery_device
    monkeypatch.setenv("INBOX_CONTROL_ENABLED", "1")
    async with c.ctx.migration.begin() as db:
        await db.execute(text("""INSERT INTO tenant_plan_controls
            (tenant_id,manual_plan_code,manual_started_at,manual_actor_id,manual_reason)
            VALUES (:t,'elite',now(),:a,'Habilitação sintética para teste de retomada')
            ON CONFLICT (tenant_id) DO UPDATE SET manual_plan_code='elite',manual_started_at=now(),
              manual_actor_id=:a,manual_reason=EXCLUDED.manual_reason"""), {"t": c.tenant, "a": c.ctx.actor.account_id})
    try:
        yield c
    finally:
        async with c.ctx.migration.begin() as db:
            for table in ("inbox_control_events", "inbox_reads", "inbox_messages", "inbox_controls", "inbox_channel_links"):
                await db.execute(text(f"DELETE FROM {table} WHERE tenant_id=:t"), {"t": c.tenant})


async def current_row(c, phone):
    async with c.ctx.migration.connect() as db:
        return (await db.execute(text("""SELECT * FROM inbox_controls WHERE tenant_id=:t
          AND channel_id=:c AND contact_e164=:phone"""), {"t": c.tenant, "c": c.row["id"], "phone": "+" + phone})).mappings().one()


async def set_mode(c, phone, mode):
    old = await current_row(c, phone)
    return await control.change_control(c.tenant, c.row["id"], control.Change(
        contact_e164="+" + phone, expected_revision=old["revision"], mode=mode), actor=c.ctx.actor)


async def test_first_link_queue_ownership_pause_and_resume_without_old_quote(central_device):
    c, phone = central_device, "5567900000701"
    await to_confirmation(c, phone)
    handoff = await send(c, phone, "Quero falar com uma pessoa de verdade")
    assert "registrada na Central" in handoff
    row = await current_row(c, phone)
    assert row["mode"] == "human" and row["assigned_account_id"] is None
    async with c.ctx.runtime() as db, tenant_transaction(db, c.tenant):
        await control.check_channel(db, c.tenant, c.row["id"], "+" + phone, delivery_control=True)
        with pytest.raises(HTTPException) as other_contact:
            await control.check_channel(db, c.tenant, c.row["id"], "+5567900000702", delivery_control=True)
        assert other_contact.value.status_code == 404
        with pytest.raises(HTTPException):
            await control.check_channel(db, c.tenant, c.row["id"], "+" + phone)
    # Real operator API output includes the private handoff context along with history.
    exposed = await inbox_conversations.messages(c.tenant, c.row["id"], phone="+" + phone, before=None, actor=c.ctx.actor)
    assert exposed["native_reply"] is True
    notes = [message["delivery_handoff"] for message in exposed["items"] if message.get("delivery_handoff")]
    assert len(notes) == 1 and "Cliente solicitou uma pessoa" in notes[0] and "Água" in notes[0]
    assigned = await set_mode(c, phone, "human")
    assert assigned["assigned_account_id"] == str(c.ctx.actor.account_id)
    for message in ("retomar atendimento", "confirmo", "Quero gás"):
        assert (await event(c, phone=phone, text=message, message_id=uuid4().hex))["effects"] == []
    await set_mode(c, phone, "ai")
    summary = await send(c, phone, "retomar atendimento")
    assert "Para confirmar," in summary and "Água" in summary
    async with c.ctx.migration.connect() as db:
        assert not await db.scalar(text("SELECT count(*) FROM delivery_storefront_orders WHERE tenant_id=:t"), {"t": c.tenant})
        history = (await db.execute(text("SELECT direction,body,status FROM inbox_messages WHERE tenant_id=:t AND control_id=:id"),
                                    {"t": c.tenant, "id": row["id"]})).mappings().all()
        assert any(r["body"] == "Quero gás" and r["direction"] == "in" for r in history)
        assert any(r["body"] == handoff and r["status"] == "accepted" for r in history)


async def test_send_slot_guards_takeover_and_revoked_device(central_device):
    c, phone = central_device, "5567900000703"
    effect = await send(c, phone, "Tem água?", acknowledge=False)
    assert (await permit(c, effect))["authorized"]
    with pytest.raises(HTTPException) as unconfirmed:
        await set_mode(c, phone, "human")
    assert unconfirmed.value.status_code == 409
    await finish(c, effect, "accepted", provider_id=uuid4().hex)
    await set_mode(c, phone, "human")
    async with c.ctx.migration.begin() as db:
        await db.execute(text("UPDATE subscription_devices SET status='disabled' WHERE id=:d"), {"d": c.saved["id"]})
    async with c.ctx.runtime() as db, tenant_transaction(db, c.tenant):
        with pytest.raises(HTTPException) as revoked:
            await control.check_channel(db, c.tenant, c.row["id"], "+" + phone, delivery_control=True)
        assert revoked.value.status_code == 404


async def test_payment_amendment_and_single_method_checkout(delivery_device):
    c, phone = delivery_device, "5567900000704"
    await to_confirmation(c, phone)
    reply = await send(c, phone, "Na verdade vou pagar em Pix")
    assert "Pix manual" in reply and "Para confirmar," in reply
    reply = await send(c, phone, "Não é Pix, é dinheiro com troco para cinquenta")
    assert "dinheiro" in reply and "50,00" in reply and "Para confirmar," in reply
    mixed = await send(c, phone, "Vou pagar metade em dinheiro e metade no Pix")
    assert "uma forma" in mixed
    assert "registrado!" not in await send(c, phone, "confirmo")
    assert "Para confirmar," in await send(c, phone, "Pix")
    assert "confer" in (await send(c, phone, "Já paguei")).lower()
    # A claim never creates an order. Review the actual summary anew before authorizing.
    async with c.ctx.migration.connect() as db:
        assert not await db.scalar(text("SELECT count(*) FROM delivery_storefront_orders WHERE tenant_id=:t"), {"t": c.tenant})
    reply = await send(c, phone, "Ver resumo")
    assert "Pix manual" in reply
    assert "registrado" in (await send(c, phone, "confirmo")).lower()
    async with c.ctx.migration.connect() as db:
        order = (await db.execute(text("SELECT * FROM delivery_storefront_orders WHERE tenant_id=:t"), {"t": c.tenant})).mappings().one()
        assert order["payment_preference"] == "pix"
        assert order["change_for_cents"] is None
        assert await db.scalar(text("""SELECT o.payment_status FROM commercial_orders o
            JOIN delivery_storefront_orders d ON d.tenant_id=o.tenant_id AND d.order_id=o.id
            WHERE o.tenant_id=:t"""), {"t": c.tenant}) == "not_verified"
        assert not await db.scalar(text("SELECT confirmed_at FROM delivery_pix_orders WHERE tenant_id=:t AND order_id=:o"),
                                   {"t": c.tenant, "o": order["order_id"]})


async def test_pending_receipt_requires_reconciliation_across_operator_takeover(central_device):
    c, phone = central_device, "5567900000705"
    await to_confirmation(c, phone)
    notice = await send(c, phone, "atendente", acknowledge=False)
    grant = await permit(c, notice)
    assert grant["authorized"] and grant["payload"]["delivery_handoff_notice"]
    await finish(c, notice, "uncertain")
    with pytest.raises(HTTPException) as held:
        await set_mode(c, phone, "human")
    assert held.value.status_code == 409
    await finish(c, notice, "accepted", provider_id=uuid4().hex, reconcile=True)
    assigned = await set_mode(c, phone, "human")
    assert assigned["assigned_account_id"] == str(c.ctx.actor.account_id)
    assert (await event(c, phone=phone, text="retomar atendimento", message_id=uuid4().hex))["effects"] == []


async def test_switching_off_central_does_not_reenable_automation_under_operator(central_device, monkeypatch):
    c, phone = central_device, "5567900000706"
    await send(c, phone, "Oi")
    outstanding = await send(c, phone, "Tem água?", acknowledge=False)
    await set_mode(c, phone, "human")
    monkeypatch.setenv("INBOX_CONTROL_ENABLED", "0")
    assert not (await permit(c, outstanding))["authorized"]
    assert (await event(c, phone=phone, text="Quero retirar água", message_id=uuid4().hex))["effects"] == []


async def test_channel_revocation_fences_a_racing_new_contact_before_first_link(central_device):
    c, phone = central_device, "5567900000707"
    request = {**scope(c), "event_id": uuid4().hex, "kind": "text",
               "occurred_at": datetime.now(timezone.utc).isoformat(),
               "phone": phone, "message_id": uuid4().hex, "text": "Quero falar com atendente"}
    async with c.ctx.migration.begin() as db:
        await db.execute(text("UPDATE qr_channels SET enabled=false WHERE id=:id"), {"id": c.row["id"]})
        incoming = asyncio.create_task(internal(c, "/event", request))
        await asyncio.sleep(.03)
        assert not incoming.done()
    denied = await asyncio.wait_for(incoming, timeout=5)
    assert denied.status_code == 401
    async with c.ctx.migration.connect() as db:
        assert not await db.scalar(text("SELECT count(*) FROM inbox_controls WHERE tenant_id=:t AND contact_e164=:p"),
                                   {"t": c.tenant, "p": "+" + phone})


async def test_private_manual_pix_instructions_only_in_signed_recipient_grant(central_device):
    c, phone = central_device, "5567900000708"
    key = uuid4().hex + "@example.test"
    async with c.ctx.runtime() as db, tenant_transaction(db, c.tenant):
        await delivery_manual_pix.save_settings(db, c.tenant, TenantAccess("owner", c.ctx.actor.account_id),
            delivery_manual_pix.Settings(expected_revision=0, key_type="email", key=key, holder="Distribuidora de Teste"))
    await to_confirmation(c, phone)
    assert "Pix manual" in await send(c, phone, "Na verdade vou pagar no Pix")
    effect = await send(c, phone, "confirmo", acknowledge=False)
    grant = await permit(c, effect)
    assert grant["authorized"] and grant["payload"]["phone"] == phone and key in grant["payload"]["text"]
    assert "delivery_private_text" not in grant["payload"]
    await finish(c, effect, "accepted", provider_id=uuid4().hex)
    async with c.ctx.migration.connect() as db:
        queue = await db.scalar(text("SELECT payload FROM subscription_device_effects WHERE id=:op"),
                                {"op": effect["operation_id"]})
        assert key not in str(queue) and queue["delivery_private_text"]
        assert not await db.scalar(text("SELECT count(*) FROM inbox_messages WHERE tenant_id=:t AND position(:key in body)>0"),
                                   {"t": c.tenant, "key": key})
        assert not await db.scalar(text("SELECT count(*) FROM delivery_pix_orders WHERE tenant_id=:t AND confirmed_at IS NOT NULL"),
                                   {"t": c.tenant})


async def test_unassigned_contact_can_resume_but_assigned_safety_case_stays_with_operator(central_device):
    c, phone = central_device, "5567900000709"
    await to_confirmation(c, phone)
    assert "antes de alguém assumir" in await send(c, phone, "quero falar com atendente")
    assert "Para confirmar," in await send(c, phone, "retomar atendimento")
    assert (await current_row(c, phone))["mode"] == "ai"
    await set_mode(c, phone, "human")
    held = await event(c, phone=phone, text="Estou sentindo cheiro forte de gás", message_id=uuid4().hex)
    assert not held["effects"]
    history = await inbox_conversations.messages(c.tenant, c.row["id"], phone="+" + phone, before=None, actor=c.ctx.actor)
    assert any("risco imediato" in (m["delivery_handoff"] or "") for m in history["items"])


async def test_emergency_in_long_text_reaches_central_without_raw_content(central_device):
    c, phone = central_device, "5567900000620"
    long_message = "frase privada de teste. " * 80 + "Está vazando gás, tem cheiro forte de gás."
    danger = await send(c, phone, long_message)
    assert "193" in danger
    async with c.ctx.migration.connect() as db:
        incoming = await db.scalar(text("""SELECT body FROM inbox_messages WHERE tenant_id=:t
            AND direction='in'"""), {"t":c.tenant})
        assert incoming == "[Mensagem longa com relato de risco]"
        assert not await db.scalar(text("""SELECT count(*) FROM inbox_messages WHERE tenant_id=:t
            AND body ILIKE '%frase privada%'"""), {"t":c.tenant})


async def test_combined_name_and_payment_validate_both_slots_and_keep_manual_file_unverified(central_device):
    c, phone = central_device, "5567900000710"
    ask = await send(c, phone, "Quero uma água de 20 litros para retirar")
    assert "nome" in ask
    offer = await send(c, phone, "Meu nome é Cliente Sintético, vou pagar no Pix")
    assert "Cliente Sintético" in offer and "Pix manual" in offer and "Para confirmar," in offer
    await send(c, phone, "confirmo")
    proof = {"type": "document", "subject": "receipt", "status": "readable", "amount_cents": 1190,
             "payment_date": "2026-11-28", "payment_time": "16:49"}
    incoming = await event(c, phone=phone, message_id=uuid4().hex, delivery_media=proof)
    assert len(incoming["effects"]) == 1
    notice = incoming["effects"][0]
    assert "confer" in (await permit(c, notice))["payload"]["text"]
    await finish(c, notice, "accepted", provider_id=uuid4().hex)
    await set_mode(c, phone, "human")
    second = await event(c, phone=phone, message_id=uuid4().hex, delivery_media={**proof, "amount_cents": 620})
    assert second["effects"] == []
    history = await inbox_conversations.messages(c.tenant, c.row["id"], phone="+" + phone, before=None, actor=c.ctx.actor)
    notes = [m["delivery_handoff"] for m in history["items"] if m.get("delivery_handoff")]
    assert any("11,90" in note and "28/11/2026" in note and "16:49" in note for note in notes)
    assert any("6,20" in note and "pendente" in note for note in notes)
    async with c.ctx.migration.connect() as db:
        assert not await db.scalar(text("SELECT count(*) FROM delivery_pix_orders WHERE tenant_id=:t AND confirmed_at IS NOT NULL"),
                                   {"t": c.tenant})
