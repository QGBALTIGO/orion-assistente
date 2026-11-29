"""A real signed checkout, reservation and customer-owned order lookup with PostgreSQL."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import text
from test_delivery_catalog_postgres import (  # noqa: F401
    business,
    complete_delivery_setup,
    new_product,
    onboarding_db,
)

from app import delivery_catalog as catalog
from app import delivery_storefront as store
from app import delivery_whatsapp as wa
from app.catalog_api import Actor
from app.database import tenant_transaction
from app.tenant_access import TenantAccess

pytestmark = pytest.mark.integration
PHONE = "+5567900000174"
OTHER = "+5567900000175"


async def seed(ctx, actor, tenant):
    await complete_delivery_setup(ctx, tenant)
    access = TenantAccess("owner", actor.account_id)
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        result = {}
        for key, title, category in (
            ("water", "Água de 10 L", "Água"),
            ("ice", "Gelo em cubos", "Gelo"),
        ):
            data = new_product(title)
            data["product"]["synonyms"] = []
            data["variant"]["sku"] = key
            data["details"].update(category=category, barcode=None)
            data["initial_quantity"] = 30
            row = await catalog.create_item(
                db, tenant, access, catalog.ProductCreate.model_validate(data)
            )
            result[key] = str(row["variant_id"])
        await store.save_store(
            db,
            tenant,
            access,
            store.Storefront(
                revision=0,
                slug="edit-" + uuid4().hex[:8],
                title="Distribuidora de teste",
                enabled=False,
                allow_pickup=True,
                payment_methods=["pix", "cash"],
                items=[],
            ),
        )
        return result


async def checkout_with_edit(db, tenant, phone, skus):
    initial = {
        "stage": "payment",
        "mode": "pickup",
        "payment_preference": "pix",
        "customer_name": "Cliente Sintético",
        "items": [
            {"variant_id": skus["water"], "quantity": 3},
            {"variant_id": skus["ice"], "quantity": 1},
        ],
    }
    review, draft = await wa.answer(
        db, tenant, phone, "Tira uma das águas de 10 L", initial, False
    )
    assert "2 × Água de 10 L" in review and "1 × Gelo" in review
    assert draft["stage"] == "confirm" and "R$ 37,50" in review
    reply, first = await wa.answer(db, tenant, phone, "confirmo", draft, True)
    assert "registrado" in reply and "last_order" in first
    _, replay = await wa.answer(db, tenant, phone, "confirmo", draft, True)
    assert replay == first
    return first["last_order"]


async def test_draft_and_registered_orders_stay_separate_across_contacts_and_stores(
    onboarding_db,  # noqa: F811 - pytest injects the imported fixture
    monkeypatch,
):
    ctx = onboarding_db
    tenant, actor = await business(ctx, monkeypatch)
    other_ctx = SimpleNamespace(new_actor=Actor("member", account_id=ctx.other))
    second, second_actor = await business(
        other_ctx, monkeypatch, name="Distribuidora de outro teste"
    )
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS", f"{tenant},{second}")
    monkeypatch.setenv(
        "PUBLIC_SITE_SIGNING_KEY", "synthetic-local-order-quote-" + uuid4().hex
    )
    skus = await seed(ctx, actor, tenant)
    skus_b = await seed(ctx, second_actor, second)
    async with ctx.runtime() as db, tenant_transaction(db, second):
        foreign = await checkout_with_edit(db, second, PHONE, skus_b)
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        first = await checkout_with_edit(db, tenant, PHONE, skus)
        another = await checkout_with_edit(db, tenant, PHONE, skus)
        other_phone = await checkout_with_edit(db, tenant, OTHER, skus)
        reply, case = await wa.answer(db, tenant, PHONE, "Cadê meu pedido?", {}, False)
        assert first in reply and another in reply and case["order_lookup"] == "status"
        assert other_phone not in reply and foreign not in reply
        reply, case = await wa.answer(db, tenant, PHONE, first, case, False)
        assert (
            first in reply
            and "recebido" in reply
            and case["order_case"]["code"] == first
        )
        for unavailable in (other_phone, foreign):
            reply, _ = await wa.answer(
                db, tenant, PHONE, f"Cancela o pedido {unavailable}", {}, False
            )
            assert "Não encontrei" in reply and unavailable not in reply
        waiting, op = await wa.answer(db, tenant, PHONE, "Quero cancelar", {}, False)
        assert "código" in waiting and op["order_lookup"] == "cancel"
        reply, selected = await wa.answer(db, tenant, PHONE, another, op, False)
        assert (
            another in reply
            and "atendente" in reply
            and selected["order_case"]["action"] == "cancel"
        )
        assert "cancelado" not in reply and "estornado" not in reply
        rows = (
            (
                await db.execute(
                    text("""SELECT o.status,q.contact_e164,q.total_cents,d.customer_id,
              d.intake_channel,d.mode,p.confirmed_at
            FROM commercial_orders o JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
            JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
            LEFT JOIN delivery_pix_orders p ON (p.tenant_id,p.order_id)=(o.tenant_id,o.id)
            WHERE o.tenant_id=:t"""),
                    {"t": tenant},
                )
            )
            .mappings()
            .all()
        )
        assert len(rows) == 3
        assert {r["contact_e164"] for r in rows} == {PHONE, OTHER}
        assert all(
            r["customer_id"]
            and r["status"] == "confirmed"
            and r["total_cents"] == 3750
            and r["intake_channel"] == "whatsapp"
            and r["mode"] == "pickup"
            and r["confirmed_at"] is None
            for r in rows
        )
        actual = (
            await db.execute(
                text("""SELECT variant_id, reserved_quantity, quantity_on_hand
              FROM commercial_inventory WHERE tenant_id=:t"""),
                {"t": tenant},
            )
        ).all()
        assert {(str(v), r, h) for v, r, h in actual} == {
            (skus["water"], 6, 30),
            (skus["ice"], 3, 30),
        }
        assert (
            await db.scalar(
                text("SELECT count(*) FROM financial_entries WHERE tenant_id=:t"),
                {"t": tenant},
            )
            == 0
        )
    async with ctx.migration.begin() as admin:
        await admin.execute(
            text("""UPDATE commercial_orders SET created_at=now()-interval '1 day'
                WHERE tenant_id=:tenant AND left(id::text,8)=:code"""),
            {"tenant": tenant, "code": first.lower()},
        )
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        reply, case = await wa.answer(
            db, tenant, PHONE, "Cancela aquele de ontem, o de hoje mantém", {}, False
        )
        assert case["order_case"] == {"action": "cancel", "code": first}
        assert first in reply and another not in reply
        reply, case = await wa.answer(
            db, tenant, PHONE, "Cadê o pedido de hoje?", {}, False
        )
        assert case["order_case"] == {"action": "status", "code": another}
        reply, case = await wa.answer(
            db, tenant, PHONE, "Cancela o pedido antigo", {}, False
        )
        assert "código do pedido anterior" in reply and case["order_lookup"] == "cancel"
        assert another not in reply and first not in reply


async def test_recover_cash_and_replace_expired_quote_before_any_reservation(
    onboarding_db,  # noqa: F811 - pytest injects the imported fixture
    monkeypatch,
):
    ctx = onboarding_db
    tenant, actor = await business(ctx, monkeypatch)
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS", str(tenant))
    monkeypatch.setenv(
        "PUBLIC_SITE_SIGNING_KEY", "synthetic-local-order-quote-" + uuid4().hex
    )
    skus = await seed(ctx, actor, tenant)
    initial = {
        "mode": "pickup",
        "customer_name": "Cliente Sintético",
        "payment_preference": "cash",
        "change_for_cents": 100,
        "items": [{"variant_id": skus["water"], "quantity": 2}],
    }

    class LaterDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return super().now(tz) + timedelta(minutes=11)

    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        shop, rows = await wa.shop_and_items(db, tenant)
        message, recover = await wa.next_step(db, tenant, shop, rows, initial, PHONE)
        assert "menor que o total" in message and recover["stage"] == "change"
        assert (
            recover["items"] == initial["items"] and "change_for_cents" not in recover
        )
        message, expired = await wa.answer(
            db, tenant, PHONE, "sem troco", recover, False
        )
        assert "R$ 25,00" in message and expired["stage"] == "confirm"
        original_key = expired["proposal"]["idempotency_key"]
        monkeypatch.setattr(wa, "datetime", LaterDateTime)
        monkeypatch.setattr(store.commerce, "now_utc", lambda: LaterDateTime.now(UTC))
        message, fresh = await wa.answer(db, tenant, PHONE, "confirmo", expired, True)
        assert "expirou" in message and fresh["stage"] == "confirm"
        assert fresh["proposal"]["idempotency_key"] != original_key
        assert fresh["proposal"]["items"] == initial["items"] and "R$ 25,00" in message
        count = text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:tenant")
        query = text(
            "SELECT reserved_quantity FROM commercial_inventory WHERE tenant_id=:tenant AND variant_id=:sku"
        )
        params = {"tenant": tenant, "sku": skus["water"]}
        assert await db.scalar(count, params) == 0
        assert await db.scalar(query, params) == 0
        message, completed = await wa.answer(db, tenant, PHONE, "confirmo", fresh, True)
        assert "registrado" in message and completed.get("last_order")
        assert await db.scalar(count, params) == 1
        assert await db.scalar(query, params) == 2
