"""Product text shared by the storefront and WhatsApp catalogue."""
import re
import unicodedata


RESTRICTED = re.compile(
    r"\b(?:gas|glp|botij(?:ao|oes)|bujao|propano|butano|p[ -]?(?:13|20|45)|cigarros?|tabaco|"
    r"cervejas?|vinhos?|destilados?|whisky|vodka|cachaca|medicamentos?)\b"
)


def normalized_text(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value or "") if not unicodedata.combining(c)).casefold()
