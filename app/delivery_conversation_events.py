"""Scope incoming Delivery identities to the authenticated conversation."""

from hashlib import sha256
import json

from sqlalchemy import text


def storage_key(generation, phone, event_id):
    material = json.dumps([str(generation), phone, event_id], separators=(",", ":")).encode()
    return "delivery:" + sha256(material).hexdigest()


async def already_recorded(db, params):
    # Rows written before contact-scoped keys stored the bridge ID verbatim.
    # The contact and generation predicates apply to both key formats.
    return bool(await db.scalar(text("""SELECT EXISTS (SELECT 1 FROM subscription_device_events
        WHERE tenant_id=:t AND device_id=:d AND generation=:g AND payload->>'phone'=:phone
          AND (payload->>'delivery'='true' OR payload ? 'delivery_ignored')
          AND (provider_event_id IN (:event,:legacy_event) OR payload->>'message_id'=:message))"""), params))


def out_of_order(payload, last):
    if payload.occurred_at != last["occurred_at"]:
        return payload.occurred_at < last["occurred_at"]
    previous_order = last["payload"].get("ingress_order")
    return previous_order is not None and payload.ingress_order is not None and payload.ingress_order <= previous_order


async def record_late(db, params, payload, *, reason="out_of_order", extra=None):
    # The marker is not a conversation transition. It must not supersede the
    # previous reply or become a source of draft/confirmation state.
    marker = {"phone": payload.phone, "message_id": payload.message_id, "delivery_ignored": reason}
    marker.update(extra or {})
    return (await db.execute(text("""INSERT INTO subscription_device_events
        (tenant_id,device_id,generation,provider_event_id,kind,occurred_at,payload)
        VALUES(:t,:d,:g,:event,'text',:at,CAST(:marker AS jsonb)) ON CONFLICT DO NOTHING RETURNING id"""),
        {**params, "at": payload.occurred_at, "marker": json.dumps(marker)})).scalar_one_or_none()
