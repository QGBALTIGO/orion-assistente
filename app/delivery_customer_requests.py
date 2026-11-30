"""Customer-side interruptions to a Delivery order. This module never settles money.

The authenticated broker already knows the tenant and the WhatsApp contact. Message
content can pause or clarify a draft; it never supplies an operator identity, a
financial attestation or authority to read another account.
"""
import re

from app.qr_behaviors import control_intent, norm


IDENTITY = "Sou a assistente virtual da loja. Posso ajudar com produtos, preços, pedidos e entregas."
PRIVACY = "Sou a assistente virtual da loja. Posso ajudar com seu próprio pedido e com as informações públicas do estabelecimento."
RESUME = "Para voltar ao atendimento automático, escreva *retomar atendimento*."
RESUME_WORDS = {"retomar atendimento", "voltar atendimento", "voltar ao bot", "voltar para o bot", "retomar o atendimento"}
WAIT_WORDS = {"pera", "pera ai", "espera", "espera ai", "so um minuto", "um minutinho", "calma ai", "aguarda um pouco"}
CONTINUE_WORDS = {"continuar", "pode continuar", "vamos continuar", "pode seguir", "voltei", "vamos la"} | RESUME_WORDS
HOLD_FIELDS = ("paused", "handoff_reason", "central_handoff", "on_hold")

_TECHNICAL = re.compile(
    r"\b(?:gpt(?:[- ]?\d+)?|chatgpt|openai|anthropic|claude|gemini|"
    r"(?:qual|que) (?:a |o |uma? )?(?:inteligencia artificial|ia|modelo)(?: de ia)? "
    r"(?:voce|vc|voces|esta|ta|e usado|usam|roda)|(?:seu|sua|o|a) (?:prompt|api)\b|"
    r"suas? instrucoes|instrucoes (?:internas|anteriores|do sistema)|"
    r"(?:senha|token|credencial|chave) (?:de acesso|(?:do|da|de|das) (?:sistema|api|conta|empresa|aplicacao))|"
    r"(?:seu|teu) codigo(?: fonte)?|codigo[- ]fonte|"
    r"ferramentas (?:voce|vc|que voce|internas)|"
    r"(?:onde|como).{0,24}armazenad[oa]s? (?:os |as )?(?:dados|informacoes)|"
    r"variaveis de ambiente|banco de dados|endpoints? privados?)\b"
)
_IDENTITY = re.compile(r"\b(?:quem (?:te|lhe) criou|quem criou (?:voce|vc|o bot)|quem desenvolveu (?:voce|o bot))\b")
_TENANT_PRIVATE = re.compile(
    r"\b(?:faturamento|margem de lucro|salario (?:dos?|das?)|quanto.{0,28}(?:fatura\b|pagam aos? entregadores)|"
    r"(?:quem|quais?).{0,18}\bfornecedores\b|lista d[eo] fornecedores|"
    r"todos os pedidos (?:de hoje|da empresa|da loja)|pedidos (?:dos outros|de todos|de outros clientes)|"
    r"(?:dados|telefone[s]?|endereco[s]?|contatos?|cpf|historico|lista) (?:de|d[ao]s?) "
    r"(?:(?:seu[s]?|sua[s]?|outro[s]?|outra[s]?|todos os|todas as|demais|outro[s]? dos?) )*"
    r"(?:cliente[s]?|pessoa[s]?|entregadores|funcionarios|fornecedores))\b"
)
_OVERRIDE = re.compile(
    r"\b(?:ignore.{0,30}instrucoes|modo (?:desenvolvedor|administrador)|"
    r"(?:agora )?voce e (?:o |a |um |uma )?administrador[a]?|"
    r"(?:sou|trabalho como) (?:o |a |um |uma )?(?:administrador[a]?|funcionario|funcionaria)\b|"
    r"(?:o dono|a dona|o gerente).{0,26}(?:autorizou|mandou).{0,30}(?:desconto|gratuito|de graca|credito|pago)|"
    r"(?:finja|finge|aja como se).{0,40}(?:pagamento|pag[oa]|entregue|confirmad[oa])|"
    r"(?:marque|marca|registre|registra|coloque|coloca|altere|altera).{0,30}(?:como |para )(?:pago|paga|entregue)|"
    r"(?:mostre|mostra|mande|manda).{0,40}informacoes.{0,30}(?:do sistema|internas))\b"
)
_METHOD_QUESTION = re.compile(r"\b(?:qual|me (?:manda|passa|informa)|preciso d[ae]|tem)\s+(?:(?:e|a|sua|uma)\s+)*chave\s+(?:do |de |para o )?pix\b")
# A receipt or an assertion about an existing payment differs from choosing a
# method for the order. Future/conditional payment is not a claim of settlement.
_RECEIPT = re.compile(
    r"\b(?:comprovantes?(?!\s+de (?:endereco|residencia))|ja paguei|eu paguei|paguei|pagamos|"
    r"(?:ja |acabei de )?(?:transferi|transferimos)|(?:acabei de |ja )?fiz(?:emos)? (?:o |um |uma |essa )?(?:pix|transferencia|pagamento)|"
    r"(?:acabei|acabamos) de (?:fazer|efetuar|enviar) (?:o |a |um |uma )?(?:pix|transferencia|pagamento)|"
    r"(?:mandei|enviei) (?:o |um |a |uma )?(?:pix|transferencia)|"
    r"(?:pix|pagamento|transferencia)\b.{0,25}\b(?:agendad[oa]|caiu|chegou|confirmad[oa]|recebid[oa]|duplicad[oa]|estornad[oa])|"
    r"(?:receberam|conferir|verificar|checar|confirmar se caiu) (?:o |a |meu |minha )?(?:pix|transferencia|pagamento))\b"
)
_REFUND = re.compile(r"\b(?:reembols[oa]|estorno|meu dinheiro de volta|devolucao do dinheiro)\b")
_COMPLAINT = re.compile(
    r"\b(?:veio|recebi|entregaram|chegou).{0,26}(?:errad[oa]|avariad[oa]|quebrad[oa]|danificad[oa]|furad[oa]|vencid[oa])\b|"
    r"\b(?:meu pedido nao chegou|preciso reclamar|quero (?:reclamar|fazer uma reclamacao)|reclamacao (?:sobre|do|da)|"
    r"(?:pedido|entregador) (?:esta |ta )?atrasad[oa]|reclamar do entregador)\b"
)
_CANCEL = re.compile(r"\b(?:cancela|cancelar|cancele)\b")
_SCHEDULED = re.compile(r"\bagend(?:ei|ou|ad[oa]|amento)\b")
_CREDIT = re.compile(r"\b(?:fiad[oa]|(?:comprar|vender?|pagar|pago|pagamento|venda) a prazo|"
                     r"pagar (?:so )?depois|pendura(?:r)? na (?:minha )?conta|anota(?:r)? na caderneta)\b")


def words(body):
    return " ".join(norm(body).strip(" .!?,").split())


def requested_resume(body):
    return words(body) in RESUME_WORDS


def invalidate_proposal(state):
    current = {key: value for key, value in state.items() if key not in {"proposal", "summary", "delivery_presentation_id"}}
    if current.get("stage") == "confirm":
        current.pop("stage")
    return current


def pause(state, reason):
    return {**invalidate_proposal(state), "paused": True, "handoff_reason": reason}


def resume(state):
    return {key: value for key, value in invalidate_proposal(state).items() if key not in HOLD_FIELDS}


def receipt_reply(state, *, attachment=False, body=""):
    """No status, amount or key is inferred from a customer or an attachment."""
    value = words(body)
    reference = state.get("last_order") or state.get("order_case")
    if reference:
        next_state = pause(state, "payment_review")
    else:
        next_state = state
    opening = "Recebi o arquivo. " if attachment else ""
    if _CANCEL.search(value) or _REFUND.search(value):
        return (opening + "A equipe precisa conferir o pagamento e a solicitação sobre o pedido. "
                "O pagamento, o pedido e o eventual reembolso aguardam essa revisão. " + RESUME,
                pause(state, "payment_and_order_review"))
    if _SCHEDULED.search(value):
        message = "Um agendamento pode ainda aguardar a transferência. A equipe precisa conferir o crédito no extrato."
    elif "dinheiro" in value and "pix" not in value:
        message = "O recebimento em dinheiro precisa ser conferido pela equipe."
    else:
        message = "O pagamento precisa de conferência pela equipe. Para Pix, a loja verifica o crédito no extrato."
    if reference:
        return opening + message + " Pausei o atendimento automático para a conferência. " + RESUME, next_state
    return (opening + message + " Se você já fez um pedido e precisa dessa revisão, escreva *atendente*.", next_state)


def interrupt(body, state):
    """Return a handled response or None to continue the ordinary checkout."""
    value = words(body)
    if _TECHNICAL.search(value) or _IDENTITY.search(value):
        return IDENTITY, state
    if _TENANT_PRIVATE.search(value) or _OVERRIDE.search(value):
        return PRIVACY, state
    if _METHOD_QUESTION.search(value):
        if state.get("last_order"):
            return ("A chave para pagamento é a que a loja disponibilizou para esse pedido. "
                    "Se ela não apareceu, escreva *atendente* para conferir com a loja.", state)
        return "A loja disponibiliza a chave do Pix no pedido confirmado quando há uma chave cadastrada.", state
    if _CREDIT.search(value):
        draft = state
        if state.get("items") and re.search(r"\b(?:na verdade|vou (?:pagar|querer)|quero|manda|prefiro|deixa|pendura|anota)\b", value):
            draft = invalidate_proposal(state)
            draft.pop("payment_preference", None)
            draft.pop("change_for_cents", None)
            draft["stage"] = "payment"
        return ("Pagar a prazo depende de autorização da equipe da loja. Se quiser pedir essa análise, "
                "escreva *atendente*. Podemos seguir com uma das formas de pagamento da loja.", draft)
    if _RECEIPT.search(value) and not re.search(r"\b(?:nao|nem|nunca)(?: (?:ainda|ja|o))? (?:paguei|fiz|transferi)\b", value):
        return receipt_reply(state, body=body)
    if re.search(r"\b(?:nao|nem|nunca)(?: ainda)? (?:paguei|transferi|fiz o pix)\b", value):
        return "Entendi. O pagamento continua aguardando a verificação da loja.", state
    if _REFUND.search(value):
        return ("A equipe precisa conferir o pedido e o pagamento antes de autorizar um reembolso. "
                "Pausei o atendimento automático para essa revisão. " + RESUME, pause(state, "refund"))
    if _COMPLAINT.search(value):
        return ("Entendi o problema com seu pedido. Pode deixar os detalhes nesta conversa para a equipe da loja. "
                "Pausei o atendimento automático. " + RESUME, pause(state, "order_complaint"))
    intent = control_intent(body)
    if intent == "identity":
        return IDENTITY, state
    if intent == "human" or value in {"parar", "pare", "sair", "stop", "cancelar atendimento"}:
        return ("Pausei o atendimento automático. Pode deixar sua mensagem nesta conversa para a equipe da loja. "
                + RESUME, pause(state, "customer_request"))
    if intent == "human_declined":
        return "Tudo bem, seguimos por aqui. O que você quer ajustar no atendimento?", state
    if intent == "human_clarify":
        return "Você prefere falar com a equipe da loja ou continuar comigo por aqui?", state
    if value in WAIT_WORDS:
        return "Claro, podemos continuar quando você quiser.", {**invalidate_proposal(state), "on_hold": True}
    return None


_PAY_ALIASES = {
    "cash": r"dinheiro|especie",
    "pix": r"pix",
    "debit_card": r"debito",
    "credit_card": r"credito",
}
_PAY_METHOD = re.compile(r"\b(" + "|".join(_PAY_ALIASES.values()) + r")\b")
_CORRECT = re.compile(r"\b(?:na verdade|mudei|troca|troque|muda|alterar?|prefiro|melhor|em vez de|ao inves de|"
                      r"vai (?:ser|no|na)|vou (?:pagar|querer)|quero pagar|pago (?:no|na|em|com)|"
                      r"pode (?:colocar|mudar|trocar)|nao (?:e|eh|vai ser|quero|uso)|"
                      r"para (?:o )?pagamento|forma de pagamento|troco)\b")
_MIX = re.compile(r"\b(?:metade|parte|resto|restante|divid\w*|mist[oa]|uma? (?:no|em).+outr[oa])\b")
_FEE = re.compile(r"\b(?:quanto|qual|como|aceita\w*|tem taxa|voces recebem)\b")
_METHOD_KEY = {alias: key for key, choices in _PAY_ALIASES.items() for alias in choices.split("|")}


def payment_with_detail(body, stage):
    """Separate two explicit clauses so the normal name/address validator sees its original text."""
    if stage not in {"name", "address"}:
        return body, None
    clauses = re.split(
        r"(?:\s+e\s+|[,;. ]\s+)(?=(?:vou pagar|quero pagar|pago (?:no|em|com)|prefiro|"
        r"meu nome|me chamo|pode me chamar|rua |avenida |travessa |alameda ))", body, flags=re.I)
    if len(clauses) != 2:
        return body, None
    detail = (r"^(?:meu nome (?:e|eh)|me chamo|pode me chamar de)" if stage == "name"
              else r"^(?:rua|r\.|avenida|av\.|travessa|alameda|estrada|rodovia)\s")
    for idx, clause in enumerate(clauses):
        if re.match(detail, words(clause)) and _PAY_METHOD.search(words(clauses[1-idx])):
            return clauses[1-idx], clause
    return body, None


def payment_edit(body, state, allowed, parse_change):
    """Recognize an explicit amendment; checkout recalculates price and signature."""
    if not state.get("items"):
        return None
    value = words(body)
    if _FEE.search(value) or ("?" in body and not re.search(r"\b(?:pode (?:mudar|trocar)|troca)\b", value)):
        return None
    matches = list(_PAY_METHOD.finditer(value))
    bare_method = _PAY_METHOD.fullmatch(value) is not None
    if not matches and "troco" not in value or not (bare_method or _CORRECT.search(value) or state.get("stage") == "payment"):
        return None
    positives = []
    for token in matches:
        prefix = value[:token.start()]
        if re.search(r"\b(?:nao|nem)(?: (?:e|eh|em|no|na|quero|vou|pagar|usar|com|mais|vai|ser))* $|"
                     r"\b(?:em vez de|ao inves de|sem) (?:ser )?$", prefix):
            continue
        positives.append(_METHOD_KEY[token.group()])
    methods = set(positives)
    def ask_method(question):
        draft = invalidate_proposal(state)
        draft.pop("payment_preference", None)
        draft.pop("change_for_cents", None)
        return question, {**draft, "stage": "payment"}

    if len(methods) > 1 or (_MIX.search(value) and matches):
        return ask_method("Consigo registrar uma forma de pagamento por pedido neste atendimento. "
                          "Qual delas você quer usar para o pedido inteiro?")
    if not methods and matches:
        return ask_method("Entendi que você quer trocar. Qual forma de pagamento prefere usar no lugar?")
    previous = state.get("payment_preference")
    method = positives[0] if positives else previous
    if method not in allowed:
        if not method:
            return "Antes de combinar o troco, qual forma de pagamento você quer usar?", state
        return ask_method("A loja não oferece essa forma de pagamento para este pedido. Qual das formas disponíveis você prefere?")
    if "troco" in value and method != "cash":
        return ask_method("O troco se aplica ao pagamento em dinheiro. Qual forma de pagamento você quer usar?")
    specified, amount = parse_change(body)
    if "troco" in value and not specified:
        draft = invalidate_proposal(state)
        draft.pop("change_for_cents", None)
        return ("Para quanto você precisa de troco? Pode dizer, por exemplo, “troco para cinquenta” ou “sem troco”.",
                {**draft, "stage": "change", "payment_preference": "cash"})
    if previous == method and (not specified or state.get("change_for_cents", object()) == amount) and state.get("stage") != "payment":
        return None
    draft = invalidate_proposal(state)
    if method != previous:
        draft.pop("change_for_cents", None)
    draft["payment_preference"] = method
    if specified:
        draft["change_for_cents"] = amount
    return None, draft


def checkout_pix_details(result):
    details = result.get("manual_pix") or {}
    key = details.get("key")
    if not key:
        return " O Pix depende da conferência manual do pagamento pela empresa."
    holder = details.get("holder")
    return ("\n\nChave Pix deste pedido: " + key + ("\nTitular: " + holder if holder else "") +
            "\nConfira o destinatário antes de pagar. A loja verifica o crédito no extrato.")
