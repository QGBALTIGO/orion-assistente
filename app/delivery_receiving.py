"""Resolve how a cart is received, keeping refusals separate from consent."""
from dataclasses import dataclass
import re

from app.delivery_conversation_address import SUGGESTION_FIELDS
from app.qr_commerce_understanding import norm


MODES = ("pickup", "delivery")
PICKUP = re.compile(
    r"\b(?:retir(?:a(?:da|r)?|o)|busc(?:a(?:r)?|o)|pegar (?:ai|aqui|no (?:balcao|local))|"
    r"(?:vou|ir|passo|passar) (?:ate )?ai|no balcao)\b"
)
DELIVERY = re.compile(
    r"\b(?:entreg(?:a(?:r|m)?|uem?)|traz(?:er)?|traga|levar (?:aqui|la|em casa)|"
    r"(?:receber|recebo) (?:aqui|em casa)|em casa|a domicilio|manda (?:aqui|pra mim|pra ca))\b"
)
NEGATION = re.compile(r"\b(?:nao|nunca|nem|sem (?:chance|condicoes)|impossivel)\b")
AFTER_NEGATION = re.compile(r"^\s+(?:(?:eu|mesmo)\s+)?(?:nao|nem|impossivel)\b")
NEGATIVES = re.compile(
    r"^(?:(?:olha|mas|eu|ja|que|falei|disse|avisei|moco|cara|ai|poxa|obrigad[oa]|"
    r"de novo|outra vez|quantas vezes|preciso dizer)\s+)*(?:nao(?: mesmo)?|negativo)"
    r"(?: (?:posso|consigo|quero|da|rola|obrigad[oa]|mesmo|de novo|cara|moco|nao))*$"
)
INFO = re.compile(r"\b(?:quanto|quando|horario|preco|frete|taxa|prazo|demora|onde|qual|porque|por que)\b")
UNCERTAIN = re.compile(r"\b(?:talvez|nao sei|nao tenho certeza|se der|ainda vou ver|vou ver se)\b")
POSITIVE = re.compile(r"^(?:sim|pode|consigo|consigo sim|posso|da sim|tudo bem|combinado|pode ser|ok|beleza)$")


def words(text):
    value = norm(text)
    aliases = {"n":"nao", "nn":"nao", "nau":"nao", "ñ":"nao", "aki":"aqui", "aq":"aqui",
               "ksa":"casa", "kza":"casa", "p":"pra", "vcs":"voces", "ñao":"nao",
               "intrega":"entrega", "entregah":"entrega", "retiraah":"retirar"}
    value = re.sub(r"\b(?:n[aã]+o+|n+a+o)\b", "nao", value)
    value = re.sub(r"\b\w+\b", lambda m: aliases.get(m[0], m[0]), value)
    return re.sub(r"\s+", " ", value).strip()


@dataclass(frozen=True)
class Preference:
    wanted: str | None = None
    refused: tuple[str, ...] = ()
    uncertain: bool = False
    bare_no: bool = False
    bare_yes: bool = False


def preference(body, *, choosing=False):
    value = words(body)
    plain = re.sub(r"[^a-z0-9 ]", " ", value)
    plain = " ".join(plain.split())
    if not plain or INFO.search(plain):
        return Preference()
    if UNCERTAIN.search(plain):
        return Preference(uncertain=choosing)
    bare_no = bool(NEGATIVES.fullmatch(plain))
    bare_yes = bool(POSITIVE.fullmatch(plain))
    # The standalone "não" in "não, pode mandar" answers the offered mode.
    # Negation inside "não pode mandar" applies to the following verb.
    clauses = re.split(r"[,;.!?]|\b(?:mas|porem|em vez disso)\b", value)
    choices: set[str] = set()
    denied: set[str] = set()
    for clause in clauses:
        clause = clause.strip()
        if "?" in value and re.match(
                r"^(?:(?:eu )?(?:posso|consigo)|da (?:para|pra)|tem como|e possivel|(?:voce[s]?|vcs) entrega[m]?)\b",
                clause):
            continue
        hits = sorted((m.start(), m.end(), mode) for mode, pattern in (("pickup", PICKUP), ("delivery", DELIVERY))
                      for m in pattern.finditer(clause))
        for idx, (start, end, mode) in enumerate(hits):
            begin = hits[idx-1][1] if idx else 0
            finish = hits[idx+1][0] if idx+1 < len(hits) else len(clause)
            before, after = clause[begin:start], clause[end:finish]
            negative = bool(NEGATION.search(before) or AFTER_NEGATION.match(after))
            # Adjacent words can describe a single receiving option ("ir aí buscar").
            if idx and mode == hits[idx-1][2] and not before.strip() and mode in denied:
                negative = True
            (denied if negative else choices).add(mode)
    if not choices and not denied and choosing:
        if re.search(r"\b(?:manda|mandar|mande)\b", plain) and not UNCERTAIN.search(plain):
            if re.search(r"\bnao (?:pode |e (?:para|pra) )?mandar\b", plain):
                denied.add("delivery")
            elif "," in value or re.search(r"^(?:pode (?:mandar|trazer)|manda (?:sim|pra mim))$", plain):
                choices.add("delivery")
    if len(choices) > 1 or choices & denied:
        return Preference(uncertain=True)
    return Preference(next(iter(choices), None), tuple(mode for mode in MODES if mode in denied),
                      bare_no=bare_no, bare_yes=bare_yes)


def allowed_modes(shop, items, state):
    ids = {line["variant_id"] for line in state.get("items", [])}
    selected = [row for row in items if str(row["variant_id"]) in ids]
    if len(selected) != len(ids):
        return []
    return [mode for mode in MODES if shop.get("allow_" + mode)
            and all(row.get("allow_" + mode, True) for row in selected)]


def modes_question(options):
    if options == ["pickup"]:
        return "Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?"
    if options == ["delivery"]:
        return "Essa compra está disponível para entrega. Você quer receber em casa?"
    if len(options) > 1:
        return "Você prefere receber em casa ou retirar no local?"
    return "Neste momento, esses itens não têm uma forma de recebimento em comum."


def clear_quote(state):
    return {k:v for k,v in state.items() if k not in {"proposal", "summary", "delivery_presentation_id"}}


def blocked(state, options, wanted, refused):
    draft = clear_quote(state)
    prior = draft.get("receiving_block") or {}
    previous_refusals = set(prior.get("refused", []))
    previous_refusals.update(refused)
    reason = {"wanted": wanted or prior.get("wanted"), "refused": sorted(previous_refusals), "available": options}
    draft.pop("mode", None)
    draft.pop("requested_mode", None)
    draft.update(stage="receiving_blocked", receiving_block=reason)
    if prior and prior.get("wanted") == reason["wanted"] and prior.get("available") == options and (
            prior.get("refused") == reason["refused"] or all(mode in previous_refusals for mode in options)):
        if prior.get("acknowledged"):
            reason["acknowledged"] = True
            return None, draft
        reason["acknowledged"] = True
        return "Entendi. Deixei seu pedido em aberto. Se quiser falar com a equipe, escreva *atendente*.", draft
    if options == ["pickup"]:
        reply = "Entendi. Para os itens do seu pedido só temos retirada no local, então não consigo confirmar uma entrega."
    elif options == ["delivery"]:
        reply = "Entendi. Esses itens estão disponíveis apenas para entrega. Não consigo combinar uma retirada."
    elif not options:
        reply = "Os itens escolhidos não têm uma forma de recebimento em comum."
    elif all(mode in previous_refusals for mode in options):
        reply = "Entendi que nenhuma das opções serve para você agora. O pedido ficou em aberto."
    else:
        reply = "Entendi. Não vou seguir com essa opção."
    remaining = [mode for mode in options if mode not in previous_refusals]
    if not reason["wanted"] and len(options) > 1 and len(remaining) == 1:
        alternative = "receber em casa" if remaining[0] == "delivery" else "retirar no local"
        return reply + " Você prefere " + alternative + "?", draft
    return reply + " Se quiser conversar com a equipe, escreva *atendente*.", draft


def resolve(body, state, shop, items):
    """Return (reply, draft). A null reply on an accepted mode advances checkout."""
    if not state.get("items") or state.get("partial_items") or state.get("choices"):
        return None
    choosing = state.get("stage") in {"mode", "receiving_blocked"}
    decision = preference(body, choosing=choosing)
    options = allowed_modes(shop, items, state)
    previous = state.get("receiving_block") or {}
    wanted, denied = decision.wanted, set(decision.refused)
    if choosing and decision.bare_no and not denied and not wanted:
        if len(options) == 1:
            denied.add(options[0])
        elif previous:
            denied.update(previous.get("refused", []))
        else:
            return "Tudo bem. Você está recusando a entrega, a retirada ou prefere deixar para depois?", state
    if choosing and decision.bare_yes and not wanted:
        remaining = [m for m in options if m not in previous.get("refused", [])]
        if len(remaining) == 1 and (not previous or len(options)>1):
            wanted = remaining[0]
    if decision.uncertain and choosing:
        return "Posso aguardar. Para seguir, me diga qual forma de recebimento você escolheu.", state
    if wanted and wanted in options:
        if not choosing and state.get("mode") == wanted:
            return None
        draft = clear_quote(state)
        draft.pop("receiving_block", None)
        draft.pop("requested_mode", None)
        if wanted == "pickup":
            for key in SUGGESTION_FIELDS | {"address", "scheduled_at", "schedule_request", "schedule_choices"}:
                draft.pop(key, None)
        draft["mode"] = wanted
        return None, draft
    if wanted or denied or (choosing and previous and decision.bare_yes):
        return blocked(state, options, wanted, denied)
    return None
