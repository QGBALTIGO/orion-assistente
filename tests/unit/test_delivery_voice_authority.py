from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app import (
    delivery_handoff as handoff,
    delivery_inbound_media as media,
    delivery_whatsapp as wa,
)


@pytest.mark.parametrize(
    "pending",
    ["Cancela o pedido", "Muda o endereço para Rua Azul, 102", "Tira duas águas"],
)
@pytest.mark.parametrize(
    "heard", ["sim", "isso mesmo!", "certo", "não", "entendeu errado"]
)
def test_asr_cannot_confirm_or_discard_earlier_operation(pending, heard):
    state = {
        media.VOICE_REVIEW: pending,
        "stage": "confirm",
        "items": [{"quantity": 2}],
    }
    original = deepcopy(state)
    body, reply, fresh = media.voice_turn(
        heard, state, recognized_voice=True, review_delivered=True
    )
    assert body is None and "escrito" in reply
    assert fresh == original and state == original
    assert media.voice_turn(
        "sim", fresh, recognized_voice=False, review_delivered=True
    ) == (pending, None, {"stage": "confirm", "items": [{"quantity": 2}]})


@pytest.mark.asyncio
async def test_unassigned_operator_keeps_control_and_receives_original_audio(
    monkeypatch,
):
    state = {"paused": True, "central_handoff": True}
    phrase = "retomar atendimento"
    assert media.voice_turn(
        phrase, state, recognized_voice=True, review_delivered=False
    ) == (None, None, state)
    record = AsyncMock()
    change = AsyncMock()
    db = AsyncMock()
    control = {
        "id": "control",
        "mode": "human",
        "assigned_account_id": None,
        "pending_operation": None,
    }
    monkeypatch.setattr(handoff.inbox_runtime, "record_inbound", record)
    monkeypatch.setattr(
        handoff.inbox_control, "lock_control", AsyncMock(return_value=control)
    )
    monkeypatch.setattr(handoff, "change_mode", change)
    message = SimpleNamespace(
        selection_id=None,
        text=phrase,
        message_id="transcription-result",
        occurred_at=None,
    )
    row, paused, muted = await handoff.start(
        db,
        {"tenant_id": "tenant", "channel_id": "channel", "id": "device"},
        "+5567999999901",
        message,
        phrase,
        state,
        None,
        voice_source_id="original-voice",
    )
    assert row == control and paused["paused"] and muted
    change.assert_not_awaited()
    assert record.await_args.args[4:7] == ("original-voice", "[Áudio]", "audio")
    assert phrase not in record.await_args.args


@pytest.mark.asyncio
async def test_emergency_invalidates_quote_preserving_cart_and_order_reference():
    state = {
        "items": [{"variant_id": "v", "quantity": 2}],
        "stage": "confirm",
        "summary": "antigo",
        "proposal": {"sig": "invalid"},
        "last_order": "SINTETICO",
        "payment_preference": "cash",
    }
    reply, after = await wa.answer(
        None, None, "+5567999999901", "tem cheiro forte de gás", deepcopy(state), True
    )
    assert "193" in reply and after["paused"]
    assert (
        after.get("items") == state["items"]
        and after.get("last_order") == state["last_order"]
    )
    assert (
        after.get("payment_preference") == "cash"
        and "proposal" not in after
        and "summary" not in after
    )
