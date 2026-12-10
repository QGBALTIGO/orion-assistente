"""Unit tests for the A1 reminder-burst fix (PHASE2 §5.1, D1 + D2).

Pure functions only: no database, no transport. The burst simulation
below is the acceptance criterion in miniature — 80 reminders for the
same start time must all fit inside the widened window at 5 sends/min,
where the old 2-minute window could deliver at most 10.
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.appointment_notifications import (
    MAX_SEND_ATTEMPTS,
    REMINDER_EXPIRY_MINUTES,
    REMINDER_LEAD_MINUTES,
    REMINDER_SPREAD_MINUTES,
    is_definite_no_send,
    refused_retry_decision,
    reminder_window,
)

START = datetime(2027, 1, 10, 10, 0, tzinfo=timezone.utc)
TENANT = uuid4()


def test_reminder_window_is_inside_75_to_30_minutes_before_start():
    due, expires = reminder_window(START, TENANT, uuid4())
    assert expires == START - timedelta(minutes=REMINDER_EXPIRY_MINUTES)
    assert START - timedelta(minutes=REMINDER_LEAD_MINUTES) <= due
    assert due < START - timedelta(minutes=REMINDER_LEAD_MINUTES - REMINDER_SPREAD_MINUTES)
    assert expires - due >= timedelta(minutes=REMINDER_EXPIRY_MINUTES - REMINDER_SPREAD_MINUTES)


def test_reminder_window_is_deterministic_per_appointment():
    appointment = uuid4()
    assert reminder_window(START, TENANT, appointment) == reminder_window(START, TENANT, appointment)


def test_reminder_window_spreads_simultaneous_appointments():
    dues = {reminder_window(START, TENANT, uuid4())[0] for _ in range(80)}
    # A deterministic hash spread must not collapse 80 appointments onto
    # one due instant (the old code put all of them on the same minute).
    assert len(dues) > 40
    assert max(dues) - min(dues) >= timedelta(minutes=20)


def test_eighty_simultaneous_reminders_all_fit_at_five_per_minute():
    dues = sorted(reminder_window(START, TENANT, uuid4())[0] for _ in range(80))
    expires = START - timedelta(minutes=REMINDER_EXPIRY_MINUTES)
    # Greedy drain at the bridge's 5 msg/min: a reminder is sent at the
    # first free minute slot at or after its due time, and must go before
    # expiry. The old 2-minute window could only drain 10 this way.
    send_times = []
    for due in dues:
        slot = due.replace(second=0, microsecond=0)
        if slot < due:
            slot += timedelta(minutes=1)
        while sum(1 for sent_at in send_times if sent_at == slot) >= 5:
            slot += timedelta(minutes=1)
        assert slot < expires, "a reminder would miss its expiry window"
        send_times.append(slot)
    assert len(send_times) == 80


def test_old_two_minute_window_could_not_fit_eighty():
    # Sanity check on the problem statement itself: 5/min * 2 min = 10.
    assert 5 * 2 == 10 < 80


def test_refused_before_any_packet_is_a_definite_no_send():
    assert is_definite_no_send({"state": "refused", "accepted": False, "delivery": "not_sent"}) is True


def test_refused_without_not_sent_proof_is_not_a_definite_no_send():
    assert is_definite_no_send({"state": "refused", "accepted": False, "delivery": "unknown"}) is False
    assert is_definite_no_send({"state": "refused", "accepted": False}) is False
    assert is_definite_no_send({"state": "refused", "accepted": True, "delivery": "not_sent"}) is False
    assert is_definite_no_send({"state": "accepted", "accepted": True, "delivery": "unknown"}) is False
    assert is_definite_no_send({}) is False
    assert is_definite_no_send(None) is False


def test_definite_refusal_retries_while_attempts_and_window_remain():
    now = START - timedelta(minutes=60)
    expires = START - timedelta(minutes=30)
    data = {"state": "refused", "accepted": False, "delivery": "not_sent"}
    assert refused_retry_decision(data, 1, now, expires) == "pending"


def test_definite_refusal_fails_when_attempts_are_exhausted():
    now = START - timedelta(minutes=60)
    expires = START - timedelta(minutes=30)
    data = {"state": "refused", "accepted": False, "delivery": "not_sent"}
    assert refused_retry_decision(data, MAX_SEND_ATTEMPTS, now, expires) == "failed"


def test_definite_refusal_fails_when_retry_would_not_fit_before_expiry():
    now = START - timedelta(minutes=30, seconds=10)
    expires = START - timedelta(minutes=30)
    data = {"state": "refused", "accepted": False, "delivery": "not_sent"}
    assert refused_retry_decision(data, 1, now, expires) == "failed"


def test_ambiguous_refusal_never_retries():
    now = START - timedelta(minutes=60)
    expires = START - timedelta(minutes=30)
    data = {"state": "refused", "accepted": False, "delivery": "unknown"}
    assert refused_retry_decision(data, 1, now, expires) == "unknown"
