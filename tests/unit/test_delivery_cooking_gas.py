"""Household cylinders must resolve to the merchant's actual variant."""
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
