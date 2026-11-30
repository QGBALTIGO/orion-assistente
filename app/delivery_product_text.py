"""Product text shared by the storefront and WhatsApp catalogue."""
import re
import unicodedata


RESTRICTED = re.compile(
    r"\b(?:gas|glp|botij(?:ao|oes)|bujao|propano|butano|p[ -]?(?:13|20|45)|cigarros?|tabaco|"
    r"cervejas?|vinhos?|destilados?|whisky|vodka|cachaca|medicamentos?)\b"
)

LPG_TERMS = re.compile(r"\b(?:gas|gaz|glp|botij(?:ao|oes)|buj(?:ao|oes)|p[\s-]?(?:2|5|8|13|45))\b")
CYLINDER_SIZE = re.compile(r"\bp[\s-]?(\d{1,3})\b|\b(\d{1,3})\s*(?:kg|quilos?)\b")
OTHER_FUEL = re.compile(
    r"\b(?:industria[l]|industriais|medicin(?:al|ais)|empilhadeiras?|veicular|automotivo|"
    r"a granel|acetileno|oxigenio|nitrogenio|hidrogenio|helio|natural|gasolina|querosene|"
    r"propano|butano|diesel|p[ -]?20)\b"
)
NON_REFILL = re.compile(r"\b(?:regulador(?:es)?|mangueiras?|registros?|adaptador(?:es)?|"
                        r"suportes?|carrinhos?|capas?|aguas?|vazi[oa]s?)\b|^\s*(?:fogao|fogoes|casco[s]?)\b")
EXCHANGE_NOTE = re.compile(r"\b(?:com troca|(?:com\s+)?devolucao)(?:\s+(?:de|do|da))?"
                           r"(?:\s+(?:casco|botijao|vasilhame|cilindro))?(?:\s+vazio)?\b")
GAS_REFERENCE = re.compile(
    r"(?P<water>\bagua(?: miner(?:al|ais))? (?:com|sem) gas\b)|"
    r"(?P<part>\b(?:mangueiras?|regulador(?:es)?|registros?|adaptador(?:es)?|capas?|"
    r"cascos?|suportes?|carrinhos?|valvulas?)\s+(?:(?:de|do|para|pra|pro)\s+(?:o\s+)?)?"
    r"(?:botijao(?: de gas)?|gas|glp)(?:\s+(?:p\d+|\d+\s*kg))?\b|"
    r"\bbotijao(?: de gas)? vazio\b|"
    r"\b(?:regulador(?:es)?|mangueiras?|registros?|adaptador(?:es)?|capas?|suportes?|carrinhos?|valvulas?)"
    r"\s+(?:(?:de|para|pra|pro|modelo)\s+)?(?:p[ -]?\d{1,3}|\d{1,3}\s*(?:kg|quilos?))\b)|"
    r"\b(?:botijao de gas|gas(?: de cozinha)?|glp|botijao)\b"
)
BUNDLE = re.compile(r"\b(?:combos?|kits?|conjuntos?)\b")
_MODEL = r"(?:p[\s-]?\d{1,3}|\d{1,3}\s*(?:kg|quilos?))"
_CYLINDER = r"(?:botijao|botijoes|bujao|bujoes|cilindros?)(?:\s+de\s+gas)?"
_EMPTY = r"(?:vazi[oa]s?|sem\s+(?:o\s+)?gas|sem\s+(?:a\s+)?recarga)"
_LINK = r"(?:\s+(?:de|do|da|para|pra|pro|modelo))?\s+"
EMPTY_CYLINDER = re.compile(
    rf"\b(?:(?:{_CYLINDER}{_LINK})?{_MODEL}\s+{_EMPTY}"
    rf"|{_CYLINDER}\s+{_EMPTY}(?:{_LINK}{_MODEL})?"
    rf"|(?:cascos?|vasilhames?)(?:\s+{_EMPTY})?(?:{_LINK}{_CYLINDER})?{_LINK}{_MODEL}(?:\s+{_EMPTY})?)\b"
)


def bundle_item(row):
    return any(BUNDLE.search(normalized_text(row.get(field))) for field in ("name", "variant_name", "label"))


def gas_order_words(value):
    """Keep a cylinder ordered by itself distinct from gas mentioned in another item's name."""
    def empty(match):
        size = CYLINDER_SIZE.search(match[0])
        return "vasilhame vazio" + (" modelo" + (size[1] or size[2]) if size else "")

    def replace(match):
        if match["water"]:
            return match[0]
        if match["part"]:
            return re.sub(r"\b(?:botijao(?: de gas)?|gas|glp)\b", "vasilhame",
                          CYLINDER_SIZE.sub(lambda size: "modelo" + (size[1] or size[2]), match[0]))
        return "botijao"
    return GAS_REFERENCE.sub(replace, EMPTY_CYLINDER.sub(empty, value))


def normalized_text(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value or "") if not unicodedata.combining(c)).casefold()


def cylinder_sizes(value):
    return {first or second for first, second in CYLINDER_SIZE.findall(value)}


def item_sizes(row):
    identity = " ".join(row.get(key) or "" for key in ("name", "variant_name", "sku"))
    sizes = cylinder_sizes(normalized_text(identity).replace("_", " "))
    # The ERP's cylinder preset identifies legacy products labeled simply "Gás".
    # An explicitly named variant always takes priority over a default photo.
    preset = re.fullmatch(r"gas-p(\d+)", row.get("preset_image") or "")
    return sizes or ({preset[1]} if preset else set())


def cooking_gas(row):
    """Identify the refill from ERP identity, before applying the merchant's channel flags."""
    identity = normalized_text(" ".join(row.get(key) or "" for key in ("name", "variant_name"))).replace("_", " ")
    category = normalized_text(row.get("category")).strip()
    sku = normalized_text(row.get("sku")).replace("_", " ")
    title = normalized_text(row.get("label") or row.get("name"))
    source = " ".join([identity, category, sku, normalized_text(row.get("product_description")),
                       normalized_text(row.get("description"))])
    if (OTHER_FUEL.search(source) or NON_REFILL.search(EXCHANGE_NOTE.sub("", identity))
            or NON_REFILL.search(EXCHANGE_NOTE.sub("", title))):
        return False
    mixed_category = bool(re.fullmatch(r"(?:gas\s*(?:e|/|&)\s*agua|agua\s*(?:e|/|&)\s*gas)", category))
    if (row.get("preset_image") or "") in {"mangueira-gas", "registro-gas"} or (NON_REFILL.match(category) and not mixed_category):
        return False
    if re.search(r"\b(?:vazio|vazia|somente (?:o )?casco)\b", category):
        return False
    sizes = item_sizes(row)
    if sizes - {"2", "5", "8", "13", "45"}:
        return False
    explicit = bool(re.search(r"\b(?:gas|glp|botijao)(?: de| para)? cozinha\b", identity))
    gas_category = mixed_category or category in {"gas", "glp", "gas de cozinha", "botijoes", "gas glp"}
    if explicit:
        return True
    if LPG_TERMS.search(identity):
        return bool(sizes) or gas_category
    return gas_category and bool(sizes) and bool(re.search(r"\b(?:recarga|carga)\b", identity))
