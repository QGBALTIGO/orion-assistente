"""Revisit the two replay transcripts from the independent review at the outbound boundary."""
import json
import os
from pathlib import Path

import pytest
from sqlalchemy import text
from test_delivery_broker_resilience import delivery_device, device_case, disposable_environment, new_owner_http, onboarding_db, send
from test_delivery_catalog_postgres import new_product
from test_subscription_devices_postgres import event

from app import delivery_catalog, delivery_logistics, delivery_storefront
from app.database import tenant_transaction
from app.tenant_access import TenantAccess
from scripts.delivery_simulation_cases import NEIGHBORHOODS, PRODUCTS

__all__ = ["delivery_device", "device_case", "disposable_environment", "new_owner_http", "onboarding_db"]
pytestmark = pytest.mark.integration


@pytest.mark.parametrize("case_id,sku,count,district,payment,number", [
    ("conversation-1065", "water10", 2, "Vila Nova", "Dinheiro, sem troco", "1165"),
    ("conversation-1068", "water5", 1, "Centro", "Pix", "1168"),
])
async def test_replay_sends_one_order_receipt(delivery_device, case_id, sku, count, district, payment, number):
    case = delivery_device
    phone = "5567900000412"
    access = TenantAccess("owner", case.ctx.actor.account_id)
    item = PRODUCTS[sku]
    async with case.ctx.runtime() as db, tenant_transaction(db, case.tenant):
        product = new_product(item.name)
        product["variant"].update(sku=sku, unit_price_cents=item.cents)
        product["product"]["synonyms"] = []
        product["details"].update(category="Água", barcode=None)
        product["initial_quantity"] = item.quantity
        saved = await delivery_catalog.create_item(db, case.tenant, access, delivery_catalog.ProductCreate.model_validate(product))
        await delivery_logistics.save_policy(db, case.tenant, access, delivery_logistics.PolicyUpdate(
            expected_revision=0, coverage_mode="areas", areas=[{"city": "Campo Grande", "state": "MS",
            "neighborhood": district, "kind": "included", "fee_cents": NEIGHBORHOODS[district]}]))
        await delivery_storefront.save_store(db, case.tenant, access, delivery_storefront.Storefront(
            revision=1, slug="broker-qa-" + case.tenant.hex[:12], title="Distribuição sintética",
            enabled=False, allow_delivery=True, allow_pickup=True, payment_methods=["cash", "pix"], items=[]))

    transcript = []
    async def turn(message, **ids):
        reply = await send(case, phone, message, **ids)
        transcript.append({"cliente": message, "orion": reply})
        return reply

    await turn(f"Quero {count} {item.plural if count > 1 else item.singular}.")
    await turn("Aline Simulada")
    await turn("Entrega em casa")
    await turn(f"Rua das Flores, {number}, {district}, Campo Grande, MS")
    assert "Para confirmar," in await turn(payment)
    ids = dict(message_id="original-confirmation", event_id="original-confirmation")
    assert "registrado!" in await turn("Confirmo", **ids)
    duplicate = await event(case, phone=phone, text="Confirmo", **{**ids, "event_id": "transport-retry"})
    assert duplicate["duplicate"] and not duplicate["effects"]
    answer = await turn("Confirmo", event_id="new-confirmation", message_id="new-confirmation")
    assert "já" in answer and "registrado" in answer and "registrado!" not in answer
    third = await event(case, phone=phone, text="Confirmo", message_id="third-confirmation")
    assert not third["effects"]
    async with case.ctx.migration.connect() as db:
        params = {"t": case.tenant, "p": "+" + phone, "v": saved["variant_id"]}
        row = (await db.execute(text("""
            SELECT q.total_cents, d.address->>'number', s.payment_preference, o.payment_status
              FROM commercial_orders o JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
              JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
              JOIN delivery_storefront_orders s ON (s.tenant_id,s.order_id)=(o.tenant_id,o.id)
             WHERE o.tenant_id=:t AND q.contact_e164=:p
        """), params)).one()
        assert tuple(row) == (item.cents * count + NEIGHBORHOODS[district], number, "cash" if sku == "water10" else "pix", "not_verified")
        assert await db.scalar(text("SELECT reserved_quantity FROM commercial_inventory WHERE tenant_id=:t AND variant_id=:v"), params) == count
        receipts = await db.scalar(text("""SELECT count(*) FROM subscription_device_effects WHERE tenant_id=:t
            AND payload->>'delivery_order_receipt'='true' AND status='accepted'"""), params)
        assert receipts == 1
    if target := os.getenv("ORION_DELIVERY_REPLAY_EVIDENCE_DIR"):
        path = Path(target)
        path.mkdir(parents=True, exist_ok=True)
        (path / f"{case_id}.json").write_text(json.dumps({"id": case_id, "transport": "peer sintético",
            "turns": transcript, "receipts": receipts, "replayed_event_effects": duplicate["effects"],
            "third_confirmation_effects": third["effects"], "sql": list(row), "reserved": count},
            indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
