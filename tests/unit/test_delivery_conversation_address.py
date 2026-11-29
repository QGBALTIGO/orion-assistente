"""Destination invariants exercised through the text handler with synthetic contacts."""
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from app import delivery_conversation_address as destination
from app import delivery_whatsapp as wa

PHONE = "+5567900003145"
VARIANT = "00000000-0000-4000-b000-000000000315"
BASE = {"customer_name": "Cliente de Teste", "mode": "delivery", "stage": "address",
        "items": [{"variant_id": VARIANT, "quantity": 2}]}
SHOP = {"title": "Distribuidora fictícia", "allow_pickup": True, "allow_delivery": True,
        "opening_hours": [], "closed_dates": [], "timezone": "America/Campo_Grande",
        "accepting_orders": True, "payment_methods": ["cash", "pix"]}
WATER = {"variant_id": VARIANT, "name": "Água 10 L", "label": "Água 10 L", "unit_price_cents": 700,
         "mode": "tracked", "observed_at": datetime(2020, 1, 1, tzinfo=UTC),
         "source": "orion.delivery.ledger.v1", "quantity_on_hand": 20, "reserved_quantity": 0,
         "allow_delivery": True, "allow_pickup": True, "exchange_container_id": None}
ADDRESS = {"street": "Rua das Flores", "number": "120", "neighborhood": "Centro",
           "city": "Campo Grande", "state": "MS", "no_number": False}


@pytest.fixture
def talk(monkeypatch):
    monkeypatch.setattr(wa, "shop_and_items", AsyncMock(return_value=(SHOP, [WATER])))
    monkeypatch.setattr(destination.delivery_logistics, "quote_delivery", AsyncMock(return_value={"delivery_fee_cents": 550}))
    monkeypatch.setattr(destination, "saved_addresses", AsyncMock(return_value=[]))

    async def say(message, state):
        return await wa.answer(None, "tenant-ficticio", PHONE, message, state, False)
    return say


async def test_address_fragments_retain_only_the_fields_given(talk):
    reply, state = await talk("Rua das Flores, 120.", dict(BASE))
    assert state.get("address_parts", {}).get("number") == "120"
    assert "bairro" in reply.lower()
    _, state = await talk("Bairro Centro", state)
    _, state = await talk("Campo Grande/MS", state)
    assert state["stage"] == "payment"
    assert {key: state["address"][key] for key in ADDRESS} == ADDRESS


async def test_correction_discards_stale_confirmation_but_keeps_the_order(talk):
    state = {**BASE, "stage": "confirm", "address": ADDRESS, "summary": "resumo antigo",
             "proposal": {"idempotency_key": "proposta-antiga"}, "delivery_presentation_id": "antigo"}
    _, new_state = await talk("Não é no 120, é no 102.", state)
    assert new_state["address"]["number"] == "102"
    assert new_state["stage"] == "payment" and new_state["items"] == BASE["items"]
    assert not ({"summary", "proposal", "delivery_presentation_id"} & new_state.keys())
    assert state["address"]["number"] == "120"


# Cross different Brazilian address shapes with how customers break up messages and with
# different commercial/policy states. Each scenario asserts the actual destination and cart.
ADDRESSES = {
    "urbano": ("Rua das Flores", "120", "Centro", "Campo Grande", "MS", "Portão azul"),
    "apto": ("Avenida Afonso Pena", "93A", "Vila São João", "Campo Grande", "MS", "Bloco 2, apto 12"),
    "rural": ("Sítio Boa Vista", "s/n", "Zona Rural", "Ivinhema", "MS", "Depois da ponte"),
    "rodovia": ("Rodovia BR-262 km 15", "s/n", "Distrito Industrial", "Aquidauana", "MS", "Portaria sul"),
    "terceiro": ("Travessa São Paulo", "45", "Jardim do Lago", "Três Lagoas", "MS", "Recepção do prédio"),
}
FORMATS = ("csv", "bairro-primeiro", "fragmentado", "com-referencia", "ponto-e-virgula")
CONTEXTS = ("novo", "novo-destino", "gps-em-movimento", "pin-fixo", "cep-sozinho",
            "nova-apos-resumo", "area-excluida", "loja-sem-cobertura")


def messages(parts, protocol):
    street, number, district, city, uf, note = parts
    if protocol == "csv":
        return [f"{street}, {number}, {district}, {city}, {uf}, complemento: {note}"]
    if protocol == "ponto-e-virgula":
        return [f"{street}; {number}; bairro {district}; {city}/{uf}; referência: {note}"]
    if protocol == "bairro-primeiro":
        return [f"bairro {district}", f"cidade {city} - {uf}", f"complemento: {note}", f"{street}, {number}"]
    if protocol == "fragmentado":
        return [f"referência: {note}", street, number, district, city, uf]
    return [f"{street}, {number}", f"{district}, referência: {note}", f"{city}/{uf}"]


@pytest.mark.parametrize("kind", tuple(ADDRESSES))
@pytest.mark.parametrize("protocol", FORMATS)
@pytest.mark.parametrize("context", CONTEXTS)
async def test_address_conversation_matrix(kind, protocol, context, talk, monkeypatch):
    from fastapi import HTTPException

    parts = ADDRESSES[kind]
    street, number, neighborhood, city, uf, note = parts
    policy = destination.delivery_logistics.quote_delivery
    state = dict(BASE)
    if context in {"novo-destino", "nova-apos-resumo"}:
        state.update(address={**ADDRESS, "number": "17", "street": "Rua Antiga", "complement": "Sala antiga"},
                     stage="confirm", summary="Resumo anterior", proposal={"id": "antiga"},
                     delivery_presentation_id="antiga")
        if context == "novo-destino":
            _, state = await talk("quero mudar o endereço", state)
        else:
            # Before an unrelated neighbourhood can be misconstrued as an amendment,
            # the contact explicitly invalidates the previous destination.
            _, state = await talk("não é nesse endereço", state)
        assert state.get("stage") == "address" and "proposal" not in state
    elif context in {"gps-em-movimento", "pin-fixo"}:
        pin = "Meu GPS tá errado" if context == "gps-em-movimento" else "https://maps.app.goo.gl/local-teste"
        reply, state = await talk(pin, state)
        assert "rua" in reply.lower() and "address" not in state
    elif context == "cep-sozinho":
        reply, state = await talk("CEP 79000-123", state)
        assert "rua" in reply.lower() and not policy.await_count and not state.get("address")
    elif context in {"area-excluida", "loja-sem-cobertura"}:
        detail = ("Este bairro está fora da área de entrega" if context == "area-excluida" else
                  "O estabelecimento ainda não configurou a cobertura de entrega")
        policy.side_effect = HTTPException(422, detail)
    for message in messages(parts, protocol):
        reply, state = await talk(message, state)
    assert state["items"] == BASE["items"] and state["customer_name"] == BASE["customer_name"]
    assert "proposal" not in state and "summary" not in state
    policy.assert_awaited_once()
    supplied = policy.await_args.args[2]
    assert (supplied.street, supplied.number, supplied.no_number, supplied.neighborhood, supplied.city,
            supplied.state, supplied.complement) == (street, None if number == "s/n" else number,
                                                     number == "s/n", neighborhood, city, uf, note)
    if context in {"area-excluida", "loja-sem-cobertura"}:
        assert "address" not in state and state["stage"] == "address"
        assert ("fora" in reply if context == "area-excluida" else "cobertura" in reply)
    else:
        assert state["address"] == supplied.model_dump(mode="json") and state["stage"] == "payment"


async def test_saved_addresses_require_refresh_and_explicit_confirmation(talk, monkeypatch):
    first = {"key": "a", "label": "Casa", "stamp": "rev1", "address": ADDRESS}
    second = {"key": "b", "label": "Trabalho", "stamp": "rev2", "address": {**ADDRESS, "number": "4"}}
    current = AsyncMock(return_value=[first, second])
    monkeypatch.setattr(destination, "saved_addresses", current)
    reply, state = await talk("No mesmo endereço", dict(BASE))
    assert "Casa" in reply and "Trabalho" in reply and "120" not in reply
    assert "address" not in state and "proposal" not in state
    _, state = await talk("Trabalho", state)
    assert state["address_selection"]["key"] == "b" and not state.get("address")
    current.return_value = [{**first, "label": "Moradia", "stamp": "updated"}]
    reply, state = await talk("sim", state)
    assert "mudou" in reply and "address" not in state
    reply, state = await talk("1", state)
    assert "120" in reply and "address" not in state
    _, state = await talk("sim", state)
    assert state["stage"] == "payment" and state["address"]["number"] == "120"
    assert all(call.args == (None, "tenant-ficticio", PHONE) for call in current.await_args_list)


async def test_explicit_two_destinations_freezes_the_cart_before_accepting_one(talk):
    original = {**BASE, "stage": "confirm", "address": ADDRESS, "summary": "Antigo",
                "proposal": {"id": "velho"}, "delivery_presentation_id": "antigo"}
    _, state = await talk("São dois endereços", original)
    assert state.get("address_split") and "proposal" not in state and "address" not in state
    _, state = await talk("confirmo", state)
    assert state.get("address_split") and not state.get("address")
    _, state = await talk("tudo no mesmo endereço", state)
    _, state = await talk("Rua Nova, 5, Centro, Campo Grande/MS", state)
    assert state["address"]["number"] == "5" and state["items"] == original["items"]


async def test_mismatched_correction_invalidates_summary_and_never_updates_registered_order(talk):
    old = {**BASE, "stage": "confirm", "summary": "Antigo", "address": ADDRESS, "proposal": {"id": "antiga"}}
    reply, state = await talk("Não é no 59, é no 12", old)
    assert "difere" in reply and not state.get("address") and not state.get("proposal")
    reply, completed = await talk("Preciso mudar o endereço", {"last_order": "QA123"})
    assert completed == {"last_order": "QA123"} and "ainda precisa" in reply


async def test_precise_correction_keeps_other_fields_and_drops_unverified_cep(talk):
    old = {**BASE, "stage": "confirm", "summary": "Antigo",
           "address": {**ADDRESS, "postal_code": "79000-123"}, "proposal": {"id": "antiga"}}
    _, state = await talk("bairro Jardim das Águas", old)
    assert state["address"]["street"] == ADDRESS["street"]
    assert state["address"]["neighborhood"] == "Jardim das Águas"
    assert state["address"]["postal_code"] is None and "proposal" not in state


@pytest.mark.parametrize("first_address", [
    "A minha é naquele endereço de sempre", "A minha é no mesmo lugar de ontem",
])
async def test_split_follows_recipient_when_the_customer_continues_without_a_keyword(talk, monkeypatch, first_address):
    history_key = "yesterday-synthetic" if "ontem" in first_address else "book"
    monkeypatch.setattr(destination, "saved_addresses", AsyncMock(return_value=[
        {"key": history_key, "label": "Casa", "stamp": "1", "address": ADDRESS}]))
    _, offered = await talk("Uma é pra minha mãe", {**BASE, "stage": "payment", "address": ADDRESS})
    reply, state = await talk(first_address, offered)
    assert state["items"][0]["quantity"] == 1 and state["split_order"]["leg"] == 1
    assert state.get("address_selection") and "120" in reply and not state.get("proposal")
    _, state = await talk("A dela é em outro endereço", state)
    assert state.get("address_selection") and not state["split_order"].get("second_parts")
    _, state = await talk("sim", state)
    assert state.get("address") == {**state["address"], **ADDRESS}
    assert state["stage"] == "payment"


@pytest.mark.parametrize("non_name", ["Confirmo", "separa", "pode confirmar", "Rua A", "a segunda", "o meu", "Pix", "pode continuar"])
async def test_split_receiver_cannot_be_inherited_from_first_order_or_confused_with_address(talk, non_name):
    from app import delivery_split_orders
    _, state = delivery_split_orders.receipt(
        {**BASE, "split_order": {"leg": 1, "variant_id": VARIANT}}, "Registrado.", "A0B0C0D0")
    # A fixed pin can invalidate the previous destination and set stage=address.
    state = destination.restart_destination(state)
    reply, state = await talk(non_name, state)
    assert "receber" in reply.lower() and "customer_name" not in state
    assert state["last_order"] == "A0B0C0D0" and not state.get("proposal")


@pytest.mark.parametrize("stage", ["split_recipient", "split_verify_address", "change", "confirm", "split_retry"])
async def test_cancel_second_draft_keeps_first_receipt_for_every_stage(talk, stage):
    state = {**BASE, "stage": stage, "items": [{"variant_id": VARIANT, "quantity": 1}], "last_order": "A0B0C0D0",
             "split_order": {"leg": 2, "first_order": "A0B0C0D0", "second_parts": ADDRESS, "variant_id": VARIANT}}
    reply, updated = await talk("cancela o segundo", state)
    assert updated == {"last_order": "A0B0C0D0"} and "primeiro" in reply and "A0B0C0D0" in reply


async def test_single_turn_address_correction_uses_the_new_street_without_old_complement(talk):
    _reply, state = await talk("Muda o endereço para Rua A, 77, bairro Jardim, Campo Grande/MS",
                              {**BASE, "stage": "confirm", "summary": "old", "proposal": {}, "address": ADDRESS})
    assert state["address"]["street"] == "Rua A" and state["address"]["number"] == "77"
    assert state["address"]["neighborhood"] == "Jardim" and state["stage"] == "payment"


async def test_yesterday_never_suggests_an_older_fulfilled_delivery_as_yesterday(talk, monkeypatch):
    address = {**ADDRESS, "number": "78"}
    archived = {"key": "previous", "label": "Última entrega", "stamp": "2", "address": address}
    book = {"key": "house", "label": "Casa", "stamp": "1", "address": ADDRESS}
    rows = AsyncMock(side_effect=lambda *_args, yesterday=False: [book] if yesterday else [book, archived])
    monkeypatch.setattr(destination, "saved_addresses", rows)
    reply, state = await talk("Manda no mesmo endereço de ontem", dict(BASE))
    assert "ontem" in reply and not state.get("address_selection") and "78" not in reply and "120" not in reply
    _, state = await talk("Casa", state)
    assert state["address_selection"]["key"] == "house" and not state.get("address")


async def test_split_receiver_after_repeated_controls_pauses_the_question_until_new_information(talk):
    from app import delivery_split_orders
    _, state = delivery_split_orders.receipt(
        {**BASE, "split_order": {"leg": 1, "variant_id": VARIANT}}, "Registrado.", "A0B0C0D0")
    replies = []
    for _ in range(4):
        reply, state = await talk("confirmo", state)
        replies.append(reply)
    assert "atendente" in replies[2] and replies[3] is None and not state.get("customer_name")
    _, state = await talk("O nome dela é Maria Rosa", state)
    assert state["customer_name"] == "Maria Rosa" and state["last_order"] == "A0B0C0D0"
