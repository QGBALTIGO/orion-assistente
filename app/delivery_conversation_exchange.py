"""Customer consent to return the empty containers required by actual cart lines."""

import re
from collections import Counter

from app import delivery_conversation_progress as progress
from app.delivery_product_text import bundle_item, cooking_gas, cylinder_sizes, item_sizes
from app.inventory_availability import available_quantity
from app.qr_commerce_understanding import QUANTITY_PHRASES, norm

CONTAINER = (
    r"(?:vasilhames?|cascos?|galao|galoes|garrafoes|garrafao|vazi[oa]s?|embalagens?)"
)
NUMBERS = "|".join(
    re.escape(word) for word in sorted(QUANTITY_PHRASES, key=len, reverse=True)
)
COUNT = re.compile(
    rf"\b(?:tenho|temos|trouxe|devolvo|com)\s+(?:(?:so|apenas|os|as)\s+)*(\d+|{NUMBERS})\b"
)
LITRES = re.compile(r"\b(\d+)\s*(?:l|litros?)\b")


def required(lines, indexed):
    amounts: Counter[str] = Counter()
    for line in lines:
        row = indexed.get(line["variant_id"])
        if row and row.get("exchange_container_id"):
            amounts[str(row["exchange_container_id"])] += line["quantity"]
    return dict(amounts)


def covered(needed, accepted):
    return bool(needed) and all(
        n <= accepted.get(kind, 0) for kind, n in needed.items()
    )


def question(lines, indexed):
    entries = [
        (line["quantity"], indexed[line["variant_id"]]["label"])
        for line in lines
        if indexed.get(line["variant_id"], {}).get("exchange_container_id")
    ]
    total = sum(n for n, _ in entries)
    if not total:
        return "Você tem os vasilhames vazios para devolver na troca?"
    sizes = ", ".join(f"{n} × {label}" for n, label in entries)
    package = (
        "um vasilhame vazio compatível"
        if total == 1
        else f"os {total} vasilhames vazios correspondentes"
    )
    return f"Para {sizes}, você tem {package} para devolver na troca?"


def answer_kind(body, needed, selected, refused):
    value = " ".join(norm(body).strip(" .!").split())
    value = re.sub(
        r"^(?:nao|n)[, ]+(?:na verdade|quer dizer|pensando bem)[, ]+(?=(?:eu )?(?:tenho|temos|estou com|to com)\b)",
        "",
        value,
    )
    if "?" in value or re.search(
        r"\b(?:talvez|acho|nao sei|nao lembro|tenho que|preciso devolver|sera que|se eu)\b",
        value,
    ):
        return None
    # Negation takes scope over possession/return. A bare consent after a refusal
    # can refer to choosing an alternative, so it cannot authorize an exchange.
    if value in {
        "nao",
        "n",
        "negativo",
        "sem troca",
        "nao tenho",
        "n tenho",
    } or re.search(
        r"\b(?:nao|n) (?:tenho|temos|possuo|vou devolver|consigo devolver|serve)|"
        rf"\bsem (?:[oa]s? )?{CONTAINER}\b|\b(?:precis(?:o|ar)|comprar) (?:d?[oa]s?|um[a]?) {CONTAINER}\b|"
        r"\b(?:furad[oa]|quebrad[oa]|outro tamanho|tamanho diferente)\b|"
        r"^(?:nao|n)[, ]+.*\b(?:ficou (?:na|no|com)|esta em outro|ta em outro|deixei|esqueci|emprestei|perdi)\b",
        value,
    ):
        return "no"
    if re.search(r"\b(?:nao|n)\b", value):
        return None
    held = bool(
        re.search(
            r"\b(?:tenho|temos|possuo|estou com|to com|vou devolver|consigo devolver|pode levar|ja separei|trouxe|devolvo)\b",
            value,
        )
    )
    if held:
        stated_sizes = set(LITRES.findall(value))
        expected_sizes = {
            size for row in selected for size in LITRES.findall(norm(row["label"]))
        }
        if stated_sizes and expected_sizes and stated_sizes != expected_sizes:
            return "no" if stated_sizes.isdisjoint(expected_sizes) else None
        stated_models = cylinder_sizes(value)
        cylinders = [row for row in selected if cooking_gas(row)]
        jug = re.search(r"\b(?:galao|galoes|garrafao|garrafoes)\b", value)
        cylinder = re.search(r"\b(?:botijao|botijoes|bujao|bujoes|cilindros?)\b", value)
        if (len(cylinders) == len(selected) and (stated_sizes or jug)) or (not cylinders and cylinder):
            return "no"
        if cylinders and len(cylinders) < len(selected) and (jug or cylinder or stated_sizes):
            return None
        stated_count = COUNT.search(value)
        if stated_models:
            expected_models = set().union(*(item_sizes(row) for row in cylinders))
            if not cylinders or (expected_models and stated_models.isdisjoint(expected_models)):
                return "no"
            if (len(needed) != 1 or len(expected_models) != 1
                    or stated_models != expected_models
                    or (not stated_count and sum(needed.values()) > 1)):
                return None
        if stated_count:
            raw = stated_count[1]
            count = int(raw) if raw.isdecimal() else QUANTITY_PHRASES[raw]
            if len(needed) > 1:
                return None
            if count < sum(needed.values()):
                return "no"
        if (
            re.search(rf"\b{CONTAINER}\b|\btod[oa]s?\b", value)
            or stated_count
            or stated_models
            or re.fullmatch(r"(?:sim[, ]+)?(?:eu )?(?:tenho|temos)(?: sim)?", value)
        ):
            return "yes"
    if not refused and value in {
        "sim",
        "s",
        "sm",
        "sim sim",
        "com certeza",
        "tenho",
        "isso mesmo",
    }:
        return "yes"
    return None


def alternative_for(original, candidate, mode):
    if not candidate or candidate.get("exchange_container_id") or (mode and not candidate.get("allow_" + mode, True)):
        return False
    if bundle_item(original) or bundle_item(candidate):
        if not (bundle_item(original) and bundle_item(candidate) and original.get("product_id") and original['product_id'] == candidate.get('product_id')):
            return False
    original_is_gas, candidate_is_gas = cooking_gas(original), cooking_gas(candidate)
    if original_is_gas or candidate_is_gas:
        sizes = item_sizes(original)
        return original_is_gas and candidate_is_gas and len(sizes) == 1 and sizes == item_sizes(candidate)
    product_id = original.get("product_id")
    category = norm(original.get("category") or "")
    return bool((product_id and product_id == candidate.get("product_id"))
                or (category and category == norm(candidate.get("category") or "")))


def choose_without_exchange(body, state, indexed, selected, now):

    if len(selected) != 1 or not state.get("exchange_options"):
        return None
    offered = [indexed.get(identity) for identity in state["exchange_options"]]
    # Keep the original positions when a saved option is no longer compatible.
    choices = [row if alternative_for(selected[0], row, state.get("mode")) else None for row in offered]
    if not any(choices):
        return None
    from app import delivery_conversation_edits as edits, delivery_whatsapp as wa

    value = norm(body).strip(" .!")
    if "?" in value or re.search(
        r"\b(?:qual|quais|qto|quanto|preco|valor|custa|tem certeza|como)\b", value
    ):
        return None
    ordinal = re.fullmatch(
        r"(?:a |opcao |a opcao )?([1-3]|primeira|segunda|terceira)", value
    )
    count = None
    if ordinal:
        token = ordinal[1]
        position = (
            int(token)
            if token.isdigit()
            else {"primeira": 1, "segunda": 2, "terceira": 3}[token]
        )
        chosen = choices[position - 1] if position <= len(choices) else None
    else:
        count, mention = edits.target_count(value)
        candidates = [row for row in choices if row]
        identity = edits.identify(mention, candidates) if candidates else None
        chosen = indexed.get(identity)
    if chosen is None:
        return None
    old = str(selected[0]["variant_id"])
    new = str(chosen["variant_id"])
    lines = {line["variant_id"]: line["quantity"] for line in state["items"]}
    previous_amount = lines.pop(old)
    if count is not None and not 0 < count <= 100:
        return "Quantas unidades da opção sem troca você quer colocar no lugar?", state
    lines[new] = lines.get(new, 0) + (previous_amount if count is None else count)
    result = [{"variant_id": key, "quantity": qty} for key, qty in lines.items()]
    if problem := wa.stock_problem(result, indexed, now):
        return problem, state
    updated = edits.without_offer(state)
    for key in (
        "accept_exchange",
        "exchange_accepted",
        "exchange_refused",
        "exchange_options",
    ):
        updated.pop(key, None)
    updated["items"] = result
    return None, updated


def respond(body, state, items, now):
    indexed = {str(row["variant_id"]): row for row in items}
    needed = required(state["items"], indexed)
    if not needed:
        return None, state
    selected = [
        indexed[line["variant_id"]]
        for line in state["items"]
        if indexed.get(line["variant_id"], {}).get("exchange_container_id")
    ]
    refused = state.get("exchange_refused", False)
    kind = answer_kind(body, needed, selected, refused)
    if (
        refused
        and kind is None
        and (
            replacement := choose_without_exchange(body, state, indexed, selected, now)
        )
    ):
        return replacement
    if kind == "yes":
        accepted = {**state, "accept_exchange": True, "exchange_accepted": needed}
        accepted.pop("exchange_refused", None)
        accepted.pop("exchange_options", None)
        return None, accepted
    if kind == "no" or refused:
        updated = {**state, "stage": "exchange", "exchange_refused": True}
        updated.pop("accept_exchange", None)
        updated.pop("exchange_accepted", None)
        show_options = bool(
            re.search(r"\b(?:opcoes|opcao|alternativas?|quais)\b", norm(body))
        )
        if refused and not show_options:
            if refused == "acknowledged" and body:
                return None, state
            updated["exchange_refused"] = "acknowledged"
            return (
                "Mantive o carrinho em aberto. Você pode pedir para tirar esse item, trocar de produto ou chamar um atendente.",
                updated,
            )
        updated.pop("exchange_options", None)
        mode = state.get("mode")
        choices = [
            row
            for row in items
            if any(alternative_for(original, row, mode) for original in selected)
            and (available_quantity(row, now) or 0) > 0
        ]
        if choices and len(selected) == 1:
            updated["exchange_options"] = [
                str(row["variant_id"]) for row in choices[:3]
            ]
            menu = "\n".join(
                f"{pos}. {row['label']}" for pos, row in enumerate(choices[:3], 1)
            )
            return (
                "Essa apresentação exige a devolução do vazio. Qual opção sem troca você quer no lugar?\n"
                + menu,
                updated,
            )
        if choices:
            return (
                "Há mais de um produto com troca no carrinho. Qual produto sai e qual entra? As opções sem troca incluem "
                + ", ".join(row["label"] for row in choices[:3])
                + ".",
                updated,
            )
        return (
            "Essa apresentação exige a devolução do vazio. Não encontrei uma opção correspondente sem troca. Você pode tirar o item do carrinho ou pedir ajuda de um atendente.",
            updated,
        )
    return progress.clarify(question(state["items"], indexed), state)
