"""Tests for customer-facing Delivery conversation without WhatsApp I/O."""
from datetime import datetime, timedelta, timezone

import pytest

from app import delivery_whatsapp as wa


NOW = datetime(2026, 11, 27, 22, 0, tzinfo=timezone.utc)
SHOP = {
    "title": "Distribuidora QA",
    "allow_pickup": True, "allow_delivery": False,
    "pickup_details": "Rua de Teste, 1",
    "payment_methods": ["cash", "pix"],
    "opening_hours": [], "closed_dates": [], "timezone": "America/Campo_Grande",
    "accepting_orders": True,
}
WATER = {
    "variant_id": "00000000-0000-0000-0000-000000000001",
    "label": "Água mineral 20 L", "name": "Água mineral 20 L",
    "unit_price_cents": 1000, "mode": "tracked",
    "observed_at": NOW - timedelta(hours=1),
    "valid_until": NOW + timedelta(hours=1),
    "quantity_on_hand": 5, "reserved_quantity": 0,
}
CART = {"items": [{"variant_id": WATER["variant_id"], "quantity": 2}]}


def test_questions_have_real_answers_not_catalog_fallback():
    result = wa.information_reply("Tem desconto? Posso retirar?", SHOP, [WATER], {}, NOW)
    assert "desconto" in result and "*retirar no local*" in result
    assert "\n\n" in result
    assert "Rua de Teste, 1" in result
    assert "não estamos fazendo entregas" in wa.information_reply(
        "Quanto tempo leva a entrega?", SHOP, [WATER], {}, NOW
    )
    assert "💳" in wa.information_reply("Aceita pix?", SHOP, [WATER], {}, NOW)
    assert "atendendo agora" in wa.information_reply("Qual é o horário?", SHOP, [WATER], {}, NOW)


def test_delivery_does_not_invent_time_or_freight():
    shop = {**SHOP, "allow_delivery": True}
    reply = wa.information_reply("Quanto tempo leva a entrega?", shop, [WATER], {}, NOW)
    assert "Ainda não tenho uma previsão" in reply
    reply = wa.information_reply("Quanto é o frete?", shop, [WATER], {}, NOW)
    assert "depende do endereço" in reply
    shop.update(estimate_min_minutes=20, estimate_max_minutes=40)
    assert "*20 a 40 min*" in wa.information_reply("Quanto tempo leva a entrega?", shop, [WATER], {}, NOW)


def test_price_and_delivery_fee_can_be_answered_in_one_message():
    shop = {**SHOP, "allow_delivery": True}
    reply = wa.information_reply(
        "Quanto custa uma água e qual o valor da entrega?", shop, [WATER], {}, NOW
    )
    assert "custa *R$ 10,00*" in reply
    assert "valor da entrega depende do endereço" in reply


def test_payment_questions_and_cash_replies_do_not_trigger_unrelated_faqs():
    reply = wa.information_reply("Como funciona o pagamento no Pix?", SHOP, [WATER], {}, NOW)
    assert "Formas de pagamento" in reply and "horário" not in reply
    assert wa.information_reply("Tenho o valor certo", SHOP, [WATER], CART, NOW) is None


@pytest.mark.parametrize("message", [
    "Sim", "Sim, pode confirmar!", "Pode fechar.", "Confirmo o pedido", "Fechou",
])
def test_order_consent_accepts_natural_explicit_replies(message):
    assert wa.order_confirmation(message)


@pytest.mark.parametrize("message", [
    "Pode fechar se chegar antes das 18h", "Não pode fechar", "Pode confirmar?",
    "Sim, pode confirmar, mas adiciona uma água", "Pode agendar", "ok",
])
def test_order_consent_does_not_accept_conditions_questions_or_edits(message):
    assert not wa.order_confirmation(message)


def test_questions_preserve_confirmation_and_quote():
    state = {**CART, "stage": "confirm", "summary": "📝 *Seu pedido*\n\n*CONFIRMO*"}
    result = wa.information_reply("Aceita Pix?", SHOP, [WATER], state, NOW)
    assert state["summary"] in result
    assert state["items"][0]["quantity"] == 2
    assert wa.information_reply("Confirmo", SHOP, [WATER], state, NOW) is None


def test_pure_price_query_does_not_initiate_purchase():
    state = {}
    reply = wa.information_reply("Quanto custa uma água?", SHOP, [WATER], state, NOW)
    assert reply == "Água mineral 20 L custa *R$ 10,00* por unidade."
    assert state == {"price_reference": WATER["variant_id"]}
    assert "*R$ 10,00*" in wa.information_reply("Qual o preço?", SHOP, [WATER], CART, NOW)


@pytest.mark.parametrize("phrase", ["Valeu. E que horas fecha hoje?", "Qual o horário de fechamento?"])
def test_business_hours_report_the_local_schedule_instead_of_delivery(phrase):
    shop = {**SHOP, "opening_hours": [{"weekday": 4, "opens": "08:30:00", "closes": "19:45:00"}]}
    assert wa.information_reply(phrase, shop, [], {}, NOW) == "Hoje a loja fecha às *19:45*."
    assert wa.information_reply(phrase, shop, [], {}, NOW + timedelta(hours=7)) == (
        "Hoje a loja não tem atendimento programado."
    )


def test_unconfigured_or_closed_hours_do_not_guess_a_schedule():
    reply = wa.information_reply("Que horas vocês fecham amanhã?", SHOP, [], {}, NOW)
    assert reply == "Não tenho horário de abertura ou fechamento cadastrado para te passar."
    shop = {**SHOP, "closed_dates": ["2026-11-28"]}
    assert wa.information_reply("Que horas abre amanhã?", shop, [], {}, NOW) == "Amanhã a loja estará fechada."
    assert "pausou" in wa.information_reply("Que horas fecha hoje?", {**SHOP, "accepting_orders": False}, [], {}, NOW)


async def test_real_price_and_hours_queries_keep_the_draft_and_follow_the_previous_product(monkeypatch):
    shop = {**SHOP, "opening_hours": []}
    smaller = {**WATER, "variant_id": "small", "name": "Água mineral 10 L", "label": "Água mineral 10 L",
               "category": "Água", "unit_price_cents": 750}
    water = {**WATER, "category": "Água"}
    different = {**smaller, "variant_id": "soap", "name": "Sabão líquido 10 L", "label": "Sabão líquido 10 L",
                 "category": "Limpeza", "unit_price_cents": 2300}

    async def shop_and_items(*args, **kwargs):
        return shop, [water, smaller, different]

    monkeypatch.setattr(wa, "shop_and_items", shop_and_items)
    draft = {**CART, "stage": "payment", "customer_name": "Cliente de teste", "mode": "pickup"}
    first, state = await wa.answer(None, None, "+5567900000001",
        "Só uma consulta, sem fazer pedido. Quanto custa a água de 20 litros e até que horas dá pra retirar hoje?",
        draft, False)
    assert "R$ 10,00" in first and "horário de abertura ou fechamento" in first
    assert "não estamos fazendo entregas" not in first and "Como prefere pagar?" not in first
    follow_up, updated = await wa.answer(None, None, "+5567900000001",
        "Quanto fica a de 10 litros? É só pra comparar os preços.", state, False)
    assert "Água mineral 10 L" in follow_up and "R$ 7,50" in follow_up
    assert "Sabão" not in follow_up and "R$ 23,00" not in follow_up
    assert updated == {**draft, "price_reference": smaller["variant_id"]}
    thanks, final = await wa.answer(None, None, "+5567900000001", "Tá bom, só queria saber mesmo.", updated, False)
    assert thanks == "Tranquilo! Qualquer coisa, é só chamar."
    assert final == updated


async def test_clear_purchase_keeps_catalog_item_when_turn_includes_delivery_and_payment(monkeypatch):
    now = datetime.now(timezone.utc)
    pizza = {**WATER, "label": "Pizza de calabresa média", "name": "Pizza de calabresa média",
             "unit_price_cents": 3990, "observed_at": now - timedelta(hours=1),
             "valid_until": now + timedelta(hours=1)}
    shop = {**SHOP, "allow_delivery": True, "allow_pickup": False}

    async def shop_and_items(*args, **kwargs):
        return shop, [pizza]

    async def customer_for_phone(*args, **kwargs):
        return None

    monkeypatch.setattr(wa, "shop_and_items", shop_and_items)
    monkeypatch.setattr(wa, "customer_for_phone", customer_for_phone)
    monkeypatch.setattr(wa, "previous_verified_name", customer_for_phone)
    reply, state = await wa.answer(None, None, "+5567900000001",
        "Oi, tudo bem? Quero uma pizza de calabresa média, só uma, com entrega no endereço da "
        "Rua das Flores, 101, Centro, Campo Grande, MS. Vou pagar pelo Pix. "
        "Pode me confirmar o resumo do pedido, por favor?", {}, False)
    assert "Pizza de calabresa" in reply and "Formas de pagamento" not in reply
    assert state["items"] == [{"variant_id": pizza["variant_id"], "quantity": 1}]
    assert state["stage"] == "name" and "proposal" not in state
    inquiry, state = await wa.answer(None, None, "+5567900000002",
        "Vocês fazem entrega e aceitam Pix?", {}, False)
    assert "Formas de pagamento" in inquiry and not state.get("items")


def test_cart_edit_and_stock_guard():
    assert wa.revised_items("melhor uma água", [WATER], CART, NOW) == [
        {"variant_id": WATER["variant_id"], "quantity": 1}
    ]
    assert wa.revised_items("adiciona uma água", [WATER], CART, NOW) == [
        {"variant_id": WATER["variant_id"], "quantity": 3}
    ]
    assert wa.revised_items("melhor seis águas", [WATER], CART, NOW) == "unavailable"
    assert wa.revised_items("tira a água", [WATER], CART, NOW) == []
    assert CART["items"][0]["quantity"] == 2


def test_natural_cash_and_layout():
    assert wa.change("troco pra 50 reais") == 5000
    assert wa.change("para 20") == 2000
    assert wa.change("sem troco") is None
    with pytest.raises(ValueError):
        wa.change("qualquer valor")
    assert "*R$ 10,00*" in wa.list_products([WATER], NOW)
    assert "\n\n" in wa.state_question("payment", {}, SHOP, [WATER])


def test_cash_change_uses_combined_message_without_reasking():
    state = {}
    wa.set_payment(state, "Dinheiro, troco pra 50 reais", "cash")
    assert state == {"payment_preference": "cash", "change_for_cents": 5000}
    wa.set_payment(state, "Pix", "pix")
    assert state == {"payment_preference": "pix"}
    wa.set_payment(state, "Dinheiro, sem troco", "cash")
    assert state == {"payment_preference": "cash", "change_for_cents": None}
    assert wa.cash_change_from_message("dinheiro, troco pra algum valor") == (False, None)
    assert wa.cash_change_from_message("dinheiro, troco pra 50 ou 100") == (False, None)


def test_confirmation_buttons_bind_current_summary_and_receipt():
    text = "📝 *Seu pedido*\n\nTotal: *R$ 10,00*" + wa.CONFIRMATION_FALLBACK
    state = {"stage": "confirm", "summary": text}
    presentation = wa.confirmation_presentation(text, state)
    buttons = presentation["action"]["buttons"]
    assert presentation["action"]["text"] + wa.CONFIRMATION_FALLBACK == text
    assert [b["title"] for b in buttons] == ["Confirmar pedido", "Cancelar"]
    assert wa.confirmation_selection(state, buttons[0]["id"], "provider1", "provider1") == "confirmo"
    assert wa.confirmation_selection(state, buttons[1]["id"], "provider1", "provider1") == "nao"
    assert wa.confirmation_selection(state, buttons[0]["id"], "old-provider", "provider1") is None
    assert wa.confirmation_selection(state, buttons[0]["id"], "provider1", None) is None
    assert wa.confirmation_selection({}, buttons[0]["id"], "provider1", "provider1") is None
    updated = wa.confirmation_presentation(text, state)
    assert updated["id"] != presentation["id"]
    assert wa.confirmation_selection(state, buttons[0]["id"], "provider1", "provider1") is None
    assert wa.confirmation_presentation("Seu pedido mudou.", state) is None
    assert "delivery_presentation_id" not in state
    long_text = "🙂" * 600 + wa.CONFIRMATION_FALLBACK
    assert wa.confirmation_presentation(long_text, {"stage":"confirm","summary":long_text}) is None


@pytest.mark.parametrize("body", [
    "Meu gás está vazando", "Está com cheiro forte de gás", "O botijão pegou fogo",
    "A mangueira está vazando", "O registro não fecha", "O gás tá escapando",
    "Meu botijão caiu", "O botijão está danificado",
])
def test_gas_risk_interrupts_commercial_flow(body):
    assert wa.emergency(body)


@pytest.mark.parametrize("body", ["Tem água com gás?", "Qual o preço da água?", "Quero retirar meu pedido"])
def test_normal_questions_do_not_trigger_emergency(body):
    assert not wa.emergency(body)


@pytest.mark.parametrize(("phrase", "blocked"), [
    ("Uma água com gás", False), ("Água mineral sem gás", False),
    ("Dois reguladores de gás", False), ("Mangueira para gás", False),
    ("Mangueira de gás e um botijão", True), ("P-13", True),
    ("Água sanitária", True), ("Água com gás e GLP", True),
    ("Cerveja", True), ("Gases combustíveis", True),
])
def test_catalogue_distinguishes_merchandise(phrase, blocked):
    assert wa.channel_catalog.restricted(phrase) is blocked


def test_channel_checks_source_and_variation_independently_of_display_label():
    for origin in ({"category": "GLP"}, {"sku": "gas-p13"}, {"preset_image": "gas-p13"},
                   {"name": "Botijão P13"}, {"variant_name": "Gás GLP"}, {"synonyms": ["botijão"]}):
        assert wa.channel_catalog.restricted_item({"label": "Água", **origin})


def test_selection_quantities_variants_and_unavailable_sizes():
    small = {**WATER, "label": "Água mineral 10 L", "name": "Água mineral 10 L", "variant_id": "small"}
    ice = {**WATER, "name": "Gelo em cubos", "label": "Gelo em cubos", "variant_id": "ice"}
    products = [WATER, small, ice]
    assert wa.interpret_items("quero água", products).ambiguous_products
    assert wa.interpret_items("quero 2 águas de 10 litros e três gelos", products).items == [
        {"variant_id": "small", "quantity": 2}, {"variant_id": "ice", "quantity": 3}]
    assert wa.interpret_items("quero água 5l", products).ambiguous_products
    assert wa.interpret_items("quero água com gás", [WATER]).ambiguous_products
    assert not wa.interpret_items("quero água", [ice]).items


def test_restricted_request_preserves_cart_and_does_not_treat_bleach_as_water():
    state = {**CART, "stage": "payment"}
    for body in ("Quero gás P13", "Quero água sanitária"):
        _, current = wa.restricted_request(body, [WATER], state, NOW)
        assert current == state
    reply, proposal = wa.restricted_request("Queria um gás e duas águas", [WATER], state, NOW)
    assert "2 × Água mineral" in reply and proposal["partial_items"] == CART["items"]
    assert "partial_items" not in state


@pytest.mark.parametrize("phrase,quantity", [("20 litros", 3), ("a de 20 L", 3), ("opção 1", 3),
                                             ("quero uma água de 20 litros", 1)])
def test_variant_choice_keeps_requested_quantity_and_uses_previous_numbering(phrase, quantity):
    water10 = {**WATER, "variant_id": "water10", "name": "Água mineral 10 L", "label": "Água mineral 10 L"}
    rows = [WATER, water10]
    group, = wa.variant_choices(wa.interpret_items("quero três águas", rows), rows)
    indexed = {r["variant_id"]: r for r in reversed(rows)}
    assert wa.choose_variant(phrase, group, indexed) == {"variant_id": WATER["variant_id"], "quantity": quantity}
    assert wa.choose_variant("5 litros", group, indexed) is None
    assert wa.choose_variant("opção 1", group, {"water10": water10}) is None


def test_stock_explains_reserved_and_external_and_future_counts():
    from app.inventory_availability import DELIVERY_LEDGER
    line = {"variant_id": WATER["variant_id"], "quantity": 2}
    def message(**values):
        row = {**WATER, **values}
        return wa.stock_problem([line], {line["variant_id"]: row}, NOW)
    assert "1 unidade disponível" in message(reserved_quantity=4)
    assert "esgotado" in message(reserved_quantity=5)
    assert "confira o estoque" in message(mode="unknown", observed_at=None, valid_until=None)
    assert "confira o estoque" in message(valid_until=NOW)
    assert not message(source=DELIVERY_LEDGER, valid_until=NOW)
    assert "confira o estoque" in message(source=DELIVERY_LEDGER, observed_at=NOW + timedelta(minutes=5))
