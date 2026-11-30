import logging
from time import monotonic
from uuid import uuid4

from app.delivery_telemetry import prepared, transition


def test_turn_trace_does_not_copy_address_customer_name_message_secrets_or_provider_id(caplog):
    private = "example unsafe customer text"
    state = {"customer_name":private, "address":private, "summary":private, "stage":private,
             "paused":True, "handoff_reason":private}
    record = transition(monotonic(), private, state, kind=private, reply=True)
    event = uuid4()
    with caplog.at_level(logging.INFO, logger="orion.delivery.conversation"):
        prepared(event, record)
    assert str(event) in caplog.text and private not in caplog.text
    assert record["input"] == "text" and record["to"] == "other" and record["reason"] == "other"
