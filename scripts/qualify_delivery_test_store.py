"""Qualify the explicitly named, unpublished Delivery demo. No WhatsApp I/O.

Run with --apply to initialize its synthetic catalogue. The default is a
read-only check of that catalogue and rollback-only checkout scenarios.
"""
import argparse
from datetime import datetime, timezone
import asyncio
import json
import os
from uuid import UUID

from sqlalchemy import text

from app import delivery_catalog as catalog
from app import delivery_whatsapp as wa
from app.database import get_session_factory, tenant_transaction
from app.inventory_availability import DELIVERY_LEDGER, available_quantity
from app.tenant_access import TenantAccess

TITLE = "Distribuidora Orion - Ambiente de Testes"
OPERATOR = TenantAccess("support")
TEST_PHONE = "+5567900000173"  # Never passed to messaging or the broker.
PRODUCTS = (
    ("agua10", "Água mineral 10 L", "Água", 750, 12),
    ("gelo5", "Gelo em cubos 5 kg", "Gelo", 1200, 8),
    ("suco1", "Suco de uva 1 L", "Bebidas", 900, 6),
    ("refri2", "Refrigerante de guaraná 2 L", "Bebidas", 850, 5),
    ("copos", "Copos descartáveis 200 ml", "Descartáveis", 550, 4),
    ("guardanapos", "Guardanapos de papel", "Descartáveis", 300, 0),
)
WATER20 = ("agua20", "Água mineral 20 L", "Água", 1000, 10)


def report(event, value):
    print("ORION_QA_STOCK_" + event, json.dumps(value, ensure_ascii=False), flush=True)


def require(condition, step):
    if not condition:
        raise RuntimeError("Falhou a verificação: " + step)


async def demo_matches(db, tenant):
    row = (await db.execute(text("""SELECT enabled, settings->>'title' AS title
        FROM delivery_storefronts WHERE tenant_id=:tenant FOR SHARE"""), {"tenant": tenant})).mappings().one_or_none()
    return bool(row and not row["enabled"] and
                (row["title"] or "").strip().casefold().replace("–", "-") == TITLE.casefold())


async def locate(factory):
    matches = []
    values = os.getenv("ORION_DELIVERY_PREVIEW_TENANTS", "").split(",")
    for tenant in dict.fromkeys(UUID(value.strip()) for value in values if value.strip()):
        async with factory() as db, tenant_transaction(db, tenant):
            if await demo_matches(db, tenant):
                matches.append(tenant)
    require(len(matches) == 1, "empresa de testes única e despublicada")
    return matches[0]


async def add_demo_product(db, tenant, sample):
    key, name, category, price, quantity = sample
    payload = catalog.ProductCreate(
        product={"name": name, "description": "Produto sintético da distribuidora de testes.", "active": True},
        variant={"name": "Padrão", "sku": "ORION-QA-" + key.upper(), "active": True,
                 "price_kind": "fixed", "unit_price_cents": price},
        initial_quantity=quantity, details={"category": category}, idempotency_key="qa-demo-stock-v1:" + key)
    return await catalog.create_item(db, tenant, OPERATOR, payload)


async def seed(db, tenant):
    require(await demo_matches(db, tenant), "nome e publicação da loja")
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:scope,0))"),
                     {"scope": f"delivery-stock-qa:{tenant}"})
    _, items = await wa.shop_and_items(db, tenant, lock=True)
    existing = [row for row in items if "agua" in wa.catalog_text(row["name"]) and
                "20l" in wa.catalog_text(row["name"] + " " + row["label"]).split()]
    require(len(existing) <= 1, "identificação da água de 20 L")
    if not existing:
        await add_demo_product(db, tenant, WATER20)
    else:
        water = existing[0]
        current = await catalog.locked_inventory(db, tenant, water["variant_id"])
        if current["source"] != DELIVERY_LEDGER:
            # Only the explicitly marked existing test item may be adopted.
            require("teste" in wa.clean(water["label"]), "água já identificada como teste")
            require(current["mode"] == "tracked", "saldo registrado da água de teste")
            await catalog.adjust(db, tenant, OPERATOR, water["variant_id"], catalog.Adjustment(
                movement="count", quantity=current["quantity_on_hand"], expected_revision=current["revision"],
                note="Conferência do saldo sintético do ambiente de testes. Reservas preservadas.",
                idempotency_key="qa-demo-stock-v1:adopt-water20"))
    for sample in PRODUCTS:
        await add_demo_product(db, tenant, sample)


async def exercise(db, tenant):
    require(await demo_matches(db, tenant), "loja ainda despublicada")
    shop, rows = await wa.shop_and_items(db, tenant)
    now = datetime.now(timezone.utc)
    indexed = {str(row["variant_id"]): row for row in rows}
    by_sku = {row["sku"]: row for row in rows}
    for key, *_ in PRODUCTS:
        require("ORION-QA-" + key.upper() in by_sku, "catálogo " + key)
    water = wa.interpret_items("uma água de 20 litros", rows)
    require(len(water.items) == 1 and not water.ambiguous_products, "seleção da água de 20 L")
    water_id = water.items[0]["variant_id"]
    water_inventory = await catalog.locked_inventory(db, tenant, UUID(water_id))
    before_reserved = water_inventory["reserved_quantity"]
    require((available_quantity(water_inventory, now) or 0) >= 1, "uma água disponível")
    require(shop["allow_pickup"] and shop["payment_methods"], "retirada e pagamento configurados")
    report("SALDOS", [{"produto": row["label"], "fisico": row["quantity_on_hand"],
            "reservado": row["reserved_quantity"], "disponivel": available_quantity(row, now)}
            for row in rows if row["sku"] in {"ORION-QA-" + s[0].upper() for s in PRODUCTS}
            or str(row["variant_id"]) == water_id])
    require(await wa.customer_for_phone(db, tenant, TEST_PHONE) is None and
            not await db.scalar(text("SELECT EXISTS (SELECT 1 FROM commercial_quotes WHERE tenant_id=:t AND contact_e164=:p)"),
                                {"t": tenant, "p": TEST_PHONE}), "identidade sintética livre")

    async def say(phrase, state=None, delivered=False):
        return await wa.answer(db, tenant, TEST_PHONE, phrase, state or {}, delivered)

    for phrase in ("Quero uma água", "Queria uma água"):
        reply, choice = await say(phrase)
        require("choices" in choice and "10 L" in reply and "20 L" in reply, "escolha de tamanhos")
        _, chosen = await say("20 litros", choice)
        require(chosen.get("items") == water.items, "retomada pelo tamanho")

    _, state = await say("Sim, quero uma agua de 20 litros para retirar.")
    require(state.get("items") == water.items and state.get("mode") == "pickup" and state.get("stage") == "name",
            "uma unidade de 20 L para retirada")
    for phrase, sku, quantity in (("Quero dois gelos", "GELO5", 2), ("Quero um suco", "SUCO1", 1),
                                 ("Quero um refrigerante", "REFRI2", 1),
                                 ("Quero um copo", "COPOS", 1)):
        _, chosen = await say(phrase)
        require(chosen.get("items") == [{"variant_id": str(by_sku["ORION-QA-" + sku]["variant_id"]),
                                          "quantity": quantity}], "pedido " + sku)
    reply, empty = await say("Quero guardanapos de papel")
    require("esgotado" in reply and not empty.get("items"), "produto esgotado")
    reply, limited = await say("Quero 99 gelos")
    require("unidades disponíveis" in reply and "quantity_for" in limited, "quantidade acima do saldo")
    _, reduced = await say("duas", limited)
    require(reduced.get("items", [{}])[0].get("quantity") == 2, "ajuste para duas unidades")
    _, mixed = await say("Quero dois gelos e um suco para retirar")
    require(len(mixed.get("items", [])) == 2 and mixed.get("mode") == "pickup", "carrinho misto")
    reply, parts = await say("Queria pedir um gás e um água")
    require("botijões" in reply and "choices" in parts, "pedido com GLP e tamanhos de água")
    reply, partial = await say("20 litros", parts)
    require("continuar só" in reply and partial.get("partial_items") == water.items, "consentimento para a parte disponível")
    _, accepted = await say("sim", partial)
    require(accepted.get("items") == water.items, "água após aceitação do pedido parcial")
    reply, absent = await say("Quero suco de 5 litros")
    require("Não encontrei essa variação" in reply and not absent.get("items"), "volume fora do catálogo")
    report("CONVERSAS", {"pedido_misto_com_glp": True, "volume_inexistente": True, "pedidos_de_agua_do_print": 3, "outras_categorias": 4,
                          "quantidade_ajustada": True, "esgotado": True, "carrinho_misto": True})

    # Exercise the actual signed proposal, checkout, reservation and replay.
    # Roll back the savepoint even on failure. No outbound effects are created.
    point = await db.begin_nested()
    try:
        _, state = await say("Cliente QA Orion Estoque", state)
        if state.get("stage") == "exchange":
            _, state = await say("sim", state)
        require(state.get("stage") == "payment", "pagamento após nome")
        method = next((key for key in ("cash", "pix", "debit_card", "credit_card") if key in shop["payment_methods"]))
        phrase = "dinheiro, sem troco" if method == "cash" else wa.PAYMENTS[method]
        summary, state = await say(phrase, state)
        require(state.get("stage") == "confirm" and "CONFIRMO" in summary, "resumo assinado")
        _, first = await say("confirmo", state, True)
        _, replay = await say("confirmo", state, True)
        require(first.get("last_order") and first == replay, "pedido e confirmação duplicada")
        current = await catalog.locked_inventory(db, tenant, UUID(water_id))
        require(current["reserved_quantity"] == before_reserved + 1, "uma única reserva")
    finally:
        await point.rollback()
    current = await catalog.locked_inventory(db, tenant, UUID(water_id))
    require(current["reserved_quantity"] == before_reserved, "reversão da reserva de teste")
    require(await wa.customer_for_phone(db, tenant, TEST_PHONE) is None, "reversão do cadastro de teste")
    report("CHECKOUT", {"confirmado_em_transacao_de_teste": True, "reserva_unica": True,
                        "pedido_e_reserva_revertidos": True, "envios_externos": 0})


async def run(apply):
    factory = get_session_factory()
    tenant = await locate(factory)
    async with factory() as db, tenant_transaction(db, tenant):
        if apply:
            await seed(db, tenant)
        await exercise(db, tenant)
    report("OK", {"catalogo_persistido": apply})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    asyncio.run(run(parser.parse_args().apply))
