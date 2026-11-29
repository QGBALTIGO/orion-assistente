"""Two sequential recipients across authenticated HTTP events, committed orders and outbound effect receipts."""
from uuid import uuid4

import pytest
from sqlalchemy import text
from test_delivery_broker_resilience import (
    delivery_device,
    device_case,
    disposable_environment,
    new_owner_http,
    onboarding_db,
    send,
)
from test_subscription_devices_postgres import event, finish, permit

from app import delivery_api, delivery_logistics, delivery_storefront
from app.database import tenant_transaction
from app.tenant_access import TenantAccess

__all__ = ["delivery_device", "device_case", "disposable_environment", "new_owner_http", "onboarding_db"]
pytestmark = pytest.mark.integration


async def test_separate_orders_keep_both_receipts_across_interleaved_whatsapp_events(delivery_device):
    case = delivery_device
    access = TenantAccess("owner", case.ctx.actor.account_id)
    phone = "5567900003149"
    async with case.ctx.runtime() as db, tenant_transaction(db, case.tenant):
        await delivery_logistics.save_policy(db, case.tenant, access, delivery_logistics.PolicyUpdate(
            expected_revision=0, coverage_mode="areas",
            areas=[{"city": "Campo Grande", "state": "MS", "neighborhood": district, "kind": "included", "fee_cents": fee}
                   for district, fee in (("Centro", 550), ("Vila Sul", 300))]))
        await delivery_storefront.save_store(db, case.tenant, access, delivery_storefront.Storefront(
            revision=1, slug="broker-qa-" + case.tenant.hex[:12], title="Distribuição sintética",
            enabled=False, allow_delivery=True, allow_pickup=True, payment_methods=["cash", "pix"], items=[]))

    await send(case, phone, "Quero duas águas de 20 litros para entrega")
    await send(case, phone, "Cliente de Teste")
    assert "separar" in await send(case, phone, "Uma é pra minha mãe")
    await send(case, phone, "separar")
    await send(case, phone, "Rua Norte, 120, Centro, Campo Grande/MS")
    first_summary = await send(case, phone, "Pix")
    assert "Pedido 1 de 2" in first_summary and "Rua Norte" in first_summary
    first_event = {"message_id": "qa-split-first", "event_id": "split-first", "text": "confirmo", "phone": phone}
    first_effect, = (await event(case, **first_event))["effects"]
    duplicate = await event(case, **{**first_event, "event_id": "split-first-retry"})
    assert duplicate["duplicate"] and not duplicate["effects"]
    async with case.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t": case.tenant}) == 1

    # The second part advances before the peer acknowledges the pending first receipt.
    assert "receber" in await send(case, phone, "confirmo")
    await send(case, phone, "Maria Rosa")
    first_grant = await permit(case, first_effect)
    assert first_grant["authorized"] and "registrado" in first_grant["payload"]["text"].lower()
    assert (await finish(case, first_effect, "accepted", provider_id=uuid4().hex))["state"] == "accepted"
    await send(case, phone, "Rua Leste, 102, Vila Sul, Campo Grande/MS")
    second_summary = await send(case, phone, "dinheiro sem troco")
    assert "Pedido 2 de 2" in second_summary and "Rua Leste" in second_summary and "Rua Norte" not in second_summary
    second_event = {"message_id": "qa-split-second", "event_id": "split-second", "text": "confirmo", "phone": phone}
    second_effect, = (await event(case, **second_event))["effects"]
    assert (await event(case, **second_event))["duplicate"]
    grant = await permit(case, second_effect)
    assert grant["authorized"] and "Primeiro pedido" in grant["payload"]["text"]
    assert (await finish(case, second_effect, "accepted", provider_id=uuid4().hex))["state"] == "accepted"
    async with case.ctx.migration.connect() as db:
        actual = (await db.execute(text("""
            SELECT q.customer_name, d.address->>'number', q.total_cents, s.payment_preference, i.quantity
            FROM commercial_orders o JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
            JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
            JOIN delivery_storefront_orders s ON (s.tenant_id,s.order_id)=(o.tenant_id,o.id)
            JOIN commercial_quote_items i ON (i.tenant_id,i.quote_id)=(q.tenant_id,q.id)
            WHERE o.tenant_id=:t AND q.contact_e164=:phone ORDER BY q.customer_name
        """), {"t": case.tenant, "phone": "+" + phone})).all()
        assert actual == [("Cliente de Teste", "120", case.price + 550, "pix", 1),
                          ("Maria Rosa", "102", case.price + 300, "cash", 1)]
        assert await db.scalar(text("""
            SELECT count(*) FROM subscription_device_effects
            WHERE tenant_id=:t AND payload->>'delivery_order_receipt'='true' AND status='accepted'
        """), {"t": case.tenant}) == 2
        assert await db.scalar(text("SELECT reserved_quantity FROM commercial_inventory WHERE tenant_id=:t AND variant_id=:v"),
                               {"t": case.tenant, "v": case.water}) == 2
    # Independently read via the authenticated dashboard API instead of trusting the bot or the SQL assertions.
    case.app.include_router(delivery_api.router)  # Same tenant-scoped router and dependencies as app.main.
    root = f"/api/v1/tenants/{case.tenant}/delivery/orders"
    listing = await case.client.get(root, params={"channel": "whatsapp", "mode": "delivery"})
    assert listing.status_code == 200, listing.text
    boxes = sorted(listing.json()["items"], key=lambda row: row["customer_name"])
    assert [(row["customer_name"], row["status"], row["total_cents"]) for row in boxes] == [
        ("Cliente de Teste", "confirmed", case.price + 550), ("Maria Rosa", "confirmed", case.price + 300)]
    for box, street, tender in zip(boxes, ("Rua Norte", "Rua Leste"), ("pix", "cash"), strict=True):
        response = await case.client.get(root + "/" + box["id"])
        assert response.status_code == 200, response.text
        detail = response.json()
        assert detail["address"]["street"] == street and detail["storefront"]["payment_preference"] == tender
        assert detail["items"][0]["quantity"] == 1 and detail["storefront"]["contact_e164"] == "+" + phone
