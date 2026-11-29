"""Synthetic WhatsApp destinations, tenant isolation and the actual checkout/stock transaction."""
import json
import os
from pathlib import Path
from time import perf_counter_ns
from uuid import uuid4

import pytest
from sqlalchemy import text
from test_delivery_catalog_postgres import (
    business,
    complete_delivery_setup,
    new_product,
    onboarding_db,
)

from app import delivery_catalog as catalog
from app import delivery_conversation_address as destination
from app import delivery_logistics as logistics
from app import delivery_storefront as store
from app import delivery_whatsapp as wa
from app.database import tenant_transaction
from app.tenant_access import TenantAccess

__all__ = ["onboarding_db"]  # Re-export the migrated PostgreSQL fixture for pytest.
pytestmark = pytest.mark.integration
PHONE = "+5567900003145"
OTHER = "+5567900003146"
ADDR = {"street": "Rua Sintética", "number": "120", "state": "MS", "neighborhood": "Centro", "city": "Campo Grande"}


async def test_scoped_saved_address_revision_and_actual_order_destination(onboarding_db, monkeypatch):
    ctx = onboarding_db
    tenant, actor = await business(ctx, monkeypatch)
    await complete_delivery_setup(ctx, tenant)
    access = TenantAccess("owner", actor.account_id)
    monkeypatch.setenv("PUBLIC_SITE_SIGNING_KEY", uuid4().hex + uuid4().hex)
    address_id = uuid4()
    for company, phone, label, house, address_key in (
            (tenant, PHONE, "Casa", "120", address_id), (tenant, OTHER, "Outra pessoa", "999", uuid4()),
            (ctx.a, PHONE, "Outra empresa", "987", uuid4())):
        customer = uuid4()
        async with ctx.migration.begin() as db:
            await db.execute(text("INSERT INTO customers(id,tenant_id,name,whatsapp_e164) VALUES (:id,:t,:n,:p)"),
                             {"id": customer, "t": company, "n": "Contato sintético", "p": phone})
            await db.execute(text("""INSERT INTO delivery_customer_addresses (tenant_id,customer_id,id,label,address)
                VALUES(:t,:c,:id,:label,CAST(:address AS jsonb))"""),
                             {"t": company, "c": customer, "id": address_key, "label": label,
                              "address": json.dumps({**ADDR, "number": house})})

    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        areas = [{"city": "Campo Grande", "state": "MS", "neighborhood": "Centro", "kind": "included", "fee_cents": 650},
                 {"city": "Campo Grande", "state": "MS", "neighborhood": "Fora", "kind": "excluded"}]
        await logistics.save_policy(db, tenant, access, logistics.PolicyUpdate(expected_revision=0, coverage_mode="areas", areas=areas))
        await store.save_store(db, tenant, access, store.Storefront(revision=0, slug="qa-" + uuid4().hex[:10],
                               title="Água de simulação", enabled=False, allow_pickup=False, allow_delivery=True,
                               payment_methods=["pix"], items=[]))
        water = await catalog.create_item(db, tenant, access, catalog.ProductCreate.model_validate(new_product("Água 10 L")))
        assert [r["label"] for r in await destination.saved_addresses(db, tenant, PHONE)] == ["Casa"]
        assert [r["label"] for r in await destination.saved_addresses(db, tenant, OTHER)] == ["Outra pessoa"]
        assert await destination.saved_addresses(db, tenant, "+5567900003147") == []
        reply, state = await wa.answer(db, tenant, PHONE, "Quero uma água de 10 litros para entrega", {}, False)
        assert "Casa" in reply and not any(value in reply for value in ("Outra empresa", "Outra pessoa", "999", "987"))
        reply, state = await wa.answer(db, tenant, PHONE, "1", state, False)
        assert "120" in reply and not state.get("address")
        await db.execute(text("""UPDATE delivery_customer_addresses SET address=CAST(:address AS jsonb),revision=revision+1
            WHERE tenant_id=:t AND id=:a"""), {"t": tenant, "a": address_id, "address": json.dumps({**ADDR, "number": "102"})})
        reply, state = await wa.answer(db, tenant, PHONE, "sim", state, False)
        assert "mudou" in reply and not state.get("address")
        _, state = await wa.answer(db, tenant, PHONE, "1", state, False)
        _, state = await wa.answer(db, tenant, PHONE, "sim", state, False)
        assert state["stage"] == "payment" and state["address"]["number"] == "102"
        reply, state = await wa.answer(db, tenant, PHONE, "Pix", state, False)
        assert "R$ 19,00" in reply and "R$ 6,50" in reply and state["stage"] == "confirm"
        await logistics.save_policy(db, tenant, access, logistics.PolicyUpdate(expected_revision=1, coverage_mode="areas",
                                    areas=[{**areas[0], "kind": "excluded", "fee_cents": 0}, {**areas[1], "kind": "included"}]))
        explanation, refused = await wa.answer(db, tenant, PHONE, "confirmo", state, True)
        assert "fora da nossa área" in explanation and refused["stage"] == "address"
        assert refused["items"] == state["items"] and not refused.get("address") and not refused.get("proposal")
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t": tenant}) == 0
        await logistics.save_policy(db, tenant, access, logistics.PolicyUpdate(expected_revision=2, coverage_mode="areas", areas=areas))
        reply, out = await wa.answer(db, tenant, PHONE, "Bairro Fora", state, True)
        assert "fora da nossa área" in reply and out["stage"] == "address"
        assert "proposal" not in out and out["items"] == state["items"]
        _, out = await wa.answer(db, tenant, PHONE, "Rua Nova, 12, Centro, Campo Grande/MS", out, False)
        assert out["stage"] == "confirm"
        for attempt in range(2):
            _, result = await wa.answer(db, tenant, PHONE, "confirmo", out, True)
            assert result.get("last_order")
        persisted = (await db.execute(text("""SELECT d.address,d.delivery_fee_cents,q.total_cents,q.contact_e164
            FROM commercial_orders o JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
            JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id) WHERE o.tenant_id=:t"""),
                                      {"t": tenant})).mappings().one()
        assert persisted["address"]["street"] == "Rua Nova" and persisted["address"]["number"] == "12"
        assert (persisted["delivery_fee_cents"], persisted["total_cents"], persisted["contact_e164"]) == (650, 1900, PHONE)
        stock = await catalog.locked_inventory(db, tenant, water["variant_id"])
        assert stock["reserved_quantity"] == 1
        # Editing the destination of this order did not change the saved CRM address.
        assert (await destination.saved_addresses(db, tenant, PHONE))[0]["address"]["number"] == "102"
    async with ctx.runtime() as db, tenant_transaction(db, ctx.a):
        assert [r["label"] for r in await destination.saved_addresses(db, ctx.a, PHONE)] == ["Outra empresa"]


@pytest.mark.parametrize("change", ["nenhuma", "saldo", "cobertura"])
async def test_two_recipients_choose_distinct_destinations_tenders_and_commits(onboarding_db, monkeypatch, change):
    ctx = onboarding_db
    tenant, actor = await business(ctx, monkeypatch)
    await complete_delivery_setup(ctx, tenant)
    access = TenantAccess("owner", actor.account_id)
    monkeypatch.setenv("PUBLIC_SITE_SIGNING_KEY", uuid4().hex + uuid4().hex)
    async with ctx.runtime() as db, tenant_transaction(db, tenant):
        areas = [{"city": "Campo Grande", "state": "MS", "neighborhood": label, "kind": "included", "fee_cents": fee}
                 for label, fee in (("Centro", 650), ("Vila Sul", 200))]
        await logistics.save_policy(db, tenant, access, logistics.PolicyUpdate(expected_revision=0, coverage_mode="areas", areas=areas))
        await store.save_store(db, tenant, access, store.Storefront(revision=0, slug="qa-" + uuid4().hex[:10],
                               title="Distribuição de teste", enabled=False, allow_pickup=True, allow_delivery=True,
                               payment_methods=["pix", "cash"], items=[]))
        water = await catalog.create_item(db, tenant, access, catalog.ProductCreate.model_validate(new_product("Água 10 L")))
        await db.execute(text("INSERT INTO customers(tenant_id,name,whatsapp_e164) VALUES (:t,:n,:p)"),
                         {"t": tenant, "n": "Cliente de Teste", "p": PHONE})
        state = {}
        transcript = []

        async def turn(body, *, delivered=False):
            nonlocal state
            started = perf_counter_ns()
            reply, state = await wa.answer(db, tenant, PHONE, body, state, delivered)
            transcript.append({"cliente": body, "orion": reply, "etapa": state.get("stage"),
                               "resumo_anterior_recebido": delivered, "ultimo_pedido": state.get("last_order"),
                               "latencia_local_ms": (perf_counter_ns() - started) / 1e6})
            return reply

        async def count():
            return await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t": tenant})

        await turn("Quero duas águas de 10 litros para entrega")
        assert state["items"][0]["quantity"] == 2
        assert "separar" in await turn("Uma é pra minha mãe")
        await turn("separar")
        assert state["items"] == [{"variant_id": str(water["variant_id"]), "quantity": 1}]
        await turn("Vou pagar as duas no Pix")
        assert state["payment_preference"] == "pix" and state["split_order"]["second_payment"] == "pix"
        assert "primeiro ou no segundo" in await turn("Não, deixa uma no dinheiro")
        await turn("a segunda")
        assert state["payment_preference"] == "pix" and state["split_order"]["second_payment"] == "cash"
        await turn("A dela é na Rua Leste, 99, Vila Sul, Campo Grande/MS")
        assert state["split_order"]["second_parts"]["street"] == "Rua Leste" and "address" not in state
        first_summary = await turn("Rua Norte, 12, Centro, Campo Grande/MS")
        assert state["stage"] == "confirm" and "Rua Norte" in first_summary and "Rua Leste" not in first_summary
        assert await turn("confirmo") == first_summary and await count() == 0
        first = dict(state)
        first_reply = await turn("confirmo", delivered=True)
        assert state["stage"] == "split_recipient" and state["last_order"] in first_reply and await count() == 1
        repeat, replay = await wa.answer(db, tenant, PHONE, "confirmo", first, True)
        assert replay["last_order"] == state["last_order"] and replay["last_order"] in repeat and await count() == 1
        assert "receber" in await turn("confirmo", delivered=True) and "customer_name" not in state
        assert "Rua Leste" in await turn("Maria Teste") and state["stage"] == "split_verify_address"
        await turn("sim")
        assert state["stage"] == "change" and state["address"]["number"] == "99"
        second_summary = await turn("sem troco")
        assert state["stage"] == "confirm" and "dinheiro" in second_summary and "R$ 14,50" in second_summary
        prior_order = state["last_order"]
        if change == "cobertura":
            await logistics.save_policy(db, tenant, access, logistics.PolicyUpdate(expected_revision=1, coverage_mode="areas",
                                        areas=[areas[0], {**areas[1], "kind": "excluded", "fee_cents": 0}]))
            failure = await turn("confirmo", delivered=True)
            assert state["stage"] == "address" and state["last_order"] == prior_order and prior_order in failure
            assert "fora da nossa área" in failure and not state.get("address") and not state.get("proposal") and await count() == 1
            await logistics.save_policy(db, tenant, access, logistics.PolicyUpdate(expected_revision=2, coverage_mode="areas", areas=areas))
            await turn("Rua Leste, 99, Vila Sul, Campo Grande/MS")
            assert state["stage"] == "confirm" and await count() == 1
        if change == "saldo":
            await db.execute(text("UPDATE commercial_inventory SET quantity_on_hand=1,revision=revision+1 WHERE tenant_id=:t AND variant_id=:v"),
                             {"t": tenant, "v": water["variant_id"]})
            failure = await turn("confirmo", delivered=True)
            assert state["stage"] == "split_retry" and state["last_order"] == prior_order and prior_order in failure
            assert "proposal" not in state and await count() == 1
            await db.execute(text("UPDATE commercial_inventory SET quantity_on_hand=5,revision=revision+1 WHERE tenant_id=:t AND variant_id=:v"),
                             {"t": tenant, "v": water["variant_id"]})
            await turn("revisar")
            assert state["stage"] == "confirm" and await count() == 1
        second = dict(state)
        second_reply = await turn("confirmo", delivered=True)
        assert state["split_completed"] == [prior_order, state["last_order"]] and prior_order != state["last_order"]
        assert state["last_order"] in second_reply and await count() == 2
        _, replay = await wa.answer(db, tenant, PHONE, "confirmo", second, True)
        assert replay["last_order"] == state["last_order"] and await count() == 2
        saved = (await db.execute(text("""
            SELECT q.customer_name, q.contact_e164, q.total_cents, d.address->>'street' AS street,
                   d.delivery_fee_cents, o.id, o.payment_status, s.payment_preference, i.quantity
            FROM commercial_orders o
            JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
            JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
            JOIN commercial_quote_items i ON (i.tenant_id,i.quote_id)=(q.tenant_id,q.id)
            JOIN delivery_storefront_orders s ON (s.tenant_id,s.order_id)=(o.tenant_id,o.id)
            WHERE o.tenant_id=:t ORDER BY q.customer_name"""), {"t": tenant})).mappings().all()
        assert [(r["customer_name"], r["street"], r["total_cents"], r["delivery_fee_cents"], r["payment_preference"],
                 r["quantity"], r["contact_e164"]) for r in saved] == [
                    ("Cliente de Teste", "Rua Norte", 1900, 650, "pix", 1, PHONE),
                    ("Maria Teste", "Rua Leste", 1450, 200, "cash", 1, PHONE)]
        assert all(row["payment_status"] == "not_verified" for row in saved)
        assert (await catalog.locked_inventory(db, tenant, water["variant_id"]))["reserved_quantity"] == 2
        if change == "nenhuma":
            # Archived synthetic records are seeded in disposable savepoints solely to exercise the local-date lookup.
            # Roll back each example so the verified checkout and reservation state remains intact.
            for day_offsets in ((1, 0), (1, 1), (7, 10)):
                async with db.begin_nested() as archive:
                    for hour, (row, days_ago) in enumerate(zip(saved, day_offsets, strict=True), start=12):
                        await db.execute(text("UPDATE commercial_orders SET status='fulfilled' WHERE tenant_id=:t AND id=:id"),
                                         {"t": tenant, "id": row["id"]})
                        await db.execute(text("""
                            INSERT INTO commercial_events(tenant_id,entity,entity_id,action,actor_role,created_at)
                            SELECT t.id,'order',:id,'fulfilled','owner',
                                   (CAST(now() AT TIME ZONE t.timezone AS date) - CAST(:days AS integer)
                                     + make_time(CAST(:hour AS integer),0,0)) AT TIME ZONE t.timezone
                            FROM tenants t WHERE t.id=:t
                        """), {"t": tenant, "id": row["id"], "days": days_ago, "hour": hour})
                    fresh = {"items": second["items"], "stage": "address", "mode": "delivery", "customer_name": "Cliente de Teste"}
                    reply, historic = await wa.answer(db, tenant, PHONE, "No mesmo lugar de ontem", fresh, False)
                    expected = [row["street"] for row, days in zip(saved, day_offsets, strict=True) if days == 1]
                    if len(expected) == 1:
                        assert expected[0] in reply and historic["address_selection"]["key"].startswith("yesterday-")
                    if len(expected) == 2:
                        assert "mais de uma" in reply and not historic.get("address_selection")
                        reply, historic = await wa.answer(db, tenant, PHONE, "1", historic, False)
                        assert expected[0] in reply
                    if expected:
                        assert "address" not in historic
                        _, historic = await wa.answer(db, tenant, PHONE, "sim", historic, False)
                        assert historic["address"]["street"] == expected[0]
                    else:
                        assert "Não encontrei" in reply and not historic.get("address_selection") and not historic.get("address")
                    await archive.rollback()
        if evidence_dir := os.getenv("ORION_DELIVERY_ADDRESS_EVIDENCE_DIR"):
            folder = Path(evidence_dir)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"duas-entregas-{change}.json").write_text(json.dumps({
                "cenario": f"Dois destinatários, alteração entre confirmações: {change}",
                "ambiente": "PostgreSQL local, empresas e contatos fictícios, transporte de WhatsApp simulado",
                "conversa": transcript, "operacoes_verificadas": [dict(row) for row in saved],
                "unidades_reservadas": 2}, default=str, ensure_ascii=False, indent=2) + "\n")
