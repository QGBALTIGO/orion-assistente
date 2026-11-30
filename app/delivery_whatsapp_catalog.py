"""WhatsApp visibility for the existing Delivery product and stock records."""
import re

from sqlalchemy import text

from app.delivery_product_text import LPG_TERMS, OTHER_FUEL, RESTRICTED, cooking_gas, normalized_text


# A saved public listing can supply a customer-facing name. Its absence must
# not disconnect a variant enabled in Produtos from the WhatsApp assistant.
VARIANTS = """
    SELECT v.id AS variant_id, p.id AS product_id, p.name, p.synonyms,
           v.name AS variant_name, v.sku, p.description AS product_description,
           d.category, d.allow_pickup, d.allow_delivery, d.exchange_container_id,
           m.brand, m.preset_image, v.unit_price_cents,
           s.label, s.description, s.kind, s.sort_order,
           i.mode, i.source, i.observed_at, i.valid_until, i.quantity_on_hand, i.reserved_quantity
    FROM commercial_variants v
    JOIN commercial_products p ON (p.tenant_id,p.id)=(v.tenant_id,v.product_id)
    JOIN delivery_variant_details d ON (d.tenant_id,d.variant_id)=(v.tenant_id,v.id)
    JOIN commercial_inventory i ON (i.tenant_id,i.variant_id)=(v.tenant_id,v.id)
    LEFT JOIN delivery_product_profiles m ON (m.tenant_id,m.product_id)=(p.tenant_id,p.id)
    LEFT JOIN delivery_storefront_items s ON (s.tenant_id,s.variant_id)=(v.tenant_id,v.id)
         AND s.product_revision=p.revision AND s.variant_revision=v.revision
    WHERE v.tenant_id=:tenant AND d.allow_storefront AND p.active AND v.active
        AND v.price_kind='fixed'
"""
ACCESSORY = re.compile(r"\b(mangueiras?|regulador(?:es)?|registros?)\s+(?:(?:de|para)\s+(?:o\s+)?)?g[aá]s\b")
CARBONATED_WATER = re.compile(r"\baguas?(?:\s+miner(?:al|ais))?\s+(?:com|sem)\s+gas\b")
CHANNEL_RESTRICTED = re.compile(
    r"\b(?:bujao|botij\w*|gas(?:es)?|combustive(?:l|is)|querosene|gasolina|etanol|diesel|"
    r"fogos|explosiv\w*|alcool\w*|veneno|solvente|acido|sanitaria|oxigenada|cloro|pesticida|"
    r"inseticida|armas?|munic\w*|vapes?|cigar\w*|narguile|tabaco|nicotina|"
    r"cannabis|maconha|remedios?|farmacos?|licor|rum|gin|champanh[ae]|espumante|"
    r"tequila|conhaque|cacha[cç]a|hidromel|chop[ep]s?|chope|sake|saque|cocaina|crack|ecstasy|metanfetamina|heroina|cervej\w*)\b"
)


def restricted(value, *, allow_cooking_gas=False):
    value = normalized_text(value).replace("_", " ")
    value = CARBONATED_WATER.sub("agua", value)
    value = ACCESSORY.sub(r"\1", value)
    if allow_cooking_gas and LPG_TERMS.search(value):
        if OTHER_FUEL.search(value):
            return True
        value = LPG_TERMS.sub(" ", value)
    return bool(RESTRICTED.search(value) or CHANNEL_RESTRICTED.search(value))


def restricted_item(row):
    fields = ("name", "variant_name", "sku", "label", "description", "product_description", "category", "brand")
    domestic = cooking_gas(row)
    return (not domestic and (row.get("preset_image") or "").startswith("gas-p")
            or any(restricted(row.get(key), allow_cooking_gas=domestic) for key in fields)
            or any(restricted(alias, allow_cooking_gas=domestic) for alias in row.get("synonyms") or []))


async def catalogue(db, tenant, shop, ids=None):
    query = VARIANTS
    params = {"tenant": tenant}
    if ids is not None:
        query += " AND v.id=ANY(:ids)"
        params["ids"] = ids
    query += " ORDER BY s.sort_order NULLS LAST, lower(p.name), lower(v.name), v.id"
    rows = (await db.execute(text(query), params)).mappings()
    result = []
    for row in rows:
        if restricted_item(row) or not any(shop.get("allow_" + mode) and row["allow_" + mode]
                                           for mode in ("pickup", "delivery")):
            continue
        item = dict(row)
        if not item["label"]:
            label = row["name"]
            variant = normalized_text(row["variant_name"])
            if variant not in {"padrao", "unica", "unico", "default", normalized_text(label)}:
                label += " · " + row["variant_name"]
            item["label"] = label
        result.append(item)
    return result
