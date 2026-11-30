"""Exercise the demo fixture and WhatsApp against a real tenant-scoped ledger."""
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
import pytest
from sqlalchemy import text

from app import commercial_service as commerce, delivery_catalog as catalog, delivery_storefront as store
from app import delivery_whatsapp as wa
from app.commercial_schemas import ReplaceStock
from app.database import tenant_transaction
from app.inventory_availability import DELIVERY_LEDGER, available_quantity
from app.tenant_access import TenantAccess
from scripts import qualify_delivery_test_store as qa
from test_delivery_catalog_postgres import business, complete_delivery_setup, new_product, onboarding_db

pytestmark = pytest.mark.integration


async def test_demo_catalogue_clock_replay_and_external_observation(onboarding_db, monkeypatch):
    ctx = onboarding_db
    tenant, actor = await business(ctx, monkeypatch)
    monkeypatch.setenv("PUBLIC_SITE_SIGNING_KEY", uuid4().hex + uuid4().hex)
    await complete_delivery_setup(ctx, tenant)
    access = TenantAccess("owner", actor.account_id)
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        await store.save_store(db, tenant, access, store.Storefront(revision=0, slug="qa-" + uuid4().hex[:9],
            title=qa.TITLE, enabled=False, allow_pickup=True, payment_methods=["cash", "pix"], items=[]))
        data = new_product("Agua mineral 20 L - TESTE")
        data["initial_quantity"] = 10
        water = (await catalog.create_item(db,tenant,access,catalog.ProductCreate.model_validate(data)))["variant_id"]
        # A legacy external/panel count physically holds ten, one already reserved.
        await db.execute(text("""UPDATE commercial_inventory SET source='delivery_panel',
            observed_at=now()-interval '5 days', valid_until=now()-interval '4 days',reserved_quantity=1
            WHERE tenant_id=:t AND variant_id=:v"""), {"t":tenant,"v":water})
        _, rows = await wa.shop_and_items(db, tenant)
        assert available_quantity(rows[0], commerce.now_utc()) is None
        response, state = await wa.answer(db,tenant,qa.TEST_PHONE,"Quero uma água",{},False)
        assert "confira o estoque" in response and state == {}
    assert await qa.locate(ctx.runtime) == tenant
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        await qa.seed(db, tenant)
        await qa.seed(db, tenant)
        # Let the underlying physical observation expire by several days.
        await db.execute(text("""UPDATE commercial_inventory SET observed_at=now()-interval '5 days',
            valid_until=now()-interval '4 days' WHERE tenant_id=:t"""), {"t": tenant})
        await qa.exercise(db, tenant)
        inv = await catalog.locked_inventory(db, tenant, water)
        assert (inv["quantity_on_hand"], inv["reserved_quantity"], inv["source"]) == (10,1,DELIVERY_LEDGER)
        assert await db.scalar(text("SELECT count(*) FROM commercial_products WHERE tenant_id=:t"), {"t":tenant}) == 1 + len(qa.PRODUCTS)
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t":tenant}) == 0
        assert await db.scalar(text("SELECT count(*) FROM delivery_catalog_operations WHERE tenant_id=:t AND operation_key LIKE 'qa-demo-stock-v1:%'"), {"t":tenant}) == 1 + len(qa.PRODUCTS)
        page = await catalog.list_items(db, tenant, search="", category="", status_filter="all", low_stock=False, offset=0, include_channels=True)
        assert {r["whatsapp_catalogue_status"] for r in page["items"]} == {"ready", "stock_empty"}
        low = await catalog.list_items(db, tenant, search="", category="", status_filter="all", low_stock=True, offset=0)
        assert [item["name"] for item in low["items"]] == ["Guardanapos de papel"]
        # One declared output movement leaves all reservations intact.
        await catalog.adjust(db, tenant, access, water, catalog.Adjustment(movement="out", quantity=2,
            expected_revision=inv["revision"], idempotency_key=uuid4().hex))
        updated = await catalog.locked_inventory(db, tenant, water)
        assert (updated["quantity_on_hand"], updated["reserved_quantity"]) == (8,1)
        await qa.seed(db, tenant)
        assert (await catalog.locked_inventory(db, tenant, water))["quantity_on_hand"] == 8
    stamp = commerce.now_utc() - timedelta(days=3)
    observation = dict(mode="tracked",quantity_on_hand=8,observed_at=stamp,valid_until=stamp+timedelta(hours=24))
    async with ctx.runtime() as db:
        with pytest.raises(HTTPException, match="saldo gerenciado"):
            await commerce.observe_stock(db,tenant,water,ReplaceStock(expected_revision=updated["revision"],
                stock={**observation, "source":DELIVERY_LEDGER}), access)
        await commerce.observe_stock(db,tenant,water,ReplaceStock(expected_revision=updated["revision"],
            stock={**observation, "source":"Observação externa de teste"}), access)
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        _, rows = await wa.shop_and_items(db, tenant)
        row = next(r for r in rows if r["variant_id"]==water)
        assert available_quantity(row, commerce.now_utc()) is None
        assert "confira o estoque" in (await wa.answer(db,tenant,qa.TEST_PHONE,"Quero uma água de 20 litros",{},False))[0]
        await db.execute(text("UPDATE delivery_storefronts SET enabled=true WHERE tenant_id=:t"), {"t":tenant})
        with pytest.raises(RuntimeError, match="nome e publicação"):
            await qa.seed(db, tenant)
    with pytest.raises(RuntimeError, match="empresa de testes única"):
        await qa.locate(ctx.runtime)
