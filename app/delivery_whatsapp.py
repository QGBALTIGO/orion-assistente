"""Delivery conversation on the existing authenticated device/effect broker.

Reuse the reception's conservative product and confirmation interpreter and
the exact same signed quote, stock reservation, and manual Pix as the store.
No external send, language-model call or provider I/O runs in a transaction.
"""
from dataclasses import replace
from datetime import datetime, time, timedelta, timezone
import json
import re
from time import monotonic
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import StrictBool, StrictInt, Field, ValidationError
from sqlalchemy import text

from app.inventory_availability import available_quantity
from app import contact_preferences
from app import qr_channels as channels
from app import delivery_customer_requests as customer_requests, delivery_handoff
from app import delivery_whatsapp_catalog as channel_catalog
from app import delivery_receiving as receiving, delivery_telemetry
from app import delivery_conversation_schedule as delivery_schedule
from app import delivery_conversation_progress as progress
from app import delivery_conversation_address as destination
from app import delivery_split_orders as split_orders
from app import delivery_conversation_edits as cart_edits
from app import delivery_conversation_exchange as exchange
from app import delivery_repeat_orders as repeat_orders
from app.delivery_product_text import BUNDLE, LPG_TERMS, bundle_item, cooking_gas, cylinder_sizes, gas_order_words, item_sizes
from app.business_profile_schemas import ProfileModel
from app.database import get_session_factory, tenant_transaction
from app.management_schemas import normalize_phone
from app.delivery_cash_change import cash_change_from_message, change
from app.onboarding_schemas import Address
from app.qr_commerce_understanding import CommercePlan, QUANTITY_PHRASES, interpret, norm
from app.qr_dialogue import contextual_response
from app.workspace_policy import delivery_preview_enabled

PURPOSE = "delivery_reply"
STATE_TTL = 1800
CONFIRMATION_FALLBACK = "\nPara confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer."
LEGACY_CONFIRMATION_FALLBACK = "\nResponda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo."
CONFIRMATION_STALE = "Esse botão não corresponde ao resumo atual. Nenhum novo pedido foi registrado."
PAYMENTS = {"cash": "dinheiro", "pix": "Pix manual", "debit_card": "cartão de débito",
            "credit_card": "cartão de crédito"}
HELP = "Se quiser falar com nossa equipe, é só escrever *atendente*."
WEEKDAYS = ("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo")
HOUR_DAY = re.compile(r"\b(" + "|".join(WEEKDAYS) + r")\b")
PICKUP_WORDS = re.compile(r"\b(?:retirada|retirar|buscar|balcao|pegar ai|pegar no local)\b")
BUSINESS_HOURS = re.compile(
    r"\b(?:(?:que horas|quando) (?:voces |vcs |a loja )?(?:abrem?|abrir|fecham?|fechar)|"
    r"(?:abrem?|fecham?) (?:(?:hoje|amanha) )?que horas|"
    r"(?:abrem?|fecham?|funcionam?) (?:aos? )?(?:" + "|".join(WEEKDAYS) + r")|"
    r"(?:ate que horas|quando) (?:voces |vcs |a loja )?funcionam?|"
    r"(?:loja|voces|vcs) (?:esta[m]? )?(?:abert|fechad)[oa]s?|"
    r"(?:ainda )?(?:esta|estao|ta|tao) (?:abert|fechad)[oa]s?(?: (?:agora|hoje|amanha)|$)|"
    r"horarios? (?:de (?:funcionamento|atendimento|retirada|abertura|fechamento)|da loja|do balcao)|"
    r"(?:qual (?:e )?o|quais (?:sao )?os) horarios?(?! de entrega)|"
    r"(?:ate |a partir de )?que horas (?:(?:da (?:pra|para)|posso|podemos|pode|consigo) )?(?:retirar|buscar|pegar)|"
    r"ainda (?:da (?:pra|para)|posso|podemos|consigo) (?:retirar|buscar|pegar))\b"
)
DELIVERY_QUESTION = re.compile(r"^(?:(?:voces|vcs|ces|a loja) )?(?:faz(?:em)? entregas?|entregam|entrega em casa)$")
DELIVERY_FEE = re.compile(
    r"\b(?:frete|taxa de entrega|(?:quanto (?:custa|fica|e)|valor|preco) (?:a |da |de )?entregar?)\b"
)
PRICE_SIZE_REFERENCE = re.compile(r"\b(?:a|o) de (\d+(?:[.,]\d+)?(?:ml|l|kg|g))\b")


class Settings(ProfileModel):
    audio_enabled: StrictBool | None = None
    expected_revision: StrictInt = Field(ge=1)
    enabled: StrictBool


def enabled(device):
    return device["settings"].get("delivery_assistant_enabled") is True


def money(cents):
    value = int(cents)
    return f"R$ {value // 100},{value % 100:02d}"


def clean(body):
    return norm(body).strip(" .!?")


def affirmative(body):
    return contextual_response(body, awaiting_confirmation=True, confirmation_action="order").kind == "affirm"


def order_confirmation(body):
    """An order-specific affirmative still requires the signed and delivered summary."""
    value = re.sub(r"[,.;!\s]+", " ", clean(body)).strip()
    decision = contextual_response(body, awaiting_confirmation=True, confirmation_action="order")
    if decision.kind == "affirm":
        return value in {"confirmo", "confirmar", "pode confirmar", "sim", "s", "sm", "isso mesmo",
                         "fechou", "de acordo", "tudo certo", "pode ser", "combinado", "ok pode confirmar"}
    return decision.reason == "unresolved" and value in {
        "sim pode confirmar", "isso pode confirmar", "tudo certo pode confirmar",
        "pode fechar", "sim pode fechar", "confirmo o pedido", "confirmo esse pedido",
    }


def emergency(body):
    """Recognize immediate gas/fire risk before any commercial interpretation."""
    value = clean(body)
    return bool(re.search(r"\b(?:vazamento|incendio|peg(?:ando|ou) fogo|explosao|"
        r"cheiro (?:forte )?de gas|gas (?:esta |ta )?(?:vazando|escapando)|"
        r"(?:botijao|mangueira|registro|valvula) (?:esta |ta )?vazando|"
        r"registro nao fecha|botijao (?:caiu|danificado)|"
        r"(?:botijao|mangueira|registro) (?:esta |ta )?(?:danificado|danificada|com defeito))\b", value))


async def customer_for_phone(db, tenant, phone):
    """Use the canonical tenant/phone identity, never a provider display name."""
    row = (await db.execute(text("""SELECT id,name,active,deleted_at FROM customers
        WHERE tenant_id=:t AND whatsapp_e164=:phone"""),
        {"t":tenant,"phone":phone})).mappings().one_or_none()
    return dict(row) if row is not None else None


async def previous_verified_name(db, tenant, phone):
    # Older WhatsApp checkouts retained the verified phone in the immutable
    # quote but did not link the CRM until fulfillment. Use the name only
    # when that contact has one unambiguous name, and show it in the review.
    names = (await db.execute(text("""SELECT DISTINCT q.customer_name FROM commercial_orders o
        JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
        JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
        WHERE o.tenant_id=:t AND o.origin='delivery' AND q.contact_e164=:phone
          AND d.intake_channel='whatsapp' AND o.status IN ('confirmed','dispatched','fulfilled')
          AND q.customer_name IS NOT NULL AND btrim(q.customer_name)<>''
        LIMIT 2"""),{"t":tenant,"phone":phone})).scalars().all()
    return names[0] if len(names)==1 else None


async def shop_and_items(db, tenant, *, lock=False, ids=None):
    from app import delivery_storefront as store
    company = await store.business(db, tenant)
    if company["status"] != "active" or not delivery_preview_enabled(tenant, company["niche"]):
        raise HTTPException(403, "Atendimento indisponível.")
    record = (await db.execute(text("""
        SELECT slug,revision,settings,enabled FROM delivery_storefronts
        WHERE tenant_id=:t
    """ + (" FOR SHARE" if lock else "")), {"t":tenant})).mappings().one_or_none()
    if record is None:
        return None, []
    shop = {**store.STORE_OPTIONS, **record["settings"], **company,
            "slug":record["slug"], "revision":record["revision"], "enabled":record["enabled"],
            "title":record["settings"]["title"]}
    return shop, await channel_catalog.catalogue(db, tenant, shop, ids)


async def catalogue_ready(tenant):
    async with get_session_factory()() as db:
        async with tenant_transaction(db, tenant):
            _, items = await shop_and_items(db, tenant)
            return len(items)


def catalog_text(value):
    value = re.sub(r"\baguas\b", "agua", clean(value))
    value = re.sub(r"\bgarrafoes\b", "garrafao", value)
    value = re.sub(r"\b(?:botijoes|bujoes|bujao)\b", "botijao", value)
    value = re.sub(r"\bgaz\b", "gas", value)
    value = re.sub(r"\bp[ -]+(\d{1,3})\b", r"p\1", value)
    value = gas_order_words(value)
    value = re.sub(r"\b(\d+(?:[.,]\d+)?)\s*(mililitros?|ml|litros?|l|quilos?|kg|gramas?|g)\b",
                   lambda m: m[1] + ("ml" if m[2].startswith("m") else "l" if m[2].startswith("l")
                                      else "g" if m[2].startswith("g") else "kg"), value)
    # A cylinder and its size are one reference. This keeps the quantity
    # attached to the variant when the buyer corrects an earlier selection.
    return re.sub(r"\b(?:botijao\s+)+(?:de\s+)?(?:p(\d{1,3})|(\d{1,3})kg)\b",
                  lambda match: "p" + (match[1] or match[2]), value)


def selected_catalog(items):
    # Shared aliases have several candidate variants. The interpreter asks the
    # customer to choose instead of adding every size with the same name.
    owners: dict[str, list[str]] = {}
    variants = {}
    for row in items:
        identity = str(row["variant_id"])
        is_bundle = bundle_item(row)
        variant_name = catalog_text(row["label"])
        if is_bundle and not BUNDLE.search(variant_name):
            variant_name = catalog_text(row["name"] + " " + (row.get("variant_name") or ""))
        if cooking_gas(row) and re.fullmatch(r"\d+kg", variant_name):
            variant_name = "botijao de " + variant_name
        variants[identity] = {"id": identity, "name": variant_name, "attributes": {}}
        names = {catalog_text(row["name"]), catalog_text(row["label"])}
        aliases = names | {catalog_text(alias) for alias in row.get("synonyms") or []}
        if cooking_gas(row) and not is_bundle:
            terms = {"botijao", "botijao de cozinha"}
            aliases.update(terms)
            for size in item_sizes(row):
                aliases.add("p" + size)
                aliases.update(f"{term} {suffix}" for term in terms
                               for suffix in ("p" + size, size + "kg", "de " + size + "kg"))
            aliases = {alias for alias in aliases if not re.fullmatch(r"\d+kg", alias)}
        if any(re.match(r"^(?:agua|garrafao de agua)\b", name) for name in names):
            aliases.update(["agua", "garrafao"])
            modifiers = {m[0] for name in names for m in re.finditer(r"\b(?:com|sem) gas\b", name)}
            sizes = {m[0] for name in names for m in re.finditer(r"\b\d+(?:[.,]\d+)?(?:ml|l)\b", name)}
            for modifier in modifiers:
                aliases.add("agua " + modifier)
            for size in sizes:
                aliases.update(["agua " + size, "agua de " + size, "garrafao de " + size, "garrafao " + size])
                aliases.update("agua " + modifier + " " + size for modifier in modifiers)
        # Use the tenant's own product names for short requests as well. Generic
        # packaging ("kit", "pacote de") cannot identify the merchandise.
        head = re.match(r"^[a-z]{3,}\b", catalog_text(row["name"]))
        packaging = {"kit", "combo", "pacote", "fardo", "caixa", "unidade", "saco", "pote", "garrafa", "lata", "produto"}
        if head and head[0] not in packaging and not is_bundle:
            terms = {head[0]}
            if head[0].endswith(("as", "os")):
                terms.add(head[0][:-1])
            sizes = {m[0] for name in names for m in re.finditer(r"\b\d+(?:[.,]\d+)?(?:ml|l|kg|g)\b", name)}
            aliases.update(terms)
            aliases.update(f"{term}{join}{size}" for term in terms for join in (" ", " de ") for size in sizes)
        if is_bundle:
            aliases = {alias for alias in aliases if BUNDLE.search(alias)}
        for alias in aliases:
            owners.setdefault(alias, []).append(identity)
    products: dict[str, dict] = {identity: {"id": identity, "name": "", "synonyms": [], "variants": [variant]}
                for identity, variant in variants.items()}
    ambiguous = []
    for alias, identities in owners.items():
        if len(identities) == 1:
            products[identities[0]]["synonyms"].append(alias)
        else:
            ambiguous.append({"id": "choice:" + alias, "name": alias, "synonyms": [],
                              "variants": [variants[key] for key in identities]})
    return [*products.values(), *ambiguous]


def product_inquiry(value):
    """Questions about merchandise never authorize checkout or overwrite a cart."""
    if re.search(r"\b(?:quanto|qto|qt|qnto|qnt)\s+(?:ta|e|fica|sai|custa|cobra[m]?)\b|"
                 r"\bpreco\b|\b(?:sai|fica|custa) (?:por |a )?quanto\b|"
                 r"\b(?:qual (?:e )?o|diz (?:o|qual o)|passa o|inform[ae] o|consultar o|saber o) valor\b|"
                 r"(?:^|[.!?]\s*)valor (?:do|da|de|dos|das)\b|"
                 r"\bquanto (?:voces )?(?:cobram|querem)\b", value):
        return "price"
    if re.search(r"\b(?:ta tendo|ainda tem|tem (?:ai|por ai)|voces tem|vcs tem|disponivel|em estoque)\b", value):
        return "stock"
    return None


def product_price_question(value):
    clauses = re.split(r"[!?;\n]+|\s+e\s+(?=(?:qual|quanto|qto|qt|qnto|qnt|o frete|a taxa de entrega)\b)", value)
    return any(not DELIVERY_FEE.search(clause) and product_inquiry(clause) == "price" for clause in clauses)


def missing_product_reply(body):
    value = catalog_text(body)
    if BUNDLE.search(value):
        return "Não encontrei esse combo no catálogo da loja. Qual é o nome do combo que você procura?"
    target = re.search(r"\b(vasilhame vazio|regulador|mangueira|registro|adaptador|capa|suporte|carrinho|valvula|gelo)\b", value)
    model = re.search(r"\b(?:modelo|p)(\d{1,3})\b", value)
    weight = re.search(r"\b(\d+(?:[.,]\d+)?)kg\b", value)
    name = target[1].replace('vasilhame vazio', 'casco vazio').replace('valvula', 'válvula') if target else 'essa apresentação'
    detail = ' P' + model[1] if model else (' de ' + weight[1] + ' kg' if weight else '')
    return f"Não encontrei essa variação no catálogo da loja. Quer consultar uma alternativa para {name}{detail}?"


def interpret_items(body, items, previous=None):
    value = catalog_text(body)
    # “Não o P45” declines that specific item. Normalize the elliptical verb
    # so the existing per-product negation rule can retain the affirmative SKU.
    value = re.sub(r"\b(?:nao|n)\s+(?=(?:[oa]s?\s+\w|p\d{1,3}\b))", "nao quero ", value)
    catalog = [product for product in selected_catalog(items) if any(
        alias and alias in value for alias in (product["name"], *product["synonyms"],
                                               *(v["name"] for v in product["variants"])))]
    plan = interpret(value, catalog, previous=previous)
    inquiry = product_inquiry(value)
    if inquiry:
        plan = replace(plan, intent=inquiry)

    options = re.split(r"\s+ou\s+", value)
    if len(options) > 1:
        alternatives = [interpret(part, catalog) for part in options]
        mentions = sum(bool(part.items or part.ambiguous_products) for part in alternatives)
        if mentions >= 2 or (mentions and re.search(r"\b(?:nao decidi|na duvida|indecis[oa]|nao sei qual)\b", value)):
            return replace(plan, intent="choose_product", items=[], ambiguous_products=["alternativas"])

    # Asking for a merchant's kit is not consent to buy its components separately.
    if BUNDLE.search(value):
        offered_bundles = {str(row['variant_id']) for row in items if bundle_item(row)}
        if not any(str(line['variant_id']) in offered_bundles for line in plan.items):
            return replace(plan, intent="unavailable_product", items=[], ambiguous_products=[*plan.ambiguous_products, "combo solicitado"])

    clauses = re.split(r"\s+(?:e|mais|mas)\s+|[,;](?!\d)", value)
    for clause in clauses:
        if re.match(r"\s*(?:nao|n) quero\b", clause):
            continue
        models = set(re.findall(r"\bmodelo(\d+)\b", clause))
        if models and not re.search(r"\b(?:troca|devolucao|devolver|tenho|trago)\b.*\bvasilhame vazio\b", clause):
            local = interpret(clause, catalog)
            matched = {line['variant_id'] for line in local.items}
            qualified = {model for row in items if str(row['variant_id']) in matched and not cooking_gas(row)
                         for label in (row['label'], row['name'], row.get('variant_name'), *(row.get('synonyms') or ())) if label
                         for model in re.findall(r"\bmodelo(\d+)\b", catalog_text(label))}
            if not models <= qualified:
                return replace(plan, intent="unavailable_product", items=[], ambiguous_products=[*plan.ambiguous_products, clause])
        sizes = cylinder_sizes(clause)
        if not sizes or not LPG_TERMS.search(clause) or channel_catalog.ACCESSORY.search(clause):
            continue
        offered = {size for row in items if cooking_gas(row) for size in item_sizes(row)}
        if not sizes <= offered:
            return replace(plan, intent="unavailable_product", items=[], ambiguous_products=[*plan.ambiguous_products, clause])
    # An unmatched size or carbonation is not permission to substitute another SKU.
    selected = {line["variant_id"] for line in plan.items}
    for match in re.finditer(r"\b(?:agua|garrafao)(?: mineral)?(?: de)?"
                             r"(?: ((?:com|sem) gas))?(?: (\d+(?:[.,]\d+)?(?:ml|l)))?\b", value):
        wanted = [qualifier for qualifier in match.groups() if qualifier]
        if not wanted:
            continue
        labels = [catalog_text(row["name"] + " " + row["label"]) for row in items
                  if str(row["variant_id"]) in selected]
        if not any(all(re.search(r"\b" + re.escape(term) + r"\b", label) for term in wanted) for label in labels):
            return replace(plan, items=[], ambiguous_products=[*plan.ambiguous_products, match[0]])
    # When the customer specifies packaging, a generic name match alone
    # cannot authorize substituting a different size of juice, ice, etc.
    for clause in clauses:
        if re.match(r"\s*(?:nao|n) quero\b", clause):
            continue
        sizes = re.findall(r"\b\d+(?:[.,]\d+)?(?:ml|l|kg|g)\b", clause)
        if not sizes:
            continue
        local = plan if clause == value else interpret(clause, catalog, previous=previous)
        if local.items:
            ids = {line["variant_id"] for line in local.items}
            label_text = " ".join(catalog_text(row["name"] + " " + row["label"]) for row in items
                              if str(row["variant_id"]) in ids)
            cylinder_weights = {size + "kg" for row in items if str(row["variant_id"]) in ids and cooking_gas(row)
                                for size in item_sizes(row)}
            missing = [size for size in sizes if size not in cylinder_weights
                       and not re.search(r"\b" + re.escape(size) + r"\b", label_text)]
            if missing:
                return replace(plan, intent="unavailable_product", items=[], ambiguous_products=[*plan.ambiguous_products, *missing])
    return plan


def in_stock(row, now, quantity=1):
    balance = available_quantity(row, now)
    return balance is not None and 0 < quantity <= balance


def stock_problem(lines, indexed, now):
    if sum(line["quantity"] for line in lines) > 100:
        return "O limite é de 100 unidades por pedido. Informe os produtos e as novas quantidades."
    issues = []
    for line in lines:
        row = indexed.get(line["variant_id"])
        if row is None:
            issues.append("Um produto saiu do catálogo. Escreva *catálogo* para ver as opções atuais.")
            continue
        balance = available_quantity(row, now)
        label = row["label"]
        if balance is None:
            issues.append(f"Preciso que a equipe confira o estoque de *{label}*. Para pedir essa conferência, escreva *atendente*.")
        elif balance == 0:
            issues.append(f"*{label}* está esgotado no momento. Escreva *catálogo* para ver outras opções.")
        elif balance < line["quantity"]:
            unit = "unidade disponível" if balance == 1 else "unidades disponíveis"
            issues.append(f"Tenho {balance} {unit} de *{label}*. Quantas você quer pedir?")
    return "\n".join(issues)


def variant_choices(plan, items):
    groups = {p["name"]: p for p in selected_catalog(items) if p["id"].startswith("choice:")}
    result = []
    for term in plan.ambiguous_products:
        group = groups.get(term)
        if group is None:
            return []  # An explicit size or attribute wasn't found.
        result.append({"term": term, "quantity": plan.ambiguous_quantities[group["id"]],
                       "ids": [v["id"] for v in group["variants"]]})
    return result


def choice_prompt(group, indexed, now):
    lines = []
    start = group.get("offset", 0)
    for i, identity in enumerate(group["ids"][start:start + 8], start + 1):
        row = indexed.get(identity)
        if row:
            balance = available_quantity(row, now)
            status = " · estoque a confirmar" if balance is None else " · esgotado" if balance == 0 else ""
            lines.append(f"{i}. {row['label']} — {money(row['unit_price_cents'])}{status}")
    footer = "Pode responder com o número ou o nome."
    if start + 8 < len(group["ids"]):
        footer += " Para continuar a lista, escreva *mais opções*."
    term = {"agua": "água", "garrafao": "garrafão", "refrigeracao": "refrigeração"}.get(group["term"], group["term"])
    return f"Qual opção de *{term}* você prefere?\n\n" + "\n".join(lines) + "\n\n" + footer


def choose_variant(body, group, indexed):
    """Use the IDs shown previously, even if catalogue order changed."""
    value = catalog_text(body)
    number = re.fullmatch(r"(?:opcao\s+)?(\d{1,3})", value)
    if number:
        index = int(number[1]) - 1
        if 0 <= index < len(group["ids"]) and group["ids"][index] in indexed:
            return {"variant_id": group["ids"][index], "quantity": group["quantity"]}
        return None
    options = [indexed[key] for key in group["ids"] if key in indexed]
    plan = interpret_items(body, options)
    if not plan.ambiguous_products and not plan.invalid_quantity and len(plan.items) == 1:
        line = dict(plan.items[0])
        if line["quantity"] == 1 and not re.search(r"\b(?:uma?|1)\s+", value):
            line["quantity"] = group["quantity"]
        return line
    size = re.fullmatch(r"(?:(?:a|o|a de|o de|de)\s+)?(\d+(?:[.,]\d+)?(?:ml|l|kg))(?: para retirar)?", value)
    if size:
        matching = [r for r in options if re.search(r"\b" + re.escape(size[1]) + r"\b", catalog_text(r["name"] + " " + r["label"]))
                    or (size[1].endswith("kg") and cooking_gas(r) and not bundle_item(r) and size[1][:-2] in item_sizes(r))]
        if len(matching) == 1:
            return {"variant_id": str(matching[0]["variant_id"]), "quantity": group["quantity"]}
    return None


def receiving_request(state, body, shop):
    decision = receiving.preference(body)
    if decision.wanted:
        state["requested_mode"] = decision.wanted
        if shop.get("allow_" + decision.wanted):
            state["mode"] = decision.wanted
    if decision.refused:
        state["receiving_refusals"] = list(decision.refused)
    schedule = delivery_schedule.request(body, datetime.now(timezone.utc), shop.get("timezone", "America/Campo_Grande"))
    if schedule and not schedule.get("immediate"):
        state["schedule_request"] = schedule
        state["requested_mode"] = "delivery"
    method = payment(body)
    if method in shop["payment_methods"]:
        set_payment(state, body, method)


def list_products(items, now, offset=0):
    if not items:
        return "Ainda não há produtos liberados para este atendimento. " + HELP
    lines = [f"• {row['label']} — *{money(row['unit_price_cents'])}*" +
             ("" if in_stock(row, now) else " _(indisponível no momento)_") for row in items[offset:offset + 10]]
    suffix = "\nPara ver a próxima página, escreva *mais produtos*." if offset + 10 < len(items) else ""
    return "*Nosso catálogo*\n\n" + "\n".join(lines) + suffix + "\n\nQual você gostaria de pedir?"


def parse_address(body):
    try:
        return Address.model_validate(destination.parse_parts(body)).model_dump(mode="json")
    except ValidationError:
        return None


def payment(body):
    value = clean(body)
    if "pix" in value:
        return "pix"
    if "dinheiro" in value or "especie" in value:
        return "cash"
    if "debito" in value:
        return "debit_card"
    if "credito" in value:
        return "credit_card"
    return None


def set_payment(state, body, method):
    if state.get("payment_preference") != method:
        state.pop("change_for_cents", None)
    state["payment_preference"] = method
    if method == "cash":
        supplied, amount = cash_change_from_message(body)
        if supplied:
            state["change_for_cents"] = amount


def confirmation_presentation(reply, state):
    """Only a complete, freshly reviewed server summary may carry buttons.

    Text remains the canonical fallback for an older or unsupported bridge.
    The opaque ID lives in the encrypted contact-scoped conversation, not in
    the product, model prompt, or an untrusted display label.
    """
    state.pop("delivery_presentation_id", None)
    summary = state.get("summary")
    if (not isinstance(reply, str) or state.get("partial_items") or state.get("stage") != "confirm" or
            not isinstance(summary, str) or not reply.endswith(summary)):
        return None
    suffix = next((text for text in (CONFIRMATION_FALLBACK, LEGACY_CONFIRMATION_FALLBACK)
                   if reply.endswith(text)), None)
    if suffix is None:
        return None
    native_text = reply[:-len(suffix)]
    if not native_text.strip() or len(native_text.encode("utf-16-le")) // 2 > 1024:
        return None
    identity = uuid4().hex
    state["delivery_presentation_id"] = identity
    return {"version": 1, "id": identity, "action": {
        "type": "reply_buttons", "text": native_text, "buttons": [
            {"id": f"oa1_{identity}_0", "title": "Confirmar pedido"},
            {"id": f"oa1_{identity}_1", "title": "Cancelar"},
        ]}}


def confirmation_selection(state, selection_id, quoted_message_id, accepted_provider_id):
    """An exact current summary, accepted receipt and contact are required.

    The caller already resolves the last encrypted state by tenant/device/
    generation/phone. A forged label, old summary or duplicate click never
    becomes a new order.
    """
    identity = state.get("delivery_presentation_id")
    if (state.get("partial_items") or state.get("stage") != "confirm" or not isinstance(identity, str) or
            not re.fullmatch(r"[a-f0-9]{32}", identity) or not accepted_provider_id or
            quoted_message_id != accepted_provider_id):
        return None
    return {f"oa1_{identity}_0": "confirmo", f"oa1_{identity}_1": "nao"}.get(selection_id)


def receiving_modes(shop, items, state):
    return receiving.allowed_modes(shop, items, state)


def state_question(stage, state, shop, items):
    if stage == "name":
        indexed = {str(row["variant_id"]): row["label"] for row in items}
        selected = ", ".join(f"{line['quantity']} × {indexed[line['variant_id']]}" for line in state.get("items", [])
                             if line["variant_id"] in indexed)
        mode = {"pickup": " para retirada", "delivery": " para entrega"}.get(state.get("mode"), "")
        return (f"Anotei *{selected}*{mode}. " if selected else "") + "Qual é o seu nome?"
    if stage == "mode":
        return receiving.modes_question(receiving_modes(shop, items, state))
    if stage == "address":
        return destination.question(state.get("address_parts", {}))
    if stage == "exchange":
        if state.get("exchange_refused"):
            return "Você pode escolher um produto sem troca, tirar o item ou pedir ajuda de um atendente."
        return exchange.question(state.get("items", []), {str(row["variant_id"]): row for row in items})
    if stage == "payment":
        choices = [PAYMENTS[key] for key in shop["payment_methods"]]
        return "💳 Como prefere pagar?\n\n" + "\n".join("• " + choice.capitalize() for choice in choices)
    if stage == "change":
        return "Precisa de troco? 😊\n\nSe precisar, me diz para quanto. Se não, pode responder *sem troco*."
    if stage == "offer":
        return "Quer que eu prepare seu pedido?"
    return state.get("summary") or list_products(items, datetime.now(timezone.utc))


async def voice_price_reply(db, tenant, body):
    """A spoken catalog inquiry reads tenant prices without entering the order state machine."""
    shop, items = await shop_and_items(db, tenant)
    if not shop or not items:
        return "Não consigo consultar esse preço no catálogo da loja agora."
    plan = interpret_items(body, items)
    selected = {line["variant_id"] for line in plan.items}
    if plan.ambiguous_products:
        choices = variant_choices(plan, items)
        if not choices:
            return "Não encontrei essa variação no catálogo da loja. Qual tamanho ou modelo você procura?"
        selected.update(identity for group in choices for identity in group["ids"])
    matches = [row for row in items if str(row["variant_id"]) in selected]
    if not matches or len(matches) > 8:
        return "Qual tamanho ou modelo você quer consultar?"
    return "\n".join(f"• {row['label']} — *{money(row['unit_price_cents'])}* por unidade" for row in matches)


def business_hours_reply(value, shop, now):
    if not shop.get("accepting_orders", True):
        return "A loja pausou os pedidos por enquanto. Ainda não tenho uma previsão de retorno."
    from app.delivery_storefront import is_open

    local = now.astimezone(ZoneInfo(shop["timezone"]))
    tomorrow = bool(re.search(r"\bamanha\b", value))
    requested_weekday = HOUR_DAY.search(value)
    days_ahead = int(tomorrow)
    day = "Amanhã" if tomorrow else "Hoje"
    if not tomorrow and requested_weekday and not re.search(r"\bhoje\b", value):
        days_ahead = (WEEKDAYS.index(requested_weekday[1]) - local.weekday()) % 7
        day = {"terca": "Terça", "sabado": "Sábado"}.get(requested_weekday[1], requested_weekday[1].capitalize())
    date = local.date() + timedelta(days=days_ahead)
    if date.isoformat() in shop.get("closed_dates", ()):
        return f"{day} a loja está fechada." if not days_ahead else f"{day} a loja estará fechada."
    hours = shop.get("opening_hours", ())
    if not hours:
        status = "Estamos *atendendo agora*, mas " if not days_ahead and is_open(shop, now) else ""
        return status + ("não tenho horário de abertura ou fechamento cadastrado para te passar." if status else
                         "Não tenho horário de abertura ou fechamento cadastrado para te passar.")
    slots = sorted((time.fromisoformat(slot["opens"]), time.fromisoformat(slot["closes"]))
                   for slot in hours if slot["weekday"] == date.weekday())
    if not slots:
        return f"{day} a loja não tem atendimento programado."
    local_clock = local.time()
    if day == "Hoje" and re.search(r"\b(?:ate que horas|fecham?|fechamento)\b", value):
        active = next((closes for opens, closes in slots if opens <= local_clock < closes), None)
        if active and len(slots) == 1:
            return f"Hoje a loja fecha às *{active:%H:%M}*."
    periods = " e ".join(f"{opens:%H:%M} às {closes:%H:%M}" for opens, closes in slots)
    if day == "Hoje" and re.search(r"\b(?:ainda|agora|abert[oa]s?)\b", value):
        if local_clock >= slots[-1][1]:
            return f"A loja já fechou hoje. O atendimento de hoje foi das *{periods}*."
        if local_clock < slots[0][0]:
            return f"A loja ainda não abriu hoje. O atendimento começa às *{slots[0][0]:%H:%M}*."
        if is_open(shop, now):
            return f"Estamos atendendo agora. Hoje, o atendimento é das *{periods}*."
        next_open = next(opens for opens, _ in slots if opens > local_clock)
        return f"Estamos em uma pausa. O atendimento volta às *{next_open:%H:%M}*."
    return f"{day}, o atendimento é das *{periods}*."


def has_incomplete_order(state):
    return any(state.get(key) for key in (*progress.TRACKED, "paused", "on_hold",
                                         "repeat_offer", "repeat_reference", "order_case"))


def catalogue_price_reply(body, items, state, now):
    value = catalog_text(body)
    plan = interpret_items(body, items, previous=state.get("items", []))
    indexed = {str(row["variant_id"]): row for row in items}
    if plan.intent == "unavailable_product" or plan.invalid_quantity:
        return "Não encontrei essa opção com preço no catálogo. Qual tamanho ou modelo você procura?"

    matches = [indexed[line["variant_id"]] for line in plan.items if line["variant_id"] in indexed]
    if plan.ambiguous_products:
        groups = variant_choices(plan, items)
        if not groups:
            return "Não encontrei essa opção com preço no catálogo. Qual tamanho ou modelo você procura?"
        matches.extend(indexed[key] for group in groups for key in group["ids"] if key in indexed)
    if not matches:
        cart_ids = {line["variant_id"] for line in state.get("items", [])}
        reference = indexed.get(state.get("price_reference"))
        if reference is None and len(cart_ids) == 1:
            reference = indexed.get(next(iter(cart_ids)))
        size = PRICE_SIZE_REFERENCE.search(value)
        if reference and size:
            # Same merchandise family, current catalog only. A volume alone
            # must never select a different product or replace the active cart.
            name_head = catalog_text(reference["name"]).partition(" ")[0]
            family = [row for row in items if
                      (reference.get("product_id") and row.get("product_id") == reference["product_id"])
                      or (row.get("category") == reference.get("category")
                          and catalog_text(row["name"]).partition(" ")[0] == name_head)]
            matches = [row for row in family if re.search(
                r"\b" + re.escape(size[1]) + r"\b", catalog_text(row["name"] + " " + row["label"]))]
        elif reference and re.fullmatch(r"(?:qual (?:o )?preco|quanto (?:custa|fica|sai|e|ta))", value):
            matches = [reference]
    prices = {str(row["variant_id"]):row for row in matches}
    if not prices or len(prices) > 8:
        return "Qual produto e tamanho você quer consultar?"
    if len(prices) == 1:
        state["price_reference"], row = next(iter(prices.items()))
        balance = available_quantity(row, now)
        if balance is not None and balance > 0 and not has_incomplete_order(state):
            state["price_purchase_reference"] = state["price_reference"]
        availability = (" Preciso conferir o estoque." if balance is None else
                        " Está indisponível no momento." if balance == 0 else "")
        return f"{row['label']} custa *{money(row['unit_price_cents'])}* por unidade.{availability}"
    return "\n".join(f"• {row['label']} — *{money(row['unit_price_cents'])}* por unidade" +
                     ("" if in_stock(row, now) else " · indisponível") for row in prices.values())


def information_reply(body, shop, items, state, now):
    """Answer grounded FAQs without discarding a draft or accepting a sale."""
    value = clean(body)
    hours = bool(BUSINESS_HOURS.search(value))
    fee = bool(DELIVERY_FEE.search(value))
    price = product_price_question(value)
    question = hours or price or DELIVERY_QUESTION.fullmatch(value) or "?" in body or bool(re.search(
        r"\b(?:quanto\w*|qual|quais|como|onde|quando|posso|pode|voces tem|tem desconto|aceita\w*)\b", value))
    # Never reinterpret a direct order as a question merely because the
    # customer says "pode mandar".
    if not question or (re.search(r"\b(?:pode mandar|pode enviar|pode trazer)\b", value) and "?" not in body
                        and not re.search(r"\b(?:quanto|qual|onde|como|quando)\b", value)):
        return None
    answers = []
    if price:
        answers.append(catalogue_price_reply(body, items, state, now))
    if hours:
        answers.append(business_hours_reply(value, shop, now))
        if PICKUP_WORDS.search(value) and not shop.get("allow_pickup"):
            answers.append("A loja não oferece retirada no local.")
    if re.search(r"\b(?:desconto|promoc\w*|cupom|mais barato|abatimento)\b", value):
        answers.append("Sobre desconto: não tenho nenhuma condição especial cadastrada para te oferecer agora. Posso encaminhar à equipe se você quiser negociar.")
    if not hours and PICKUP_WORDS.search(value):
        if shop.get("allow_pickup"):
            reply = "Sim, você pode *retirar no local*!"
            if shop.get("pickup_details"):
                reply += "\n📍 " + shop["pickup_details"]
            else:
                reply += " O endereço de retirada ainda não está disponível aqui; posso te encaminhar à equipe."
            answers.append(reply)
        else:
            answers.append("Por enquanto, a retirada no local não está disponível.")
    delivery = bool(re.search(r"\b(?:entrega\w*|domicilio|em casa|frete|taxa)\b", value))
    duration = bool(re.search(r"\b(?:quanto tempo|demora\w*|prazo|minutos?|chega\w*)\b", value))
    free_delivery = delivery and bool(re.search(r"\b(?:gratis|gratuit\w*)\b", value))
    if (delivery and not hours) or duration or fee or free_delivery:
        if not shop.get("allow_delivery"):
            answers.append("No momento, não estamos fazendo entregas." +
                           (" Você pode retirar no local." if shop.get("allow_pickup") else ""))
        else:
            if duration:
                low, high = shop.get("estimate_min_minutes"), shop.get("estimate_max_minutes")
                if low is not None and high is not None:
                    estimate = f"{low} a {high} min" if low != high else f"{low} min"
                    answers.append(f"⏱️ Nossa previsão geral é de *{estimate}*, mas o prazo pode variar conforme o endereço.")
                else:
                    answers.append("Ainda não tenho uma previsão confirmada para a sua região. Posso consultar a entrega com o endereço.")
            if fee or free_delivery:
                answers.append("🛵 O valor da entrega depende do endereço e dos bairros atendidos. A taxa é calculada com o endereço completo na preparação do pedido.")
            if not duration and not fee and not free_delivery:
                answers.append("Fazemos entrega nas áreas atendidas pela empresa. Posso preparar seu pedido e verificar a cobertura pelo endereço.")
    if re.search(r"\b(?:endereco|localizacao|onde fica|onde voces ficam)\b", value) and not delivery and not any("📍" in a for a in answers):
        answers.append("📍 " + (shop.get("pickup_details") or "O endereço de retirada ainda não está cadastrado no atendimento. Posso encaminhar à equipe."))
    if re.search(r"\b(?:pix|cartao|credito|debito|dinheiro|pagamento|pagar|pagam)\b", value):
        methods = [PAYMENTS[k].capitalize() for k in shop.get("payment_methods", []) if k in PAYMENTS]
        answers.append("💳 *Formas de pagamento*\n" + ("\n".join("• " + method for method in methods) if methods else
                       "Ainda não tenho uma forma de pagamento cadastrada."))
        if "pix" in value and "pix" in shop.get("payment_methods", []):
            answers.append("_O Pix é conferido manualmente pela equipe._")
    if not answers:
        return None
    if hours or price:
        return "\n\n".join(answers)
    stage = state.get("stage")
    if stage == "confirm":
        answers.append("Seu pedido aguarda confirmação. Para conferir os itens, escreva *ver resumo*.")
    elif stage and stage != "offer":
        answers.append(state_question(stage, state, shop, items))
    elif stage == "offer":
        answers.append("Quer que eu continue com o seu pedido?")
    return "\n\n".join(answers)


def revised_items(body, items, state, now):
    """Compatibility view of the draft editor for existing consumers."""
    edit = cart_edits.edit_items(body, items, state)
    if edit is None:
        return None
    if edit.lines is None:
        return "ambiguous"
    indexed = {str(row["variant_id"]): row for row in items}
    return "unavailable" if stock_problem(edit.lines, indexed, now) else edit.lines


def updated_payment_options(state, shop, items):
    method = state.get("payment_preference")
    if not method or method in shop["payment_methods"]:
        return None
    draft = cart_edits.without_offer(state)
    draft.pop("payment_preference", None)
    draft.pop("change_for_cents", None)
    draft["stage"] = "payment"
    return "A loja atualizou as formas de pagamento. " + state_question("payment", draft, shop, items), draft


async def next_step(db, tenant, shop, items, state, phone):
    from app import delivery_storefront as store
    chosen = {str(row["variant_id"]):row for row in items}
    if state.get("split_order"):
        waiting = split_orders.pending_question(state)
        if waiting:
            return waiting, state
        if not split_orders.unit_matches(state, state.get("items", [])):
            return split_orders.retry(state, "A divisão precisa de uma unidade do item escolhido em cada pedido.")
        if state["items"][0]["variant_id"] not in chosen:
            return split_orders.retry(state, "O item separado saiu do catálogo.")
    if not state.get("items"):
        return list_products(items, datetime.now(timezone.utc)), cart_edits.cleared(state)
    if any(line["variant_id"] not in chosen for line in state["items"]):
        return cart_edits.catalog_changed(state, chosen, datetime.now(timezone.utc))
    problem = stock_problem(state["items"], chosen, datetime.now(timezone.utc))
    if problem:
        if state.get("split_order"):
            return split_orders.retry(state, problem)
        available_draft = {**cart_edits.without_offer(state), "stage": "offer"}
        return problem + " Informe os produtos e as quantidades para continuar.", available_draft
    modes = receiving_modes(shop, items, state)
    requested = state.pop("requested_mode", None) or state.get("mode")
    refused = state.pop("receiving_refusals", [])
    if not modes or requested and requested not in modes or refused and not requested:
        return receiving.blocked(state, modes, requested, refused)
    if state.get("schedule_request") and not state.get("scheduled_at"):
        message, state = await delivery_schedule.select(db, tenant, shop, state, state["schedule_request"], datetime.now(timezone.utc))
        if message:
            return message, state
    if not state.get("customer_name"):
        customer = await customer_for_phone(db,tenant,phone)
        if customer is not None and (not customer["active"] or customer["deleted_at"] is not None):
            return "Seu cadastro precisa de uma revisão pela equipe antes de um novo pedido. " + HELP, {}
        name = customer["name"] if customer else await previous_verified_name(db,tenant,phone)
        if name:
            state["customer_name"] = name
        else:
            state["stage"] = "name"
            return state_question("name",state,shop,items),state
    if not state.get("mode"):
        state["stage"] = "mode"
        return state_question("mode",state,shop,items),state
    if state["mode"] == "delivery" and not state.get("address"):
        return await destination.prompt(db, tenant, phone, state)
    needed = exchange.required(state["items"], chosen)
    if needed and not (state.get("accept_exchange") and exchange.covered(needed, state.get("exchange_accepted", {}))):
        state["stage"] = "exchange"
        state.pop("accept_exchange", None)
        if state.get("exchange_refused"):
            return exchange.respond("", state, items, datetime.now(timezone.utc))
        return state_question("exchange",state,shop,items),state
    if not needed:
        for key in ("accept_exchange", "exchange_accepted", "exchange_refused", "exchange_options"):
            state.pop(key, None)
    if refreshed_payment := updated_payment_options(state, shop, items):
        return refreshed_payment
    if not state.get("payment_preference"):
        state["stage"] = "payment"
        return state_question("payment",state,shop,items),state
    if state["payment_preference"] == "cash" and "change_for_cents" not in state:
        state["stage"] = "change"
        return state_question("change",state,shop,items),state
    if state.get("stage") == "capacity_wait" and await store.checkout_at_capacity(db, tenant, shop):
        return "Ainda estamos sem vaga para registrar o pedido. Guardei seu carrinho para você rever mais tarde.", state
    try:
        draft = store.CheckoutDraft.model_validate({key:state[key] for key in store.CheckoutDraft.model_fields if key in state})
        estimate, _, logistics = await store.prepare_checkout(db,tenant,shop,draft,source="whatsapp")
    except (HTTPException, ValidationError) as error:
        if isinstance(error, HTTPException) and (recovered := destination.coverage_error(error, state)):
            return recovered
        return cart_edits.quote_issue(error, state, shop)
    expires = int(datetime.now(timezone.utc).timestamp())+600
    signature = store.quote_signature(tenant,shop,draft,estimate,logistics["policy_revision"],expires,source="whatsapp")
    proposal = store.Checkout(**draft.model_dump(), customer_name=state["customer_name"],customer_phone=phone,
                              confirmed=True, quote=f"{expires}.{signature}", idempotency_key=str(uuid4()))
    lines = [f"• {line['quantity']} × {line['product_name']} — {money(line['total_cents'])}" for line in estimate["items"]]
    address = draft.address
    destination_text = (f"{address.street}, {address.number or 's/n'}, {address.neighborhood}, {address.city}/{address.state}" +
                   (f" — {address.complement}" if address.complement else "")) if address else (shop.get("pickup_details") or "Retirada no estabelecimento")
    delivery_fee = f"\nTaxa de entrega: {money(estimate['delivery_fee_cents'])}" if address else ""
    summary = ("📝 *Seu pedido*\n\n" + "\n".join(lines) +
               f"\n\n👤 *Nome:* {state['customer_name']}" +
               f"\n\n📍 *{'Entrega' if address else 'Retirada'}:* {destination_text}{delivery_fee}"
               f"\n\n💰 *Total: {money(estimate['total_cents'])}*\nPagamento: {PAYMENTS[draft.payment_preference]}")
    if state.get("split_order"):
        summary = f"Pedido {state['split_order']['leg']} de 2\n" + summary
    if draft.scheduled_at:
        summary += "\nEntrega agendada para " + delivery_schedule.label(draft.scheduled_at.isoformat(), shop["timezone"])
    if estimate.get("eta_minutes") is not None:
        summary += f"\nPrevisão estimada: {estimate['eta_minutes']} min."
    if draft.accept_exchange:
        summary += "\nCom devolução dos vasilhames vazios."
    if draft.change_for_cents is not None:
        summary += "\nValor entregue em dinheiro: "+money(draft.change_for_cents)
        summary += "\nTroco previsto: "+money(draft.change_for_cents-estimate["total_cents"])
    summary += "\n\nEstá tudo certo com o pedido?" + CONFIRMATION_FALLBACK
    state.update(stage="confirm",proposal=proposal.model_dump(mode="json"),summary=summary)
    return summary,state


def channel_limit(body):
    if LPG_TERMS.search(clean(body)):
        return "Não encontrei esse tipo de botijão entre os produtos disponíveis desta loja."
    return "Esse tipo de produto não está disponível para venda pelo WhatsApp."


def partial_question(lines, indexed):
    names = ", ".join(f"{line['quantity']} × {indexed[line['variant_id']]['label']}" for line in lines)
    return f"Quer continuar só com *{names}*? Responda *sim* ou *não*."


def partial_offer(message, plan, items, state, now):
    pending = {k: v for k, v in state.items() if k != "partial_items"}
    if plan.ambiguous_products and not plan.invalid_quantity and not pending.get("stage") and not pending.get("items"):
        groups = variant_choices(plan, items)
        if groups:
            indexed = {str(row["variant_id"]): row for row in items}
            choices = {"groups": groups, "selected": plan.items, "intent": plan.intent, "partial": True}
            return message + "\n\n" + choice_prompt(groups[0], indexed, now), {**pending, "choices": choices}
    if not plan.items or plan.invalid_quantity or plan.ambiguous_products:
        return message + "\n\n" + list_products(items, now), pending
    indexed = {str(row["variant_id"]): row for row in items}
    desired = {line["variant_id"]: dict(line) for line in pending.get("items", [])}
    for line in plan.items:
        desired[line["variant_id"]] = dict(line)
    lines = list(desired.values())
    if not available_lines(lines, indexed, now):
        return message + "\n\n" + stock_problem(lines, indexed, now), pending
    return message + "\n\n" + partial_question(lines, indexed), {**pending, "partial_items": lines}


def restricted_request(body, items, state, now, *, allow_cooking_gas=False):
    # Interpret only unrestricted clauses. Phrases like "água sanitária" must
    # never create an order for drinking water through a partial name match.
    message = channel_limit(body)
    clauses = re.split(r"\s+(?:e|mais)\s+|\s*[,+;]\s*", body, flags=re.IGNORECASE)
    allowed = [clause for clause in clauses
               if not channel_catalog.restricted(clause, allow_cooking_gas=allow_cooking_gas)]
    pending = {k: v for k, v in state.items() if k != "partial_items"}
    if not allowed:
        return message + (" O seu pedido anterior continua em aberto." if pending.get("items") else ""), pending
    plan = interpret_items(" e ".join(allowed), items)
    return partial_offer(message, plan, items, pending, now)


def available_lines(lines, indexed, now):
    return sum(line["quantity"] for line in lines) <= 100 and all(
        line["variant_id"] in indexed and in_stock(indexed[line["variant_id"]], now, line["quantity"])
        for line in lines)


async def resolve_partial(db, tenant, phone, body, state, shop, items, now):
    indexed = {str(row["variant_id"]): row for row in items}
    lines = state["partial_items"]
    original = {k: v for k, v in state.items() if k != "partial_items"}
    if clean(body) in {"nao", "nao quero", "negativo", "deixa", "cancelar", "desistir"}:
        if original.get("items"):
            reply, restored = await next_step(db, tenant, shop, items, original, phone)
            return "Mantive o pedido anterior.\n\n" + reply, restored
        return "Tudo bem. Nenhum pedido foi registrado.", original
    if not available_lines(lines, indexed, now):
        return "A disponibilidade mudou. Confira os produtos antes de continuar.\n\n" + list_products(items, now), original
    if not affirmative(body):
        return partial_question(lines, indexed), state
    from app.delivery_storefront import is_open
    if not is_open(shop, now):
        return shop.get("closed_message") or "Estamos fora do horário de atendimento.", state
    draft = {k: v for k, v in original.items() if k not in
             {"proposal", "summary", "stage", "change_for_cents", "accept_exchange", "delivery_presentation_id"}}
    draft["items"] = lines
    return await next_step(db, tenant, shop, items, draft, phone)


async def resume_review(db, tenant, phone, shop, items, state):
    """Re-read the merchant's current catalogue before reviving a saved draft."""
    indexed = {str(row["variant_id"]): row for row in items}
    now = datetime.now(timezone.utc)
    choices = state.get("choices", {}).get("groups", [])
    if choices:
        if all(key in indexed for group in choices for key in group["ids"]):
            return choice_prompt(choices[0], indexed, now), state
        return "As opções desse produto mudaram. Qual item você gostaria de pedir?", {}
    if state.get("quantity_for"):
        needed = state["quantity_for"]["items"]
        issue = stock_problem(needed, indexed, now)
        if issue:
            return issue, state
        state = {**state, "items": needed}
        state.pop("quantity_for")
    if state.get("partial_items"):
        lines = state["partial_items"]
        if available_lines(lines, indexed, now):
            return partial_question(lines, indexed), state
        return "A disponibilidade mudou. Quais itens você quer manter?", {}
    if state.get("items"):
        return await next_step(db, tenant, shop, items, state, phone)
    return "Podemos continuar. O que você precisa?", state


async def answer(db, tenant, phone, body, state, summary_delivered):
    before = progress.milestone(state)
    attempts = state.get("question_attempts", 0)
    reply, updated = await _answer(db, tenant, phone, body, dict(state), summary_delivered)
    if state.get("split_order") and state.get("last_order") and not updated.get("last_order"):
        updated = {**updated, "last_order": state["last_order"]}
    return progress.observe(before, attempts, reply, updated)


async def _answer(db, tenant, phone, body, state, summary_delivered):
    from app import delivery_storefront as store
    value = clean(body)
    price_purchase_reference = state.pop("price_purchase_reference", None)
    # Emergency assistance takes precedence over every order stage.
    if emergency(body):
        return ("⚠️ *Sua segurança vem primeiro.*\n\n"
                "Afaste-se da área de risco e mantenha outras pessoas afastadas. "
                "Não acenda chamas nem acione interruptores ou aparelhos elétricos na área afetada.\n\n"
                "Em caso de emergência, ligue *193 (Corpo de Bombeiros)* a partir de um local seguro. "
                "Não tente reparar o equipamento.\n\n"
                "Interrompi o atendimento automático."),customer_requests.pause(state, "safety")
    if state.get("paused"):
        if state.get("central_handoff") or not customer_requests.requested_resume(body):
            return None,state
        state = customer_requests.resume(state)
        if state.get("items") or state.get("choices") or state.get("quantity_for"):
            shop, items = await shop_and_items(db, tenant)
            if shop and store.is_open(shop, datetime.now(timezone.utc)):
                return await resume_review(db, tenant, phone, shop, items, state)
            return "A loja está fora do horário de atendimento. Podemos rever o pedido quando ela abrir.", state
    interrupted = customer_requests.interrupt(body, state)
    if interrupted is not None:
        return interrupted
    if state.get("on_hold"):
        state = customer_requests.resume(state)
        if customer_requests.words(body) in customer_requests.CONTINUE_WORDS or affirmative(body):
            shop, items = await shop_and_items(db, tenant)
            if shop and store.is_open(shop, datetime.now(timezone.utc)):
                return await resume_review(db, tenant, phone, shop, items, state)
            return "A loja está fora do horário de atendimento. Podemos rever o pedido quando ela abrir.", state
    shop, items = await shop_and_items(db,tenant,lock=state.get("stage")=="confirm")
    now = datetime.now(timezone.utc)
    stage = state.get("stage")
    if shop and (BUSINESS_HOURS.search(value) or product_price_question(value)):
        if channel_catalog.restricted(body, allow_cooking_gas=any(cooking_gas(row) for row in items)):
            return channel_limit(body), state
        info = information_reply(body, shop, items, state, now)
        if info:
            state.pop("repeat_offer", None)
            state.pop("repeat_reference", None)
            if stage == "confirm":
                state["_preserve_delivery_review"] = True
            return info, state
    if state.get("price_reference") and re.fullmatch(
            r"(?:(?:ta bom|beleza|certo|tranquilo|valeu)[, ]+)?(?:so queria saber(?: mesmo)?|so (?:estou|to) pesquisando)", value):
        return "Tranquilo! Qualquer coisa, é só chamar.", state
    if shop and items and store.is_open(shop, now) and (state.get("split_order") or state.get("address_split")
                                                       or destination.SPLIT.search(value)):
        split_result = await split_orders.respond(db, tenant, phone, body, state, shop, receiving_modes(shop, items, state))
        if split_result is not None:
            message, draft = split_result
            if message is not None:
                return message, draft
            return await next_step(db, tenant, shop, items, draft, phone)
    # Resolve the question we actually asked before generic cart corrections
    # interpret "na verdade, pra cinquenta" as a change of product quantity.
    if (stage == "change" and state.get("payment_preference") == "cash" and shop and items
            and "cash" in shop["payment_methods"] and store.is_open(shop, now)):
        try:
            tender = change(body)
        except ValueError:
            pass  # A different intent (cancel, swap products or payment method) may still match.
        else:
            state["change_for_cents"] = tender
            return await next_step(db, tenant, shop, items, state, phone)
    edit_result = await cart_edits.handle(db, tenant, phone, body, state, shop, items, now)
    if edit_result is not None:
        return edit_result
    repeat_result = await repeat_orders.respond(db, tenant, phone, body, state, shop, items, now)
    if repeat_result is not None:
        return repeat_result
    state.pop("repeat_offer", None)
    state.pop("repeat_reference", None)
    if shop and items and store.is_open(shop, now):
        payment_body, accompanying_detail = customer_requests.payment_with_detail(body, stage)
        amendment = customer_requests.payment_edit(payment_body, state, shop.get("payment_methods", []), cash_change_from_message)
        if amendment is not None:
            question, draft = amendment
            if question:
                return question, draft
            if accompanying_detail:
                return await _answer(db, tenant, phone, accompanying_detail, draft, False)
            return await next_step(db, tenant, shop, items, draft, phone)
    if not shop or not items:
        if channel_catalog.restricted(body):
            return channel_limit(body), state
        return "Ainda não tenho o catálogo disponível por aqui. " + HELP, state
    has_cooking_gas = any(cooking_gas(row) for row in items)
    if (channel_catalog.restricted(body, allow_cooking_gas=has_cooking_gas)
            and not (stage == "address" and destination.parse_parts(body, state.get("address_parts"), pending=True))):
        return restricted_request(body, items, state, now, allow_cooking_gas=has_cooking_gas)
    if value in {"menu", "catalogo", "ver catalogo", "ver produtos", "quais produtos", "quais produtos voces tem",
                 "quais produtos voces vendem", "o que voces vendem", "lista de produtos", "quais as opcoes"}:
        return list_products(items, now), {**state, "catalog_offset": 0}
    if value in {"mais produtos", "proxima pagina", "ver mais produtos"}:
        offset = int(state.get("catalog_offset", -10)) + 10
        if offset >= len(items):
            return "Você chegou ao fim do catálogo. Escreva *catálogo* para voltar ao início.", state
        return list_products(items, now, offset), {**state, "catalog_offset": offset}
    if state.get("partial_items"):
        return await resolve_partial(db, tenant, phone, body, state, shop, items, now)
    if store.is_open(shop, now):
        scheduling = await delivery_schedule.respond(db, tenant, body, state, shop, items, now,
                                                     receiving_modes(shop, items, state))
        if scheduling is not None:
            message, draft = scheduling
            if message is not None:
                return message, draft
            return await next_step(db, tenant, shop, items, draft, phone)
    if store.is_open(shop, now):
        address_response = await destination.respond(db, tenant, phone, body, state)
        if address_response is not None:
            address_reply, draft = address_response
            if address_reply is not None:
                return address_reply, draft
            return await next_step(db, tenant, shop, items, draft, phone)
    info = information_reply(body, shop, items, state, now)
    if not store.is_open(shop, now):
        closed = shop.get("closed_message") or "No momento estamos fora do horário de atendimento."
        if stage == "confirm" and order_confirmation(body):
            draft = cart_edits.without_offer(state)
            draft["stage"] = "offer"
            return closed + " Este pedido não foi registrado. Quando reabrirmos, posso conferir os itens e o preço de novo.", draft
        if order_confirmation(body) and re.search(r"\b(?:confirm\w*|pode fechar)\b", value) and not state.get("last_order"):
            return closed + " Nenhum novo pedido foi registrado. Quando a loja reabrir, posso te ajudar a continuar.", state
        return (info + "\n\n" if info else "") + closed + "\n\n" + HELP,state
    resolution = receiving.resolve(body, state, shop, items)
    if resolution is not None:
        response, draft = resolution
        if response is not None or draft.get("stage") == "receiving_blocked" and not draft.get("mode"):
            return response, draft
        return await next_step(db, tenant, shop, items, draft, phone)
    if stage == "receiving_blocked" and not info:
        options = receiving_modes(shop, items, state)
        prior = state.get("receiving_block") or {}
        wanted = prior.get("wanted")
        if wanted and wanted in options:
            # Availability changed while the cart was open. Ask for fresh consent.
            fresh = receiving.clear_quote(state)
            fresh.pop("receiving_block", None)
            fresh["stage"] = "mode"
            return "Agora existe outra opção para esse pedido. " + receiving.modes_question(options), fresh
        return receiving.blocked(state, options, wanted, prior.get("refused", ()))
    if info:
        # A direct purchase can include delivery and payment phrases. The FAQ
        # must not consume that request while no checkout step is pending.
        statement = re.search(
            r"(?:^|[.!?,]\s*)(?:eu )?(?:quero (?!saber\b)|vou levar\b|gostaria de pedir\b|"
            r"queria pedir\b|manda\b|pode separar\b)", value
        )
        if stage or not statement or interpret_items(body, items).intent != "order":
            if stage == "confirm":
                state["_preserve_delivery_review"] = True
            return info, state
    if re.search(r"\bou\b", value) and interpret_items(body, items).intent == "choose_product":
        draft = cart_edits.without_offer(state)
        draft['stage'] = 'product_alternative'
        return "Qual dessas opções você prefere? Pode me dizer o produto e a quantidade quando decidir.", draft
    if stage == "name" and re.match(r"^(?:(?:sim|ok)[, ]+)?(?:eu )?(?:quero|queria|gostaria|preciso|vou levar|pode mandar)\b", value):
        # A customer can repeat or correct their order while we ask for a name.
        # Product requests must never be written into the customer's identity.
        state, stage = {}, None
    if not stage and (value in {"retomar atendimento","voltar atendimento","voltar ao bot"} or
                      re.fullmatch(r"(?:oi+|oie+|ola+|opa+|e ?a[iê]+|eae|boa|bom dia|boa tarde|boa noite)(?:[,! ]+(?:tudo bem|td bem|tudo bom|beleza))?", value)):
        return (f"Oi! Tudo bem? 😊\n\nSou a atendente virtual da *{shop['title']}*. "
                "Posso consultar os produtos, os preços e preparar seu pedido.\n\n"
                "Me conta o que você precisa!"),{}
    if stage=="confirm":
        corrected_name = re.fullmatch(r"(?:meu nome (?:é|e)|me chamo|pode me chamar de)\s+([^?\n\r]{2,120})", body.strip(), re.IGNORECASE)
        if corrected_name and any(c.isalpha() for c in corrected_name.group(1)) and not re.search(r"\d", corrected_name.group(1)):
            # The current order can name a different recipient on a shared
            # number. The permanent CRM identity is not silently overwritten.
            state["customer_name"] = " ".join(corrected_name.group(1).split())
            state.pop("proposal", None)
            state.pop("summary", None)
            return await next_step(db,tenant,shop,items,state,phone)
        if value in {"nao","não","cancelar","desistir","nao confirmo"}:
            return "Tudo bem! 😊 Cancelei o resumo. Nenhum pedido novo foi registrado.",{}
        if value in {"ver resumo","rever resumo","como ficou","mostra de novo"}:
            return state["summary"],state
        if order_confirmation(body):
            if refreshed_payment := updated_payment_options(state, shop, items):
                return refreshed_payment
            if not summary_delivered:
                return state["summary"],state
            proposal = store.Checkout.model_validate(state["proposal"])
            if state.get("split_order") and (not split_orders.unit_matches(state, state.get("items", [])) or
                                             not split_orders.unit_matches(state, state["proposal"]["items"])):
                return split_orders.retry(state, "A divisão de itens mudou. Precisamos rever o pedido.")
            if proposal.customer_phone != phone:
                return "Não foi possível verificar o pedido. "+HELP,{}
            # The same persisted proposal key makes replay safe even if the
            # runtime committed before the device acknowledgement was stored.
            try:
                async with db.begin_nested():
                    result = await store.save_checkout(db,tenant,shop,proposal,source="whatsapp")
            except store.CheckoutAtCapacity:
                draft = cart_edits.without_offer(state)
                draft["stage"] = "capacity_wait"
                return ("A loja chegou ao limite de pedidos em andamento. Guardei seu carrinho. "
                        "Para consultar a disponibilidade depois, escreva *rever resumo*."), draft
            except (HTTPException, ValidationError) as error:
                if isinstance(error, HTTPException) and (recovered := destination.coverage_error(error, state)):
                    return recovered
                if state.get("split_order"):
                    return split_orders.retry(state, "As condições deste pedido mudaram. Nenhum novo pedido foi registrado.")
                if isinstance(error, HTTPException) and error.status_code == 409:
                    # A fresh signed review requires another customer confirmation.
                    # Re-read the catalogue after a concurrent change; never retry the purchase here.
                    refreshed = cart_edits.without_offer(state)
                    shop, items = await shop_and_items(db, tenant, lock=True)
                    if shop and items and store.is_open(shop, now):
                        review, refreshed = await next_step(db, tenant, shop, items, refreshed, phone)
                        return "O resumo mudou ou expirou. Nenhum novo pedido foi confirmado.\n\n" + review, refreshed
                return cart_edits.quote_issue(error, state, shop)
            reply = (f"✅ *Pedido {result['order_code']} registrado!*\n\n"
                     f"Total: *{money(result['total_cents'])}*\n\nObrigada! 😊")
            if proposal.payment_preference=="pix":
                reply += customer_requests.checkout_pix_details(result)
            if shop["enabled"] and store.configured_public(tenant,shop["niche"]):
                from app.public_origins import canonical_public_origin
                # The public store accepts a private tracking code; do not
                # reveal another customer's address or order history.
                reply += f"\nAcompanhe em {canonical_public_origin()}/loja/{shop['slug']}. Código: {result['tracking_code']}"
            return split_orders.receipt(state, reply, result["order_code"])
        return "Ainda não confirmei o pedido. Se quiser mudar algo, pode me dizer.\n\n"+state["summary"],state
    if stage=="name":
        name = " ".join(body.split())
        name = re.sub(r"^(?:meu nome (?:é|e)|me chamo|pode me chamar de|sou)\s+", "", name, flags=re.IGNORECASE)
        if "?" in name or not 2<=len(name)<=120 or not any(c.isalpha() for c in name) or re.search(r"\d",name):
            return progress.clarify("Como posso chamar você neste pedido?", state)
        state["customer_name"]=name
    elif stage=="mode":
        return progress.clarify(receiving.modes_question(receiving_modes(shop, items, state)), state)
    elif stage=="address":
        return progress.clarify(destination.question(state.get("address_parts", {})), state)
    elif stage=="exchange":
        message, state = exchange.respond(body, state, items, now)
        if message is not None or state.get("exchange_refused"):
            return message, state
    elif stage=="payment":
        method=payment(body)
        if method not in shop["payment_methods"]:
            return progress.clarify(state_question("payment", state, shop, items), state)
        set_payment(state, body, method)
    elif stage=="change":
        if refreshed_payment := updated_payment_options(state, shop, items):
            return refreshed_payment
        return progress.clarify("Qual é o valor que você vai entregar em dinheiro? Pode dizer o valor da nota ou “sem troco”.", state)
    elif stage=="offer" and (affirmative(body) or value in {"ver resumo", "rever resumo", "refazer resumo"}):
        pass
    elif stage == "capacity_wait" and (affirmative(body) or value in {
            "confirmo", "rever resumo", "ver resumo", "refazer resumo", "revisar", "tentar de novo",
            "tentar novamente", "tenta de novo", "ja tem vaga", "tem vaga agora", "tem vaga"}):
        return await next_step(db, tenant, shop, items, state, phone)
    else:
        indexed = {str(row["variant_id"]): row for row in items}
        plan = interpret_items(body, items)
        contextual_purchase = False
        if (not plan.relevant and not plan.items and not plan.ambiguous_products and not plan.invalid_quantity
                and isinstance(price_purchase_reference, str) and price_purchase_reference in indexed
                and not has_incomplete_order(state) and "?" not in body):
            explicit = re.fullmatch(r"(?:quero|vou querer|vou levar|pode separar)\s+(.+?)(?:\s+unidades?)?", value)
            if explicit:
                raw = explicit[1]
                amount = int(raw) if re.fullmatch(r"\d{1,3}", raw) else QUANTITY_PHRASES.get(raw)
                if amount and 1 <= amount <= 100:
                    plan = CommercePlan(intent="order", items=[{"variant_id": price_purchase_reference, "quantity": amount}])
                    contextual_purchase = True
        pending_quantity = state.get("quantity_for")
        if pending_quantity:
            supplied = re.fullmatch(r"(?:quero |entao |so )?(.+?)(?: unidades?)?", value)
            raw = supplied[1] if supplied else ""
            amount = int(raw) if re.fullmatch(r"\d{1,3}", raw) else QUANTITY_PHRASES.get(raw)
            if amount and 1 <= amount <= 100:
                lines = [{**line, "quantity": amount} if line["variant_id"] == pending_quantity["id"] else line
                         for line in pending_quantity["items"]]
                plan = CommercePlan(intent=pending_quantity["intent"], items=lines)
            else:
                pending_quantity = None
        pending = state.get("choices")
        if pending:
            group, *remaining = pending["groups"]
            if value in {"mais opcoes", "outras opcoes"} and group.get("offset", 0) + 8 < len(group["ids"]):
                group = {**group, "offset": group.get("offset", 0) + 8}
                return choice_prompt(group, indexed, now), {**state, "choices": {**pending, "groups": [group, *remaining]}}
            # A fully specified new multi-item message replaces the pending request.
            if not plan.invalid_quantity and not plan.ambiguous_products and (
                    len(plan.items) > 1 or any(line["variant_id"] not in group["ids"] for line in plan.items)):
                state = {}
            else:
                picked = choose_variant(body, group, indexed)
                if picked is None:
                    return progress.clarify(choice_prompt(group, indexed, now), state)
                selected = [dict(line) for line in pending["selected"]]
                existing = next((line for line in selected if line["variant_id"] == picked["variant_id"]), None)
                if existing:
                    existing["quantity"] += picked["quantity"]
                else:
                    selected.append(picked)
                state = {**state}
                receiving_request(state, body, shop)
                if remaining:
                    state["choices"] = {**pending, "groups": remaining, "selected": selected}
                    return choice_prompt(remaining[0], indexed, now), state
                state.pop("choices")
                plan = CommercePlan(intent=pending["intent"], items=selected)
                if pending.get("partial"):
                    return partial_offer("Separei a parte disponível pelo WhatsApp.", plan, items, state, now)
        if plan.invalid_quantity:
            return "Quantas unidades de cada produto você gostaria de pedir?", {}
        if plan.intent == "unavailable_product":
            return missing_product_reply(body), cart_edits.without_offer(state)
        clauses = re.split(r"\s+(?:e|mais)\s+(?=(?:\d+|um|uma|duas|dois|três|tres)\b)", body, flags=re.IGNORECASE)
        if not contextual_purchase and len(clauses) > 1:
            parts = [interpret_items(clause, items) for clause in clauses]
            if any(not (part.items or part.ambiguous_products) for part in parts):
                return partial_offer("Não encontrei todos os produtos que você pediu.", plan, items, state, now)
        if plan.ambiguous_products:
            groups = variant_choices(plan, items)
            if groups:
                state = {"choices": {"groups": groups, "selected": plan.items, "intent": plan.intent}}
                receiving_request(state, body, shop)
                return choice_prompt(groups[0], indexed, now), state
            return "Não encontrei essa variação. " + list_products(items, now), {}
        if not plan.items:
            # A second tap can arrive as a distinct provider message after checkout.
            # The durable original receipt remains eligible for delivery independently.
            if (state.get("last_order") and not any(state.get(key) for key in
                    ("stage", "items", "choices", "quantity_for", "partial_items", "order_case", "split_order"))
                    and value in {"confirmo", "confirmar", "pode confirmar", "confirmo o pedido"}
                    and "?" not in body):
                code = state["last_order"]
                if state.get("last_confirmation_acknowledged") == code:
                    return None, state
                return (f"Seu pedido *{code}* já está registrado. Para consultar o andamento, escreva *meu pedido*.",
                        {**state, "last_confirmation_acknowledged": code})
            if re.search(r"\b(?:de sempre|da outra vez|que nem (?:da outra vez|ontem)|igual (?:ao|o) (?:ultimo|de ontem))\b", value):
                return "Qual produto e quantidade você quer repetir desta vez? Depois confirmamos o destino.", state
            return "Me diz qual produto ou tamanho você procura. Se preferir ver as opções, escreva *catálogo*.", state
        if plan.intent in {"decline","cancel"}:
            return "Certo. Nenhum pedido foi registrado.",{}
        hints = {key: state[key] for key in ("mode", "requested_mode", "receiving_refusals", "payment_preference", "change_for_cents", "schedule_request") if key in state} if pending or pending_quantity else {}
        if stage in {"catalog_changed", "product_alternative"} and plan.intent not in {"price", "stock", "catalog"}:
            hints = {key: state[key] for key in ("customer_name", "mode", "address", "payment_preference", "change_for_cents", "last_order") if key in state}
        receiving_request(hints, body, shop)
        problem = stock_problem(plan.items, indexed, now)
        if problem:
            if plan.intent == "price":
                prices = [f"{indexed[line['variant_id']]['label']} — {money(indexed[line['variant_id']]['unit_price_cents'])}"
                          for line in plan.items if line["variant_id"] in indexed]
                problem = "\n".join(prices) + "\n\n" + problem
            short = [line for line in plan.items if line["variant_id"] in indexed and
                     0 < (available_quantity(indexed[line["variant_id"]], now) or 0) < line["quantity"]]
            if len(short) == 1 and sum(line["quantity"] for line in plan.items) <= 100:
                hints["quantity_for"] = {"id": short[0]["variant_id"], "items": plan.items, "intent": plan.intent}
                return problem, hints
            return problem, {}
        state = {**hints, "items": plan.items}
        if plan.intent == "stock":
            state["stage"] = "offer"
            names = ", ".join(indexed[line["variant_id"]]["label"] for line in plan.items)
            return f"Temos {names} disponível. Quer que eu separe para você?", state
        if plan.intent in {"price","catalog"}:
            state["stage"]="offer"
            return ("\n".join(f"• {indexed[line['variant_id']]['label']} — *{money(indexed[line['variant_id']]['unit_price_cents'])}* por unidade" for line in plan.items)
                    +"\n\nQuer que eu prepare seu pedido? 😊"),state
    return await next_step(db,tenant,shop,items,state,phone)


async def record_event(db, device, payload, *, recognized_voice=False, voice_source_id=None):
    from app import delivery_inbound_media as inbound
    started = monotonic()
    media=getattr(payload,"delivery_media",None)
    if payload.kind=="audio" and media is None:
        media=inbound.DeliveryMedia(type="audio")  # Older bridge with a real voice note.
    if (not enabled(device) or payload.kind not in {"text","audio"} or payload.origin!="contact" or not payload.message_id
            or not (payload.text or payload.selection_id or media or payload.delivery_text_overflow)):
        return {"effects":[],"duplicate":False}
    try:
        phone=normalize_phone("+"+payload.phone)
    except ValueError:
        return {"effects":[],"duplicate":False}
    params={"t":device["tenant_id"],"d":device["id"],"g":device["generation"],"phone":payload.phone}
    if await db.scalar(text("""SELECT COALESCE((SELECT revoked FROM subscription_campaign_permissions
        WHERE tenant_id=:t AND phone=:phone),false)"""),params):
        return {"effects":[],"duplicate":False,"ignored":"contact_optout"}
    from app import delivery_conversation_events as events
    params.update(event=events.storage_key(device["generation"], payload.phone, payload.event_id),
                  legacy_event=payload.event_id, message=payload.message_id)
    if await events.already_recorded(db, params):
        return {"effects":[],"duplicate":True}
    last=(await db.execute(text("""SELECT id,payload,occurred_at FROM subscription_device_events
        WHERE tenant_id=:t AND device_id=:d AND generation=:g AND payload->>'phone'=:phone
          AND payload->>'delivery'='true' ORDER BY received_at DESC,id DESC LIMIT 1"""),params)).mappings().one_or_none()
    state: dict = {}
    delivered=False
    accepted_provider_id=None
    review_delivered=False
    summary_event = None
    summary_reference = "delivery_accepted_summary_event"
    if last:
        if events.out_of_order(payload, last):
            from app import delivery_late_messages
            return await delivery_late_messages.receive(db, device, params, phone, payload, last)
        old=last["payload"]
        if old.get("delivery_paused") is True:
            state = {"paused": True}
            if old.get("delivery_central_handoff"):
                state["central_handoff"] = True
        if old.get("settings_revision")==device["revision"] and old.get("delivery_state"):
            try:
                decoded=channels._cipher().decrypt(old["delivery_state"].encode(),ttl=STATE_TTL)
                state=json.loads(decoded)
            except (InvalidToken,ValueError,TypeError):
                pass
        remembered = state.pop(summary_reference, None)
        if state.get("stage") == "confirm" and state.get("proposal") and not state.get("partial_items"):
            if old.get("delivery_summary") is True:
                summary_event = last["id"]
            elif isinstance(remembered, str) and re.fullmatch(r"[a-f0-9]{32}", remembered):
                summary_event = UUID(hex=remembered)
        audio_event = last["id"] if old.get("delivery_audio_review") is True else None
        if summary_event is not None or audio_event is not None:
            accepted = dict((await db.execute(text("""SELECT event_id,provider_id FROM subscription_device_effects
                WHERE tenant_id=:t AND device_id=:d AND generation=:g
                  AND event_id IN (:summary_event,:audio_event) AND purpose=:purpose
                  AND status='accepted' AND settings_revision=:revision AND payload->>'phone'=:phone"""),
                {**params, "summary_event": summary_event, "audio_event": audio_event,
                 "purpose": PURPOSE, "revision": device["revision"]})).all())
            delivered = summary_event in accepted
            review_delivered = audio_event in accepted
            accepted_provider_id = accepted.get(summary_event)
    if media and (media.type=="sticker" or media.type=="live_location" and state.get("delivery_live_pin_requested")):
        await events.record_late(db,params,payload,reason="passive_media")
        return {"effects":[],"duplicate":False}
    long_text = payload.delivery_text_overflow or bool(payload.text and len(payload.text) > 1500)
    risk_in_long_text = bool(long_text and payload.text and emergency(payload.text))
    if long_text and not risk_in_long_text and state.get("long_text_prompted"):
        await events.record_late(db, params, payload, reason="long_text_followup")
        return {"effects": [], "duplicate": False}
    if not long_text:
        state.pop("long_text_prompted", None)
    # Savepoint avoids retaining half an order after a business rejection. The
    # checkout's own idempotency key is reused across delivery retries.
    prior_stage = state.get("stage")
    previous_order = state.get("last_order")
    body = payload.text
    if long_text:
        # Do not retain fragments of an unparsed message in Central or let its
        # closing words act as a checkout confirmation.
        marker = "[Mensagem longa com relato de risco]" if risk_in_long_text else "[Mensagem longa]"
        payload = payload.model_copy(update={"text": marker, "delivery_text_overflow": False})
        body = "vazamento" if risk_in_long_text else None
    if payload.selection_id and not long_text:
        body = confirmation_selection(state, payload.selection_id, payload.quoted_message_id, accepted_provider_id)
    draft_summary = state.get("summary")
    draft_proposal = json.dumps(state["proposal"], sort_keys=True) if delivered else None
    draft_presentation = state.get("delivery_presentation_id")
    transcribe = False
    review = None
    preference = None
    handoff_notice = False
    ordinary_text = False
    central = delivery_handoff.inbox_control.enabled()
    previous_central = bool(last and last["payload"].get("delivery_central"))
    async with get_session_factory()() as runtime, tenant_transaction(runtime, device["tenant_id"]):
        control = None
        muted = False
        if central:
            control, state, muted = await delivery_handoff.start(runtime, device, phone, payload, body, state, media,
                emergency=bool(body and emergency(body)), voice_source_id=voice_source_id if recognized_voice else None)
        elif previous_central and await delivery_handoff.held_while_disabled(runtime, device, phone):
            muted = True
            state = {**customer_requests.pause(state, "operator"), "central_handoff": True}
        if not muted and not long_text and body and (recognized_voice or state.get(inbound.VOICE_REVIEW)):
            pending_voice = state.get(inbound.VOICE_REVIEW)
            body,review,state=inbound.voice_turn(body,state,recognized_voice=recognized_voice,review_delivered=review_delivered)
            if (not recognized_voice and review_delivered and pending_voice and body == pending_voice
                    and re.search(r"\b(?:mensagens?|contato|comunicacao|comunicacoes|receber promocoes)\b", clean(body))):
                # Only a written confirmation of an explicit communications request may
                # revoke consent. Generic cart removals ('tira o combo promocional') cannot.
                preference = contact_preferences.preference_intent(body)
        if muted:
            reply = None
        elif risk_in_long_text:
            reply,state=await answer(runtime,device["tenant_id"],phone,body,state,delivered)
        elif long_text:
            reply = None
            if not state.get("paused"):
                reply = "Pode mandar a primeira parte em uma mensagem mais curta? Se preferir falar com a equipe, escreva *atendente*."
                state["long_text_prompted"] = True
        elif review is not None:
            reply = review
        elif preference:
            await contact_preferences.record_optout(runtime,device["tenant_id"],phone,preference)
            label = {"birthday":"as mensagens de aniversário", "marketing":"as mensagens promocionais",
                     "all":"as comunicações automáticas"}[preference]
            reply = f"Interrompi {label} para este número."
        elif media is not None:
            if media.type=="audio" and not state.get("paused") and payload.kind=="audio":
                transcribe=await inbound.can_transcribe(db,device,payload)
            reply,state=(None,state) if transcribe else inbound.media_reply(media,state)
        elif recognized_voice and body and not state.get("paused") and inbound.is_voice_price_question(body):
            reply=await voice_price_reply(runtime,device["tenant_id"],body)
        elif body:
            reply,state=await answer(runtime,device["tenant_id"],phone,body,state,delivered)
            ordinary_text = payload.kind == "text" and not recognized_voice and not payload.selection_id
        elif state.get("paused"):
            reply = None
        else:
            reply = CONFIRMATION_STALE
            if state.get("stage") == "confirm" and state.get("summary") and not state.get("partial_items"):
                reply += "\n\n" + state["summary"]
        if not ordinary_text:
            state.pop("price_purchase_reference", None)
        if control and not muted:
            state, reply, handoff_notice = await delivery_handoff.register_request(
                runtime, device, control, state, reply, voice_source_id or payload.message_id or payload.event_id, draft_summary)
    order_receipt = bool(prior_stage == "confirm" and state.get("last_order") and
                         state["last_order"] != previous_order and reply)
    # A standalone information reply does not replace a previously accepted
    # review. Keep its original provider binding only if the draft is identical.
    preserve_review = state.pop("_preserve_delivery_review", False)
    if (delivered and ordinary_text and preserve_review and reply and draft_summary
            and draft_summary not in reply and state.get("stage") == "confirm" and not state.get("partial_items")
            and not state.get("paused") and not state.get("on_hold")
            and state.get("summary") == draft_summary and state.get("delivery_presentation_id") == draft_presentation
            and json.dumps(state.get("proposal"), sort_keys=True) == draft_proposal):
        state[summary_reference] = summary_event.hex
        presentation = None
    else:
        presentation = confirmation_presentation(reply, state)
    data={"delivery":True,"phone":payload.phone,"message_id":payload.message_id,
          "settings_revision":device["revision"],"delivery_paused":state.get("paused") is True,
          "delivery_summary": bool(reply and not state.get("partial_items") and state.get("stage")=="confirm"
                                   and state.get("summary") and state["summary"] in reply)}
    if state.get("central_handoff"):
        data["delivery_central_handoff"] = True
    if long_text:
        data["delivery_text_over_limit"] = True
    if central or previous_central:
        data["delivery_central"] = True
    data["delivery_transition"] = delivery_telemetry.transition(
        started, prior_stage, state, kind=media.type if media else payload.kind, receipt=order_receipt,
        muted=muted, audio=transcribe, reply=bool(reply))
    if review and state.get(inbound.VOICE_REVIEW):
        data["delivery_audio_review"]=True
    if media is not None:
        data["delivery_media_kind"]=media.type
        if transcribe:
            data["delivery_audio"]=True
    if state:
        data["delivery_state"]=channels._cipher().encrypt(json.dumps(jsonable_encoder(state),ensure_ascii=False).encode()).decode()
    if payload.ingress_order is not None:
        data["ingress_order"] = payload.ingress_order
    if order_receipt:
        data["delivery_order_receipt"] = True
    event_id=(await db.execute(text("""INSERT INTO subscription_device_events
        (tenant_id,device_id,generation,provider_event_id,kind,occurred_at,payload)
        VALUES(:t,:d,:g,:event,'text',:at,CAST(:data AS jsonb)) ON CONFLICT DO NOTHING RETURNING id"""),
        {**params,"at":payload.occurred_at,"data":json.dumps(data)})).scalar_one_or_none()
    if event_id is None:
        return {"effects":[],"duplicate":True}
    delivery_telemetry.prepared(event_id, data["delivery_transition"])
    if last:
        await db.execute(text("""UPDATE subscription_device_events SET payload=payload-'delivery_state'
            WHERE tenant_id=:t AND device_id=:d AND id=:event"""),{**params,"event":last["id"]})
    # Clear expired encrypted conversational drafts, but retain the event
    # identity for deduplication and opt-out markers.
    await db.execute(text("""UPDATE subscription_device_events SET payload=payload-'delivery_state'
        WHERE tenant_id=:t AND device_id=:d AND payload ? 'delivery_state'
          AND received_at<now()-interval '30 minutes'"""),params)
    # Supersede obsolete questions; a committed order still needs its receipt.
    await db.execute(text("""UPDATE subscription_device_effects SET status='not_sent',finished_at=clock_timestamp(),
        error_code='newer_delivery_input' WHERE tenant_id=:t AND device_id=:d AND purpose=:purpose
        AND generation=:g AND payload->>'phone'=:phone AND status='pending'
        AND (:paused OR (payload->>'delivery_order_receipt' IS DISTINCT FROM 'true'
            AND payload->>'delivery_late_notice' IS DISTINCT FROM 'true'))"""),
        {**params,"purpose":PURPOSE,"paused":data["delivery_paused"]})
    if transcribe:
        return await inbound.audio_grant(db,device,event_id,payload)
    if not reply:
        return {"effects":[],"duplicate":False}
    from app.subscription_devices import _insert_effect
    effect_payload={"phone":payload.phone,"text":reply}
    if order_receipt and "\n\nChave Pix deste pedido:" in reply:
        # The buyer may receive the merchant's personal Pix key. Keep it out
        # of the device journal and operator transcript in plaintext.
        head, details = reply.split("\n\nChave Pix deste pedido:", 1)
        _, tracking, link = details.partition("\nAcompanhe em ")
        effect_payload["text"] = head + "\nPagamento Pix sujeito à conferência da loja." + tracking + link
        private = [str(device["tenant_id"]), str(device["id"]), str(event_id), payload.phone, reply]
        effect_payload["delivery_private_text"] = channels._cipher().encrypt(json.dumps(private).encode()).decode()
    if central:
        effect_payload["delivery_central"] = True
    if handoff_notice:
        effect_payload["delivery_handoff_notice"] = True
    if order_receipt:
        effect_payload["delivery_order_receipt"] = True
    if presentation is not None:
        effect_payload["delivery_presentation"]=presentation
    effect_id=await _insert_effect(db,device,event_id,"delivery-reply",
        {"type":"send_text","purpose":PURPOSE,"payload":effect_payload})
    return {"effects":[{"operation_id":str(effect_id),"type":"send_text"}],"duplicate":False}


def authorized_payload(device, effect):
    stored = effect["payload"]
    if "delivery_private_text" not in stored:
        return stored
    result = {k: v for k, v in stored.items() if k != "delivery_private_text"}
    binding = [str(device["tenant_id"]), str(device["id"]), str(effect["event_id"]), stored["phone"]]
    try:
        bound = json.loads(channels._cipher().decrypt(stored["delivery_private_text"].encode()))
        if isinstance(bound, list) and len(bound) == 5 and bound[:4] == binding and isinstance(bound[4], str):
            result["text"] = bound[4]
            return result
    except (InvalidToken, ValueError, TypeError):
        pass
    result["text"] += "\nA loja precisa verificar a chave deste pedido. Escreva *atendente* para conferi-la."
    return result


async def permits(db, device, effect):
    if not enabled(device) or effect["purpose"]!=PURPOSE or effect["type"]!="send_text":
        return False
    return bool(await db.scalar(text("""SELECT 1 FROM subscription_device_events e
        WHERE e.tenant_id=:t AND e.device_id=:d AND e.generation=:g AND e.id=:event
          AND (e.payload->>'delivery'='true' OR e.payload->>'delivery_late_notice'='true') AND e.payload->>'phone'=:phone
          AND e.occurred_at>clock_timestamp()-interval '24 hours'
          AND NOT EXISTS(SELECT 1 FROM subscription_device_events newer WHERE newer.tenant_id=e.tenant_id
            AND newer.device_id=e.device_id AND newer.generation=e.generation
            AND newer.payload->>'delivery'='true' AND newer.payload->>'phone'=:phone
            AND (newer.received_at,newer.id)>(e.received_at,e.id)
            AND ((e.payload->>'delivery_order_receipt' IS DISTINCT FROM 'true' AND e.payload->>'delivery_late_notice' IS DISTINCT FROM 'true')
                 OR newer.payload->>'delivery_paused'='true'))
          AND NOT COALESCE((SELECT revoked FROM subscription_campaign_permissions WHERE tenant_id=:t AND phone=:phone),false)
    """),{"t":device["tenant_id"],"d":device["id"],"g":device["generation"],
          "event":effect["event_id"],"phone":effect["payload"]["phone"]}))


async def pending(db, device):
    params={"t":device["tenant_id"],"d":device["id"],"g":device["generation"],"r":device["revision"],"purpose":PURPOSE}
    await db.execute(text("""UPDATE subscription_device_effects SET status='uncertain',error_code='interrupted_attempt'
        WHERE tenant_id=:t AND device_id=:d AND purpose=:purpose AND status='running'
          AND authorized_at<clock_timestamp()-interval '180 seconds'"""),params)
    await db.execute(text("""UPDATE subscription_device_effects SET status='not_sent',finished_at=clock_timestamp(),
        error_code='delivery_reply_expired' WHERE tenant_id=:t AND device_id=:d AND purpose=:purpose
          AND status='pending' AND (expires_at<=clock_timestamp() OR settings_revision<>:r)"""),params)
    rows=(await db.execute(text("""SELECT id AS operation_id,type FROM subscription_device_effects
        WHERE tenant_id=:t AND device_id=:d AND generation=:g AND settings_revision=:r
          AND purpose=:purpose AND type='send_text' AND status='pending'
          AND due_at<=clock_timestamp() AND expires_at>clock_timestamp() ORDER BY created_at,id LIMIT 25"""),params)).mappings().all() if enabled(device) else []
    reconcile=(await db.execute(text("""SELECT id AS operation_id,type,device_id,generation,settings_revision
        FROM subscription_device_effects WHERE tenant_id=:t AND device_id=:d AND generation=:g
          AND purpose=:purpose AND type='send_text' AND status='uncertain' ORDER BY created_at,id LIMIT 25"""),params)).mappings().all()
    return jsonable_encoder({"effects":[dict(row) for row in rows],"reconcile":[dict(row) for row in reconcile]})
