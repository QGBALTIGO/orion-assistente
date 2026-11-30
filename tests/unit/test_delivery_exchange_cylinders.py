"""Delivery must check the model of a returnable gas cylinder before promising an exchange."""
from datetime import datetime, timezone
from uuid import UUID

import pytest

from app import delivery_conversation_exchange as exchange
from app.inventory_availability import DELIVERY_LEDGER


NOW = datetime(2026, 11, 29, 16, tzinfo=timezone.utc)


def product(key, name, *, empty=None, category="GLP", quantity=6, pickup=True, preset=None):
    return {
        "variant_id": str(UUID(int=key)), "product_id": str(UUID(int=100 + key)),
        "name": name, "label": name, "category": category, "preset_image": preset,
        "exchange_container_id": empty, "source": DELIVERY_LEDGER, "mode": "tracked",
        "quantity_on_hand": quantity, "reserved_quantity": 0, "observed_at": NOW,
        "allow_pickup": pickup, "allow_delivery": True,
    }


P13 = product(13, "Gás", empty="casco-13", preset="gas-p13")
P45 = product(45, "Botijão GLP P45")
FULL13 = product(14, "Botijão de cozinha P13 com vasilhame")
GALAO = product(20, "Água 20 L", empty="galão-20", category="Água")


def cart(row=P13, amount=1):
    return {"stage": "exchange", "mode": "pickup",
            "items": [{"variant_id": row["variant_id"], "quantity": amount}]}


@pytest.mark.parametrize("message", [
    "Tenho um casco P45", "Tenho um botijão de 45 kg", "Tenho o vasilhame P-45",
    "Tenho um P20", "Tenho um galão de 20 litros", "Tenho um garrafão",
])
def test_different_returnable_never_accepts_the_p13_exchange(message):
    initial = cart()
    reply, after = exchange.respond(message, initial, [P13, P45], NOW)
    assert reply and after["stage"] == "exchange" and not after.get("accept_exchange")
    assert not after.get("proposal") and after["items"] == initial["items"]
    assert P45["label"] not in reply and not after.get("exchange_options")


@pytest.mark.parametrize("message", ["Tenho o P13", "Tenho um casco de 13 kg", "Sim, tenho o vazio para trocar"])
def test_matching_returnable_accepts_the_current_requirement(message):
    reply, after = exchange.respond(message, cart(), [P13], NOW)
    assert reply is None and after.get("exchange_accepted") == {"casco-13": 1}


def test_p13_refusal_only_offers_available_matching_full_cylinders():
    no_stock = product(15, "GLP P13 completo", quantity=0)
    delivery_only = product(16, "GLP P13 completo", pickup=False)
    accessory = product(17, "Regulador para botijão P13")
    unknown = product(18, "Gás de cozinha")
    choices = [P13, P45, no_stock, delivery_only, accessory, unknown, FULL13]
    reply, after = exchange.respond("Estou sem o casco", cart(), choices, NOW)
    assert after.get("exchange_options") == [FULL13["variant_id"]]
    assert FULL13["label"] in reply and P45["label"] not in reply


def test_model_alone_cannot_confirm_two_empties_or_a_mixed_cart():
    for initial, catalog in [
        (cart(amount=2), [P13]),
        ({"stage": "exchange", "mode": "pickup", "items": cart()["items"] + cart(GALAO)["items"]},
         [P13, GALAO]),
    ]:
        _, after = exchange.respond("Tenho o casco P13", initial, catalog, NOW)
        assert not after.get("accept_exchange") and after["items"] == initial["items"]


@pytest.mark.parametrize("message", ["Tenho um casco P13", "Tenho um botijão vazio"])
def test_water_cannot_be_exchanged_for_an_explicit_cylinder(message):
    _, after = exchange.respond(message, cart(GALAO), [P13, GALAO], NOW)
    assert not after.get("accept_exchange") and after["stage"] == "exchange"


def test_stored_menu_cannot_replace_a_p13_with_a_p45():
    initial = {**cart(), "exchange_refused": True, "exchange_options": [P45["variant_id"]]}
    _, after = exchange.respond("opção 1", initial, [P13, P45], NOW)
    assert after["items"] == initial["items"] and not after.get("proposal")
