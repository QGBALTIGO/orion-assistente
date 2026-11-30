"""Household cylinders must resolve to the merchant's actual variant."""
from datetime import UTC, datetime
from uuid import UUID

import pytest

from app import delivery_whatsapp as wa
from app import delivery_whatsapp_catalog as catalog


def product(key, name, category):
    return {"variant_id": key, "name": name, "label": name, "variant_name": "Padrão",
            "category": category, "sku": key, "synonyms": []}


P13 = product("p13", "Botijão GLP P-13", "Gás")
P8 = product("p8", "Gás de cozinha P8", "GLP")
SODA = product("agua", "Água mineral com gás", "Água")
HOSE = product("mangueira", "Mangueira para gás", "Acessórios")


@pytest.mark.parametrize("name,category,blocked", [
    ("Botijão GLP P-13", "Gás", False), ("Recarga P13", "GLP", False),
    ("Gás de cozinha", "Gás", False), ("Gás", "Gás", False),
    ("Gás GLP 13 kg", "Gás", False), ("GLP P8", "Gás", False),
    ("Gás de cozinha P13 para fogão", "GLP", False),
    ("Gás de cozinha P13", "Gás e água", False), ("Gás", "Água e gás", False),
    ("Recarga P13 com troca de botijão vazio", "GLP", False),
    ("Gás de cozinha P45", "GLP", False), ("Gás P20 para empilhadeira", "GLP", True),
    ("Botijão GLP P45", "GLP", False), ("Gás industrial P45", "GLP", True),
    ("Oxigênio industrial P13", "Gás", True), ("Propano a granel", "Gás", True),
    ("Gás natural veicular", "Gás", True), ("Gás medicinal", "Gás", True),
    ("Gás P13 e gasolina", "GLP", True), ("P13 e cerveja", "GLP", True),
    ("Água sem gás", "Água", False), ("Regulador de gás", "Acessórios", False),
])
def test_catalogue_reads_merchandise(name, category, blocked):
    assert catalog.restricted_item(product("estoque", name, category)) is blocked


@pytest.mark.parametrize("message,lines", [
    ("Manda 2 p13", [("p13", 2)]), ("manda um gaz", [("p13", 1)]),
    ("Quero dois botijões de 13 quilos", [("p13", 2)]),
    ("Quero dois botijões", [("p13", 2)]), ("Quero um bujão", [("p13", 1)]),
    ("um gás e duas águas com gás", [("p13", 1), ("agua", 2)]),
    ("Duas águas com gás", [("agua", 2)]), ("Uma mangueira para gás", [("mangueira", 1)]),
])
def test_actual_merchandise_and_quantities(message, lines):
    plan = wa.interpret_items(message, [P13, SODA, HOSE])
    assert not plan.invalid_quantity and not plan.ambiguous_products
    assert {i["variant_id"]: i["quantity"] for i in plan.items} == dict(lines)


def test_multiple_cylinders_and_missing_sizes():
    items = [P13, P8]
    assert wa.interpret_items("quero gás", items).ambiguous_products
    plan = wa.interpret_items("quero dois botijões P-13", items)
    assert not plan.ambiguous_products and plan.items == [{"variant_id": "p13", "quantity": 2}]
    assert wa.interpret_items("quero gás P45", items).ambiguous_products


@pytest.mark.parametrize("message", ["Na verdade, quero 2 botijões P13", "Melhor dois gás de 13 kg"])
def test_correction_preserves_the_new_quantity(message):
    original = [{"variant_id": "p13", "quantity": 1}]
    updated = wa.interpret_items(message, [P13, P8], previous=original)
    assert not updated.ambiguous_products and updated.items == [{"variant_id": "p13", "quantity": 2}]


def test_legacy_gas_product_with_erp_cylinder_preset():
    legacy = {**product("item-antigo", "Gás", "Outros"), "preset_image": "gas-p13"}
    assert not catalog.restricted_item(legacy)
    assert wa.interpret_items("Manda 2 p13", [legacy]).items == [{"variant_id": "item-antigo", "quantity": 2}]
    accessory = {**legacy, "name": "P13", "preset_image": "registro-gas"}
    assert not catalog.cooking_gas(accessory)


def test_gas_leak_still_takes_priority():
    assert wa.emergency("Quero um P13, o gás está vazando")


@pytest.mark.parametrize("message", ["Quero água com gás", "Quero uma mangueira de gás",
                                     "Quero um regulador para botijão P13", "Quero uma capa de botijão"])
def test_related_goods_never_add_a_refill_that_was_not_requested(message):
    plan = wa.interpret_items(message, [P13])
    assert not any(i["variant_id"] == "p13" for i in plan.items)


P45 = product("p45", "Botijão GLP P45", "Gás")
ICE = product("gelo", "Gelo em cubos 5 kg", "Gelo")
WATER = product("agua10", "Água mineral 10 L", "Água")
JUICE = product("suco", "Suco de uva", "Bebidas")
KIT = product("kit", "Combo P13 e gelo", "Gás")
STOCK = [P13, P45, ICE, WATER, JUICE]


@pytest.mark.parametrize("model", [13, 20, 45])
@pytest.mark.parametrize("phrase", ["Quero um gelo de {} kg", "Quero um botijão vazio P{}", "P{} vazio", "Quero o casco do P{}", "Apenas um regulador P{}", "uma mangueira para P{}"])
def test_unavailable_product_or_container_never_selects_a_refill(model, phrase):
    plan = wa.interpret_items(phrase.format(model), STOCK)
    assert plan.items == []
    assert plan.ambiguous_products


@pytest.mark.parametrize("message,expected", [
    ("Quero 2 P13", {"p13":2}), ("Quero um P45", {"p45":1}),
    ("Quero um P13 mas não o P45", {"p13":1}), ("Quero um P45 e não o P13", {"p45":1}),
    ("Quero dois botijões de 13 quilos", {"p13":2}), ("Quero um botijão de 45 kg", {"p45":1}),
    ("Quero P13 com troca do botijão vazio", {"p13":1}),
    ("Quero gelo de 5 kg e dois P13", {"gelo":1,"p13":2}),
    ("Quero um combo P13 e gelo", {"kit":1}),
])
def test_exact_model_negation_and_kit_keep_only_requested_skus(message, expected):
    plan = wa.interpret_items(message, [*STOCK,KIT])
    assert not plan.ambiguous_products
    assert {line['variant_id']:line['quantity'] for line in plan.items} == expected


@pytest.mark.parametrize("message,label,key", [
    ("um casco P13", "Casco vazio P13", "casco"), ("regulador P13", "Regulador P13", "regulador"),
    ("um saco de gelo de 13 kg", "Gelo de 13 kg", "gelo13"),
])
def test_matching_accessory_or_ice_does_not_include_the_cylinder(message, label, key):
    fixture = product(key, label, "Acessórios" if key != "gelo13" else "Gelo")
    plan = wa.interpret_items(message, [*STOCK, fixture])
    assert not plan.ambiguous_products and plan.items == [{"variant_id":key,"quantity":1}]


def test_kit_presence_and_weight_only_followup_require_context():
    assert wa.interpret_items("um P13", [KIT]).items == []
    assert wa.interpret_items("combo P13 e gelo", STOCK).items == []
    group = {"ids":["p13","p45"],"quantity":2}
    assert wa.choose_variant("o de 13 kg", group, {"p13":P13,"p45":P45}) == {"variant_id":"p13","quantity":2}
    assert wa.interpret_items("13 kg", [P13,P45]).items == []


@pytest.mark.parametrize("message", ["P13 ou P45", "Quero duas águas de 10 litros ou um suco de uva, ainda não decidi"])
def test_either_or_never_combines_the_options(message):
    plan = wa.interpret_items(message, STOCK)
    assert plan.intent == "choose_product" and plan.items == []


@pytest.mark.parametrize("message,expected", [
    ("Quero um gelo de 13 kg", []), ("Quero um botijão vazio P13", []), ("P13 vazio", []),
    ("Quero só um regulador P13", []), ("Quero um P13 mas não o P45", ["p13"]),
    ("Quero duas águas de 10 litros ou um suco de uva, ainda não decidi", []),
    ("Quero um P13", ["p13"]), ("Quero um combo P13 e gelo",["kit"]),
])
async def test_normal_delivery_answer_registers_no_checkout_for_catalogue_interpretation(monkeypatch, message, expected):
    from app import delivery_storefront as store
    from app.inventory_availability import DELIVERY_LEDGER

    shop = {"title":"Catálogo sintético", "allow_pickup":True, "allow_delivery":True,
            "accepting_orders":True, "opening_hours":[], "closed_dates":[], "timezone":"UTC", "payment_methods":["cash"]}
    rows = [{**row, "source":DELIVERY_LEDGER,"mode":"tracked","observed_at":datetime.now(UTC),
             "valid_until":None,"quantity_on_hand":12,"reserved_quantity":0,"unit_price_cents":1000,
             "allow_pickup":True,"allow_delivery":True,"exchange_container_id":None} for row in [*STOCK,KIT]]
    async def catalogue(*args, **kwargs):
        return shop, rows

    async def no_name(*args):
        return None

    async def no_write(*args, **kwargs):
        pytest.fail("O cliente ainda não recebeu nem confirmou um resumo")

    monkeypatch.setattr(wa, "shop_and_items", catalogue)
    monkeypatch.setattr(wa, "customer_for_phone", no_name)
    monkeypatch.setattr(wa, "previous_verified_name", no_name)
    monkeypatch.setattr(store, "save_checkout", no_write)
    reply, state = await wa.answer(None, UUID(int=1), "+5567900000121", message, {}, False)
    assert reply and not state.get("proposal") and not state.get("last_order")
    assert [line["variant_id"] for line in state.get("items", [])] == expected
    if not expected and "ainda não decidi" not in message:
        assert "no catálogo da loja" in reply and "R$" not in reply and "GLP P45" not in reply
    if "ainda não decidi" in message:
        assert "Qual dessas opções" in reply
        assert state['stage'] == 'product_alternative'
        _, decided = await wa.answer(None, UUID(int=1), "+5567900000121", "o suco de uva", state, False)
        assert decided['items'] == [{"variant_id":"suco","quantity":1}] and not decided.get('proposal')
        prior = {'stage':'confirm', 'items':[{"variant_id":"p13","quantity":1}], 'customer_name':'Ana',
                 'summary':'Resumo anterior', 'proposal':{'idempotency_key':'old'}, 'delivery_presentation_id':'old-button'}
        _, cleared = await wa.answer(None, UUID(int=1), "+5567900000121", message, prior, True)
        assert cleared['stage'] == 'product_alternative' and cleared['customer_name'] == 'Ana'
        assert not {'proposal','summary','delivery_presentation_id'}.intersection(cleared)
