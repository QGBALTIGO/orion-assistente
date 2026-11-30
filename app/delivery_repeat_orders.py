"""Offer only warehouse-validated items from this customer's own recent orders."""

import re
from datetime import timedelta
from zoneinfo import ZoneInfo

from app import delivery_conversation_edits as edits

REQUEST = re.compile(
    r"^(?:(?:pode |quero |queria )?(?:mandar?|repetir?|traz|trazer|pedir|enviar?|fazer)\s+|(?:quero|queria|repete|repita)\s+)?"
    r"(?:(?:a |o |um |uma )?(?:mesm[oa] (?:coisa |pedido )?|pedido )?)?"
    r"(?:d[aeo] sempre|como (?:sempre|ontem)|(?:igual |(?:q|que) nem )?(?:d[aeo] |[ao] |ao )?(?:outra vez|ultima vez|ultimo pedido|ultimo|ontem)|igual ao que pedi ontem)$"
)


def clean_request(body):
    value = edits.simplify(body)
    if value in {"ontem", "ultimo", "ultimo pedido", "outra vez"}:
        return None
    return value if REQUEST.fullmatch(value) else None


def offer(lines, indexed):
    from app.delivery_whatsapp import money

    prices = {
        line["variant_id"]: indexed[line["variant_id"]]["unit_price_cents"]
        for line in lines
    }
    summary = [
        f"{line['quantity']} × {indexed[line['variant_id']]['label']} ({money(prices[line['variant_id']])} por unidade)"
        for line in lines
    ]
    return "\n".join(summary), {"items": lines, "prices": prices}


def available(lines, indexed, now):
    from app.delivery_whatsapp import stock_problem

    if not lines or any(line["variant_id"] not in indexed for line in lines):
        return "Um dos itens do pedido anterior saiu do catálogo deste canal. Quais produtos você quer pedir agora?"
    return stock_problem(lines, indexed, now)


async def respond(db, tenant, phone, body, state, shop, items, now):
    from app import delivery_storefront as store
    from app import delivery_whatsapp as wa

    value = edits.simplify(body)
    request = clean_request(body)
    reference = state.get("repeat_reference")
    pick = edits.CODE.fullmatch(value) if reference else None
    if reference and value in {
        "ontem",
        "o de ontem",
        "a de ontem",
        "ultimo",
        "o ultimo",
    }:
        request = value
    pending = state.get("repeat_offer")
    if not (request or pick or pending):
        return None
    current = {
        key: val
        for key, val in state.items()
        if key not in {"repeat_offer", "repeat_reference"}
    }
    indexed = {str(row["variant_id"]): row for row in items}
    if pending and not (request or pick):
        if value in {
            "nao",
            "n",
            "nao quero",
            "deixa",
            "deixa pra la",
            "outro",
            "quero outros",
        }:
            return "Tudo bem. Quais produtos você quer pedir?", current
        if not wa.affirmative(body):
            # A new explicit product request can start a different draft. A
            # history offer is never materialized on an unrelated message.
            return None
        if not shop or not store.is_open(shop, now):
            return "A loja está fora do horário para preparar um novo pedido.", current
        if reason := available(pending["items"], indexed, now):
            return reason, current
        summary, latest = offer(pending["items"], indexed)
        if latest["prices"] != pending["prices"]:
            return (
                "Os preços mudaram. Quer preparar um novo pedido com esses itens?\n"
                + summary,
                {**current, "repeat_offer": latest},
            )
        # Only explicit data from this open draft may survive. Never read a
        # previous address, name, payment, tender, time or empty-container consent.
        draft = edits.without_offer(current)
        for key in (
            "stage",
            "accept_exchange",
            "exchange_accepted",
            "exchange_refused",
            "exchange_options",
        ):
            draft.pop(key, None)
        draft["items"] = latest["items"]
        return await wa.next_step(db, tenant, shop, items, draft, phone)
    if not shop or not store.is_open(shop, now):
        return "A loja está fora do horário para preparar um novo pedido.", current
    zone = ZoneInfo(shop.get("timezone") or "America/Sao_Paulo")
    midnight = now.astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday = "ontem" in (request or "")
    period = (midnight - timedelta(days=1), midnight) if yesterday else None
    rows = await edits.own_orders(
        db,
        tenant,
        phone,
        now,
        code=pick[1] if pick else None,
        period=period,
        with_items=True,
    )
    if not rows:
        return (
            "Não encontrei um pedido recente deste número com essa referência. Qual produto e quantidade você quer agora?",
            current,
        )
    if not yesterday and not pick and "sempre" not in request:
        rows = [row for row in rows if row["created_at"] == rows[0]["created_at"]]
    patterns = {
        tuple(
            sorted(
                (line["variant_id"], line["quantity"]) for line in row["items"] or []
            )
        )
        for row in rows
    }
    if len(patterns) != 1 or len(rows) > 5 or pick and len(rows) != 1:
        return (
            "Preciso identificar quais itens você quer repetir. Pode me dizer o código do pedido ou quais produtos e quantidades são?",
            {**current, "repeat_reference": True},
        )
    lines = rows[0]["items"]
    if reason := available(lines, indexed, now):
        return reason, current
    summary, proposal = offer(lines, indexed)
    current = edits.without_offer(current)
    return (
        "Os itens do pedido anterior estão disponíveis pelos preços de hoje. Quer preparar seu carrinho com eles?\n"
        + summary,
        {**current, "repeat_offer": proposal},
    )
