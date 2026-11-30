"""Delivery conversation on the existing authenticated device/effect broker.

Reuse the reception's conservative product and confirmation interpreter and
the exact same signed quote, stock reservation, and manual Pix as the store.
No external send, language-model call or provider I/O runs in a transaction.
"""
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
import json
import re
from uuid import uuid4

from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import StrictBool, StrictInt, Field, ValidationError
from sqlalchemy import text

from app.inventory_availability import available_quantity
from app import qr_channels as channels
from app import delivery_whatsapp_catalog as channel_catalog
from app.delivery_product_text import LPG_TERMS, cooking_gas, cylinder_sizes, gas_order_words, item_sizes
from app.business_profile_schemas import ProfileModel
from app.database import get_session_factory, tenant_transaction
from app.management_schemas import normalize_phone, MAX_MONEY
from app.onboarding_schemas import Address
from app.qr_commerce_understanding import CommercePlan, QUANTITY_PHRASES, interpret, norm
from app.qr_dialogue import contextual_response
from app.workspace_policy import delivery_preview_enabled

PURPOSE = "delivery_reply"
STATE_TTL = 1800
CONFIRMATION_FALLBACK = "\nResponda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo."
CONFIRMATION_STALE = "Esse botão não corresponde ao resumo atual. Nenhum novo pedido foi registrado."
PAYMENTS = {"cash": "dinheiro", "pix": "Pix manual", "debit_card": "cartão de débito",
            "credit_card": "cartão de crédito"}
HELP = "Se quiser falar com nossa equipe, é só escrever *atendente*."
ADDRESS_PROMPT = ("📍 Me passa o endereço de entrega, por favor?\n\n"
                  "Rua, número, bairro, cidade e estado. Se tiver complemento ou ponto de referência, pode mandar também.\n\n"
                  "_Ex.: Rua das Flores, 123, Centro, Cidade, MS_")


class Settings(ProfileModel):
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
    owners = {}
    variants = {}
    for row in items:
        identity = str(row["variant_id"])
        variants[identity] = {"id": identity, "name": catalog_text(row["label"]), "attributes": {}}
        names = {catalog_text(row["name"]), catalog_text(row["label"])}
        aliases = names | {catalog_text(alias) for alias in row.get("synonyms") or []}
        if cooking_gas(row):
            terms = {"botijao", "botijao de cozinha"}
            aliases.update(terms)
            for size in item_sizes(row):
                aliases.update({"p" + size, size + "kg"})
                aliases.update(f"{term} {suffix}" for term in terms
                               for suffix in ("p" + size, size + "kg", "de " + size + "kg"))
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
        if head and head[0] not in packaging:
            terms = {head[0]}
            if head[0].endswith(("as", "os")):
                terms.add(head[0][:-1])
            sizes = {m[0] for name in names for m in re.finditer(r"\b\d+(?:[.,]\d+)?(?:ml|l|kg|g)\b", name)}
            aliases.update(terms)
            aliases.update(f"{term}{join}{size}" for term in terms for join in (" ", " de ") for size in sizes)
        for alias in aliases:
            owners.setdefault(alias, []).append(identity)
    products = {identity: {"id": identity, "name": "", "synonyms": [], "variants": [variant]}
                for identity, variant in variants.items()}
    ambiguous = []
    for alias, identities in owners.items():
        if len(identities) == 1:
            products[identities[0]]["synonyms"].append(alias)
        else:
            ambiguous.append({"id": "choice:" + alias, "name": alias, "synonyms": [],
                              "variants": [variants[key] for key in identities]})
    return [*products.values(), *ambiguous]


def interpret_items(body, items, previous=None):
    value = catalog_text(body)
    catalog = [product for product in selected_catalog(items) if any(
        alias and alias in value for alias in (product["name"], *product["synonyms"],
                                               *(v["name"] for v in product["variants"])))]
    plan = interpret(value, catalog, previous=previous)
    for clause in re.split(r"\s+(?:e|mais)\s+|[,;](?!\d)", value):
        sizes = cylinder_sizes(clause)
        if not sizes or not LPG_TERMS.search(clause) or channel_catalog.ACCESSORY.search(clause):
            continue
        offered = {size for row in items if cooking_gas(row) for size in item_sizes(row)}
        if not sizes <= offered:
            return replace(plan, ambiguous_products=[*plan.ambiguous_products, clause])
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
            return replace(plan, ambiguous_products=[*plan.ambiguous_products, match[0]])
    # When the customer specifies packaging, a generic name match alone
    # cannot authorize substituting a different size of juice, ice, etc.
    for clause in re.split(r"\s+(?:e|mais)\s+|[,;](?!\d)", value):
        sizes = re.findall(r"\b\d+(?:[.,]\d+)?(?:ml|l|kg|g)\b", clause)
        if not sizes:
            continue
        local = plan if clause == value else interpret(clause, catalog, previous=previous)
        if local.items:
            ids = {line["variant_id"] for line in local.items}
            labels = " ".join(catalog_text(row["name"] + " " + row["label"]) for row in items
                              if str(row["variant_id"]) in ids)
            cylinder_weights = {size + "kg" for row in items if str(row["variant_id"]) in ids and cooking_gas(row)
                                for size in item_sizes(row)}
            missing = [size for size in sizes if size not in cylinder_weights
                       and not re.search(r"\b" + re.escape(size) + r"\b", labels)]
            if missing:
                return replace(plan, ambiguous_products=[*plan.ambiguous_products, *missing])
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
    return f"Qual opção de *{group['term']}* você prefere?\n\n" + "\n".join(lines) + "\n\n" + footer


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
        matching = [r for r in options if re.search(r"\b" + re.escape(size[1]) + r"\b",
                    catalog_text(r["name"] + " " + r["label"]))]
        if len(matching) == 1:
            return {"variant_id": str(matching[0]["variant_id"]), "quantity": group["quantity"]}
    return None


def receiving_request(state, body, shop):
    value = clean(body)
    if re.search(r"\b(?:entrega|entregar|em casa)\b", value) and shop.get("allow_delivery"):
        state["mode"] = "delivery"
    elif re.search(r"\b(?:retirada|retirar|buscar)\b", value) and shop.get("allow_pickup"):
        state["mode"] = "pickup"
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
    parts = [value.strip() for value in re.split(r"[,;]", body)]
    if len(parts) not in (5,6):
        return None
    street, number, neighborhood, city, state = parts[:5]
    no_number = clean(number) in {"s/n", "sn", "sem numero"}
    try:
        return Address(street=street, number=None if no_number else number, no_number=no_number,
                       neighborhood=neighborhood, city=city, state=state.upper(),
                       complement=parts[5] if len(parts)==6 else None).model_dump(mode="json")
    except (ValidationError, ValueError):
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


def change(body):
    value = clean(body)
    if value in {"nao", "sem troco", "valor certo", "nao preciso", "nao precisa"}:
        return None
    match = re.fullmatch(r"(?:(?:troco\s+)?(?:para|pra|de)\s+)?(?:r\$\s*)?(\d{1,7}(?:[.,]\d{1,2})?)(?:\s+reais?)?", value)
    if not match:
        raise ValueError("valor")
    amount = int(Decimal(match.group(1).replace(",", "."))*100)
    if not 0 < amount <= MAX_MONEY:
        raise ValueError("valor")
    return amount


def cash_change_from_message(body):
    """Extract only an explicit, complete cash-change instruction."""
    value = clean(body)
    if re.search(r"\b(?:sem troco|nao (?:preciso|precisa) de troco|valor (?:certo|exato))$", value):
        return True, None
    match = re.search(r"\btroco\s+(?:(?:para|pra|de)\s+)?(?:r\$\s*)?\d{1,7}(?:[.,]\d{1,2})?(?:\s+reais?)?$", value)
    if match:
        try:
            return True, change(match.group())
        except ValueError:
            pass
    return False, None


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
            not isinstance(summary, str) or not reply.endswith(summary) or
            not reply.endswith(CONFIRMATION_FALLBACK)):
        return None
    native_text = reply[:-len(CONFIRMATION_FALLBACK)]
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
    identities = {line["variant_id"] for line in state.get("items", [])}
    selected = [row for row in items if str(row["variant_id"]) in identities]
    return [mode for mode in ("pickup", "delivery") if shop.get("allow_" + mode)
            and all(row.get("allow_" + mode, True) for row in selected)]


def state_question(stage, state, shop, items):
    if stage == "name":
        indexed = {str(row["variant_id"]): row["label"] for row in items}
        selected = ", ".join(f"{line['quantity']} × {indexed[line['variant_id']]}" for line in state.get("items", [])
                             if line["variant_id"] in indexed)
        mode = {"pickup": " para retirada", "delivery": " para entrega"}.get(state.get("mode"), "")
        return (f"Anotei *{selected}*{mode}. " if selected else "") + "Qual é o seu nome?"
    if stage == "mode":
        labels = {"pickup":"retirada", "delivery":"entrega"}
        choices = [labels[mode] for mode in receiving_modes(shop, items, state)]
        if choices == ["retirada"]:
            return "Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?"
        if choices == ["entrega"]:
            return "Vamos de *entrega*? Me confirma, por favor."
        if not choices:
            return "No momento, nenhuma forma de recebimento está disponível. " + HELP
        return "Você prefere receber em casa ou retirar aqui com a gente? 😊"
    if stage == "address":
        return ADDRESS_PROMPT
    if stage == "exchange":
        return "Você tem os vasilhames vazios para devolver na troca?"
    if stage == "payment":
        choices = [PAYMENTS[key] for key in shop["payment_methods"]]
        return "💳 Como prefere pagar?\n\n" + "\n".join("• " + choice.capitalize() for choice in choices)
    if stage == "change":
        return "Precisa de troco? 😊\n\nSe precisar, me diz para quanto. Se não, pode responder *sem troco*."
    if stage == "offer":
        return "Quer que eu prepare seu pedido?"
    return state.get("summary") or list_products(items, datetime.now(timezone.utc))


def information_reply(body, shop, items, state, now):
    """Answer grounded FAQs without discarding a draft or accepting a sale."""
    value = clean(body)
    question = "?" in body or bool(re.search(
        r"\b(?:quanto\w*|qual|quais|como|onde|quando|posso|pode|voces tem|tem desconto|aceita\w*)\b", value))
    # Never reinterpret a direct order as a question merely because the
    # customer says "pode mandar".
    if not question or (re.search(r"\b(?:pode mandar|pode enviar|pode trazer)\b", value) and "?" not in body
                        and not re.search(r"\b(?:quanto|qual|onde|como|quando)\b", value)):
        return None
    answers = []
    if re.search(r"\b(?:desconto|promoc\w*|cupom|mais barato|abatimento)\b", value):
        answers.append("Sobre desconto: não tenho nenhuma condição especial cadastrada para te oferecer agora. Posso encaminhar à equipe se você quiser negociar.")
    if re.search(r"\b(?:retirada|retirar|buscar|balcao|pegar ai|pegar no local)\b", value):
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
    duration = bool(re.search(r"\b(?:tempo|demora\w*|prazo|minutos?|horas?|chega\w*)\b", value))
    fee = bool(re.search(r"\b(?:frete|taxa|valor|quanto custa|quanto fica|gratis|gratuit\w*)\b", value))
    if delivery or duration:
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
            if fee:
                answers.append("🛵 O valor da entrega depende do endereço e dos bairros atendidos. A taxa é calculada com o endereço completo na preparação do pedido.")
            if not duration and not fee:
                answers.append("Fazemos entrega nas áreas atendidas pela empresa. Posso preparar seu pedido e verificar a cobertura pelo endereço.")
    if re.search(r"\b(?:endereco|localizacao|onde fica|onde voces ficam)\b", value) and not delivery and not any("📍" in a for a in answers):
        answers.append("📍 " + (shop.get("pickup_details") or "O endereço de retirada ainda não está cadastrado no atendimento. Posso encaminhar à equipe."))
    if re.search(r"\b(?:pix|cartao|credito|debito|dinheiro|pagamento|pagar|pagam)\b", value):
        methods = [PAYMENTS[k].capitalize() for k in shop.get("payment_methods", []) if k in PAYMENTS]
        answers.append("💳 *Formas de pagamento*\n" + ("\n".join("• " + method for method in methods) if methods else
                       "Ainda não tenho uma forma de pagamento cadastrada."))
        if "pix" in value and "pix" in shop.get("payment_methods", []):
            answers.append("_O Pix é conferido manualmente pela equipe._")
    if re.search(r"\b(?:funciona\w*|abre|fecha|aberto|fechado|horario\w*)\b", value) and not duration:
        from app.delivery_storefront import is_open
        opened = is_open(shop, now)
        answers.append("Estamos *atendendo agora*. 😊" if opened else "Estamos fora do horário de atendimento no momento.")
    if (answers or state.get("items")) and re.search(r"\b(?:preco|valor|quanto custa|quanto fica|custa)\b", value) and not (delivery and fee):
        plan = interpret_items(body, items, previous=state.get("items", []))
        selected = plan.items if not plan.invalid_quantity and not plan.ambiguous_products else []
        indexed = {str(row["variant_id"]): row for row in items}
        if not selected and not plan.ambiguous_products and not plan.invalid_quantity:
            selected = state.get("items", [])
        if selected and all(line["variant_id"] in indexed for line in selected):
            answers.append("\n".join(f"• {indexed[line['variant_id']]['label']} — *{money(indexed[line['variant_id']]['unit_price_cents'])}* por unidade"
                                     for line in selected))
    if not answers:
        return None
    stage = state.get("stage")
    if stage == "confirm":
        answers.append("Seu pedido ainda está aguardando confirmação.\n\n" + state["summary"])
    elif stage and stage != "offer":
        answers.append(state_question(stage, state, shop, items))
    elif stage == "offer":
        answers.append("Quer que eu continue com o seu pedido?")
    return "\n\n".join(answers)


def revised_items(body, items, state, now):
    """Resolve only explicit changes to a pending cart; never confirm it."""
    if not state.get("items"):
        return None
    value = clean(body)
    if not re.search(r"\b(?:na verdade|melhor|troca|troque|muda|tira|retire|remove|remova|adiciona|adicione|inclui|inclua|coloca|coloque|so quero|apenas)\b", value):
        return None
    plan = interpret_items(body, items, previous=state["items"])
    if plan.invalid_quantity or plan.ambiguous_products:
        return "ambiguous"
    previous = {str(line["variant_id"]): dict(line) for line in state["items"]}
    if plan.selection_mode == "remove":
        if not plan.removed_variants:
            return "ambiguous"
        for identity in plan.removed_variants:
            previous.pop(identity, None)
        chosen = list(previous.values())
    elif plan.selection_mode == "add":
        if not plan.items:
            return "ambiguous"
        for line in plan.items:
            identity = line["variant_id"]
            quantity = previous.get(identity, {}).get("quantity", 0) + line["quantity"]
            previous[identity] = {"variant_id": identity, "quantity": quantity}
        chosen = list(previous.values())
    elif plan.items:
        chosen = plan.items
    else:
        return None
    indexed = {str(row["variant_id"]): row for row in items}
    if sum(line["quantity"] for line in chosen) > 100 or any(
        line["variant_id"] not in indexed or not in_stock(indexed[line["variant_id"]], now, line["quantity"]) for line in chosen
    ):
        return "unavailable"
    return chosen


async def next_step(db, tenant, shop, items, state, phone):
    from app import delivery_storefront as store
    chosen = {str(row["variant_id"]):row for row in items}
    if not state.get("items") or any(line["variant_id"] not in chosen for line in state["items"]):
        return list_products(items, datetime.now(timezone.utc)), {}
    problem = stock_problem(state["items"], chosen, datetime.now(timezone.utc))
    if problem:
        return problem + " Informe os produtos e as quantidades para continuar.", {}
    modes = receiving_modes(shop, items, state)
    if not modes:
        return "Esses produtos não têm uma opção de entrega ou retirada em comum. Quais itens você quer manter?", {**state, "stage":"offer"}
    if state.get("mode") not in modes:
        state.pop("mode", None)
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
        state["stage"] = "address"
        return ADDRESS_PROMPT,state
    if any(chosen[line["variant_id"]]["exchange_container_id"] is not None for line in state["items"]) and not state.get("accept_exchange"):
        state["stage"] = "exchange"
        return state_question("exchange",state,shop,items),state
    if not state.get("payment_preference"):
        state["stage"] = "payment"
        return state_question("payment",state,shop,items),state
    if state["payment_preference"] == "cash" and "change_for_cents" not in state:
        state["stage"] = "change"
        return state_question("change",state,shop,items),state
    try:
        draft = store.CheckoutDraft.model_validate({key:state[key] for key in store.CheckoutDraft.model_fields if key in state})
        estimate, _, logistics = await store.prepare_checkout(db,tenant,shop,draft,source="whatsapp")
    except (HTTPException, ValidationError):
        return "Não consegui validar preço, estoque, endereço ou troco. Nenhum pedido foi registrado. Informe o produto novamente ou escreva atendente.",{}
    expires = int(datetime.now(timezone.utc).timestamp())+600
    signature = store.quote_signature(tenant,shop,draft,estimate,logistics["policy_revision"],expires)
    proposal = store.Checkout(**draft.model_dump(), customer_name=state["customer_name"],customer_phone=phone,
                              confirmed=True, quote=f"{expires}.{signature}", idempotency_key=str(uuid4()))
    lines = [f"• {line['quantity']} × {line['product_name']} — {money(line['total_cents'])}" for line in estimate["items"]]
    address = draft.address
    destination = (f"{address.street}, {address.number or 's/n'}, {address.neighborhood}, {address.city}/{address.state}" +
                   (f" — {address.complement}" if address.complement else "")) if address else (shop.get("pickup_details") or "Retirada no estabelecimento")
    summary = ("📝 *Seu pedido*\n\n" + "\n".join(lines) +
               f"\n\n👤 *Nome:* {state['customer_name']}" +
               f"\n\n📍 *{'Entrega' if address else 'Retirada'}:* {destination}\nTaxa: {money(estimate['delivery_fee_cents'])}"
               f"\n\n💰 *Total: {money(estimate['total_cents'])}*\nPagamento: {PAYMENTS[draft.payment_preference]}")
    if estimate.get("eta_minutes") is not None:
        summary += f"\nPrevisão estimada: {estimate['eta_minutes']} min."
    if draft.accept_exchange:
        summary += "\nCom devolução dos vasilhames vazios."
    if draft.change_for_cents is not None:
        summary += "\nTroco previsto: "+money(draft.change_for_cents-estimate["total_cents"])
    summary += "\n\nEstá tudo certinho? 😊" + CONFIRMATION_FALLBACK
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


async def answer(db, tenant, phone, body, state, summary_delivered):
    from app import delivery_storefront as store
    value = clean(body)
    # Emergency assistance takes precedence over every order stage.
    if emergency(body):
        return ("⚠️ *Sua segurança vem primeiro.*\n\n"
                "Afaste-se da área de risco e mantenha outras pessoas afastadas. "
                "Não acenda chamas nem acione interruptores ou aparelhos elétricos na área afetada.\n\n"
                "Em caso de emergência, ligue *193 (Corpo de Bombeiros)* a partir de um local seguro. "
                "Não tente reparar o equipamento.\n\n"
                "Interrompi o atendimento automático."),{"paused":True}
    if state.get("paused"):
        if value not in {"retomar atendimento","voltar atendimento","voltar ao bot"}:
            return None,state
        state = {}
    if value in {"atendente","humano","falar com atendente","falar com humano","parar","pare","sair","stop","cancelar atendimento"}:
        return "Pausei o atendimento automático. Aguarde uma pessoa da empresa responder. Para voltar, escreva retomar atendimento.",{"paused":True}
    shop, items = await shop_and_items(db,tenant,lock=state.get("stage")=="confirm")
    if value in {"meu pedido","status do pedido","cadê meu pedido","cade meu pedido","acompanhar pedido"}:
        row = (await db.execute(text("""SELECT o.id,o.status FROM commercial_orders o
            JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
            JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
            WHERE o.tenant_id=:t AND o.origin='delivery' AND q.contact_e164=:phone
              AND d.intake_channel='whatsapp' AND o.created_at>=now()-interval '30 days'
            ORDER BY o.created_at DESC,o.id DESC LIMIT 1"""),{"t":tenant,"phone":phone})).mappings().one_or_none()
        if row:
            labels={"confirmed":"recebido, aguardando atendimento","dispatched":"em rota","fulfilled":"concluído","cancelled":"cancelado"}
            return f"Pedido {str(row['id'])[:8].upper()}: {labels.get(row['status'],'em análise')}.",state
        return "Não encontrei pedido recente deste número pelo WhatsApp. "+HELP,state
    if value in {"cancelar pedido","cancela meu pedido","quero cancelar"}:
        return "Entendi! Vou pausar as respostas automáticas para nossa equipe conferir seu pedido.\n\n⚠️ _O cancelamento ainda não foi efetuado._",{"paused":True}
    now = datetime.now(timezone.utc)
    stage = state.get("stage")
    if (stage or state.get("partial_items") or state.get("choices") or state.get("quantity_for")) and value in {"cancelar", "desistir", "nao quero mais", "deixa pra la", "cancela tudo", "nao vou querer"}:
        return "Tudo bem! 😊 Cancelei o resumo. Nenhum novo pedido foi registrado.",{}
    if not shop or not items:
        if channel_catalog.restricted(body):
            return channel_limit(body), state
        return "Ainda não tenho o catálogo disponível por aqui. " + HELP, state
    has_cooking_gas = any(cooking_gas(row) for row in items)
    if (channel_catalog.restricted(body, allow_cooking_gas=has_cooking_gas)
            and not (stage == "address" and parse_address(body))):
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
    info = information_reply(body, shop, items, state, now)
    if not store.is_open(shop, now):
        closed = shop.get("closed_message") or "No momento estamos fora do horário de atendimento."
        return (info + "\n\n" if info else "") + closed + "\n\n" + HELP,state
    if info:
        return info,state
    if stage == "name" and re.match(r"^(?:(?:sim|ok)[, ]+)?(?:eu )?(?:quero|queria|gostaria|preciso|vou levar|pode mandar)\b", value):
        # A customer can repeat or correct their order while we ask for a name.
        # Product requests must never be written into the customer's identity.
        state, stage = {}, None
    edits = revised_items(body, items, state, now)
    if edits == "ambiguous":
        return "Claro, posso ajustar! Me diz exatamente quais produtos e quantidades você quer manter.",state
    if edits == "unavailable":
        return "Não consegui encontrar essa quantidade no estoque. Quer escolher outra quantidade?",state
    if isinstance(edits, list):
        if not edits:
            return "Pronto, retirei os itens do resumo. Nenhum novo pedido foi registrado.",{}
        state = {k:v for k,v in state.items() if k not in {"proposal","summary","change_for_cents","accept_exchange","stage"}}
        state["items"] = edits
        reply, state = await next_step(db,tenant,shop,items,state,phone)
        return "Combinado, ajustei o seu pedido!\n\n" + reply,state
    if not stage and (value in {"retomar atendimento","voltar atendimento","voltar ao bot"} or
                      re.fullmatch(r"(?:oi+|ola|opa|e ai|bom dia|boa tarde|boa noite)(?:[,! ]+(?:tudo bem|td bem|tudo bom|beleza))?", value)):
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
        if value in {"confirmo","confirmar","pode confirmar","sim","s","sm","isso mesmo","fechou","de acordo","tudo certo","pode ser","combinado","ok pode confirmar"} and affirmative(body):
            if not summary_delivered:
                return state["summary"],state
            proposal = store.Checkout.model_validate(state["proposal"])
            if proposal.customer_phone != phone:
                return "Não foi possível verificar o pedido. "+HELP,{}
            # The same persisted proposal key makes replay safe even if the
            # runtime committed before the device acknowledgement was stored.
            try:
                async with db.begin_nested():
                    result = await store.save_checkout(db,tenant,shop,proposal,source="whatsapp")
            except (HTTPException, ValidationError):
                return "O resumo mudou ou expirou. Não confirmei um novo pedido. Confira os itens novamente ou escreva atendente.",{}
            reply = (f"✅ *Pedido {result['order_code']} registrado!*\n\n"
                     f"Total: *{money(result['total_cents'])}*\n\nObrigada! 😊")
            if proposal.payment_preference=="pix":
                reply += " O Pix depende da conferência manual do pagamento pela empresa."
            if shop["enabled"] and store.configured_public(tenant,shop["niche"]):
                from app.public_origins import canonical_public_origin
                # The public store accepts a private tracking code; do not
                # reveal another customer's address or order history.
                reply += f"\nAcompanhe em {canonical_public_origin()}/loja/{shop['slug']}. Código: {result['tracking_code']}"
            return reply,{"last_order":result["order_code"]}
        return "Ainda não confirmei o pedido. Se quiser mudar algo, pode me dizer.\n\n"+state["summary"],state
    if stage=="name":
        name = " ".join(body.split())
        name = re.sub(r"^(?:meu nome (?:é|e)|me chamo|pode me chamar de|sou)\s+", "", name, flags=re.IGNORECASE)
        if "?" in name or not 2<=len(name)<=120 or not any(c.isalpha() for c in name) or re.search(r"\d",name):
            return "Informe apenas seu nome, por favor.",state
        state["customer_name"]=name
    elif stage=="mode":
        mode = "delivery" if re.search(r"\b(?:entrega|entregar|em casa|a domicilio)\b",value) else "pickup" if re.search(r"\b(?:retirada|retirar|buscar|balcao|pegar ai)\b",value) else None
        modes = receiving_modes(shop, items, state)
        if mode is None and affirmative(body):
            mode = modes[0] if len(modes)==1 else None
        if mode not in modes:
            return state_question("mode",state,shop,items),state
        state["mode"]=mode
    elif stage=="address":
        addr=parse_address(body)
        if addr is None:
            return ADDRESS_PROMPT,state
        state["address"]=addr
    elif stage=="exchange":
        if not affirmative(body):
            if value in {"nao","nao tenho","sem troca"}:
                return "Sem os vasilhames vazios, escolha uma variação sem troca que esteja cadastrada. "+list_products(items,datetime.now(timezone.utc)),{}
            return state_question("exchange",state,shop,items),state
        state["accept_exchange"]=True
    elif stage=="payment":
        method=payment(body)
        if method not in shop["payment_methods"]:
            return state_question("payment",state,shop,items),state
        set_payment(state, body, method)
    elif stage=="change":
        try:
            supplied, amount = cash_change_from_message(body)
            state["change_for_cents"]=amount if supplied else change(body)
        except ValueError:
            return state_question("change",state,shop,items),state
    elif stage=="offer" and affirmative(body):
        pass
    else:
        indexed = {str(row["variant_id"]): row for row in items}
        plan = interpret_items(body, items)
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
                    return choice_prompt(group, indexed, now), state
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
        clauses = re.split(r"\s+(?:e|mais)\s+(?=(?:\d+|um|uma|duas|dois|três|tres)\b)", body, flags=re.IGNORECASE)
        if len(clauses) > 1:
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
            return list_products(items, now) + " " + HELP, {}
        if plan.intent in {"decline","cancel"}:
            return "Certo. Nenhum pedido foi registrado.",{}
        hints = {key: state[key] for key in ("mode", "payment_preference", "change_for_cents") if key in state} if pending or pending_quantity else {}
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
        if plan.intent in {"price","stock","catalog"}:
            state["stage"]="offer"
            return ("\n".join(f"• {indexed[line['variant_id']]['label']} — *{money(indexed[line['variant_id']]['unit_price_cents'])}* por unidade" for line in plan.items)
                    +"\n\nQuer que eu prepare seu pedido? 😊"),state
    return await next_step(db,tenant,shop,items,state,phone)


async def record_event(db, device, payload):
    if (not enabled(device) or payload.kind!="text" or payload.origin!="contact" or not payload.message_id
            or not (payload.text or payload.selection_id)):
        return {"effects":[],"duplicate":False}
    if payload.text and len(payload.text)>1500:
        return {"effects":[],"duplicate":False}
    try:
        phone=normalize_phone("+"+payload.phone)
    except ValueError:
        return {"effects":[],"duplicate":False}
    params={"t":device["tenant_id"],"d":device["id"],"g":device["generation"],"phone":payload.phone}
    if await db.scalar(text("""SELECT COALESCE((SELECT revoked FROM subscription_campaign_permissions
        WHERE tenant_id=:t AND phone=:phone),false)"""),params):
        return {"effects":[],"duplicate":False,"ignored":"contact_optout"}
    duplicate=await db.scalar(text("""SELECT id FROM subscription_device_events
        WHERE tenant_id=:t AND device_id=:d AND (provider_event_id=:event OR
        (generation=:g AND payload->>'message_id'=:message AND payload->>'delivery'='true')) LIMIT 1"""),
        {**params,"event":payload.event_id,"message":payload.message_id})
    if duplicate:
        return {"effects":[],"duplicate":True}
    last=(await db.execute(text("""SELECT id,payload,occurred_at FROM subscription_device_events
        WHERE tenant_id=:t AND device_id=:d AND generation=:g AND payload->>'phone'=:phone
          AND payload->>'delivery'='true' ORDER BY received_at DESC,id DESC LIMIT 1"""),params)).mappings().one_or_none()
    state={}
    delivered=False
    accepted_provider_id=None
    if last:
        if payload.occurred_at<last["occurred_at"]:
            return {"effects":[],"duplicate":False,"ignored":"out_of_order"}
        old=last["payload"]
        if old.get("delivery_paused") is True:
            state={"paused":True}
        if old.get("settings_revision")==device["revision"] and old.get("delivery_state"):
            try:
                decoded=channels._cipher().decrypt(old["delivery_state"].encode(),ttl=STATE_TTL)
                state=json.loads(decoded)
            except (InvalidToken,ValueError,TypeError):
                pass
        if old.get("delivery_summary") is True:
            accepted=(await db.execute(text("""SELECT provider_id FROM subscription_device_effects
                WHERE tenant_id=:t AND device_id=:d AND generation=:g AND event_id=:event
                  AND purpose=:purpose AND status='accepted' AND settings_revision=:revision
                  AND payload->>'phone'=:phone"""),
                {**params,"event":last["id"],"purpose":PURPOSE,"revision":device["revision"]})).mappings().one_or_none()
            delivered=accepted is not None
            accepted_provider_id=accepted["provider_id"] if accepted else None
    # Savepoint avoids retaining half an order after a business rejection. The
    # checkout's own idempotency key is reused across delivery retries.
    body = payload.text
    if payload.selection_id:
        body = confirmation_selection(state, payload.selection_id, payload.quoted_message_id, accepted_provider_id)
    if body:
        async with get_session_factory()() as runtime:
            async with tenant_transaction(runtime,device["tenant_id"]):
                reply,state=await answer(runtime,device["tenant_id"],phone,body,state,delivered)
    elif state.get("paused"):
        reply = None
    else:
        reply = CONFIRMATION_STALE
        if state.get("stage") == "confirm" and state.get("summary") and not state.get("partial_items"):
            reply += "\n\n" + state["summary"]
    presentation = confirmation_presentation(reply, state)
    data={"delivery":True,"phone":payload.phone,"message_id":payload.message_id,
          "settings_revision":device["revision"],"delivery_paused":state.get("paused") is True,
          "delivery_summary": bool(reply and not state.get("partial_items") and state.get("stage")=="confirm"
                                   and state.get("summary") and state["summary"] in reply)}
    if state and not state.get("paused"):
        data["delivery_state"]=channels._cipher().encrypt(json.dumps(jsonable_encoder(state),ensure_ascii=False).encode()).decode()
    event_id=(await db.execute(text("""INSERT INTO subscription_device_events
        (tenant_id,device_id,generation,provider_event_id,kind,occurred_at,payload)
        VALUES(:t,:d,:g,:event,'text',:at,CAST(:data AS jsonb)) ON CONFLICT DO NOTHING RETURNING id"""),
        {**params,"event":payload.event_id,"at":payload.occurred_at,"data":json.dumps(data)})).scalar_one_or_none()
    if event_id is None:
        return {"effects":[],"duplicate":True}
    if last:
        await db.execute(text("""UPDATE subscription_device_events SET payload=payload-'delivery_state'
            WHERE tenant_id=:t AND device_id=:d AND id=:event"""),{**params,"event":last["id"]})
    # Clear expired encrypted conversational drafts, but retain the event
    # identity for deduplication and opt-out markers.
    await db.execute(text("""UPDATE subscription_device_events SET payload=payload-'delivery_state'
        WHERE tenant_id=:t AND device_id=:d AND payload ? 'delivery_state'
          AND received_at<now()-interval '30 minutes'"""),params)
    # Suppress any older unsent reply to this contact.
    await db.execute(text("""UPDATE subscription_device_effects SET status='not_sent',finished_at=clock_timestamp(),
        error_code='newer_delivery_input' WHERE tenant_id=:t AND device_id=:d AND purpose=:purpose
        AND payload->>'phone'=:phone AND status='pending'"""),{**params,"purpose":PURPOSE})
    if not reply:
        return {"effects":[],"duplicate":False}
    from app.subscription_devices import _insert_effect
    effect_payload={"phone":payload.phone,"text":reply}
    if presentation is not None:
        effect_payload["delivery_presentation"]=presentation
    effect_id=await _insert_effect(db,device,event_id,"delivery-reply",
        {"type":"send_text","purpose":PURPOSE,"payload":effect_payload})
    return {"effects":[{"operation_id":str(effect_id),"type":"send_text"}],"duplicate":False}


async def permits(db, device, effect):
    if not enabled(device) or effect["purpose"]!=PURPOSE or effect["type"]!="send_text":
        return False
    return bool(await db.scalar(text("""SELECT 1 FROM subscription_device_events e
        WHERE e.tenant_id=:t AND e.device_id=:d AND e.generation=:g AND e.id=:event
          AND e.payload->>'delivery'='true' AND e.payload->>'phone'=:phone
          AND e.occurred_at>clock_timestamp()-interval '24 hours'
          AND NOT EXISTS(SELECT 1 FROM subscription_device_events newer WHERE newer.tenant_id=e.tenant_id
            AND newer.device_id=e.device_id AND newer.generation=e.generation
            AND newer.payload->>'delivery'='true' AND newer.payload->>'phone'=:phone
            AND (newer.received_at,newer.id)>(e.received_at,e.id))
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
