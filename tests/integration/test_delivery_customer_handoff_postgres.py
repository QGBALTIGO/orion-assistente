"""Financial claims and operator handoff through authenticated synthetic Delivery events."""
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text

from app import inbox_control as control
from app.database import tenant_transaction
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
    assigned = await set_mode(c, phone, "human")
    assert assigned["assigned_account_id"] == str(c.ctx.actor.account_id)
    for message in ("retomar atendimento", "confirmo", "Quero gás"):
        assert (await event(c, phone=phone, text=message, message_id=uuid4().hex))["effects"] == []
    await set_mode(c, phone, "ai")
    summary = await send(c, phone, "retomar atendimento")
    assert "CONFIRMO" in summary and "Água" in summary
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
    assert "Pix manual" in reply and "CONFIRMO" in reply
    reply = await send(c, phone, "Não é Pix, é dinheiro com troco para cinquenta")
    assert "dinheiro" in reply and "50,00" in reply and "CONFIRMO" in reply
    mixed = await send(c, phone, "Vou pagar metade em dinheiro e metade no Pix")
    assert "uma forma" in mixed
    assert "registrado!" not in await send(c, phone, "confirmo")
    assert "CONFIRMO" in await send(c, phone, "Pix")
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
