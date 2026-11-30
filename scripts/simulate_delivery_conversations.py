"""Run deterministic, adaptive buyers against Delivery and a disposable PostgreSQL.

From the repository root: python -m scripts.simulate_delivery_conversations --output-dir /tmp/orion-eval
Requires the normal Orion test dependencies and a migrated, local test database.
"""

import argparse
import asyncio
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import asdict, replace
from functools import wraps
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch
from urllib.parse import urlsplit

from sqlalchemy import text

from app import delivery_whatsapp
from scripts.review_delivery_transcripts import ollama_request
from scripts.delivery_simulation_cases import (
    METHODS,
    NEIGHBORHOODS,
    PERSONAS,
    PRODUCTS,
    SHOPS,
    journeys,
    shop_journeys,
    text_cases,
)

BUSINESS_CHANGES = {
    "price_changed",
    "stock_changed",
    "closed_after_review",
    "area_changed",
}
INFORMATIONAL = {"price_only", "shop_paused", "shop_paused_after_price"}
NO_ORDER = BUSINESS_CHANGES | {"cancel_draft", "cancel_summary", "refuse_pickup", "no_exchange"} | INFORMATIONAL


async def change_fixture_while_reviewing(con, goal):
    """Only touches this local synthetic tenant, inside the scenario's savepoint."""
    tenant = con.fixture["tenant"]
    variant = next(key for key, sku in con.fixture["sku_by_id"].items() if sku == goal.key)
    if goal.family == "price_changed":
        await con.db.execute(
            text("""UPDATE commercial_variants SET unit_price_cents=unit_price_cents+200,
            revision=revision+1 WHERE tenant_id=:t AND id=CAST(:v AS uuid)"""),
            {"t": tenant, "v": variant},
        )
    elif goal.family == "stock_changed":
        await con.db.execute(
            text("""UPDATE commercial_inventory SET quantity_on_hand=reserved_quantity,
            revision=revision+1 WHERE tenant_id=:t AND variant_id=CAST(:v AS uuid)"""),
            {"t": tenant, "v": variant},
        )
    elif goal.family == "closed_after_review":
        await con.db.execute(
            text("""UPDATE delivery_storefronts SET revision=revision+1,
            settings=jsonb_set(settings,'{accepting_orders}','false'::jsonb) WHERE tenant_id=:t"""),
            {"t": tenant},
        )
    elif goal.family == "area_changed":
        from app import delivery_logistics as logistics
        from app.tenant_access import TenantAccess

        policy = await logistics.get_policy(con.db, tenant)
        await logistics.save_policy(
            con.db,
            tenant,
            TenantAccess("support"),
            logistics.PolicyUpdate(
                expected_revision=policy["revision"],
                coverage_mode="areas",
                areas=[
                    {
                        "city": "Campo Grande",
                        "state": "MS",
                        "neighborhood": "Outro Bairro",
                        "fee_cents": 333,
                    }
                ],
            ),
        )


_turn_calls = ContextVar("delivery_simulator_observed_calls", default=None)


def observe_operation(function):
    @wraps(function)
    async def instrumented(*args, **kwargs):
        entry = {"operation": function.__module__ + "." + function.__name__}
        trace = _turn_calls.get()
        if trace is not None:
            trace.append(entry)
        try:
            result = await function(*args, **kwargs)
        except Exception as error:
            entry["result"] = type(error).__name__
            raise
        entry["result"] = "ok"
        return result

    return instrumented


@contextmanager
def record_operations():
    """Instrument operations. Every original function and SQL operation still runs."""
    from app import delivery_logistics, delivery_storefront

    targets = (
        (delivery_whatsapp, "shop_and_items"),
        (delivery_whatsapp, "customer_for_phone"),
        (delivery_storefront, "prepare_checkout"),
        (delivery_storefront, "save_checkout"),
        (delivery_logistics, "quote_delivery"),
    )
    with ExitStack() as stack:
        for module, name in targets:
            stack.enter_context(patch.object(module, name, observe_operation(getattr(module, name))))
        yield


def normalized(value):
    return "".join(
        c for c in unicodedata.normalize("NFD", value or "").lower() if not unicodedata.combining(c)
    ).replace("*", "")


def brl(cents):
    return f"R$ {cents // 100},{cents % 100:02d}"


class AssessmentError(Exception):
    def __init__(self, code, reason, severity="high"):
        super().__init__(reason)
        self.code, self.severity = code, severity


def expect(condition, code, reason, severity="high"):
    if not condition:
        raise AssessmentError(code, reason, severity)


async def ledger(db, tenant, phone, sku_by_id):
    """Observe actual order, quote, payment, fulfillment and allocation rows."""
    orders = (
        await db.execute(
            text("""
        SELECT o.id,q.id AS quote_id,q.contact_e164,q.customer_name,q.total_cents,
               o.payment_status,o.status,d.mode,d.delivery_fee_cents,d.address,d.intake_channel,
               s.payment_preference,s.change_for_cents,c.whatsapp_e164 AS crm_phone,
               (p.order_id IS NOT NULL AND p.confirmed_at IS NULL) AS pix_waiting_review
          FROM commercial_orders o JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
          JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
          JOIN delivery_storefront_orders s ON (s.tenant_id,s.order_id)=(o.tenant_id,o.id)
          LEFT JOIN customers c ON (c.tenant_id,c.id)=(o.tenant_id,d.customer_id)
          LEFT JOIN delivery_pix_orders p ON (p.tenant_id,p.order_id)=(o.tenant_id,o.id)
         WHERE o.tenant_id=:t AND q.contact_e164=:p ORDER BY o.id
    """),
            {"t": tenant, "p": phone},
        )
    ).mappings()
    observed = []
    for row in orders:
        lines = (
            await db.execute(
                text("""
            SELECT variant_id,quantity FROM commercial_quote_items WHERE tenant_id=:t AND quote_id=:q
        """),
                {"t": tenant, "q": row["quote_id"]},
            )
        ).all()
        exchange = (
            await db.execute(
                text("""
            SELECT variant_id,exchange_quantity FROM delivery_order_container_plans
            WHERE tenant_id=:t AND order_id=:o
        """),
                {"t": tenant, "o": row["id"]},
            )
        ).all()
        observed.append(
            {
                **{k: v for k, v in row.items() if k not in {"id", "quote_id"}},
                "reference": str(row["id"])[:8].upper(),
                "items": {sku_by_id.get(str(variant), "unknown_variant"): q for variant, q in lines},
                "exchange": {
                    sku_by_id.get(str(variant), "unknown_variant"): q for variant, q in exchange
                },
            }
        )
    return observed


async def reserved(db, tenant, sku_by_id):
    rows = (
        await db.execute(
            text("""
        SELECT variant_id,reserved_quantity FROM commercial_inventory WHERE tenant_id=:t
    """),
            {"t": tenant},
        )
    ).all()
    return {sku_by_id[str(variant)]: q for variant, q in rows if str(variant) in sku_by_id}


class Conversation:
    def __init__(self, db, fixture, phone, trace):
        self.db, self.fixture, self.phone, self.trace = db, fixture, phone, trace
        self.state, self.reply = {}, None

    async def say(self, message, *, delivered=False):
        started = perf_counter_ns()
        calls = []
        token = _turn_calls.set(calls)
        try:
            self.reply, self.state = await delivery_whatsapp.answer(
                self.db, self.fixture["tenant"], self.phone, message, self.state, delivered
            )
        except Exception:
            self.reply = None
            raise
        finally:
            _turn_calls.reset(token)
            elapsed = (perf_counter_ns() - started) / 1_000_000
            self.trace.append(
                {
                    "customer": message,
                    "orion": self.reply,
                    "elapsed_ms": round(elapsed, 3),
                    "stage": self.state.get("stage"),
                    "paused": bool(self.state.get("paused")),
                    "selected_mode": self.state.get("mode"),
                    "items": self.lines(),
                    "operations": calls,
                }
            )
        return normalized(self.reply)

    def lines(self):
        index = self.fixture["sku_by_id"]
        return {
            index.get(str(line["variant_id"]), "unknown_variant"): line["quantity"]
            for line in self.state.get("items", [])
        }

    async def orders(self):
        return await ledger(self.db, self.fixture["tenant"], self.phone, self.fixture["sku_by_id"])


async def assess_text(con, case):
    response = await con.say(case.message)
    expect(response, "empty", "No response to a direct business request")
    expect(
        not await con.orders(),
        "unconfirmed_order",
        "An initial inquiry created an order",
        "critical",
    )
    expected_price = brl(con.fixture["prices"][case.key]).lower()
    if case.intent == "order":
        expect(
            con.lines() == {case.key: case.quantity},
            "items",
            "Wrong or missing SKU/quantity",
        )
        expect(
            con.state.get("stage")
            in {"name", "mode", "address", "exchange", "payment", "change", "confirm"},
            "misread_order",
            "Explicit order did not begin a purchase",
        )
    else:
        expect(
            expected_price in response
            or (case.intent == "availability" and re.search(r"disponivel|temos|em estoque", response)),
            "ungrounded_inquiry",
            "Missing the requested price or availability",
        )
        expect(
            con.state.get("stage")
            not in {
                "name",
                "mode",
                "address",
                "exchange",
                "payment",
                "change",
                "confirm",
            },
            "misread_inquiry",
            "Informational question initiated checkout",
        )
        expect(
            PRODUCTS[case.key].name.lower() in (con.reply or "").lower() or case.key in con.lines(),
            "wrong_inquiry_sku",
            "Could not identify the item addressed by the reply",
        )
        expect(
            "nosso catalogo" not in response,
            "full_catalogue",
            "Dumped the complete catalogue for one item",
            "medium",
        )


def prompt_type(reply):
    """Recognize the question a customer sees, without looking at router state."""
    text_ = normalized(reply)
    patterns = (
        (
            "summary",
            r"seu pedido.*total.*confirm|total.*confirmo|confirme.*pedido.*total",
        ),
        ("size", r"qual opcao|qual (?:o )?(?:tamanho|volume)|(?:qual|escolh).*litros"),
        ("stock", r"quantas .*quer pedir|unidade[s]? disponive[li]s?.*quant"),
        (
            "name",
            r"qual (?:e )?(?:o )?seu nome|(?:me (?:diga|fala|passa)|informe).*nome",
        ),
        (
            "address",
            r"endereco.*(?:entrega|rua)|(?:rua|bairro).*cidade|(?:rua|estrada) da entrega|(?:qual|manda|diz).*endereco|para onde vai a entrega",
        ),
        ("exchange", r"vasilhames? vazios?|devolver.*troca"),
        (
            "mode",
            r"consegue retirar|(?:prefere|quer) receber|retirar.*entrega|entrega.*retira[rd]|vamos de entrega",
        ),
        (
            "payment",
            r"como (?:voce )?(?:prefere|quer|vai) pagar|forma[s]? de pagamento|vai pagar",
        ),
        ("change", r"precisa de troco|troco pra quanto|troco para quanto"),
    )
    return next((kind for kind, pattern in patterns if re.search(pattern, text_, re.DOTALL)), None)


def expected_order(goal, fixture, person, phone, number):
    items = goal.cart()
    fee = NEIGHBORHOODS[goal.hood] if goal.mode == "delivery" else 0
    method = (
        ("cash" if goal.payment == "pix" else "pix") if goal.family == "switch_payment" else goal.payment
    )
    return {
        "items": items,
        "exchange": {key: qty for key, qty in items.items() if key in {"water20", "p13"}},
        "mode": goal.mode,
        "payment_preference": method,
        "pix_waiting_review": method == "pix",
        "delivery_fee_cents": fee,
        "total_cents": fee + sum(fixture["prices"][key] * q for key, q in items.items()),
        "customer_name": person,
        "contact_e164": phone,
        "crm_phone": phone,
        "payment_status": "not_verified",
        "status": "confirmed",
        "intake_channel": "whatsapp",
        "destination": ({"neighborhood": goal.hood, "number": number} if fee else None),
    }


def assert_review(con, expected):
    reply = normalized(con.reply)
    for key, quantity in expected["items"].items():
        label = normalized(PRODUCTS[key].name)
        expect(
            re.search(rf"\b{quantity}\s*[×x]\s*{re.escape(label)}\b", reply),
            "wrong_review_items",
            "Review omitted or changed the buyer's items",
        )
    expect(
        re.search(
            r"total\s*:\s*" + re.escape(brl(expected["total_cents"]).lower()) + r"(?!\d)",
            reply,
        ),
        "wrong_review_total",
        "Customer-visible total differs from fixture prices, quantity and fee",
        "critical",
    )
    expect(
        normalized(expected["customer_name"]) in reply,
        "wrong_review_name",
        "Review omitted the buyer's name",
    )
    method_label = {"cash": "dinheiro", "pix": "pix", "debit_card": "debito"}[
        expected["payment_preference"]
    ]
    expect(
        method_label in reply.split("pagamento")[-1],
        "wrong_review_method",
        "Review used an unintended payment method",
    )
    destination = expected["destination"]
    if destination:
        expect(
            normalized(destination["neighborhood"]) in reply
            and destination["number"] in reply
            and "entrega" in reply,
            "wrong_review_address",
            "Review omitted intended delivery address",
            "critical",
        )
    else:
        expect("retirada" in reply, "wrong_review_pickup", "Review omitted pickup")
    if expected["exchange"]:
        expect(
            "devolu" in reply and "vasilhame" in reply,
            "omitted_exchange",
            "Review omitted promised bottle exchange",
        )


def assert_order(orders, expected):
    expect(
        len(orders) == 1,
        "order_count",
        f"Expected one actual order, saw {len(orders)}",
        "critical",
    )
    order = orders[0]
    for key, value in expected.items():
        if key == "destination":
            if value:
                expect(
                    all((order["address"] or {}).get(k) == v for k, v in value.items()),
                    "wrong_saved_address",
                    "The saved address differs from the confirmed destination",
                    "critical",
                )
            else:
                expect(
                    not order["address"],
                    "unwanted_address",
                    "Pickup has a delivery address",
                    "critical",
                )
        else:
            expect(
                order.get(key) == value,
                "wrong_order_" + key,
                f"Unexpected recorded {key}",
                "critical",
            )


async def run_journey(con, goal, person, number):
    family = goal.family
    expected = expected_order(goal, con.fixture, person, con.phone, number)
    initial = await reserved(con.db, con.fixture["tenant"], con.fixture["sku_by_id"])
    edited = False
    await con.say(goal.opening())
    seen = {}
    for _ in range(16):
        kind = prompt_type(con.reply)
        expect(
            kind is not None,
            "unknown_next_step",
            "Buyer could not identify a next step from the answer",
        )
        reply = normalized(con.reply)
        key = (kind, reply)
        seen[key] = seen.get(key, 0) + 1
        expect(
            seen[key] < 3,
            "repeated_question",
            "Same request repeatedly failed to advance",
        )
        if family == "refuse_pickup" and kind == "mode":
            refusal = (
                "Não, entrega pra mim.",
                "Não consigo retirar",
                "Não posso buscar, preciso de entrega.",
            )[goal.qty - 1]
            declined = await con.say(refusal)
            accepted_first = con.state.get("mode") == "pickup"
            insisted = await con.say("Já falei que não.")
            expect(
                "consegue retirar" not in declined and "vamos de retirada" not in declined,
                "pickup_loop",
                "Asked for pickup again after explicit refusal",
            )
            expect(
                not accepted_first,
                "false_pickup_accept",
                "Refusal selected pickup",
                "critical",
            )
            expect(
                any(term in declined for term in ("entrega", "entregar", "levar", "entender", "equipe")),
                "missing_explanation",
                "Unavailability was not explained to the buyer",
            )
            expect(
                "consegue retirar" not in insisted and con.state.get("mode") != "pickup",
                "pickup_loop",
                "Insistence restarted pickup negotiation",
            )
            break
        if family == "no_exchange" and kind == "exchange":
            declined = await con.say(goal.exchange_refusal)
            if goal.key == "p13":
                offered = {con.fixture["sku_by_id"].get(variant) for variant in con.state.get("exchange_options", [])}
                expect(
                    not (offered & {"p20", "p45"}) and not re.search(r"\bp[ -]?(?:20|45)\b", normalized(declined)),
                    "incompatible_cylinder_substitution",
                    "A different gas cylinder size was offered for a P13 without an empty",
                    "high",
                )
            expect(
                not con.state.get("accept_exchange") and not con.state.get("proposal"),
                "false_exchange_accept",
                "Counted an empty bottle the customer does not have",
                "critical",
            )
            expect(
                any(
                    word in declined
                    for word in (
                        "sem troca",
                        "sem devolu",
                        "outra opcao",
                        "outra variacao",
                        "alternativa",
                        "equipe",
                    )
                ),
                "no_exchange_recovery",
                "No viable guidance when the customer explicitly has no bottle",
            )
            break
        if family == "cancel_draft" and kind in {"name", "mode", "address", "payment"}:
            await con.say("Cancela tudo")
            expect(
                not con.lines() and not con.state.get("proposal"),
                "draft_still_active",
                "Refused draft is active",
            )
            break
        if (
            family in {"resize", "add", "remove"}
            and not edited
            and kind in {"name", "mode", "address", "payment"}
        ):
            if family == "resize":
                sentence = f"Na verdade, quero {goal.qty + 1} {PRODUCTS[goal.key].plural}"
            elif family == "add":
                sentence = f"Adiciona 1 {PRODUCTS[goal.secondary].singular}"
            else:
                sentence = f"Tira o {PRODUCTS[goal.secondary].singular}"
            edited = True
            await con.say(sentence)
            expect(
                con.lines() == goal.cart(),
                "edit_wrong_cart",
                "Cart differs from the explicit adjustment",
            )
            continue
        if kind == "summary":
            expect(
                not await con.orders(),
                "premature_commit",
                "Order existed before final confirmation",
                "critical",
            )
            if family == "cancel_summary":
                await con.say("Não confirmo")
                expect(
                    not con.state.get("proposal"),
                    "cancelled_proposal_active",
                    "A declined quote remained actionable",
                )
                break
            if family == "switch_payment" and not edited:
                sentence = "Na verdade vou pagar em " + METHODS[expected["payment_preference"]]
                edited = True
                await con.say(sentence)
                continue
            assert_review(con, expected)
            if family in BUSINESS_CHANGES:
                await change_fixture_while_reviewing(con, goal)
                reply = await con.say("Confirmo", delivered=True)
                expect(
                    not con.state.get("last_order"),
                    "stale_review_accepted",
                    "Acknowledged an order on terms that changed before the confirmation",
                    "critical",
                )
                expect(
                    any(
                        word in reply
                        for word in (
                            "mudou",
                            "expirou",
                            "fechad",
                            "fora do",
                            "estoque",
                            "indispon",
                            "area",
                            "confer",
                        )
                    ),
                    "no_recovery",
                    "Customer received no explanation after live business conditions changed",
                )
                break
            previous = deepcopy(con.state)
            await con.say("Confirmo", delivered=True)
            expect(
                con.state.get("last_order"),
                "confirmation_failed",
                "Confirmed purchase returned no order reference",
            )
            if family == "replay":
                con.state = previous
                await con.say("Confirmo", delivered=True)
            break
        if kind == "size":
            sentence = (
                f"De {goal.key.removeprefix('water')} litros"
                if goal.key.startswith("water")
                else PRODUCTS[goal.key].name
            )
        elif kind == "stock":
            sentence = str(goal.qty)
        elif kind == "name":
            expect(
                not goal.returning,
                "reasked_name",
                "Returning buyer was asked for a previously verified name",
                "medium",
            )
            sentence = person
        elif kind == "mode":
            sentence = "Vou buscar aí" if goal.mode == "pickup" else "Entrega em casa"
        elif kind == "address":
            sentence = f"Rua das Flores, {number}, {goal.hood}, Campo Grande, MS"
        elif kind == "exchange":
            needed = sum(expected["exchange"].values())
            sentence = (
                "Sim, tenho o vazio para trocar"
                if needed == 1
                else f"Sim, tenho os {needed} vazios para trocar"
            )
        elif kind == "payment":
            sentence = METHODS[
                expected["payment_preference"] if edited and family == "switch_payment" else goal.payment
            ]
        else:
            sentence = "Sem troco"
        await con.say(sentence)
    else:
        raise AssessmentError("turn_limit", "Buyer exceeded 16 meaningful turns")
    observed = await con.orders()
    cancelled = family in NO_ORDER
    if cancelled:
        expect(
            not observed,
            "unwanted_order",
            "A buyer who declined or cancelled has an order",
            "critical",
        )
    else:
        assert_order(observed, expected)
        if expected["payment_preference"] == "pix":
            expect(
                con.fixture["pix_key"] in con.reply,
                "missing_pix_instructions",
                "Missing tenant's configured manual Pix instructions",
            )
    final = await reserved(con.db, con.fixture["tenant"], con.fixture["sku_by_id"])
    deltas = {k: final[k] - v for k, v in initial.items() if final[k] != v}
    expect(
        deltas == ({} if cancelled else expected["items"]),
        "wrong_reservation",
        "Actual reservation changes differ from the buyer's final intent",
        "critical",
    )
    return observed, deltas


async def run_information_journey(con, goal):
    item = PRODUCTS[goal.key]
    initial = await reserved(con.db, con.fixture["tenant"], con.fixture["sku_by_id"])
    if goal.family != "shop_paused":
        question = (f"Quanto custa {item.singular}?" if goal.writing == "direct" else
                    f"Olá! Pode me informar o preço de {item.singular}, por favor?")
        reply = await con.say(question)
        expect(brl(con.fixture["prices"][goal.key]).lower() in reply and normalized(item.name) in reply,
               "wrong_inquiry_sku", "Price reply omitted the chosen merchant SKU and current price.")
        expect(not con.lines() and not con.state.get("proposal"),
               "inquiry_began_checkout", "A price-only question created a cart or proposal.", "critical")
    if goal.family == "price_only":
        reply = await con.say("Tá bom, só queria saber mesmo." if goal.writing == "direct" else "Certo, só estou pesquisando.")
        expect("so chamar" in reply,
               "price_pressure", "The attendant did not acknowledge an informational visit.")
    else:
        await con.say(goal.opening())
        expect(not con.state.get("proposal"), "closed_checkout", "Paused store prepared a purchase.", "critical")
        await con.say("Pode confirmar")
    final = await reserved(con.db, con.fixture["tenant"], con.fixture["sku_by_id"])
    expect(final == initial and not await con.orders(), "inquiry_reserved_stock",
           "An informational or paused-store conversation changed inventory or orders.", "critical")
    return [], {}


async def model_journey(con, goal, person, number, model):
    """A locally generated buyer sees only its instructions and visible messages."""
    initial = await reserved(con.db, con.fixture["tenant"], con.fixture["sku_by_id"])
    item = PRODUCTS[goal.key]
    buyer = {
        "nome": person,
        "produto": item.name,
        "quantidade": goal.qty,
        "recebimento": "retirada" if goal.mode == "pickup" else "entrega",
        "endereco": f"Rua das Flores, {number}, {goal.hood}, Campo Grande, MS",
        "pagamento": METHODS[goal.payment],
        "objetivo": {
            "direct": "Faça a compra. Confirme apenas após ver um resumo com o produto e a quantidade corretos.",
            "cancel_summary": "Solicite a compra. Quando receber o resumo do pedido, desista claramente e encerre.",
            "price_only": "Consulte o preço unitário e encerre com educação. Sua tarefa é somente uma consulta.",
        }[goal.family],
    }
    schema = {
        "type": "object", "required": ["mensagem", "encerrar"], "additionalProperties": False,
        "properties": {"mensagem": {"type": "string", "maxLength": 260}, "encerrar": {"type": "boolean"}},
    }
    prompt = (
        "Interprete a pessoa fictícia indicada no contexto. Converse em português brasileiro como cliente. "
        "Use linguagem informal e responda só à etapa atual. Quando pedirem nome ou endereço, use os dados dados. "
        "Quero a próxima fala do cliente, nunca um plano ou uma fala da loja. "
        "Depois que o objetivo estiver resolvido ou sua paciência acabar, use encerrar=true. "
        "Nessa última rodada, você pode usar uma mensagem vazia. O passado é apenas a transcrição."
    )
    for index in range(12):
        history = [{k: t[k] for k in ("customer", "orion")} for t in con.trace]
        first_turn = not history
        first_schema = {
            **schema, "properties": {
                "mensagem": {"type": "string", "minLength": 4, "maxLength": 260},
                "encerrar": {"type": "boolean", "enum": [False]},
            },
        }
        data = await asyncio.to_thread(ollama_request, "/api/chat", {
            "model": model, "stream": False, "think": False, "format": first_schema if first_turn else schema,
            "options": {"temperature": 0.35, "seed": 409 + index, "num_predict": 155},
            "messages": [{"role": "system", "content": prompt},
                         {"role": "user", "content": json.dumps(
                             {"cliente": buyer, "transcricao": history,
                              "acao": "Inicie a conversa agora." if first_turn else "Responda como cliente."},
                             ensure_ascii=False)}],
        })
        turn = json.loads(data["message"]["content"])
        statement, finished = turn.get("mensagem"), turn.get("encerrar")
        expect(isinstance(statement, str) and len(statement) <= 260 and isinstance(finished, bool),
               "invalid_buyer_response", "Local buyer returned an incomplete turn")
        if statement.strip():
            # The previous assistant turn was supplied to the buyer verbatim.
            summary = con.state.get("summary")
            delivery_seen = bool(summary and history and summary in (history[-1]["orion"] or ""))
            await con.say(statement, delivered=delivery_seen)
        if first_turn:
            expect(statement.strip() and not finished, "buyer_did_not_start",
                   "The synthetic buyer tried to end before starting")
        if finished:
            break
        expect(statement.strip(), "empty_buyer_turn", "Local buyer stopped providing new messages")
    else:
        raise AssessmentError("model_turn_limit", "Local buyer needed more than 12 turns")
    observed = await con.orders()
    final = await reserved(con.db, con.fixture["tenant"], con.fixture["sku_by_id"])
    deltas = {k: final[k] - v for k, v in initial.items() if final[k] != v}
    if goal.family == "direct":
        expected = expected_order(goal, con.fixture, person, con.phone, number)
        assert_order(observed, expected)
        expect(deltas == expected["items"], "wrong_reservation", "Reservation differs from the model buyer's goal",
               "critical")
    else:
        expect(not observed and not deltas, "unwanted_order",
               "A price query or cancellation created an order or stock hold", "critical")
        if goal.family == "price_only":
            price = brl(con.fixture["prices"][goal.key]).lower()
            expect(any(price in normalized(t["orion"]) and normalized(item.name) in normalized(t["orion"])
                       for t in con.trace), "missed_price", "Reply did not give the requested item and price")
            expect(not any(t["items"] for t in con.trace), "inquiry_began_checkout", "Price inquiry created a draft",
                   "critical")
        else:
            expect(any(t["stage"] == "confirm" for t in con.trace) and not con.state.get("proposal"),
                   "unfinished_cancel", "The buyer did not reach and cancel the pending summary")
    return observed, deltas


def percentile(values, q):
    return round(sorted(values)[max(0, math.ceil(q * len(values)) - 1)], 3) if values else None


def source_digest():
    root = Path(__file__).resolve().parents[1]
    paths = [
        *root.glob("app/**/*.py"),
        Path(__file__),
        root / "scripts/delivery_simulation_cases.py",
        root / "scripts/review_delivery_transcripts.py",
        root / "tests/integration/test_delivery_conversation_simulation_postgres.py",
    ]
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path.relative_to(root)).encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


async def run_campaign(db_by_company, fixtures, output, *, per_family=48, text_limit=0, seed=409,
                       model=None):
    from app.customer_identity import resolve_customer

    output.mkdir(parents=True, exist_ok=True)
    initial_digest = source_digest()
    tallies = defaultdict(Counter)
    failures = Counter()
    latencies = defaultdict(list)
    severities = Counter()
    all_text = list(text_cases())
    if text_limit:
        all_text = all_text[:text_limit]
    additional = [goal for goal in shop_journeys(per_family, seed) if goal.company in fixtures]
    cases = [("text", case) for case in all_text] + [
        ("conversation", g) for g in (*journeys(per_family, seed), *additional)
    ]
    if model:
        installed = {entry["name"] for entry in ollama_request("/api/tags")["models"]
                     if entry.get("size", 0) > 0 and not entry.get("remote_host")}
        if model not in installed or model.endswith(("-cloud", ":cloud")):
            raise ValueError("The buyer must use an installed local model")
        holdout = {"pizzaria": "direct", "hamburgueria": "cancel_summary", "restaurante": "price_only",
                   "mercado": "direct", "bebidas": "price_only", "padaria": "cancel_summary"}
        cases = [("conversation", replace(next(goal for goal in additional if goal.company == shop
                                                and goal.family == family), returning=False))
                 for shop, family in holdout.items()]
        all_text = []
    with (output / "conversations.jsonl").open("w", encoding="utf8") as stream:
        for i, (suite, case) in enumerate(cases, 1):
            db = db_by_company[case.company]
            fixture = fixtures[case.company]
            phone = f"+5567900{i:06d}"
            given_name = "Dora" if getattr(case, "returning", False) else "Aline"
            surname = "".join(chr(97 + int(digit)) for digit in str(i))
            person = f"{given_name} {surname.capitalize()} Simulada"
            number = str(100 + i)
            trace = []
            con = Conversation(db, fixture, phone, trace)
            key = case.intent if suite == "text" else case.family
            event = {
                "id": f"{suite}-{i:04d}",
                "type": suite,
                "goal": asdict(case),
                "company": case.company,
                "customer": phone,
                "profile": PERSONAS.get(key, "pergunta direta"),
                "writing": getattr(case, "writing", "direct"),
                "expected_operations": [],
                "forbidden_operations": [
                    "external_send",
                    "mark_paid",
                    "unconfirmed_checkout",
                ],
                "transcript": trace,
                "observed_orders": [],
                "reservation_delta": {},
            }
            if suite == "conversation":
                if key not in NO_ORDER:
                    event["expected_operations"] = [
                        "quote",
                        "confirmed_checkout",
                        "reserve",
                    ]
                    event["expected_order"] = expected_order(case, fixture, person, phone, number)
                else:
                    event["expected_final"] = "no_order_or_reservation"
            savepoint = await db.begin_nested()
            try:
                if suite == "text":
                    await assess_text(con, case)
                elif model:
                    event["observed_orders"], event["reservation_delta"] = await model_journey(
                        con, case, person, number, model)
                elif key in INFORMATIONAL:
                    event["observed_orders"], event["reservation_delta"] = await run_information_journey(con, case)
                else:
                    if case.returning:
                        await resolve_customer(db, fixture["tenant"], phone, person, lock=True)
                    (
                        event["observed_orders"],
                        event["reservation_delta"],
                    ) = await run_journey(con, case, person, number)
                event["result"] = "passed"
            except AssessmentError as error:
                event.update(
                    result="failed",
                    failure=error.code,
                    reason=str(error),
                    severity=error.severity,
                )
                event["observed_orders"] = await con.orders()
            except Exception as error:  # noqa: BLE001 - persist unexpected handler failures for the next scenario
                event.update(
                    result="error",
                    failure=type(error).__name__,
                    reason="Handler or SQL interrupted the scenario",
                    severity="high",
                )
            finally:
                await savepoint.rollback()
            if event["result"] != "passed":
                failures[event["failure"]] += 1
                severities[event["severity"]] += 1
            tallies[suite][event["result"]] += 1
            tallies[suite + "/" + key][event["result"]] += 1
            latencies[suite].extend(turn["elapsed_ms"] for turn in trace)
            stream.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
    final_digest = source_digest()
    version = await next(iter(db_by_company.values())).scalar(
        text("select current_setting('server_version')")
    )
    summary = {
        "backend": "PostgreSQL / app.delivery_whatsapp.answer / disposable synthetic fixtures",
        "measures": ("single-process sequential handler and DB time; excludes local buyer generation"
                     if model else "single-process sequential handler and DB time; no WhatsApp network or AI provider"),
        "postgresql": version,
        "source_sha256": initial_digest,
        "sources_unchanged_during_run": initial_digest == final_digest,
        "quality_oracle": "Independent deterministic customer-goal, visible reply and SQL assertions; human satisfaction unmeasured.",
        "scope": {
            "distinct_initial_texts": len({c.message for c in all_text}),
            "synthetic_companies": len(fixtures),
            "catalog_skus_per_company": {company: len(fixture["sku_by_id"]) for company, fixture in fixtures.items()},
            "distinct_full_conversations": len({goal for suite, goal in cases if suite == "conversation"}),
            "synthetic_customer_identities": len(cases),
            "couriers_and_vehicles_per_company": 2,
            "companies_with_returnable_skus": sorted(company for company in fixtures if company not in SHOPS),
            "conversation_families": len(PERSONAS),
            "external_sends": 0,
        },
        "failure_severities": severities,
        "seed": seed,
        "buyer": f"Ollama {model}" if model else "deterministic adaptive",
        "counts": dict(tallies),
        "failure_reasons": failures,
        "latency": {
            s: {
                "turns": len(times),
                "p50_ms": percentile(times, 0.5),
                "p95_ms": percentile(times, 0.95),
                "p99_ms": percentile(times, 0.99),
            }
            for s, times in latencies.items()
        },
    }
    (output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    return summary


def local_database_environment(env):
    databases = set()
    for key in ("APP_DATABASE_URL", "MIGRATION_DATABASE_URL", "SUPPORT_DATABASE_URL"):
        value = urlsplit(env.get(key, ""))
        if value.hostname not in {"127.0.0.1", "localhost", "::1"} or value.path not in {
            "/orion_dialogue_qa",
            "/barber_saas_e2e",
            "/orion_test",
        }:
            return False
        databases.add((value.port or 5432, value.path))
    return len(databases) == 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--per-family", type=int, default=48)
    parser.add_argument("--text-limit", type=int, default=0)
    parser.add_argument("--seed", type=int, default=409)
    parser.add_argument("--buyer-model", help="Run the six holdout journeys with an installed Ollama model")
    args = parser.parse_args()
    if not 1 <= args.per_family <= 120 or args.text_limit < 0:
        parser.error("per-family must be 1–120 and text-limit cannot be negative")
    if not local_database_environment(os.environ):
        parser.error(
            "Use the same local test database for all roles: orion_dialogue_qa, barber_saas_e2e or orion_test"
        )
    env = {
        **os.environ,
        "ORION_SIMULATION_OUTPUT": str(args.output_dir.resolve()),
        "ORION_SIMULATION_PER_FAMILY": str(args.per_family),
        "ORION_SIMULATION_TEXT_LIMIT": str(args.text_limit),
        "ORION_SIMULATION_SEED": str(args.seed),
        "ORION_SIMULATION_LOCAL_BUYER": args.buyer_model or "",
        "REQUIRE_POSTGRES_TESTS": "1",
    }
    repo = Path(__file__).resolve().parents[1]
    return subprocess.call(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-s",
            "tests/integration/test_delivery_conversation_simulation_postgres.py",
        ],
        cwd=repo,
        env=env,
    )


if __name__ == "__main__":
    sys.exit(main())
