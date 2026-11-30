"""A scheduled WhatsApp quote must agree with the time saved in Delivery."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from app import delivery_catalog, delivery_logistics, delivery_storefront, delivery_whatsapp
from app.database import tenant_transaction
from app.tenant_access import TenantAccess
from test_delivery_catalog_postgres import business, complete_delivery_setup, new_product, onboarding_db


pytestmark = pytest.mark.integration


async def test_checkout_saves_only_the_last_explicitly_reviewed_time(onboarding_db, monkeypatch):
    ctx = onboarding_db
    tenant, actor = await business(ctx, monkeypatch)
    await complete_delivery_setup(ctx, tenant)
    access = TenantAccess("owner", actor.account_id)
    monkeypatch.setenv("PUBLIC_SITE_SIGNING_KEY", uuid4().hex + uuid4().hex)
    phone = "+5567900006713"
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        previous = await delivery_logistics.get_policy(db, tenant)
        zone = ZoneInfo(previous["timezone"])
        local_day = datetime.now(zone).date() + timedelta(days=1)
        await delivery_logistics.save_policy(db, tenant, access, delivery_logistics.PolicyUpdate(
            expected_revision=previous["revision"], coverage_mode="areas",
            areas=[dict(city="Campo Grande", state="MS", neighborhood="Centro", fee_cents=250)],
            scheduling_enabled=True, lead_minutes=15, horizon_days=3,
            windows=[dict(weekday=local_day.weekday(), start="09:00", end="11:00")]))
        await delivery_storefront.save_store(db, tenant, access, delivery_storefront.Storefront(
            revision=0, slug="qa-" + uuid4().hex[:10], title="Distribuidora de simulação",
            enabled=False, allow_delivery=True, allow_pickup=False, payment_methods=["pix"], items=[]))
        await delivery_catalog.create_item(db, tenant, access, delivery_catalog.ProductCreate.model_validate(new_product("Água 10 L")))
        state = {}
        for phrase in ["Quero uma água de 10 litros para entrega amanhã às 9h", "Lia",
                       "Rua de Teste, 123, Centro, Campo Grande/MS", "Pix"]:
            reply, state = await delivery_whatsapp.answer(db, tenant, phone, phrase, state, False)
        assert state["stage"] == "confirm" and "às 09:00" in reply
        first_token = state["proposal"]["quote"]
        reply, state = await delivery_whatsapp.answer(db, tenant, phone, "Agendar para amanhã às 10h", state, True)
        assert "às 10:00" in reply and first_token != state["proposal"]["quote"]
        _, waiting = await delivery_whatsapp.answer(db, tenant, phone, "confirmo", state, False)
        assert waiting["stage"] == "confirm" and not waiting.get("last_order")
        _, done = await delivery_whatsapp.answer(db, tenant, phone, "confirmo", waiting, True)
        assert done["last_order"]
        stored = (await db.execute(text("SELECT scheduled_at, delivery_fee_cents FROM delivery_order_details WHERE tenant_id=:t"),
                                   {"t":tenant})).mappings().one()
        target = datetime.combine(local_day, datetime.min.time().replace(hour=10), zone).astimezone(timezone.utc)
        assert stored["scheduled_at"] == target and stored["delivery_fee_cents"] == 250
