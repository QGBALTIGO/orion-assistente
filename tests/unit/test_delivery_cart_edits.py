"""Conversation-level cart regression cases. Only catalogue/contact reads are substituted."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from app import delivery_whatsapp as wa
from app.inventory_availability import DELIVERY_LEDGER

TENANT = UUID(int=111)
PHONE = "+5567900000174"
NOW = datetime.now(UTC)
SHOP = {
    "title": "Teste de carrinho",
    "slug": "teste-carrinho",
    "revision": 3,
    "allow_pickup": True,
    "allow_delivery": True,
    "accepting_orders": True,
    "opening_hours": [],
    "closed_dates": [],
    "timezone": "America/Campo_Grande",
    "payment_methods": ["pix", "cash"],
}


def sku(key, label, balance):
    return {
        "variant_id": str(UUID(int=key)),
        "label": label,
        "name": label,
        "unit_price_cents": 750,
        "exchange_container_id": None,
        "mode": "tracked",
        "source": DELIVERY_LEDGER,
        "observed_at": NOW - timedelta(days=1),
        "valid_until": NOW,
        "reserved_quantity": 0,
        "quantity_on_hand": balance,
    }


W10 = sku(10, "Água mineral 10 L", 12)
W20 = sku(20, "Água mineral 20 L", 5)
ICE = sku(50, "Gelo em cubos 5 kg", 9)
JUICE = sku(60, "Suco de uva 1 L", 5)
CATALOG = [W10, W20, ICE, JUICE]


def cart(lines):
    return [
        {"variant_id": row["variant_id"], "quantity": count} for row, count in lines
    ]


@pytest.fixture
def talk(monkeypatch):
    async def catalogue(db, tenant, **kwargs):
        assert tenant == TENANT
        return SHOP, CATALOG

    async def contact(db, tenant, phone):
        return None

    async def forbidden(*args, **kwargs):
        raise AssertionError("An edit must never persist a checkout")

    async def estimate(db, tenant, shop, draft, *, source):
        assert source == "whatsapp" and tenant == TENANT
        indexed = {r["variant_id"]: r for r in CATALOG}
        lines = []
        for item in draft.items:
            row = indexed[str(item.variant_id)]
            assert 1 <= item.quantity <= row["quantity_on_hand"]
            lines.append(
                {
                    "product_id": row["variant_id"],
                    "variant_id": row["variant_id"],
                    "product_revision": 1,
                    "variant_revision": 1,
                    "unit_price_cents": row["unit_price_cents"],
                    "product_name": row["label"],
                    "quantity": item.quantity,
                    "total_cents": row["unit_price_cents"] * item.quantity,
                }
            )
        return (
            {
                "items": lines,
                "total_cents": sum(r["total_cents"] for r in lines),
                "delivery_fee_cents": 0,
                "estimate_version": "fixture",
                "eta_minutes": None,
                "exchange_containers": [],
            },
            [],
            {"policy_revision": 1},
        )

    from app import delivery_storefront

    monkeypatch.setenv(
        "PUBLIC_SITE_SIGNING_KEY", "synthetic-local-delivery-cart-quote-key"
    )
    monkeypatch.setattr(delivery_storefront, "prepare_checkout", estimate)
    monkeypatch.setattr(wa, "shop_and_items", catalogue)
    monkeypatch.setattr(wa, "customer_for_phone", contact)
    monkeypatch.setattr(wa, "previous_verified_name", contact)
    monkeypatch.setattr(delivery_storefront, "save_checkout", forbidden)

    async def say(body, state):
        return await wa.answer(None, TENANT, PHONE, body, state, True)

    return say


async def test_removing_one_unit_keeps_remainder_and_other_sku(talk):
    state = {
        "stage": "payment",
        "customer_name": "Maria",
        "mode": "pickup",
        "items": cart([(W20, 3), (ICE, 2)]),
    }
    _, after = await talk("Tira uma água de 20 litros", state)
    assert after["items"] == cart([(W20, 2), (ICE, 2)])


async def test_quantity_correction_preserves_other_products(talk):
    state = {
        "stage": "mode",
        "customer_name": "Ana",
        "items": cart([(W20, 3), (ICE, 2)]),
    }
    _, after = await talk("Na verdade duas águas de 20 litros", state)
    assert after["items"] == cart([(W20, 2), (ICE, 2)])


async def test_deictic_partial_cancellation_asks_sku_then_continues(talk):
    state = {"stage": "name", "items": cart([(W10, 3), (ICE, 2)])}
    reply, pending = await talk("Não cancela tudo, só tira uma", state)
    assert "qual" in reply.lower() and pending["items"] == state["items"]
    _, updated = await talk("da água de 10 litros", pending)
    assert updated["items"] == cart([(W10, 2), (ICE, 2)])
    assert "customer_name" not in updated


# Each intent runs in five materially different draft phases. A confirmation
# already on screen must be invalidated. Exchange, payment and contact fields
# have different rules and stock checks still apply in all of them.
BASE = [(W10, 4), (ICE, 2), (JUICE, 1)]


def row_quantities(water=4, ice=2, juice=1, *, water20=0):
    return [
        (r, n)
        for r, n in ((W10, water), (ICE, ice), (JUICE, juice), (W20, water20))
        if n
    ]


EDITS = (
    ("tira uma água de 10 litros", row_quantities(water=3)),
    ("remove duas águas de 10 litros", row_quantities(water=2)),
    ("quero tirar o gelo", row_quantities(ice=0)),
    ("pode tirar uma unidade do gelo", row_quantities(ice=1)),
    ("cancela o suco", row_quantities(juice=0)),
    ("tira a água", row_quantities(water=0)),
    ("remove o suco, mas mantém o gelo", row_quantities(juice=0)),
    ("retire 2 águas de 10 L e um gelo", row_quantities(water=2, ice=1)),
    ("remova uma água de 10 L e o suco", row_quantities(water=3, juice=0)),
    ("tira todo o gelo", row_quantities(ice=0)),
    ("não cancela tudo, só tira um gelo", row_quantities(ice=1)),
    ("não cancela o carrinho, mas remove uma água de 10 L", row_quantities(water=3)),
    ("adiciona um gelo", row_quantities(ice=3)),
    ("adiciona gelo", row_quantities(ice=3)),
    ("inclua dois sucos", row_quantities(juice=3)),
    ("acrescente duas águas de 10 L", row_quantities(water=6)),
    ("mais uma água de 20 litros", row_quantities(water20=1)),
    ("coloca 3 gelos", row_quantities(ice=5)),
    ("põe mais um suco", row_quantities(juice=2)),
    ("bota mais duas águas de 20 L", row_quantities(water20=2)),
    ("adiciona uma água de 20 L e dois gelos", row_quantities(water20=1, ice=4)),
    ("inclui um gelo e um suco", row_quantities(ice=3, juice=2)),
    ("na verdade duas águas de 10 litros", row_quantities(water=2)),
    ("melhor 3 gelos", row_quantities(ice=3)),
    ("na verdade quero quatro sucos", row_quantities(juice=4)),
    ("ajusta para 1 água de 10 L", row_quantities(water=1)),
    ("corrigindo, três gelos", row_quantities(ice=3)),
    ("muda pra duas águas de 10 L", row_quantities(water=2)),
    ("altera para três sucos", row_quantities(juice=3)),
    ("na verdade são 2 sucos e três gelos", row_quantities(juice=2, ice=3)),
    ("só quero uma água de 10 litros", [(W10, 1)]),
    ("quero só dois gelos", [(ICE, 2)]),
    ("deixa apenas três sucos", [(JUICE, 3)]),
    ("quero apenas um gelo e dois sucos", [(ICE, 1), (JUICE, 2)]),
    ("apenas duas águas de 20 L", [(W20, 2)]),
    ("troca uma água de 10 L por um gelo", row_quantities(water=3, ice=3)),
    ("troque os gelos pelo suco", row_quantities(ice=0, juice=3)),
    ("troque uma água de 10 litros por duas de suco", row_quantities(water=3, juice=3)),
    ("substitua o suco por uma água de 20 L", row_quantities(juice=0, water20=1)),
    ("troca o gelo pela água de 20 L", row_quantities(ice=0, water20=2)),
)


def draft(stage):
    result = {"stage": stage, "items": cart(BASE)}
    if stage != "name":
        result["customer_name"] = "Cliente Sintético"
    if stage in {"exchange", "payment", "confirm"}:
        result["mode"] = "pickup"
    if stage == "confirm":
        result.update(
            payment_preference="pix",
            proposal={"idempotency_key": "old-draft"},
            delivery_presentation_id="old-button",
            summary="Resumo anterior",
        )
    return result


@pytest.mark.parametrize("stage", ["name", "mode", "exchange", "payment", "confirm"])
@pytest.mark.parametrize("message,expected", EDITS)
async def test_explicit_edit_preserves_unmentioned_items_rechecks_stock_and_renews_offer(
    talk, stage, message, expected
):
    original = draft(stage)
    reply, updated = await talk(message, original)
    assert reply and updated.get("items") == cart(expected)
    assert original["items"] == cart(BASE)
    assert updated.get("last_order") is None
    assert updated.get("delivery_presentation_id") != "old-button"
    assert updated.get("proposal", {}).get("idempotency_key") != "old-draft"
    if stage == "confirm":
        assert updated["stage"] == "confirm"
        assert updated["proposal"]["items"] == cart(expected)
        assert "Para confirmar," in reply
    if stage == "name":
        assert "customer_name" not in updated
    else:
        assert updated.get("customer_name") == original["customer_name"]


@pytest.mark.parametrize(
    "message",
    [
        "Eu não falei pra cancelar",
        "não cancela tudo",
        "cancela o cancelamento",
        "não quero cancelar",
        "não tire o gelo",
        "eu não pedi para remover",
    ],
)
async def test_negated_change_preserves_draft_and_confirmed_reference(talk, message):
    original = {**draft("confirm"), "last_order": "1ABC0000"}
    _, after = await talk(message, original)
    assert (
        after["items"] == original["items"]
        and after["last_order"] == original["last_order"]
    )


@pytest.mark.parametrize(
    "message",
    ["n quero mais n", "cancela ae", "desistir", "cancela tudo", "não vou querer"],
)
async def test_withdrawal_of_draft_preserves_registered_order_reference(talk, message):
    original = {**draft("confirm"), "last_order": "1ABC0000"}
    _, updated = await talk(message, original)
    assert updated == {"last_order": "1ABC0000"}


@pytest.mark.parametrize(
    "message",
    [
        "tira 4 gelos",
        "tira 0 gelo",
        "tira -2 gelos",
        "tira 1/2 gelo",
        "adiciona metade de uma água",
        "tira o gelo e o abacaxi",
        "troca o suco por abacaxi",
        "na verdade 99 gelos",
        "adiciona água",
        "tira o suco, mas mantém o abacaxi",
    ],
)
async def test_ambiguous_or_impossible_edits_do_not_replace_third_items(talk, message):
    original = draft("confirm")
    _, updated = await talk(message, original)
    assert updated.get("items") == original["items"]
    assert updated.get("proposal", {}).get("idempotency_key") != "old-draft"


async def test_above_existing_quantity_can_be_corrected_with_just_a_number(talk):
    state = draft("payment")
    _, pending = await talk("tira sete gelos", state)
    _, after = await talk("um", pending)
    assert after["items"] == cart(row_quantities(ice=1))


async def test_customer_can_revise_excessive_stock_without_losing_the_other_lines(talk):
    state = draft("payment")
    _, pending = await talk("adiciona 80 gelos", state)
    _, after = await talk("três", pending)
    assert after["items"] == cart(row_quantities(ice=3))


@pytest.mark.parametrize("stage", ["name", "mode", "payment", "confirm"])
@pytest.mark.parametrize(
    "phrase",
    [
        "Na verdade, quero 3 águas de 10 litros",
        "na verdade, eu queria três águas de 10 L",
        "corrigindo, quero 3 águas de 10L!",
        "melhor, eu vou querer três águas de 10 litros",
        "na verdade, são 3 águas de 10 litros",
        "corrigindo, água de 10 L x 3",
    ],
)
async def test_clause_after_comma_obeys_spoken_quantity(talk, stage, phrase):
    _, after = await talk(phrase, draft(stage))
    assert after["items"] == cart(row_quantities(water=3))


@pytest.mark.parametrize(
    "phrase", ["melhor duas águas de 20 L", "muda pra 2 águas de 20 litros"]
)
async def test_new_size_in_a_set_command_needs_explicit_swap_or_add(talk, phrase):
    before = draft("confirm")
    response, after = await talk(phrase, before)
    assert "trocar" in response
    assert after["items"] == before["items"] and "proposal" not in after


async def test_keep_one_named_sku_preserves_its_count(talk):
    _, after = await talk("deixa só o gelo", draft("payment"))
    assert after["items"] == cart([(ICE, 2)])


@pytest.mark.parametrize(
    "phrase,desired",
    [
        ("tira uma água de 10 L e adiciona um gelo", row_quantities(water=3, ice=3)),
        ("inclui dois sucos, mas remove um gelo", row_quantities(ice=1, juice=3)),
        (
            "coloca um gelo e troca o suco por uma água de 20 L",
            row_quantities(ice=3, juice=0, water20=1),
        ),
    ],
)
async def test_compound_edits_apply_atomically_with_their_own_verbs(
    talk, phrase, desired
):
    _, after = await talk(phrase, draft("payment"))
    assert after["items"] == cart(desired)


async def test_compound_edits_abort_all_changes_if_any_target_is_unknown(talk):
    before = draft("confirm")
    _, after = await talk("tira um gelo e adiciona o pêssego", before)
    assert after["items"] == before["items"] and "proposal" not in after


@pytest.fixture
def empties(talk, monkeypatch):
    monkeypatch.setitem(W20, "exchange_container_id", str(UUID(int=327)))
    monkeypatch.setitem(W20, "category", "Água")
    monkeypatch.setitem(W10, "category", "Água")
    return {
        "stage": "exchange",
        "items": cart([(W20, 2), (ICE, 1)]),
        "customer_name": "Joana",
        "mode": "pickup",
        "payment_preference": "pix",
    }


@pytest.mark.parametrize(
    "message",
    [
        "Sim, tenho o vazio para trocar",
        "Não, na verdade eu tenho",
        "tenho o casco",
        "Tenho os dois vazios",
        "tenho dois galões de 20 L",
        "vou devolver os vasilhames",
        "sim",
        "sim, tenho sim",
    ],
)
async def test_typed_returnable_consent_reaches_real_signed_review(
    talk, empties, message
):
    reply, after = await talk(message, empties)
    assert after["stage"] == "confirm" and after["proposal"]["accept_exchange"] is True
    assert "Com devolução" in reply and after["items"] == empties["items"]


@pytest.mark.parametrize(
    "message",
    [
        "não tenho o vasilhame",
        "Não, o galão ficou na casa da minha mãe",
        "Vou precisar do galão",
        "Só tenho um casco",
        "tenho um galão de 10 litros",
        "meu vasilhame está furado",
        "sem os vazios",
    ],
)
async def test_partial_absent_or_incompatible_empty_offers_compatible_available_stock(
    talk, empties, message
):
    reply, after = await talk(message, empties)
    assert "sem troca" in reply and W10["label"] in reply and ICE["label"] not in reply
    assert (
        after["exchange_refused"]
        and not after.get("proposal")
        and after["items"] == empties["items"]
    )
    _, unchanged = await talk("sim", after)
    assert unchanged.get("exchange_refused") and not unchanged.get("accept_exchange")
    review, swapped = await talk("a primeira", unchanged)
    assert swapped["stage"] == "confirm" and not swapped["proposal"]["accept_exchange"]
    assert swapped["items"] == cart([(ICE, 1), (W10, 2)]) and W10["label"] in review


@pytest.mark.parametrize(
    "message",
    [
        "Talvez eu tenha o casco",
        "Não, pode mandar",
        "tenho que devolver?",
        "não sei",
        "vou ver depois",
    ],
)
async def test_unclear_returnable_response_does_not_sign_a_quote(
    talk, empties, message
):
    reply, after = await talk(message, empties)
    assert reply and after["stage"] == "exchange" and not after.get("proposal")


async def test_accepted_empty_counts_follow_products_and_quantity(talk, empties):
    _, accepted = await talk("tenho os dois vazios", empties)
    _, updated = await talk("adiciona um gelo", accepted)
    assert updated["stage"] == "confirm" and updated["proposal"]["accept_exchange"]
    reply, changed = await talk("adiciona uma água de 20 litros", updated)
    assert (
        "3 vasilhames" in reply
        and changed["stage"] == "exchange"
        and not changed.get("proposal")
    )
    _, recovered = await talk("agora tenho todos os vazios", changed)
    assert recovered["stage"] == "confirm" and recovered["proposal"]["accept_exchange"]


async def test_repeated_empty_refusal_preserves_choices_and_does_not_reissue_the_question(
    talk, empties
):
    _, refused = await talk("não tenho o casco", empties)
    ack, confirmed_refusal = await talk("já falei que não", refused)
    assert "vasilhame" not in ack and confirmed_refusal["exchange_refused"]
    silent, still_open = await talk("já falei que não", confirmed_refusal)
    assert silent is None and still_open["items"] == empties["items"]
    price, same = await talk("qual o preço da água de 10 L?", still_open)
    assert (
        "R$ 7,50" in price
        and "vasilhame vazio" not in price
        and same["items"] == empties["items"]
    )
    options, same = await talk("quais as opções sem troca?", still_open)
    assert W10["label"] in options and same["items"] == empties["items"]
    _, after = await talk("opção 1", same)
    assert after["stage"] == "confirm" and after["items"] == cart([(ICE, 1), (W10, 2)])
