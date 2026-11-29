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


async def test_repeat_from_owned_history_quotes_only_current_items_and_requires_separate_consent(
    onboarding_db,  # noqa: F811 - pytest injects the imported fixture
    monkeypatch,
):
    ctx = onboarding_db
    tenant, actor = await business(ctx, monkeypatch)
    second_ctx = SimpleNamespace(new_actor=Actor("member", account_id=ctx.other))
    second, other_actor = await business(
        second_ctx, monkeypatch, name="Outra distribuidora de repetição"
    )
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS", f"{tenant},{second}")
    monkeypatch.setenv(
        "PUBLIC_SITE_SIGNING_KEY", "synthetic-local-order-quote-" + uuid4().hex
    )
    skus = await seed(ctx, actor, tenant)
    await seed(ctx, other_actor, second)
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        old = await checkout_with_edit(db, tenant, PHONE, skus)
        other_phone = await checkout_with_edit(db, tenant, OTHER, skus)
        no_history, _ = await wa.answer(
            db, tenant, "+5567900000197", "a de sempre", {}, False
        )
        assert "Não encontrei" in no_history and old not in no_history
    async with ctx.runtime() as db, tenant_transaction(db, second):
        no_history, _ = await wa.answer(
            db, second, PHONE, "igual da outra vez", {}, False
        )
        assert "Não encontrei" in no_history and "Água" not in no_history
    async with ctx.migration.begin() as db:
        await db.execute(
            text("""UPDATE commercial_orders SET created_at=now()-interval '1 day'
            WHERE tenant_id=:tenant AND left(id::text,8)=:code"""),
            {"tenant": tenant, "code": old.lower()},
        )
        await db.execute(
            text("""UPDATE commercial_variants SET unit_price_cents=1675,revision=revision+1
            WHERE tenant_id=:tenant AND id=:sku"""),
            {"tenant": tenant, "sku": skus["water"]},
        )
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        offer, pending = await wa.answer(
            db, tenant, PHONE, "Manda q nem ontem", {}, False
        )
        assert "2 × Água" in offer and "R$ 16,75" in offer and "1 × Gelo" in offer
        assert set(pending) == {"repeat_offer"} and set(pending["repeat_offer"]) == {
            "items",
            "prices",
        }
        assert (
            "address" not in pending
            and "payment_preference" not in pending
            and "proposal" not in pending
        )
        reply, starts_fresh = await wa.answer(db, tenant, PHONE, "sim", pending, False)
        assert (
            starts_fresh["stage"] == "mode"
            and starts_fresh["items"] == pending["repeat_offer"]["items"]
        )
        assert not {
            "mode",
            "address",
            "payment_preference",
            "proposal",
            "accept_exchange",
        }.intersection(starts_fresh)
        _, dismissed = await wa.answer(db, tenant, PHONE, "não", pending, False)
        assert dismissed == {}
        _, changed_subject = await wa.answer(
            db, tenant, PHONE, "qual é o horário?", pending, False
        )
        assert "repeat_offer" not in changed_subject
    async with ctx.migration.begin() as db:
        await db.execute(
            text("""UPDATE commercial_variants SET unit_price_cents=1800,revision=revision+1
            WHERE tenant_id=:tenant AND id=:sku"""),
            {"tenant": tenant, "sku": skus["water"]},
        )
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        latest, fresh_price = await wa.answer(db, tenant, PHONE, "sim", pending, False)
        assert (
            "Os preços mudaram" in latest
            and "R$ 18,00" in latest
            and "items" not in fresh_price
        )
        assert (
            await db.scalar(
                text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"),
                {"t": tenant},
            )
            == 2
        )
        shop, rows = await wa.shop_and_items(db, tenant)
        _, draft = await wa.next_step(
            db,
            tenant,
            shop,
            rows,
            {
                "customer_name": "Cliente Sintético",
                "mode": "pickup",
                "payment_preference": "pix",
                "items": [{"variant_id": skus["ice"], "quantity": 1}],
            },
            PHONE,
        )
        _, actual = await wa.answer(db, tenant, PHONE, "confirmo", draft, True)
        assert actual.get("last_order")
        question, ambiguity = await wa.answer(
            db, tenant, PHONE, "a de sempre", {}, False
        )
        assert "código" in question and set(ambiguity) == {"repeat_reference"}
        missing, _ = await wa.answer(db, tenant, PHONE, other_phone, ambiguity, False)
        assert "Não encontrei" in missing and other_phone not in missing
        specified, own = await wa.answer(db, tenant, PHONE, old, ambiguity, False)
        assert "2 × Água" in specified and set(own) == {"repeat_offer"}
        reply, most_recent = await wa.answer(
            db, tenant, PHONE, "repete o último pedido", {}, False
        )
        assert "1 × Gelo" in reply and len(most_recent["repeat_offer"]["items"]) == 1
    async with ctx.migration.begin() as db:
        await db.execute(
            text("""UPDATE commercial_inventory SET quantity_on_hand=reserved_quantity
            WHERE tenant_id=:tenant AND variant_id=:sku"""),
            {"tenant": tenant, "sku": skus["water"]},
        )
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        reason, recovered = await wa.answer(
            db, tenant, PHONE, "sim", fresh_price, False
        )
        assert (
            "esgotado" in reason
            and not recovered.get("proposal")
            and "repeat_offer" not in recovered
        )
        assert (
            await db.scalar(
                text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"),
                {"t": tenant},
            )
            == 3
        )


async def test_withdrawn_sku_preserves_current_cart_until_customer_selects_surviving_items(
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
    lines = [
        {"variant_id": skus["water"], "quantity": 2},
        {"variant_id": skus["ice"], "quantity": 1},
    ]
    current = {
        "mode": "pickup",
        "customer_name": "Cliente Sintético",
        "payment_preference": "pix",
        "items": lines,
    }
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        shop, rows = await wa.shop_and_items(db, tenant)
        _, before = await wa.next_step(db, tenant, shop, rows, current, PHONE)
        assert before["stage"] == "confirm"
    async with ctx.migration.begin() as db:
        await db.execute(
            text("""UPDATE delivery_variant_details SET allow_storefront=false
                WHERE tenant_id=:tenant AND variant_id=:sku"""),
            {"tenant": tenant, "sku": skus["water"]},
        )
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        offer, after = await wa.answer(db, tenant, PHONE, "confirmo", before, True)
        assert (
            "1 × Gelo" in offer
            and "Quer continuar só" in offer
            and after["items"] == lines
        )
        assert (
            after["stage"] == "catalog_changed"
            and "proposal" not in after
            and "summary" not in after
        )
        _, no = await wa.answer(db, tenant, PHONE, "não", after, False)
        assert not no["catalog_remaining"] and no["items"] == lines
        _, replacement = await wa.answer(
            db, tenant, PHONE, "Quero dois gelos", no, False
        )
        assert replacement["stage"] == "confirm" and replacement["proposal"][
            "items"
        ] == [{"variant_id": skus["ice"], "quantity": 2}]
        quote, reviewed = await wa.answer(db, tenant, PHONE, "sim", after, False)
        assert (
            "R$ 12,50" in quote
            and reviewed["stage"] == "confirm"
            and reviewed["items"] == [lines[1]]
        )
        assert all(
            reviewed[key] == current[key]
            for key in ("mode", "payment_preference", "customer_name")
        )
        count = text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t")
        assert await db.scalar(count, {"t": tenant}) == 0
        result, accepted = await wa.answer(
            db, tenant, PHONE, "confirmo", reviewed, True
        )
        assert "registrado" in result and accepted["last_order"]
        assert await db.scalar(count, {"t": tenant}) == 1
