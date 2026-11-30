"""Opt-in isolated matrix exercising the durable broker at five checkout stages."""

import asyncio
import itertools
import json
import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text

from test_delivery_broker_load import percentiles, renew_peer_leases, second_owner, verify_orders
from test_delivery_broker_resilience import prepare_shop, send
from test_subscription_devices_postgres import (
    device_case, disposable_environment, event, finish, internal, new_owner_http, onboarding_db, permit,
)

pytestmark = pytest.mark.integration

STAGES = ("greeting", "selection", "identified", "summary", "confirmed")
FAULTS = ("admission_reply_lost", "competing_permits", "definite_send_failure",
          "unknown_send_outcome", "sender_restart")


async def scenario(case, index, stage, fault, alias, orders):
    phone = f"556790{index:07d}"
    # Two stores deliberately share the same phone and wire identity. The
    # comparison after each run independently checks the owner and catalogue.
    name = "Pessoa " + "".join(chr(97 + int(ch)) for ch in str(index))
    stages = ["oi", "Quero uma água de 20 litros para retirar", name, "pix", "confirmo"]
    at = STAGES.index(stage)
    for body in stages[:at]:
        await send(case, phone, body)
    message = f"recovery-{index}-{at}"
    payload = dict(phone=phone, message_id=message, event_id=message, text=stages[at])
    initial = await event(case, **payload)
    op, = initial["effects"]
    replay = {**payload, "event_id": message + "-relay" if alias else message}
    duplicate = await event(case, **replay)
    assert duplicate["duplicate"] and not duplicate["effects"]
    if fault == "admission_reply_lost":
        # Deliberately ignore the admission payload and recover the persisted
        # operation through the same polling call made by a restarted bridge.
        queue = await internal(case, "/effects/pending", method="GET")
        pending = queue.json()["effects"]
        assert any(row["operation_id"] == op["operation_id"] for row in pending)
    if fault == "competing_permits":
        claims = await asyncio.gather(*(permit(case, op) for _ in range(3)))
        authorized = [result for result in claims if result["authorized"]]
        assert len(authorized) == 1
        grant = authorized[0]
    else:
        grant = await permit(case, op)
        assert grant["authorized"], grant
    assert grant["payload"]["phone"] == phone
    if stage == "summary":
        assert "Para confirmar," in grant["payload"]["text"] and "Pix" in grant["payload"]["text"]
    if stage == "confirmed":
        assert "registrado" in grant["payload"]["text"].lower()
        orders[(case.tenant, "+" + phone)] = (name, case.price, 1, 0)
    recovery = False
    if fault == "definite_send_failure":
        state = "not_sent"
        await finish(case, op, state, error_code="synthetic_not_transmitted")
    else:
        state = "accepted"
        if fault == "unknown_send_outcome":
            await finish(case, op, "uncertain", error_code="synthetic_missing_receipt")
            recovery = True
        elif fault == "sender_restart":
            # Advance only this synthetic operation's lease age. Waiting three
            # minutes for each matrix cell would not change the SQL predicate.
            async with case.ctx.migration.begin() as db:
                await db.execute(text("""UPDATE subscription_device_effects
                    SET authorized_at=clock_timestamp()-interval '181 seconds'
                    WHERE tenant_id=:t AND id=:id"""), {"t":case.tenant,"id":op["operation_id"]})
            recovery = True
        if recovery:
            pending = (await internal(case, "/effects/pending", method="GET")).json()
            assert any(row["operation_id"] == op["operation_id"] for row in pending["reconcile"])
            assert not (await permit(case, op))["authorized"]
        result = await finish(case, op, "accepted", reconcile=recovery, provider_id="peer-" + uuid4().hex)
        assert result["state"] == "accepted"
    assert not (await permit(case, op))["authorized"]
    async with case.ctx.migration.connect() as db:
        row = (await db.execute(text("""SELECT status,attempts FROM subscription_device_effects
            WHERE tenant_id=:t AND id=:id"""), {"t":case.tenant,"id":op["operation_id"]})).one()
        assert row == (state, 1)
    return {"checkout_stage":stage,"failure":fault,"replay": "relay_id" if alias else "identical",
            "test_shop":case.price,"effect_final_state":state,"physical_send_attempts":0,
            "simulated_send_authorizations":1}


@pytest.mark.skipif(not os.getenv("ORION_DELIVERY_RECOVERY_REPORT"), reason="Opt-in PostgreSQL recovery matrix")
async def test_delivery_recovery_matrix(device_case, monkeypatch):
    output = Path(os.environ["ORION_DELIVERY_RECOVERY_REPORT"])
    first = device_case
    monkeypatch.setenv("PUBLIC_SITE_SIGNING_KEY", uuid4().hex + uuid4().hex)
    matrix = list(itertools.product(STAGES, FAULTS, (False, True)))
    rows, errors, orders = [], [], {}
    renewal_seconds: list[float] = []
    async with second_owner(first) as (other, owner):
        cases = (first, other)
        monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS", ",".join(str(case.tenant) for case in cases))
        for idx, (case, actor) in enumerate(zip(cases, (first.ctx.actor.account_id, owner))):
            await prepare_shop(case, actor, index=idx)
        done = asyncio.Event()
        renew = asyncio.create_task(renew_peer_leases(cases, done, renewal_seconds))
        try:
            # Bounded to six callers, so a full polling page is always
            # sufficient when proving restart discovery for the six test cases.
            for start in range(0, len(matrix), 3):
                batch = [(case, i, *matrix[i]) for i in range(start, min(start+3, len(matrix))) for case in cases]
                results = await asyncio.gather(*(scenario(*item, orders) for item in batch), return_exceptions=True)
                for item, result in zip(batch, results):
                    if isinstance(result, BaseException):
                        _, index, stage, fault, alias = item
                        errors.append({"id":index,"stage":stage,"failure":fault,"relay":alias,
                                       "error":type(result).__name__, "detail":str(result)[:320]})
                    else:
                        rows.append(result)
        finally:
            done.set()
            await renew
        db_ok = True
        try:
            await verify_orders(cases, orders)
        except AssertionError as exc:
            db_ok = False
            errors.append({"invariant":"commercial_orders, CRM and reserved inventory", "detail":str(exc)[:320]})
        output.write_text(json.dumps({"cases": len(matrix)*2, "passed":len(rows),"errors":errors,
            "database_verified":db_ok,"expected_confirmed_orders":len(orders),
            "lease_renewal_ms":percentiles(renewal_seconds),"rows":rows},
            ensure_ascii=False, indent=2)+"\n")
        assert not errors and db_ok, errors[:5]
