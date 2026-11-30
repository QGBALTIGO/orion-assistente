"""Low-cardinality diagnostics for a single authenticated Delivery turn."""
import json
import logging
from time import monotonic

log = logging.getLogger("orion.delivery.conversation")
STAGES = frozenset({
    "name", "mode", "receiving_blocked", "address", "payment", "change", "exchange",
    "confirm", "offer", "capacity_wait", "schedule", "split_recipient", "split_verify_address",
    "exchange_alternative", "repeat_offer", "choices", "quantity_for",
})
MEDIA = frozenset({"audio", "image", "document", "video", "sticker", "location", "live_location"})
REASONS = frozenset({"safety", "customer_request", "complaint", "payment_review", "human_requested",
                     "human", "payment", "order_amendment", "refund", "return", "commercial_exception"})


def stage(value):
    if not value:
        return "idle"
    return value if value in STAGES else "other"


def transition(started, previous, current, *, kind, receipt=False, muted=False, audio=False, reply=False):
    next_stage = stage(current.get("stage"))
    if current.get("choices"):
        next_stage = "choices"
    if current.get("quantity_for"):
        next_stage = "quantity_for"
    if muted:
        decision = "human_control"
    elif receipt:
        decision = "order_committed"
    elif audio:
        decision = "transcription_requested"
    elif current.get("paused"):
        decision = "handoff"
    elif next_stage == "capacity_wait":
        decision = "store_at_capacity"
    elif current.get("question_attempts", 0) >= 2:
        decision = "question_recovery"
    elif current.get("receiving_block"):
        decision = "fulfillment_unavailable"
    elif next_stage == "confirm" and current.get("summary") and reply:
        decision = "quote_presented"
    else:
        decision = "reply" if reply else "no_reply"
    record = {"from": stage(previous), "to": next_stage, "decision": decision,
              "input": kind if kind in MEDIA else "text", "handler_ms": round((monotonic()-started)*1000, 1)}
    if decision == "handoff":
        reason = current.get("handoff_reason")
        record["reason"] = reason if reason in REASONS else "other"
    return record


def prepared(event_id, record):
    # An operation handed to the broker still needs a provider receipt.
    log.info("delivery.turn.prepared %s", json.dumps({"event": str(event_id), **record}, separators=(",", ":")))
