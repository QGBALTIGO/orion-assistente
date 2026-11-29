"""Interpret the amount handed over for a cash purchase. Never confirm the order here."""
import re

from app.management_schemas import MAX_MONEY
from app.qr_commerce_understanding import norm


_DENOMINATIONS = {"um": 1, "dois": 2, "cinco": 5, "dez": 10, "vinte": 20,
                  "cinquenta": 50, "cem": 100, "duzentos": 200}
_NO_CHANGE = re.compile(
    r"(?:(?:nao|negativo)[,! ]+)?(?:sem troco|(?:tenho |vou (?:dar|pagar) )?(?:(?:o )?valor )?"
    r"(?:exato|certo|certinho)|(?:nao|n) (?:preciso|precisa|quero)(?: (?:de )?troco)?(?: nao)?)"
)
_ACK = re.compile(r"^(?:nao[, ]+quer dizer|na verdade|corrigindo|ja (?:falei|disse)(?: que e)?|"
                  r"sim|s|isso(?: mesmo)?|preciso|positivo)\b[\s,!:.]*")
_CASH = re.compile(r"^(?:(?:vou pagar|quero pagar|pago) (?:em|no|com) )?(?:dinheiro|especie)\b[\s,!:.]*")
_CHANGE = re.compile(r"^(?:(?:preciso|precisa|quero)(?: de)? |com |o )?troco\b\s*(?:(?:e|eh)\s+)?")
_NOTE = re.compile(r"^(?:(?:eu )?(?:(?:so )?tenho|vou (?:pagar(?: com)?|entregar|dar)|pago com)\s+)?"
                   r"(?:(?:uma? |a |a minha )?nota\s+(?:de\s+)?)?")
_FOR = re.compile(r"^(?:para|pra|pro|de|p/|p)\s*")
_AMOUNT = re.compile(r"(?:r\$\s*)?([0-9]{1,3}(?:\.[0-9]{3})+,[0-9]{2}|[0-9]{1,7}(?:[.,][0-9]{1,2})?|"
                     + "|".join(_DENOMINATIONS) + r")(?:\s*(?:reais?|contos?|pila[s]?))?")
# Only a complete affirmative payment clause may be extracted from a longer order.
_CLAUSE = re.compile(r"\b(?:(?:(?:vou pagar|pago) (?:em|no|com) )?dinheiro|(?:com |preciso de |o )?troco|sem troco)\b")
_REPLACES_OTHER_METHOD = re.compile(
    r"(?:nao (?:e|eh|quero|vai ser)|em vez de|ao inves de) (?:no |em |no cartao de )?"
    r"(?:pix|cartao(?: de (?:debito|credito))?|debito|credito)[, ]+(?:(?:e|eh|agora e|prefiro|quero) )?"
)
_HESITATION = re.compile(r"\b(?:nao|nem|n|ou|sem|talvez|se|acho|duvida|troco|dinheiro)\b")


def _normalize(body: str) -> str:
    if "?" in body:
        raise ValueError("Pergunta sobre o troco")
    return " ".join(norm(body).split()).strip(" .,!")


def change(body: str) -> int | None:
    """A direct reply in the cash-change stage, including abbreviated PT-BR."""
    value = _normalize(body)
    if value in {"nao", "n", "negativo"}:
        return None
    value = _CASH.sub("", value, count=1)
    if _NO_CHANGE.fullmatch(value):
        return None
    # Keep "preciso de troco" together. "preciso, pra cem" is a short affirmation.
    if not value.startswith("preciso de troco"):
        value = _ACK.sub("", value, count=1)
    if _NO_CHANGE.fullmatch(value):
        return None
    value = _CHANGE.sub("", value, count=1)
    value = _FOR.sub("", value, count=1)
    value = _NOTE.sub("", value, count=1)
    match = _AMOUNT.fullmatch(value)
    if not match:
        raise ValueError("Valor entregue em dinheiro indefinido")
    token = match[1]
    if token in _DENOMINATIONS:
        return _DENOMINATIONS[token] * 100
    if "," in token:
        token = token.replace(".", "").replace(",", ".")
    whole, _, fraction = token.partition(".")
    cents = int(whole) * 100 + int(fraction.ljust(2, "0"))
    if not 0 < cents <= MAX_MONEY:
        raise ValueError("Valor entregue fora do limite")
    return cents


def cash_change_from_message(body: str) -> tuple[bool, int | None]:
    """Outside that stage, require an explicit tender or change clause."""
    try:
        value = _normalize(body)
        if _NO_CHANGE.fullmatch(value) and re.search(r"\b(?:troco|valor)\b", value):
            return True, change(value)
        start = _CLAUSE.search(value)
        if start is None:
            return False, None
        prefix = value[:start.start()]
        if _HESITATION.search(prefix) and not (_CASH.match(value[start.start():]) and _REPLACES_OTHER_METHOD.fullmatch(prefix)):
            return False, None
        return True, change(value[start.start():])
    except ValueError:
        return False, None
