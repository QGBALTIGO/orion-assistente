"""Customer-scoped draft edits and read-only enquiries about registered orders."""

import re
from dataclasses import dataclass
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.qr_commerce_understanding import QUANTITY_PHRASES, norm

REMOVE = r"(?:tira(?:r)?|tire|retira|retire|remove(?:r)?|remova|cancela(?:r)?|cancele|exclu[ai])"
ADD = r"(?:adicion[ae](?:r)?|inclui(?:r)?|inclua|coloc[ae](?:r)?|coloque|acrescent[ae](?:r)?|poe|bota|mais)"
SET = r"(?:na verdade(?: (?:quero|sao))?|melhor(?: (?:manda|quero))?|corrigindo|ajusta(?: para)?|altera(?: para)?|muda pra|corrige pra)"
KEEP = r"(?:so quero|quero (?:so|apenas)|deixa (?:so|apenas)|mant[eé]m (?:so|apenas)|apenas)"
SWAP = r"(?:troca|troque|substitu[ai]|substitua)"
SHIFT = re.compile(
    rf"^(?:(?:eu )?(?:quero|preciso|queria) |pode |vamos |favor de )?(?:so )?({REMOVE}|{ADD}|{SET}|{KEEP}|{SWAP})\b[ ,]*(.*)$"
)
NUMBER = "|".join(re.escape(q) for q in sorted(QUANTITY_PHRASES, key=len, reverse=True))
AMOUNT = re.compile(
    rf"^(?:(?:so|apenas|mais) )?(?P<n>[-+]?\d+(?:[.,/]\d+)?|{NUMBER})\b(?:\s*(?:x|unidades?)\b)?",
    re.ASCII,
)
SIDE_REFERENCE = re.compile(
    r"\b(?:endereco|troco|pagamento|pix|dinheiro|cartao|retirada|entrega|destinatario|horario|agendamento|meu nome|complemento|observacao|vasilhame|vazio)\b"
)
HISTORICAL = re.compile(
    r"\b(?:ontem|hoje cedo|outro dia|semana passada|anterior|antigo|registrado|confirmado|em rota|ja pago|ja saiu|ja fiz|que fiz|que eu fiz|de hoje)\b"
)
STATUS = re.compile(
    r"^(?:(?:qual (?:e )?o )?status(?: d[oe] (?:meu |o )?)?(?:pedido)?|meu pedido|(?:cade|onde (?:esta|ta)|como (?:esta|ta)|acompanhar|rastrear|ver) (?:o |a |meu |minha )?(?:pedido|entrega|agua|gas))\b"
)
CODE = re.compile(r"(?<![a-z0-9])(?:#)?([a-f0-9]{8})(?![a-z0-9])")
ABANDON = re.compile(
    r"^(?:(?:eu )?(?:nao|n) (?:quero(?: mais)?|vou querer)(?: mais)?(?: n| nao)?|deixa (?:pra|para) la|desist[oi]|desistir|(?:pode )?(?:cancelar?|cancele)(?: (?:ai|ae|tudo|o carrinho|o rascunho|o resumo))?)$"
)
KEEP_CANCEL = re.compile(
    r"\b(?:(?:nao|n) (?:(?:e |era |foi )?(?:pra|para) |(?:mandei|pedi|falei)(?: (?:pra|para))? |vou |quero |precisa |preciso |e para )?(?:cancel\w*|tir\w*|remov\w*|exclu\w*)|cancela(?:r)? o cancelamento|desist[oi] (?:de cancelar|do cancelamento))\b"
)
CANCEL = re.compile(r"\b(?:cancel(?:a(?:r)?|e)|desistir d[oae]|desisto d[oae])\b")
DRAFT_KEYS = (
    "items",
    "choices",
    "quantity_for",
    "partial_items",
    "stage",
    "cart_edit",
    "repeat_offer",
)
PROPOSAL_KEYS = {
    "proposal",
    "summary",
    "delivery_presentation_id",
    "cart_edit",
    "quantity_for",
    "choices",
    "partial_items",
    "repeat_offer",
    "repeat_reference",
    "catalog_remaining",
}
LABELS = {
    "confirmed": "recebido, aguardando atendimento",
    "dispatched": "em rota",
    "fulfilled": "concluído",
    "cancelled": "cancelado",
}


def simplify(body):
    value = " ".join(norm(body).split()).strip(" !?.")
    value = re.sub(
        r"^(?:(?:opa|por favor|por gentileza|faz favor|amigo|moco)[, ]+)+", "", value
    )
    return re.sub(r"[, ]+(?:por favor|pfv|pf|por gentileza)$", "", value)


def without_offer(state):
    result = {key: val for key, val in state.items() if key not in PROPOSAL_KEYS}
    if result.get("stage") in {"confirm", "catalog_changed"}:
        result.pop("stage")
    return result


@dataclass
class Edit:
    lines: list | None = None
    question: str = ""
    pending: dict | None = None


def command(value):
    match = SHIFT.fullmatch(value)
    if not match:
        return None
    verb, target = match.groups()
    for op, rule in (
        ("remove", REMOVE),
        ("add", ADD),
        ("keep", KEEP),
        ("swap", SWAP),
        ("set", SET),
    ):
        if re.fullmatch(rule, verb):
            return op, target
    return None


def request_target(op, count, rows):
    names = ", ".join(r["label"] for r in rows[:5])
    actions = {
        "remove": "tirar",
        "set": "ajustar",
        "keep": "manter",
        "add": "adicionar",
    }
    suffix = f" As opções são {names}." if names else ""
    return Edit(
        question=f"Qual produto você quer {actions[op]}?{suffix}",
        pending={"op": op, "count": count},
    )


def identify(target, rows):
    """Resolve a positive catalogue mention after removing the edit verb."""
    from app import delivery_whatsapp as wa

    plan = wa.interpret_items(target, rows)
    if plan.invalid_quantity or plan.ambiguous_products or len(plan.items) != 1:
        return None
    return plan.items[0]["variant_id"]


def target_count(target):
    # Corrections often start a second clause after the verb and a comma,
    # as in "na verdade, eu quero três águas".
    target = re.sub(
        r"^(?:(?:eu )?(?:quero|queria|preciso|vou querer)|sao|serao)\s+", "", target
    )
    matched = AMOUNT.match(target)
    if not matched:
        suffix = re.fullmatch(r"(.+?)\s*(?:[x:=]\s*(\d+)|(\d+)\s+unidades?)", target)
        if suffix:
            return int(suffix[2] or suffix[3]), suffix[1].strip()
        return None, target
    raw = matched["n"]
    amount = int(raw) if raw.isdigit() else QUANTITY_PHRASES.get(raw, 0)
    return amount, re.sub(r"^(?:d[aeo]s?\s+)", "", target[matched.end() :].strip())


def edit_items(body, items, state, *, combined=True):
    previous = {str(x["variant_id"]): x["quantity"] for x in state.get("items", ())}
    if not previous:
        return None
    value = simplify(body)
    # A negative clause scopes over its verb. A following explicit correction
    # can still be resolved independently, e.g. "não cancela tudo, só tira uma".
    if KEEP_CANCEL.search(value):
        suffix = re.search(
            r"[,;]\s*(?:mas\s+)?(?:so\s+)?(.+)$|\b(?:mas|so)\s+((?:tira|remove|deixa|adiciona|muda)\b.+)$",
            value,
        )
        rest = next((v for v in suffix.groups() if v), "") if suffix else ""
        if not command(rest):
            return Edit(question="Certo, mantive o seu pedido como estava.")
        value = rest
    if combined and command(value):
        operations = re.split(
            rf"(?:\s+(?:e|mas)\s+|[,;]\s*(?:(?:e|mas)\s+)?)(?=(?:{REMOVE}|{ADD}|{SET}|{SWAP}|{KEEP})\b)",
            value,
        )
        if len(operations) > 1:
            if len(operations) > 6:
                return Edit(
                    question="Vamos conferir por partes. Qual alteração você quer fazer primeiro?"
                )
            working = {**state}
            for operation in operations:
                part = edit_items(operation.strip(), items, working, combined=False)
                if part is None or part.lines is None:
                    return Edit(
                        question="Qual item sai e qual entra, e em que quantidade? Mantive o carrinho até conferir."
                    )
                working.update(items=part.lines)
                working.pop("cart_edit", None)
            return Edit(lines=working["items"])
    parsed = command(value)
    prior = state.get("cart_edit")
    if parsed is None and prior:
        if value in {"sim", "confirmo", "ok", "isso", "nao"}:
            return Edit(
                question="Qual produto ou quantidade você quer ajustar antes de rever o resumo?",
                pending=prior,
            )
        parsed = (prior["op"], value)
    if parsed is None:
        return None
    op, target = parsed
    # Changes to the payment, destination and empty vessel are handled separately.
    if SIDE_REFERENCE.search(target) and not identify(target, items):
        return None
    if op == "remove" and not target:
        return None
    if re.search(r"\b(?:ou|talvez|acho que|pensando bem|nao sei)\b", target):
        return Edit(
            question="O que você quer manter no carrinho? Me diga o produto e a quantidade."
        )
    operands = re.split(
        r"\s*(?:,?\s+mas)\s+(?:mantem|mantenha|deixa|conserva)\s+", target, maxsplit=1
    )
    if len(operands) == 2:
        keep = identify(operands[1], items)
        if keep not in previous:
            return Edit(
                question="Qual produto do carrinho deve ficar? Preciso confirmar isso antes de tirar o outro."
            )
        target = operands[0]
    if op == "swap":
        halves = re.split(r"\s+(?:por|pela|pelo)\s+", target, maxsplit=1)
        if len(halves) != 2:
            return Edit(question="Qual produto sai e qual entra no lugar dele?")
        amount, source = target_count(halves[0])
        fresh_amount, destination = target_count(halves[1])
        source_id = identify(
            source, [r for r in items if str(r["variant_id"]) in previous]
        )
        dest_id = identify(destination, items)
        if not source_id or not dest_id or source_id == dest_id:
            return Edit(
                question="Me diga o produto e o tamanho que sai e o que entra no lugar."
            )
        take = previous[source_id] if amount is None else amount
        put = take if fresh_amount is None else fresh_amount
        if not 0 < take <= previous[source_id] or not 0 < put <= 100:
            return Edit(
                question="Quantas unidades você quer trocar? Confira as quantidades do seu carrinho."
            )
        previous[source_id] -= take
        previous[dest_id] = previous.get(dest_id, 0) + put
    else:
        # Edits with multiple targets are atomic. An unresolved part keeps the
        # original cart intact instead of silently applying the known lines.
        # Replace complete number expressions first, so "vinte e uma"
        # does not look like two different products.
        spelled = re.sub(
            rf"\b(?:{NUMBER})\b", lambda m: str(QUANTITY_PHRASES[m[0]]), target
        )
        clauses = re.split(r"\s+e\s+|\s*;\s*|,\s+(?!\d)", spelled)
        current = [row for row in items if str(row["variant_id"]) in previous]
        rows = current if op == "remove" else items
        edits = {}
        for clause in clauses:
            count, noun = target_count(clause.strip(" ."))
            if count is None and prior and parsed[1] == value:
                count = prior.get("count")
            noun = re.sub(r"^(?:d[aeo]s?|d[ae]ss[ea]s?)\s+", "", noun).strip()
            if re.search(
                r"\b(?:metade|alguns?|algumas?|varios?|muit[oa]s?|pouc[oa]s?|umas|uns|parte)\b",
                noun,
            ):
                return Edit(
                    question="Quantas unidades desse produto você quer alterar?"
                )
            if not noun or noun in {"deles", "delas", "do pedido", "do carrinho"}:
                identity = (
                    prior.get("variant_id") if prior and parsed[1] == value else None
                )
                if identity is None and len(previous) == 1:
                    identity = next(iter(previous))
                if identity not in previous:
                    identity = None
            else:
                identity = identify(noun, rows)
            if not identity:
                if len(clauses) != 1:
                    return Edit(
                        question="Qual é o produto e a quantidade de cada alteração? Mantive o carrinho como estava."
                    )
                return request_target(
                    op, count, rows if noun and op == "add" else current
                )
            if identity in edits or (len(operands) == 2 and identity == keep):
                return Edit(
                    question="Qual quantidade desse produto deve ficar no carrinho?"
                )
            if op == "remove":
                if count is None:
                    count = previous[identity]
                if not 0 < count <= previous[identity]:
                    return Edit(
                        question=f"Há {previous[identity]} no carrinho. Quantas unidades você quer tirar?",
                        pending={"op": "remove", "count": None, "variant_id": identity},
                    )
            elif op == "set" and identity not in previous:
                return Edit(
                    question="Esse produto ainda não está no carrinho. Quer adicionar ou trocar um dos itens? Diga qual item entra e qual sai."
                )
            elif count is None:
                count = previous.get(identity, 1) if op in {"set", "keep"} else 1
            if not 0 < count <= 100:
                return Edit(
                    question="Qual quantidade entre 1 e 100 você quer usar no carrinho?"
                )
            edits[identity] = count
        if op == "keep":
            previous = edits
        else:
            for identity, count in edits.items():
                if op == "remove":
                    previous[identity] -= count
                elif op == "add":
                    previous[identity] = previous.get(identity, 0) + count
                else:
                    previous[identity] = count
    return Edit(
        lines=[{"variant_id": k, "quantity": v} for k, v in previous.items() if v]
    )


def cleared(state):
    return {k: state[k] for k in ("last_order", "order_case") if k in state}


def catalog_changed(state, indexed, now):
    from app import delivery_whatsapp as wa

    remaining = [
        line
        for line in state["items"]
        if line["variant_id"] in indexed
        and wa.in_stock(indexed[line["variant_id"]], now, line["quantity"])
    ]
    updated = {
        **without_offer(state),
        "stage": "catalog_changed",
        "catalog_remaining": remaining,
    }
    message = "O catálogo mudou e nem todos os itens do carrinho estão disponíveis como você pediu. "
    if remaining:
        return message + wa.partial_question(remaining, indexed), updated
    return message + "Quais produtos você quer escolher para este carrinho?", updated


def quote_issue(error, state, shop):
    """Keep a correctable draft, invalidate its unsigned or stale proposal."""
    updated = without_offer(state)
    detail = getattr(error, "detail", None)
    if detail == "O valor em dinheiro deve cobrir o total do pedido":
        updated.pop("change_for_cents", None)
        updated["stage"] = "change"
        return (
            "O valor em dinheiro é menor que o total. Para quanto será o troco, ou você vai pagar o valor exato?",
            updated,
        )
    if detail == "O subtotal dos produtos está abaixo do pedido mínimo da loja":
        from app.delivery_whatsapp import money

        updated["stage"] = "offer"
        return (
            f"O mínimo da loja é {money(shop['minimum_subtotal_cents'])}. Qual produto você quer acrescentar?",
            updated,
        )
    updated["stage"] = "offer"
    return (
        "Ainda não consegui confirmar as condições desse carrinho. Você pode ajustar os itens, pedir para rever o resumo ou escrever *atendente*.",
        updated,
    )


async def own_orders(
    db, tenant, phone, now, *, code=None, period=None, with_items=False
):
    """Only consult incoming-contact WhatsApp orders. Show a bounded shortlist."""
    predicates = []
    params = {"tenant": tenant, "phone": phone, "since": now - timedelta(days=30)}
    if period:
        predicates.append("o.created_at >= :start AND o.created_at < :end")
        params.update(start=period[0], end=period[1])
    if code:
        predicates.append("left(o.id::text, 8) = :code")
        params["code"] = code.lower()
    fields = "o.id, o.status, o.created_at"
    if with_items:
        predicates.append("o.status IN ('confirmed','dispatched','fulfilled')")
        fields += """, (SELECT jsonb_agg(jsonb_build_object('variant_id',i.variant_id,'quantity',i.quantity)
                    ORDER BY i.item_order) FROM commercial_quote_items i
                    WHERE (i.tenant_id,i.quote_id)=(o.tenant_id,o.quote_id)) AS items"""
    sql = (
        "SELECT "
        + fields
        + """ FROM commercial_orders o
        JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
        JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
        WHERE o.tenant_id=:tenant AND q.contact_e164=:phone AND o.origin='delivery'
        AND d.intake_channel='whatsapp' AND o.created_at>=:since"""
    )
    if predicates:
        sql += " AND " + " AND ".join(predicates)
    sql += " ORDER BY o.created_at DESC, o.id DESC LIMIT :limit"
    params["limit"] = 6 if with_items else 5
    return (await db.execute(text(sql), params)).mappings().all()


async def registered(db, tenant, phone, state, shop, now, value, action):
    # Scope a request like "cancela o de ontem, o de hoje mantém" to its first
    # clause. Re-read the current status after the customer chooses an order.
    target = re.split(r"\s*[,;]\s*|\s+mas\s+", value, maxsplit=1)[0]
    code_match = CODE.search(target)
    code = code_match[1] if code_match else None
    zone = ZoneInfo((shop or {}).get("timezone", "America/Sao_Paulo"))
    midnight = now.astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    result = {k: v for k, v in state.items() if k not in {"order_lookup", "order_case"}}
    period = None
    if "semana passada" in target:
        end = midnight - timedelta(days=midnight.weekday())
        period = (end - timedelta(days=7), end)
    elif "ontem" in target or "hoje" in target:
        start = midnight - timedelta(days=int("ontem" in target))
        period = (start, start + timedelta(days=1))
    elif not code and re.search(r"\b(?:outro dia|anterior|antigo)\b", target):
        return (
            "Qual é o código do pedido anterior? Assim eu consulto o pedido certo.",
            {**result, "order_lookup": action},
        )
    orders = await own_orders(db, tenant, phone, now, code=code, period=period)
    if not orders:
        return (
            "Não encontrei um pedido recente desse número com essa referência. Você tem o código do pedido?",
            {**result, "order_lookup": action},
        )
    if len(orders) > 1:
        if code:
            return (
                "Mais de um pedido desse número tem esse código. A equipe precisa conferir o histórico. Escreva *atendente*.",
                result,
            )
        labels = [
            f"{str(o['id'])[:8].upper()} ({o['created_at'].astimezone(zone):%d/%m %Hh%M})"
            for o in orders
        ]
        return "A qual pedido você se refere? Responda com o código. " + ", ".join(
            labels
        ) + ".", {**result, "order_lookup": action}
    row = orders[0]
    label = str(row["id"])[:8].upper()
    status = LABELS.get(row["status"], "em análise")
    result["order_case"] = {"code": label, "action": action}
    if action == "status":
        return f"Seu pedido {label} está {status}.", result
    if row["status"] == "cancelled":
        return f"O pedido {label} já aparece como cancelado.", result
    if row["status"] == "fulfilled":
        message = "Para tratar uma devolução ou outro ajuste, escreva *atendente*."
    elif row["status"] == "dispatched":
        message = "A equipe precisa verificar a entrega em andamento. Escreva *atendente* para falar com ela."
    else:
        message = "O ajuste no pedido registrado precisa ser conferido pela equipe. Escreva *atendente* para falar com ela."
    return f"O pedido {label} está {status}. {message}", result


async def handle(db, tenant, phone, body, state, shop, items, now):
    from app import delivery_whatsapp as wa

    value = simplify(body)
    draft = any(state.get(k) for k in DRAFT_KEYS)
    cancellation = bool(CANCEL.search(value))
    protected = bool(KEEP_CANCEL.search(value))
    cmd = command(value)
    lookup = state.get("order_lookup")
    selecting = lookup and (
        CODE.fullmatch(value) or value in {"hoje", "o de hoje", "ontem", "o de ontem"}
    )
    if protected and not draft:
        return "Certo. Nenhum cancelamento foi solicitado por esta mensagem.", {
            k: v for k, v in state.items() if k not in {"order_lookup", "order_case"}
        }
    if not protected and (
        selecting
        or STATUS.match(value)
        or (cancellation or cmd)
        and HISTORICAL.search(value)
        or (cancellation or cmd)
        and CODE.search(value)
        or not draft
        and (cancellation or state.get("last_order") and cmd)
    ):
        action = (
            lookup
            if selecting
            else "status"
            if STATUS.match(value)
            else "cancel"
            if cancellation
            else "edit"
        )
        if cancellation and re.search(r"\b(?:como|posso|e possivel)\b", value):
            return (
                "Um carrinho em aberto pode ser descartado por aqui. Para um pedido registrado, a equipe confere a situação antes de cancelar.",
                state,
            )
        return await registered(db, tenant, phone, state, shop, now, value, action)
    if not draft:
        return None
    if re.search(
        r"\b(?:cancela(?:r)?|cancele) tudo[,.!; ]+(?:pensando bem|mas|e |manda|quero)",
        value,
    ):
        return (
            "Vamos conferir os itens antes de mudar o carrinho. O que você quer manter?",
            {**without_offer(state), "cart_edit": {"op": "keep", "count": None}},
        )
    if not protected and (
        ABANDON.fullmatch(value)
        or value
        in {
            "quero cancelar",
            "cancelar pedido",
            "cancela meu pedido",
            "cancela o pedido",
            "cancela esse pedido",
        }
    ):
        message = (
            "Cancelei o resumo deste carrinho."
            if state.get("summary")
            else "Cancelei este carrinho. Nenhum novo pedido foi registrado."
        )
        return message, cleared(state)
    if state.get("stage") == "catalog_changed":
        indexed = {str(row["variant_id"]): row for row in items}
        remaining = state.get("catalog_remaining")
        if value in {"nao", "n", "quero outro", "quero outros"}:
            return (
                "Mantive o carrinho em aberto. Quais produtos você quer pedir agora?",
                {**state, "catalog_remaining": []},
            )
        if remaining and wa.affirmative(body):
            if not shop or not wa.available_lines(remaining, indexed, now):
                return catalog_changed(state, indexed, now)
            from app.delivery_storefront import is_open

            if not is_open(shop, now):
                return (
                    "A loja está fora do horário. Podemos retomar seu carrinho quando abrir.",
                    state,
                )
            updated = without_offer(state)
            updated["items"] = remaining
            return await wa.next_step(db, tenant, shop, items, updated, phone)
    # Defer channel restrictions unless the person is explicitly correcting
    # or removing a selection. Never add a restricted item through cart edits.
    if wa.channel_catalog.restricted(body, allow_cooking_gas=any(wa.cooking_gas(row) for row in items)):
        if protected or cmd and cmd[0] == "remove":
            return (
                "Esse item tem restrição neste canal. Qual item do carrinho você quer manter ou tirar?",
                state,
            )
        return None
    edit = edit_items(body, items, state)
    if not edit:
        return None
    if edit.lines is None:
        if protected and not edit.pending and edit.question.startswith("Certo"):
            return edit.question, {k: v for k, v in state.items() if k != "cart_edit"}
        updated = without_offer(state)
        if edit.pending:
            updated["cart_edit"] = edit.pending
        return edit.question, updated
    if not edit.lines:
        return "Retirei os itens do carrinho.", cleared(state)
    if not shop:
        return (
            "Preciso do catálogo atualizado para conferir essa alteração.",
            without_offer(state),
        )
    from app.delivery_storefront import is_open

    if not is_open(shop, now):
        return shop.get(
            "closed_message"
        ) or "Estamos fora do horário para alterar este carrinho.", without_offer(state)
    indexed = {str(row["variant_id"]): row for row in items}
    problem = wa.stock_problem(edit.lines, indexed, now)
    if problem:
        updated = without_offer(state)
        previous = {line["variant_id"]: line["quantity"] for line in state["items"]}
        changed = [
            line["variant_id"]
            for line in edit.lines
            if previous.get(line["variant_id"]) != line["quantity"]
        ]
        if len(changed) == 1:
            updated["cart_edit"] = {
                "op": "set",
                "count": None,
                "variant_id": changed[0],
            }
        return problem, updated
    updated = without_offer(state)
    updated.pop("stage", None)
    updated["items"] = edit.lines
    reply, updated = await wa.next_step(db, tenant, shop, items, updated, phone)
    return "Ajustei o carrinho. " + reply, updated
