"""Cash tender as the answer to the previous question, independently of order consent."""
import pytest
from app import delivery_whatsapp as wa


@pytest.mark.parametrize("reply,cents", [
    ("Sim, pra 100", 10000), ("SIM PRA CEM!", 10000), ("s, pra cem reais", 10000),
    ("Sim, p/ 100", 10000), ("isso, pra R$ 100,00", 10000),
    ("preciso, pra 100", 10000), ("Sim! Uma nota de 100", 10000),
    ("Tenho uma nota de cem", 10000), ("só tenho uma nota de 100", 10000),
    ("Vou pagar com uma nota de 100", 10000), ("nota de cinquenta", 5000),
    ("Sim, vou entregar 50 reais", 5000), ("vou dar R$ 50,00", 5000),
    ("cem conto", 10000), ("sim, pra 25,50", 2550), ("pra R$ 1.250,50", 125050),
    ("já falei, pra 100", 10000), ("não, quer dizer, pra 200", 20000),
    ("na verdade, pra 50", 5000), ("troco para vinte", 2000),
    ("dinheiro, pra 100", 10000), ("não preciso de troco", None),
    ("vou pagar certinho", None), ("tenho o valor exato", None),
    ("não, sem troco", None), ("negativo, valor certinho", None), ("n precisa não", None),
])
def test_reply_to_cash_question(reply, cents):
    assert wa.change(reply) == cents


@pytest.mark.parametrize("reply", [
    "sim", "sim, pra quanto?", "100?", "pode ser 100 ou 200", "troco pra 50 ou 100",
    "não tenho certeza se vai ser cem", "100 de troco", "preciso de 20 de troco",
    "Rua São João, 100", "duas de 100", "dez e meia", "R$ 0", "-50", "quase cem",
    "não tenho troco pra 100", "não preciso de troco pra 100", "cem mais cinquenta",
    "50, não, 100", "R$ 1.00,50", "pra 100, mas talvez seja 50", "quero 100 unidades",
    "era sem troco ou pra cem", "sim, cartão de 100", "só tenho 100?", "pra 1.250",
])
def test_ambiguous_tender_requires_another_answer(reply):
    with pytest.raises(ValueError):
        wa.change(reply)


@pytest.mark.parametrize("reply,expected", [
    ("dinheiro, pra 100", (True, 10000)), ("vou pagar em dinheiro, nota de cem", (True, 10000)),
    ("dinheiro, tenho uma nota de cinquenta", (True, 5000)), ("pix", (False, None)),
    ("sim, pra 100", (False, None)), ("Rua das Flores, 100", (False, None)),
    ("dinheiro, Rua ABC, 100", (False, None)), ("não tenho troco pra 100", (False, None)),
    ("não preciso de troco pra 100", (False, None)), ("troco para cem?", (False, None)),
    ("troco de cem ou troco de duzentos", (False, None)), ("talvez vá sem troco", (False, None)),
    ("não vou dar cem, vou pagar com cartão", (False, None)),
    ("Não é Pix, é dinheiro com troco para cinquenta", (True, 5000)),
    ("não é dinheiro com troco para cem", (False, None)),
    ("em vez de cartão, dinheiro sem troco", (True, None)),
])
def test_tender_outside_the_change_stage_needs_explicit_context(reply, expected):
    assert wa.cash_change_from_message(reply) == expected
