"""Regression for the 10 L pickup loop at the actual Delivery dialogue entry."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app import delivery_whatsapp as wa
from app.inventory_availability import DELIVERY_LEDGER


@pytest.fixture
def store(monkeypatch):
    now = datetime.now(timezone.utc)
    rows = [{
        "variant_id": str(uuid4()), "label": f"Água mineral {size} L",
        "name": f"Água mineral {size} L", "mode": "tracked", "source": DELIVERY_LEDGER,
        "quantity_on_hand": 9, "reserved_quantity": 1, "observed_at": now,
        "unit_price_cents": size * 60, "allow_pickup": True, "allow_delivery": True,
        "exchange_container_id": None,
    } for size in (10, 20)]
    shop = {"title":"Distribuidora sintética", "allow_pickup":True, "allow_delivery":False,
            "timezone":"America/Campo_Grande", "opening_hours":[], "payment_methods":["cash","pix"]}
    monkeypatch.setattr(wa, "shop_and_items", AsyncMock(return_value=(shop, rows)))
    monkeypatch.setattr(wa, "customer_for_phone", AsyncMock(return_value={
        "name":"Cliente de teste", "active":True, "deleted_at":None}))
    return shop, rows


@pytest.mark.asyncio
async def test_reported_ten_litre_dialogue(store):
    tenant, phone, state = uuid4(), "+5567900000001", {}
    for phrase in ("Quero uma água", "De 10 litros"):
        reply, state = await wa.answer(None, tenant, phone, phrase, state, False)
    assert state["stage"] == "mode"
    question = reply
    reply, state = await wa.answer(None, tenant, phone, "Não, entrega pra mim.", state, False)
    assert reply != question and "consegue retirar" not in reply
    assert state["items"][0]["variant_id"] == store[1][0]["variant_id"]
    assert state.get("mode") is None and state["stage"] == "receiving_blocked"
    reply2, state = await wa.answer(None, tenant, phone, "Já falei que não.", state, False)
    assert reply2 != reply and "consegue retirar" not in (reply2 or "")
    assert state.get("mode") is None and "proposal" not in state
    reply3, state = await wa.answer(None, tenant, phone, "Minha irmã vai buscar", state, False)
    assert state["mode"] == "pickup" and state["stage"] == "payment"


@pytest.mark.parametrize("refusal", [
    "Não consigo retirar", "não dá pra buscar", "não quero retirada", "retirar eu não consigo",
    "n vou buscar", "não posso ir buscar", "nao consigo ir ai", "não consigo pegar aí",
    "retirada não", "não vou conseguir ir buscar", "não tenho como buscar", "não dá para retirar",
    "Não dá pra eu ir aí", "impossível ir buscar", "não tenho como ir buscar", "não vou aí",
    "eu não retiro", "não posso pegar no local", "buscar não rola", "negativo", "Já falei que não",
    "não vou retirar não", "Não.", "ñ posso buscar", "sem chance de ir aí", "Não, obrigada", "N",
])
async def test_refusals_never_accept_only_option(store, refusal):
    cart = {"customer_name":"Lia", "stage":"mode", "items":[{"variant_id":store[1][0]["variant_id"], "quantity":1}]}
    reply, state = await wa.answer(None, uuid4(), "+5567900000001", refusal, cart, False)
    assert state.get("mode") is None and state.get("stage") == "receiving_blocked", (refusal, reply, state)
    assert "consegue retirar" not in reply and "proposal" not in state


@pytest.mark.parametrize("refusal", ["não quero retirar", "não consigo buscar", "entrega pra mim",
                                     "quero receber em casa", "pode trazer pra mim", "manda aq em ksa"])
async def test_product_pickup_only_blocks_offer_of_home_delivery(store, refusal):
    shop, rows = store
    shop["allow_delivery"] = True
    rows[0]["allow_delivery"] = False
    cart = {"customer_name":"Lia", "stage":"mode", "items":[{"variant_id":rows[0]["variant_id"], "quantity":1}]}
    _, state = await wa.answer(None, uuid4(), "+5567900000001", refusal, cart, False)
    assert state.get("stage") == "receiving_blocked" and not state.get("mode")

async def test_multiple_failures_on_same_required_field_recover_without_order(store):
    tenant, phone = uuid4(), "+5567900000001"
    state = {"customer_name":"Lia", "mode":"pickup", "stage":"payment",
             "items":[{"variant_id":store[1][0]["variant_id"], "quantity":1}]}
    replies = []
    for message in ("vale presente", "não tenho nenhum desses", "pode ser cheque", "cheque mesmo"):
        reply, state = await wa.answer(None, tenant, phone, message, state, False)
        replies.append(reply)
    assert len(set(replies)) == 4 and replies[-1] is None
    assert "atendente" in replies[-2] and state["items"] and "proposal" not in state
    reply, state = await wa.answer(None, tenant, phone, "em dinheiro", state, False)
    assert state["stage"] == "change" and "troco" in reply and "question_attempts" not in state

@pytest.mark.parametrize("phrase", ["Qto tá a água de 10 litros?", "Tá tendo água de 10 litros?",
                                    "Vcs têm água de 10 litros?", "Água de 10 litros sai por quanto?"])
async def test_inquiry_returns_catalog_data_without_requesting_customer_identity(store, phrase):
    reply, state = await wa.answer(None, uuid4(), "+5567900000001", phrase, {}, False)
    assert "nome" not in reply.lower() and "proposal" not in state
    assert "R$ 6,00" in reply or "disponível" in reply
    if wa.product_inquiry(wa.clean(phrase)) == "price":
        assert state.get("price_reference") and "items" not in state and "stage" not in state


@pytest.mark.asyncio
async def test_asking_about_pickup_does_not_accept_the_previous_quote(store):
    tenant, phone = uuid4(), "+5567900000001"
    _, offer = await wa.answer(None, tenant, phone, "Vcs têm água de 10 litros?", {}, False)
    assert offer["stage"] == "offer"
    reply, updated = await wa.answer(None, tenant, phone, "Tem desconto? Posso retirar?", offer, False)
    assert "desconto" in reply.casefold() and "retirar" in reply.casefold()
    assert updated["stage"] == "offer" and not updated.get("mode") and "proposal" not in updated
