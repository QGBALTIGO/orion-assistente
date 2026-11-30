"""Two separately quoted one-unit deliveries requested by one verified contact."""
import re

from app import delivery_conversation_address as address
from app.delivery_conversation_edits import without_offer
from app.delivery_conversation_progress import clarify
from app.qr_commerce_understanding import norm

ACCEPT = {"separar", "separa", "sim", "sim separar", "pode separar", "uma em cada", "um em cada"}
LEG = re.compile(r"\b(?:primeir[ao]|segund[ao]|a minha|o meu|pra mim|a dela|o dela|minha mae)\b")
BOTH = re.compile(r"\b(?:as duas|os dois|ambos|ambas|dois pedidos|duas entregas)\b")
ONE = re.compile(r"\b(?:uma|um|delas|deles)\b")
METHODS = {"pix": "pix", "dinheiro": "cash", "debito": "debit_card", "credito": "credit_card"}
EDIT_CART = re.compile(r"^(?:(?:na verdade|melhor|so) (?:quero )?\d|"
                       r"(?:adiciona|acrescenta|inclui|tira|remove|troca|troque|muda|altera)\b)")
REVIEW = {"revisar", "tentar novamente", "rever o pedido", "rever", "pode revisar"}
DEST_TEXT = re.compile(r"^\s*(?:a|o|para a|pra minha)\s+(?:dela|segund[ao]|(?:minha )?m[aã]e)"
                       r"(?:\s+entrega)?\s*(?:vai|[ée]|fica)?\s*(?:(?:nesse |no |neste )?endere[çc]o)?"
                       r"\s*(?:na |no |em )?[:,-]?\s*(.+)$", re.IGNORECASE)
OWN_DEST = re.compile(r"^(?:a minha|o meu|[ao] primeir[ao](?: entrega| pedido)?)\s+(?:fica |vai |[ée] )?"
                      r"(?:para |pra |em |na |no )?(.+)$", re.IGNORECASE)
NAME = re.compile(r"^(?:me chamo |meu nome [ée] |(?:o )?nome (?:dela |dele )?[ée] |(?:ela|ele) se chama )", re.IGNORECASE)
CANCEL_SECOND = {"cancela o segundo", "cancela a segunda", "cancelar o segundo", "cancela essa segunda entrega"}
NOT_A_NAME = {"sim", "ok", "isso", "a segunda", "a dela", "o meu", "minha mae", "eu", "eu mesmo", "eu mesma",
              "separar", "separa", "continuar", "troco", "obrigado", "obrigada", "oi", "ola"}



def _target(value):
    legs = set()
    for part in LEG.findall(value):
        legs.add(2 if part in {"segunda", "segundo", "a dela", "o dela", "minha mae"} else 1)
    return next(iter(legs)) if len(legs) == 1 else None


def _split_cart(state):
    lines = state.get("items", [])
    return len(lines) == 1 and lines[0]["quantity"] == 2


def unit_matches(state, lines):
    split = state.get("split_order")
    return not split or (len(lines) == 1 and str(lines[0]["variant_id"]) == split["variant_id"]
                         and lines[0]["quantity"] == 1)


def pending_question(state):
    split = state.get("split_order", {})
    if split.get("assign_payment"):
        return "Em qual pedido fica esse pagamento: no primeiro ou no segundo?"
    if split.get("leg") == 2 and not split.get("has_recipient"):
        return "Quem vai receber a segunda entrega? Pode dizer só o nome da pessoa."
    if state.get("stage") == "split_verify_address":
        return f'Para a segunda entrega, confirma {address.format_address(split["second_parts"])}?'
    if state.get("stage") == "split_retry":
        return "Para rever esse rascunho nas condições atuais, escreva *revisar*."
    return None


def _resume(draft, split):
    draft["split_order"] = split
    return None, draft


def _payments(body, value, state, split, shop):
    """'uma no dinheiro' does not select a recipient, even if the previous preference was Pix."""
    methods = {mapped for word, mapped in METHODS.items() if re.search(r"\b" + word + r"\b", value)}
    target = _target(value)
    many = bool(BOTH.search(value))
    choice = split.get("assign_payment")
    if not methods and not (choice and target):
        return None
    if not (target or many or ONE.search(value) or choice):
        return None
    if len(methods) > 1 or (("nao " in value or value.startswith("n ")) and
                             not re.match(r"^(?:nao|n)[, ]+(?:deixa|coloca|troca|quero|muda)\b", value)):
        return "Qual forma vale para a primeira entrega e qual vale para a segunda? Pode me dizer uma de cada vez.", state
    if "?" in body:
        return None
    method = next(iter(methods), choice)
    if method not in shop["payment_methods"]:
        return "Essa forma não está habilitada para a loja. Qual você prefere para essa entrega?", state
    draft = without_offer(state)
    if not many and not target:
        split["assign_payment"] = method
        draft["split_order"] = split
        return "Em qual pedido fica esse pagamento: no primeiro ou no segundo?", draft
    if split["leg"] == 2 and (target == 1 or many):
        return ((f'O primeiro pedido, {split["first_order"]}, já foi registrado. Para alterar o pagamento dele, '
                "a equipe precisa verificar. Qual forma quer usar no segundo?"), state)
    split.pop("assign_payment", None)
    if many or target == split["leg"]:
        draft["payment_preference"] = method
        draft.pop("change_for_cents", None)
    if split["leg"] == 1 and (many or target == 2):
        split["second_payment"] = method
    if state.get("stage") in {"split_recipient", "split_retry"}:
        draft["split_order"] = split
        return "Anotei a forma de pagamento. " + ("Quem vai receber a segunda entrega?"
                 if state["stage"] == "split_recipient" else "Para rever o rascunho, escreva *revisar*."), draft
    return _resume(draft, split)


async def respond(db, tenant, phone, body, state, shop, available_modes):
    value = norm(body).strip(" .!?")
    split = dict(state.get("split_order") or {})
    if not split:
        if state.get("address_split") != "offer":
            if not (address.SPLIT.search(value) and _split_cart(state) and "delivery" in available_modes):
                return None
            draft = address.restart_destination(state)
            draft["address_split"] = "offer"
            return (("Consigo separar uma unidade para cada endereço. Cada pedido terá seu frete, pagamento "
                    "e confirmação. Podemos começar pelo seu. Para aceitar, diga *separar* ou informe "
                    "qual destino é o seu. Se preferir um destino só, diga “tudo no mesmo endereço”."), draft)
        own = OWN_DEST.match(body)
        defines_dest = (own and (address.SAVED.search(value) or address.parse_parts(own[1]))) or DEST_TEXT.match(body)
        defines_payment = BOTH.search(value) and re.search(r"\b(?:pix|dinheiro|debito|credito)\b", value)
        if value not in ACCEPT and not (defines_dest or defines_payment):
            return None
        if not _split_cart(state) or "delivery" not in available_modes:
            return "A entrega ou o carrinho mudou. Confira os itens antes de separar os pedidos.", address.restart_destination(state)
        state = address.restart_destination(state)
        key = state["items"][0]["variant_id"]
        state.update(items=[{"variant_id": key, "quantity": 1}], mode="delivery")
        for field in ("accept_exchange", "change_for_cents", "payment_preference"):
            state.pop(field, None)
        split = state["split_order"] = {"leg": 1, "variant_id": key}
        if value in ACCEPT:
            return None, state
    if state.get("paused") or state.get("on_hold"):
        return None
    if split["leg"] == 2 and value in CANCEL_SECOND:
        return (f'O rascunho da segunda entrega foi cancelado. O primeiro pedido, {split["first_order"]}, continua registrado.',
                {"last_order": split["first_order"]})
    if split["leg"] == 2 and value in {"cancela o primeiro", "cancela a primeira", "cancelar o primeiro"}:
        return ((f'O primeiro pedido, {split["first_order"]}, já foi registrado. A equipe precisa verificar o cancelamento. '
                'Para falar com ela, escreva *atendente*.'), state)
    if re.search(r"\b(?:cancel\w*|desist\w*|atendente|humano|status)\b", value):
        return None
    if state.get("stage") == "split_retry":
        if value in REVIEW:
            draft = without_offer(state)
            draft.pop("stage", None)
            return _resume(draft, split)
        if value in {"sim", "confirmo", "pode confirmar"}:
            return retry(state, "Precisamos rever as condições antes de uma nova confirmação.")
    pay = _payments(body, value, state, split, shop)
    if pay is not None:
        return pay
    if split.get("assign_payment") and value in {"sim", "ok", "confirmo", "pode confirmar", "continuar"}:
        return pending_question(state), state
    if split["leg"] == 1 and (match := DEST_TEXT.match(body)):
        facts = address.parse_parts(match[1], split.get("second_parts"), pending=True)
        if facts:
            second = address.merge_parts(split.get("second_parts", {}), facts)
            split["second_parts"] = second
            return ("Guardei os dados para conferir na segunda entrega. Vamos concluir primeiro o seu pedido.",
                    {**state, "split_order": split})
    if split["leg"] == 1 and (own := OWN_DEST.match(body)):
        facts = address.parse_parts(own[1], state.get("address_parts"), pending=False)
        if address.SAVED.search(value) or facts:
            return await address.respond(db, tenant, phone, own[1], state)
    if address.SPLIT.search(value):
        return ("Vamos confirmar uma unidade por vez. Neste momento estamos no " +
                ("primeiro" if split["leg"] == 1 else "segundo") + " pedido.", state)
    if split["leg"] == 2 and not split.get("has_recipient"):
        current = {**state, "stage": "split_recipient", "split_order": split}
        facts = address.parse_parts(body, split.get("second_parts"), pending=False)
        if facts:
            split["second_parts"] = address.merge_parts(split.get("second_parts", {}), facts)
            return "Guardei o destino. Quem vai receber a segunda entrega?", current
        name = NAME.sub("", body.strip(), count=1)
        if (not 2 <= len(name) <= 100 or not re.fullmatch(r"[^\W\d_]+(?:[ '’-][^\W\d_]+){0,7}", name)
                or norm(name) in NOT_A_NAME or address.CONTROL.search(norm(name))):
            return clarify(pending_question(current), current)
        split["has_recipient"] = True
        draft = without_offer(current)
        draft["customer_name"] = name
        draft["stage"] = "address"
        if split.get("second_parts"):
            # Even an early, fully typed destination gets a dedicated confirmation on its own leg.
            facts = split["second_parts"]
            if not address.missing_field(facts):
                draft["stage"] = "split_verify_address"
                return f"Para a segunda entrega, confirma {address.format_address(facts)}?", draft
            draft["address_parts"] = facts
            return address.question(facts), draft
        return _resume(draft, split)
    if state.get("stage") == "split_verify_address":
        if value in {"sim", "confirmo", "isso", "nesse mesmo"}:
            draft = without_offer(state)
            draft["stage"] = "address"
            # Check the actual tenant policy after the recipient confirms the saved fragment.
            return await address.apply_parts(db, tenant, draft, split["second_parts"])
        if value in {"nao", "n", "outro", "endereco errado", "nao e esse"}:
            split.pop("second_parts", None)
            draft = address.restart_destination(state)
            draft["split_order"] = split
            return address.FIRST, draft
        return clarify("Esse é o endereço da segunda entrega? Pode responder sim ou não.", state)
    if EDIT_CART.match(value) and not re.search(r"\b(?:endereco|bairro|numero|complemento|pagamento|troco|forma|pix|dinheiro|cartao)\b", value):
        return (("Separei uma unidade para cada pedido. Para trocar essa divisão, você pode cancelar o "
                "rascunho atual antes de escolher os itens de novo."), state)
    return None


def receipt(state, reply, code):
    split = state.get("split_order")
    if not split:
        return reply, {"last_order": code}
    if split["leg"] == 2:
        return reply + f'\nPrimeiro pedido: {split["first_order"]}. Segundo pedido: {code}.', {
            "last_order": code, "split_completed": [split["first_order"], code]}
    next_leg = {**split, "leg": 2, "first_order": code}
    draft = {"stage": "split_recipient", "last_order": code, "split_order": next_leg, "mode": "delivery",
             "items": [{"variant_id": split["variant_id"], "quantity": 1}]}
    if split.get("second_payment"):
        draft["payment_preference"] = split["second_payment"]
    return reply + "\n\nAgora vamos à segunda unidade. Quem vai receber essa entrega?", draft


def retry(state, explanation):
    split = state["split_order"]
    first = f' O primeiro pedido, {split["first_order"]}, continua registrado.' if split["leg"] == 2 else ""
    draft = {**without_offer(state), "stage": "split_retry"}
    return explanation + first + " Para rever esse rascunho, escreva *revisar*.", draft
