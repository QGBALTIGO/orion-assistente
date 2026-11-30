"""Build a contact-scoped delivery destination without accepting an order or a payment."""
import hashlib
import json
import re

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import text

from app import delivery_logistics
from app.brazilian_fields import BRAZILIAN_STATES, normalize_postal_code
from app.onboarding_schemas import Address
from app.qr_commerce_understanding import norm

FIRST = "Para onde vai a entrega? Pode começar pela rua e o número."
QUESTIONS = {
    "street": "Qual é a rua ou estrada da entrega?",
    "number": "Qual é o número? Se o imóvel não tiver número, pode escrever “sem número”.",
    "neighborhood": "Em qual bairro fica?",
    "city": "Em qual cidade e estado fica?",
    "state": "Qual é a sigla do estado?",
}
STREET = re.compile(r"^(?:rua|r\.|avenida|av\.?|travessa|tv\.?|alameda|praça|rodovia|estrada|fazenda|sítio|sitio|chácara|chacara|quadra|viela)\s+\S.*", re.IGNORECASE)
HOUSE = r"(?:\d{1,6}(?:\s*[-/]?\s*[a-z])?|s\s*/\s*n|s[.]?n[.]?|sem n[uú]mero)"
NUMBER = re.compile(r"^(?:(?:n[úu]mero|n[º°.]?)\s*(?:[ée]\s+)?[:#]?\s*)?(" + HOUSE + r")$", re.IGNORECASE)
OLD_NUMBER = re.compile(r"^(?:n[aã]o\s+(?:[ée]|era)\s+(?:o\s+|no\s+)?)(?:n[úu]mero\s+)?(" + HOUSE +
                        r")[,\s]+(?:[ée]\s+)?(?:no\s+|o\s+)?(?:n[úu]mero\s+)?(" + HOUSE + r")$", re.IGNORECASE)
CITY_UF = re.compile(r"^([\wÀ-ÿ][\wÀ-ÿ .'’-]{1,118}?)\s*(?:/|\s+-\s+|\s+)\s*([A-Za-z]{2})$")
CEP = re.compile(r"^(?:CEP\s*:?\s*)?(\d{5}-?\d{3})$", re.IGNORECASE)
LABEL = re.compile(r"^(bairro|cidade|munic[ií]pio|uf|estado|complemento|refer[eê]ncia|ponto de refer[eê]ncia)"
                   r"\s*(?::\s*|\s+(?:[ée]\s+)?)\s*(.+)$", re.IGNORECASE)
REFERENCE = re.compile(r"^(?:[ée]\s+)?(?:perto d[ao]|ao lado d[ao]|atr[aá]s d[ao]|em frente|entra pela|"
                       r"entrada pela|casa (?:azul|amarela|verde|branca)\b|apartamento\b|apto\b|bloco\b|lote\b|condom[ií]nio\b)", re.IGNORECASE)
MAP = re.compile(r"https?://|^[-+]?\d{1,2}[.,]\d+\s*[,; ]\s*[-+]?\d{1,3}[.,]\d+\b|"
                 r"\b(?:gps|localizacao (?:fixa|em tempo real)|vou mandar a localizacao|mandar minha localizacao)\b")
SAVED = re.compile(r"\b(?:endereco(?:s)? (?:de sempre|salvo[s]?|habitual|anterior)|"
                   r"(?:mesmo|aquele) (?:lugar|endereco)|(?:onde|lugar (?:de|d[ao])) .*ontem|"
                   r"mesm[oa] (?:da ultima|de ontem)|ultima entrega|la de sempre)\b")
SPLIT = re.compile(r"\b(?:dois (?:enderecos|lugares|destinos)|(?:uma|um) (?:vai |e )?(?:pra|para) (?:a )?minha mae|"
                   r"(?:a (?:minha|dela)|a outra|o outro) (?:e |vai )?(?:em|para|pra) outro (?:endereco|lugar)|"
                   r"(?:em |para )?enderecos diferentes|cada (?:uma?|produto) (?:em|num|para|pra) (?:um )?(?:endereco|lugar))\b")
SINGLE = re.compile(r"^(?:sim[, ]+)?(?:tudo|todos|todas|os dois|as duas) (?:vai |vao )?"
                    r"(?:no|num|para o|pro|pra um|em um|para um) (?:mesmo|unico|so) (?:endereco|lugar)$")
RESET = re.compile(r"\b(?:muda(?:r)?|troca(?:r)?|corrig[ea]|alterar|altera) (?:o |meu )?endereco\b|"
                   r"\b(?:outro endereco|endereco (?:errado|novo)|nao e (?:la|ali|nesse endereco)|"
                   r"(?:cep|bairro|gps) (?:ta |esta )?(?:errado|incorreto|incompativel|nao (?:bate|corresponde)))\b")
CONTROL = re.compile(r"\b(?:pix|dinheiro|retir\w*|pag\w*|cancela\w*|confirm\w*|aguard\w*|quanto|qual|"
                     r"descont\w*|atendent\w*|entreg\w*|quero|troca\w*|nao|posso|pode|queria|pedido|talvez|"
                     r"bom dia|boa tarde|boa noite|sou|meu nome|esta certo|foi mal)\b")
POSTAL_FIELDS = {"street", "number", "no_number", "neighborhood", "city", "state", "postal_code", "complement"}
SUGGESTION_FIELDS = {"address_choices", "address_selection", "address_parts", "address_split", "address_yesterday", "delivery_location_hint"}
QUOTE_FIELDS = {"address", "summary", "proposal", "delivery_presentation_id"}


def restart_destination(state):
    """Preserve the cart and its owner. An unresolved destination revokes its signed summary."""
    fresh = {key: value for key, value in state.items() if key not in QUOTE_FIELDS | SUGGESTION_FIELDS}
    fresh["stage"] = "address"
    return fresh


def missing_field(parts):
    return next((key for key in QUESTIONS if not parts.get(key)
                 and not (key == "number" and parts.get("no_number"))), None)


def question(parts):
    field = missing_field(parts)
    return QUESTIONS.get(field, FIRST) if parts else FIRST


def _number(raw):
    number = NUMBER.fullmatch(raw)
    if not number:
        return None
    value = number[1]
    if not value[0].isdigit():
        return {"number": None, "no_number": True}
    return {"number": value.upper().replace(" ", ""), "no_number": False}


def _city(raw):
    match = CITY_UF.fullmatch(raw)
    if match and match[2].upper() in BRAZILIAN_STATES:
        return {"city": match[1].strip(), "state": match[2].upper()}
    return None


def _plain_place(raw):
    return (1 < len(raw) <= 120 and re.fullmatch(r"[\wÀ-ÿ .'’-]+", raw)
            and any(char.isalpha() for char in raw) and not CONTROL.search(norm(raw))
            and norm(raw) not in {"sim", "s", "n", "ok", "oi", "ola", "isso", "pera", "nao sei", "cento"})


def parse_parts(message, previous=None, *, pending=False):
    """Accept explicit components anywhere, and an unlabelled locality only after its question."""
    previous = previous or {}
    raw = " ".join(message.strip().rstrip(".!").split())
    if not raw or len(raw) > 650 or "?" in raw:
        return {}
    correction = OLD_NUMBER.fullmatch(raw)
    if correction:
        # Correcting someone else's number is not evidence of which destination should change.
        old = _number(correction[1])
        if previous and any(old.get(key) != previous.get(key, False if key == "no_number" else None) for key in old):
            return {}
        return _number(correction[2])
    segments = [p.strip().rstrip(".") for p in re.split(r"\s*[,;\n]\s*", message.strip().rstrip(".!")) if p.strip()]
    pieces: dict[str, str | bool | None] = {}
    positional = False
    for index, segment in enumerate(segments):
        # Keep periods in abbreviations such as Av.; the street label is part of the address.
        value = re.sub(r"^(?:(?:é|e)\s+(?:na|no)\s+|(?:endereço|endereco)\s*:\s*)", "", segment, flags=re.IGNORECASE)
        if match := CEP.fullmatch(value):
            item = {"postal_code": normalize_postal_code(match[1])}
        elif item := _number(value):
            pass
        elif match := LABEL.fullmatch(value):
            label, content = norm(match[1]), match[2].strip()
            if label in {"uf", "estado"}:
                if content.upper() not in BRAZILIAN_STATES:
                    return {}
                item = {"state": content.upper()}
            elif label in {"cidade", "municipio"}:
                item = _city(content) or ({"city": content} if _plain_place(content) else {})
            elif label == "bairro":
                item = {"neighborhood": content} if _plain_place(content) else {}
            else:
                item = {"complement": content}
        elif STREET.match(value):
            street = re.fullmatch(r"(.+?\s+\S+?)\s+(?:(?:n[º°.]?|n[uú]mero)\s*)?(" + HOUSE + ")", value, re.IGNORECASE)
            item = {"street": street[1].strip() if street else value}
            if (index + 1 < len(segments) and _number(segments[index + 1])) or re.search(r"\b(?:km|br|ms|sp)\s*[- ]?\s*\d+$", norm(value)):
                street = None
                item = {"street": value}
            if street:
                item.update(_number(street[2]))
            positional = True
        elif REFERENCE.match(value):
            item = {"complement": value}
        elif item := _city(value):
            pass
        elif value.upper() in BRAZILIAN_STATES:
            item = {"state": value.upper()}
        elif (positional or pending) and _plain_place(value):
            field = missing_field({**previous, **pieces})
            if field in {"city", "neighborhood"}:
                item = {field: value}
            elif positional and not field:
                item = {"complement": value}
            else:
                return {}
        else:
            # Preserve older complete CSV addresses whose street has no standard prefix.
            if not pieces and len(segments) >= 4 and _plain_place(value) and _number(segments[1]):
                item = {"street": value}
                positional = True
            else:
                return {}
        prior_note = pieces.get("complement")
        next_note = item.get("complement") if item else None
        if isinstance(prior_note, str) and isinstance(next_note, str):
            item = {"complement": prior_note + ", " + next_note}
            pieces.pop("complement")
        if not item or any(key in pieces and pieces[key] != val for key, val in item.items()):
            return {}
        pieces.update(item)
    if any(isinstance(val, str) and len(val) > (160 if key in {"street", "complement"} else 120)
           for key, val in pieces.items()):
        return {}
    return pieces


def format_address(address):
    parts = [address["street"], address.get("number") or "s/n", address["neighborhood"],
             f'{address["city"]}/{address["state"]}']
    if address.get("complement"):
        parts.append(address["complement"])
    if address.get("postal_code"):
        parts.append("CEP " + address["postal_code"])
    return ", ".join(parts)


async def saved_addresses(db, tenant, phone, *, yesterday=False):
    """The authenticated contact can reference only their active CRM and fulfilled WhatsApp deliveries."""
    rows = (await db.execute(text("""
        WITH owner AS (
            SELECT id FROM customers WHERE tenant_id=:t AND whatsapp_e164=:phone
            AND active AND deleted_at IS NULL
        ), book AS (
            SELECT a.id::text AS key,a.label,a.address,0 AS priority
            FROM delivery_customer_addresses a JOIN owner ON owner.id=a.customer_id
            WHERE a.tenant_id=:t AND a.address IS NOT NULL AND a.label IS NOT NULL
            ORDER BY lower(a.label),a.id LIMIT 8
        ), previous AS (
            SELECT CASE WHEN :yesterday THEN 'yesterday-'||o.id::text ELSE 'previous' END AS key,
                   CASE WHEN :yesterday THEN 'Entrega de ontem às '||to_char(done.at AT TIME ZONE t.timezone,'HH24:MI')
                        ELSE 'Última entrega' END AS label,d.address,1 AS priority
            FROM delivery_order_details d JOIN owner ON owner.id=d.customer_id
            JOIN commercial_orders o ON (o.tenant_id,o.id)=(d.tenant_id,d.order_id)
            JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
            JOIN tenants t ON t.id=d.tenant_id
            LEFT JOIN LATERAL (
                SELECT e.created_at AS at FROM commercial_events e WHERE (e.tenant_id,e.entity_id)=(o.tenant_id,o.id)
                  AND e.entity='order' AND e.action='fulfilled' ORDER BY e.created_at LIMIT 1
            ) done ON true
            WHERE d.tenant_id=:t AND d.mode='delivery' AND d.intake_channel='whatsapp'
              AND o.origin='delivery' AND o.status='fulfilled' AND q.contact_e164=:phone AND d.address IS NOT NULL
              AND (NOT :yesterday OR CAST(done.at AT TIME ZONE t.timezone AS date)=CAST(now() AT TIME ZONE t.timezone AS date)-1)
            ORDER BY coalesce(done.at,o.created_at) DESC,o.id DESC LIMIT :cap
        )
        SELECT * FROM (SELECT * FROM book UNION ALL SELECT * FROM previous) AS choices
        ORDER BY priority,lower(label),key
    """), {"t": tenant, "phone": phone, "yesterday": yesterday, "cap": 8 if yesterday else 1})).mappings()
    result = []
    for row in rows:
        try:
            address = Address.model_validate(row["address"]).model_dump(mode="json")
        except ValidationError:
            continue
        # Detect edits/deletion between presenting the saved destination and the customer's consent.
        fingerprint = hashlib.sha256(json.dumps([row["label"], address], sort_keys=True).encode()).hexdigest()
        result.append({"key": row["key"], "label": row["label"], "stamp": fingerprint, "address": address})
    return result


def _choices(rows, state):
    draft = restart_destination(state)
    if not rows:
        return FIRST, draft
    refs = [{key: row[key] for key in ("key", "label", "stamp")} for row in rows]
    draft["address_choices"] = refs
    options = " · ".join(f"{i}. {r['label']}" for i, r in enumerate(refs, 1))
    return f"Tenho estes destinos salvos para este número: {options}. Qual quer usar? Também pode mandar um novo.", draft


async def prompt(db, tenant, phone, state):
    if state.get("address_parts"):
        return question(state["address_parts"]), state
    return _choices(await saved_addresses(db, tenant, phone), state)


async def _offer_saved(db, tenant, phone, state, body):
    choices = state.get("address_choices") or []
    text_value = norm(body).strip(" .!")
    yesterday = "ontem" in text_value or state.get("address_yesterday", False)
    rows = (await saved_addresses(db, tenant, phone, yesterday=True) if yesterday else await saved_addresses(db, tenant, phone))
    if not rows:
        prefix = "Não encontrei uma entrega concluída ontem para este número. " if yesterday else "Não encontrei um endereço salvo para este número. "
        return prefix + FIRST, restart_destination(state)
    index = re.fullmatch(r"(?:opcao\s+|endereco\s+)?(\d{1,2})", text_value)
    ref = None
    if choices and index and 0 < int(index[1]) <= len(choices):
        ref = choices[int(index[1]) - 1]
    else:
        matches = [r for r in (choices or rows) if norm(r["label"]) == text_value]
        if len(matches) == 1:
            ref = matches[0]
        elif SAVED.search(text_value):
            if yesterday:
                matches = [r for r in rows if r["key"].startswith("yesterday-")]
                if len(matches) == 1:
                    ref = matches[0]
                else:
                    reply, draft = _choices(rows, state)
                    draft["address_yesterday"] = True
                    return ("Houve mais de uma entrega ontem. " if matches else
                            "Não encontrei uma entrega concluída ontem. ") + reply, draft
            else:
                previous = next((r for r in rows if r["key"] == "previous"), None)
                if previous and re.search(r"ultima|mesmo", text_value):
                    ref = previous
                elif len(rows) == 1:
                    ref = rows[0]
    current = next((r for r in rows if ref and (r["key"], r["stamp"]) == (ref["key"], ref["stamp"])), None)
    if not current:
        reply, draft = _choices(rows, state)
        if yesterday:
            draft["address_yesterday"] = True
        return ("Os endereços salvos mudaram. " if ref else "") + reply, draft
    draft = restart_destination(state)
    draft["address_selection"] = {key: current[key] for key in ("key", "stamp")}
    return f'Confirma a entrega em {format_address(current["address"])}?', draft


async def apply_parts(db, tenant, state, parts):
    draft = restart_destination(state)
    if missing_field(parts):
        draft["address_parts"] = parts
        return question(parts), draft
    try:
        address = Address.model_validate(parts)
    except ValidationError:
        return "Preciso conferir esse endereço. " + FIRST, draft
    try:
        # This uses the same tenant policy as the final signed quote. The fee remains provisional.
        await delivery_logistics.quote_delivery(db, tenant, address, require_coverage=True)
    except HTTPException as error:
        recovered = coverage_error(error, draft)
        if recovered:
            return recovered
        raise
    draft["address"] = address.model_dump(mode="json")
    return None, draft


def coverage_error(error, state):
    if error.status_code != 422:
        return None
    detail = error.detail
    split = state.get("split_order", {})
    first = f' O primeiro pedido, {split["first_order"]}, continua registrado.' if split.get("first_order") else ""
    if detail == "Este bairro está fora da área de entrega":
        return "Esse bairro fica fora da nossa área de entrega. Quer usar outro endereço para este pedido?" + first, restart_destination(state)
    if detail == "O estabelecimento ainda não configurou a cobertura de entrega":
        return "Ainda não consigo confirmar cobertura para entrega. A equipe pode conferir se você escrever *atendente*." + first, restart_destination(state)
    return None


async def respond(db, tenant, phone, body, state):
    """Return (text, draft), (None, draft) to advance, or None to let other intents run."""
    value = norm(body).strip(" .!?")
    stage = state.get("stage")
    divided = SPLIT.search(value)
    has_cart = bool(state.get("items"))
    if not has_cart:
        if state.get("last_order") and (RESET.search(value) or OLD_NUMBER.fullmatch(body.strip(" .!"))):
            return (("O pedido já foi registrado. Para verificar a mudança do endereço com a equipe, "
                    "escreva *atendente*. A alteração ainda precisa ser confirmada."), state)
        return None
    if divided and "minha mae" in value and sum(line["quantity"] for line in state["items"]) <= 1:
        divided = None
    if divided or state.get("address_split"):
        draft = restart_destination(state)
        if state.get("address_split") and SINGLE.fullmatch(value):
            if draft.get("mode") != "delivery":
                return None, draft
            return "Certo, será um destino para todos os itens. " + FIRST, draft
        draft["address_split"] = state.get("address_split") or True
        return (("Para entregar em locais diferentes, precisamos separar os pedidos. Quer seguir com todos "
                "os itens em um único endereço ou falar com a equipe? Para escolher um destino, diga "
                "“tudo no mesmo endereço”."), draft)
    if state.get("mode") != "delivery" or stage not in {"address", "exchange", "payment", "change", "confirm"}:
        return None
    if MAP.search(value):
        return (("O ponto do mapa pode ajudar como referência. Qual é a rua e o número do destino "
                "em que você vai receber o pedido?"), restart_destination(state))
    selection = state.get("address_selection")
    if selection and value in {"sim", "s", "isso", "confirmo", "e esse", "nesse mesmo", "correto", "pode ser", "esse mesmo"}:
        dated = selection["key"].startswith("yesterday-")
        rows = (await saved_addresses(db, tenant, phone, yesterday=True) if dated else await saved_addresses(db, tenant, phone))
        current = next((r for r in rows if (r["key"], r["stamp"]) == (selection["key"], selection["stamp"])), None)
        if current:
            return await apply_parts(db, tenant, state, current["address"])
        reply, draft = _choices(rows, state)
        if dated:
            draft["address_yesterday"] = True
        return "O cadastro mudou desde a sua escolha. " + reply, draft
    if selection and value in {"nao", "n", "outro", "nao e esse", "esse nao"}:
        return "Certo. " + FIRST, restart_destination(state)
    refs = state.get("address_choices", [])
    if SAVED.search(value) or any(norm(r["label"]) == value for r in refs) or (refs and re.fullmatch(r"(?:opcao |endereco )?\d{1,2}", value)):
        return await _offer_saved(db, tenant, phone, state, body)
    if RESET.search(value):
        # An explicit replacement in this message starts from an empty destination.
        replacement = re.search(r"(?:para |pra |\s[ée] |:\s*|,\s*)((?:rua|r\.|avenida|av\.|travessa|"
                                r"estrada|rodovia|s[ií]tio|fazenda)\s+.+)$", body, re.IGNORECASE)
        draft = restart_destination(state)
        if replacement and (parts := parse_parts(replacement[1])):
            return await apply_parts(db, tenant, draft, parts)
        return FIRST, draft
    previous = state.get("address") or state.get("address_parts", {})
    parts = parse_parts(body, previous, pending=stage == "address")
    if not parts:
        if OLD_NUMBER.fullmatch(body.strip(" .!")):
            return "Esse número anterior difere do endereço do pedido. Qual é o endereço correto?", restart_destination(state)
        # Let customer questions, mode changes, cart edits and cancellation reach their own handlers.
        return None
    if (stage != "address" and set(parts) <= {"number", "no_number", "postal_code"}
            and not OLD_NUMBER.fullmatch(body.strip(" .!"))
            and not re.match(r"^(?:n[úu]mero|n[º°]|cep)\s*", body, re.IGNORECASE)):
        return None
    return await apply_parts(db, tenant, state, merge_parts(previous, parts))


def merge_parts(previous, parts):
    # A different street is a new destination, not a patch to the old apartment or city.
    if "street" in parts and previous.get("street") and norm(parts["street"]) != norm(previous["street"]):
        previous = {}
    combined = {k: v for k, v in previous.items() if k in POSTAL_FIELDS}
    if "postal_code" not in parts and any(k in parts and k in combined and parts[k] != combined[k]
                                          for k in ("street", "neighborhood", "city", "state")):
        combined.pop("postal_code", None)
    combined.update(parts)
    return combined
