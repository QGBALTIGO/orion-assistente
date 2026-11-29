"""Restricted event workflow. Unknown submissions are reconciled by consulting the sale."""

import asyncio
from datetime import datetime
from hashlib import sha256
from uuid import uuid4
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives import hashes
from fastapi import HTTPException
from sqlalchemy import text

from app.fiscal import authorizer, events, signature, store, submissions, xml
from app.fiscal.certificates import holder

MATCH = (
    "tenant_id=:t AND establishment_id=:e AND draft_id=:d AND kind=:k AND sequence=:s"
)


def now():
    return datetime.now(ZoneInfo("America/Campo_Grande"))


async def parameters(db, tenant, draft, kind, seq):
    if not submissions.permitted(tenant):
        raise PermissionError("Empresa fora da homologação de eventos em MS.")
    est = await store.establishment(db, tenant)
    return {"t": tenant, "e": est["id"], "d": draft, "k": kind, "s": seq}, est


async def stage(
    db, tenant, draft, kind, seq, reason, private_key, certificate, attested=False
):
    p, est = await parameters(db, tenant, draft, kind, seq)
    if not attested:
        raise ValueError(
            "Confirme os requisitos legais da operação antes de preparar o evento."
        )
    source = (
        await db.execute(
            text("""SELECT state FROM fiscal_submissions
       WHERE tenant_id=:t AND establishment_id=:e AND draft_id=:d FOR UPDATE"""),
            p,
        )
    ).scalar_one_or_none()
    if source != "authorized" or holder(certificate)[:8] != est["cnpj"][:8]:
        raise ValueError("Confira a autorização de homologação e o titular do A1.")
    p["reason_sha"] = sha256(reason.strip().encode()).hexdigest()
    previous = await db.scalar(
        text("SELECT reason_sha FROM fiscal_sale_events WHERE " + MATCH), p
    )
    if previous:
        if previous != p["reason_sha"]:
            raise ValueError("Já existe outro texto nesta sequência.")
        return
    others = await store.rows(
        db,
        "SELECT kind,sequence,state FROM fiscal_sale_events WHERE tenant_id=:t AND establishment_id=:e AND draft_id=:d",
        **p,
    )
    if any(row["kind"] == "cancel" or row["state"] != "registered" for row in others):
        raise ValueError(
            "Existe um cancelamento ou um evento anterior pendente de conciliação."
        )
    if kind == "correction" and seq != 1 + max(
        (r["sequence"] for r in others if r["kind"] == "correction"), default=0
    ):
        raise ValueError("A correção precisa seguir a última sequência registrada.")
    _, model, proc = await store.official_sale(db, tenant, draft)
    packet = events.new_event(
        proc,
        kind,
        seq,
        reason,
        now(),
        private_key,
        certificate,
    )
    p.update(raw=packet, sha=sha256(packet).hexdigest())
    await db.execute(
        text("""INSERT INTO fiscal_sale_events(tenant_id,establishment_id,draft_id,kind,sequence,request_xml,request_sha,reason_sha)
       VALUES(:t,:e,:d,:k,:s,:raw,:sha,:reason_sha)"""),
        p,
    )


async def claim(db, tenant, draft, kind, seq, certificate):
    p, est = await parameters(db, tenant, draft, kind, seq)
    if holder(certificate)[:8] != est["cnpj"][:8]:
        raise ValueError("O A1 não corresponde ao estabelecimento.")
    rows = await store.rows(
        db,
        "SELECT * FROM fiscal_sale_events WHERE "
        + MATCH
        + " AND state IN ('queued','uncertain') AND next_check<=now() FOR UPDATE SKIP LOCKED",
        **p,
    )
    if not rows:
        return None
    row = rows[0]
    if row["attempts"] >= 8:
        await db.execute(
            text(
                "UPDATE fiscal_sale_events SET state='review',lease_id=NULL WHERE "
                + MATCH
            ),
            p,
        )
        return None
    packet = bytes(row["request_xml"])
    if sha256(packet).hexdigest() != row["request_sha"]:
        raise ValueError("Falha de integridade do evento.")
    event = xml.parse(packet).find(events.NS + "evento")
    cert = signature.verify(event, event.find(events.NS + "infEvento"))
    action = "submit" if row["state"] == "queued" else "query"
    if action == "submit" and cert.fingerprint(
        hashes.SHA256()
    ) != certificate.fingerprint(hashes.SHA256()):
        raise ValueError("O A1 diverge da assinatura deste evento.")
    sale = (
        await store.rows(
            db,
            "SELECT model,access_key,digest FROM fiscal_submissions WHERE tenant_id=:t AND establishment_id=:e AND draft_id=:d",
            **p,
        )
    )[0]
    if kind == "cancel" and action == "submit":
        _, _, proc = await store.official_sale(db, tenant, draft)
        authorized_at = xml.parse(proc).findtext(
            events.NS + "protNFe/" + events.NS + "infProt/" + events.NS + "dhRecbto"
        )
        try:
            events.within_window(
                sale["model"], kind, datetime.fromisoformat(authorized_at), now()
            )
        except ValueError:
            await db.execute(
                text(
                    "UPDATE fiscal_sale_events SET state='review',reason='Prazo de cancelamento normal expirado.' WHERE "
                    + MATCH
                ),
                p,
            )
            return None
    p["lease"] = uuid4()
    await db.execute(
        text(
            "UPDATE fiscal_sale_events SET state='uncertain',attempts=attempts+1,lease_id=:lease,next_check=now()+interval '90 seconds' WHERE "
            + MATCH
        ),
        p,
    )
    return p, action, sale, packet, row["attempts"] + 1


async def finish(db, tenant, p, action, attempt, result, reply):
    if p["t"] != tenant:
        raise ValueError("Empresa do evento divergente.")
    data = result.processed if result else None
    code = result.status if result else None
    if data:
        state = "registered"
    elif attempt >= 8 or (
        action == "submit"
        and code
        and code not in {"108", "109", "128", "136", "573", "656", "999"}
    ):
        state = "review"
    else:
        state = "uncertain"
    delay = 3600 if code == "656" else min(3600, 60 * 2 ** (attempt - 1))
    args = {
        **p,
        "state": state,
        "code": code,
        "reason": result.reason
        if result
        else "Resposta não confirmada. Consultar a chave original.",
        "protocol": result.protocol if data else None,
        "data": data,
        "sha": sha256(data).hexdigest() if data else None,
        "delay": delay,
        "action": action,
        "reply": reply,
        "reply_sha": sha256(reply).hexdigest() if reply else None,
    }
    changed = await db.scalar(
        text(
            """UPDATE fiscal_sale_events SET state=:state,code=:code,reason=:reason,protocol=:protocol,
      processed_xml=:data,processed_sha=:sha,lease_id=NULL,next_check=now()+CAST(:delay AS int)*interval '1 second' WHERE """
            + MATCH
            + " AND state='uncertain' AND lease_id=:lease RETURNING draft_id"
        ),
        args,
    )
    if changed:
        await db.execute(
            text("""INSERT INTO fiscal_sale_event_attempts(tenant_id,establishment_id,draft_id,kind,sequence,attempt_id,action,reply_xml,reply_sha)
         VALUES(:t,:e,:d,:k,:s,:lease,:action,:reply,:reply_sha)"""),
            args,
        )
    return state if changed else "uncertain"


async def process(tenant, draft, kind, seq, tls, certificate):
    claimed = await submissions.transact(tenant, claim, draft, kind, seq, certificate)
    if not claimed:
        return "Nenhuma tentativa disponível."
    p, action, sale, packet, attempt = claimed
    reply = result = None
    try:
        if action == "submit":
            target, enveloped = events.envelope(sale["model"], packet)
            reply = await asyncio.to_thread(authorizer.exchange, target, enveloped, tls)
            result = events.interpret(sale["model"], kind, packet, reply)
        else:
            consultation = await asyncio.to_thread(
                authorizer.consult,
                sale["model"],
                tls,
                key=sale["access_key"],
                expected_digest=sale["digest"],
            )
            reply = consultation.proof
            result = events.recover(sale["model"], kind, packet, reply)
    except (ValueError, ConnectionError):
        result = None
    state = await submissions.transact(
        tenant, finish, p, action, attempt, result, reply
    )
    return {
        "registered": "Evento registrado em homologação.",
        "review": "Evento requer revisão.",
        "uncertain": "Aguardando consulta à chave original.",
    }[state]


async def download(db, tenant, actor, draft, kind, seq):
    est = await store.establishment(db, tenant)
    rows = await store.rows(
        db,
        "SELECT processed_xml,processed_sha FROM fiscal_sale_events WHERE "
        + MATCH
        + " AND state='registered'",
        t=tenant,
        e=est["id"],
        d=draft,
        k=kind,
        s=seq,
    )
    if not rows:
        raise HTTPException(404, "Evento registrado não encontrado.")
    data = bytes(rows[0]["processed_xml"])
    if sha256(data).hexdigest() != rows[0]["processed_sha"]:
        raise HTTPException(503, "Falha de integridade do evento.")
    await store.audit(
        db, tenant, est["id"], actor, "homologation.event.download", draft
    )
    return data
