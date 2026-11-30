"""Detect an unchanged commercial question across turns, independently of wording."""
from copy import deepcopy

HINTS = {
    "name": "Como posso chamar você neste pedido? Pode ser só o primeiro nome.",
    "mode": "Para continuar, me diga se quer receber em casa ou retirar no local.",
    "address": "Vamos por partes. ",
    "exchange": "Para esse item preciso saber se você tem o vasilhame vazio para trocar.",
    "payment": "Precisamos escolher uma forma de pagamento que a loja aceita.",
    "change": "Se tiver o valor exato, diga “sem troco”. Se precisar de troco, diga o valor que vai entregar.",
    "split_recipient": "Para quem vai a segunda unidade? Pode dizer só o nome dessa pessoa.",
    "split_verify_address": "Esse é o destino da segunda entrega? Você também pode dizer que quer outro endereço.",
    "choices": "Para escolher, use o tamanho ou o número que aparece ao lado da opção.",
    "quantity_for": "Quantas unidades você quer levar dentro do saldo disponível?",
}
TRACKED = ("stage", "items", "customer_name", "mode", "address", "address_parts", "address_choices",
           "address_selection", "accept_exchange", "payment_preference", "change_for_cents",
           "choices", "quantity_for", "partial_items", "address_split", "split_order")


def milestone(state):
    if state.get("paused") or state.get("on_hold"):
        return None
    kind = next((key for key in ("quantity_for", "choices") if state.get(key)), state.get("stage"))
    if kind not in HINTS:
        return None
    # Snapshot only transient memory. No customer content belongs in diagnostics.
    return kind, deepcopy({key:state[key] for key in TRACKED if key in state})


def clarify(reply, state):
    return reply, {**state, "_question_reissued": True}


def observe(before, previous_attempts, reply, state):
    reissued = state.pop("_question_reissued", False)
    after = milestone(state)
    if not reissued or not before or before != after or not reply:
        if previous_attempts and (reply or before != after):
            state.pop("question_attempts", None)
        return reply, state
    attempts = min(previous_attempts + 1, 4)
    state["question_attempts"] = attempts
    if attempts == 2:
        if after[0] == "address":
            return HINTS["address"] + reply, state
        if after[0] == "mode":
            # Keep the offer derived from this store/product. Never advertise
            # both modalities to a shop offering just one.
            return "Se essa opção não serve, pode me dizer. " + reply, state
        return HINTS[after[0]] + " " + reply if after[0] in {"choices", "payment"} else HINTS[after[0]], state
    if attempts == 3:
        return ("Seu pedido ficou em aberto. Podemos continuar quando você tiver essa informação. "
                "Se preferir ajuda da equipe, escreva *atendente*."), state
    if attempts == 4:
        return None, state
    return reply, state
