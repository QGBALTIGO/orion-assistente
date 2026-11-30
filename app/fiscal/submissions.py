"""Persistent, single-document homologation outbox. A lost transmission is only queried."""

import asyncio
import os
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import text

from app.database import get_session_factory, tenant_transaction
from app.fiscal import authorizer, sales_xml, store

# Only explicit refusals are terminal. Duplicity and unknown statuses require consultation or review.
REFUSED = {"203", "207", "208", "209", "210", "215", "225"}
UNRESOLVED = {"103", "105", "106", "108", "109", "204", "217", "539", "656", "999"}


def permitted(tenant):
    return str(tenant) in {
        t.strip()
        for t in os.getenv("ORION_FISCAL_HOMOLOGATION_TENANTS", "").split(",")
        if t.strip()
    }


async def stage(db, tenant, draft_id, raw, signing_certificate, private_key=None):
    from cryptography.hazmat.primitives import hashes

    from app.fiscal import signature, xml

    if not permitted(tenant):
        raise PermissionError("Empresa não habilitada pela operação para homologação.")
    est = await store.establishment(db, tenant)
    draft = await store.detail(db, tenant, "drafts", draft_id)
    if draft["model"] not in est["data"].get("models", []):
        raise ValueError("Modelo fiscal desabilitado para o estabelecimento.")
    if private_key is not None:
        raw = sales_xml.sign_reviewed(
            raw,
            private_key,
            signing_certificate,
            est["cnpj"],
            draft["model"],
            draft["snapshot"],
            draft["total_cents"],
        )
    sale = sales_xml.validate_sale(
        raw, est["cnpj"], draft["model"], draft["snapshot"], draft["total_cents"]
    )
    root = xml.parse(raw)
    from app.fiscal.technical_contact import identify

    signed_info = root.find(sales_xml.NS + "infNFe")
    identify(signed_info)
    cert = signature.verify(root, signed_info)
    if cert.fingerprint(hashes.SHA256()) != signing_certificate.fingerprint(
        hashes.SHA256()
    ):
        raise ValueError("O A1 apresentado não corresponde à assinatura.")
    params = {
        "t": tenant,
        "e": est["id"],
        "d": draft_id,
        "model": sale.model,
        "series": sale.series,
        "n": sale.number,
        "key": sale.key,
        "digest": sale.digest,
        "hash": sale.hash,
        "xml": raw,
    }
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:id,0))"),
        {"id": f"fiscal-sale/{tenant}/{draft_id}"},
    )
    prior = await db.scalar(
        text(
            "SELECT sha256 FROM fiscal_submissions WHERE tenant_id=:t AND establishment_id=:e AND draft_id=:d"
        ),
        params,
    )
    if prior:
        if prior != sale.hash:
            raise ValueError("O rascunho já tem outro XML reservado.")
        return sale.key
    order = (
        (
            await db.execute(
                text("""SELECT status,revision FROM commercial_orders WHERE tenant_id=:t AND id=:o
        AND origin='delivery' FOR SHARE"""),
                {"t": tenant, "o": draft["order_id"]},
            )
        )
        .mappings()
        .one_or_none()
    )
    if (
        not order
        or order["status"] in {"draft", "cancelled", "returned"}
        or order["revision"] != draft["order_revision"]
    ):
        raise ValueError(
            "O pedido mudou após a revisão fiscal. Confira o pedido e o rascunho."
        )
    taken = await db.scalar(
        text("""UPDATE fiscal_series SET next_number=next_number+1
        WHERE tenant_id=:t AND establishment_id=:e AND model=:model AND environment='2' AND series=:series AND next_number=:n
        RETURNING next_number"""),
        params,
    )
    if taken is None:
        raise ValueError("O número do XML não é o próximo da série de homologação.")
    await db.execute(
        text("""INSERT INTO fiscal_submissions(tenant_id,establishment_id,draft_id,model,environment,series,number,access_key,signed_xml,sha256,digest)
        VALUES(:t,:e,:d,:model,'2',:series,:n,:key,:xml,:hash,:digest)"""),
        params,
    )
    return sale.key


async def claim(db, tenant, draft, certificate=None):
    if not permitted(tenant):
        raise PermissionError("Empresa não habilitada para homologação.")
    est = await store.establishment(db, tenant)
    params = {"t": tenant, "e": est["id"], "d": draft, "lease": uuid4()}
    if certificate is not None:
        from app.fiscal.certificates import holder

        if holder(certificate)[:8] != est["cnpj"][:8]:
            raise ValueError("O A1 não corresponde ao estabelecimento da transmissão.")
    await db.execute(
        text("""UPDATE fiscal_submissions SET state='needs_review',lease_id=NULL,lease_until=NULL
        WHERE tenant_id=:t AND establishment_id=:e AND draft_id=:d AND state='uncertain'
          AND attempts>=8 AND (lease_until IS NULL OR lease_until<=now())"""),
        params,
    )
    rows = await store.rows(
        db,
        """WITH next AS (
        SELECT state FROM fiscal_submissions WHERE tenant_id=:t AND establishment_id=:e AND draft_id=:d
        AND state IN ('queued','uncertain') AND next_check<=now() AND (lease_until IS NULL OR lease_until<=now())
        AND attempts<9 FOR UPDATE SKIP LOCKED)
        UPDATE fiscal_submissions f SET state='uncertain', attempts=attempts+1, lease_id=:lease,
        lease_until=now()+interval '90 seconds'
        FROM next WHERE f.tenant_id=:t AND f.establishment_id=:e AND f.draft_id=:d
        RETURNING f.*,next.state AS prior""",
        **params,
    )
    if not rows:
        return None
    row = rows[0]
    if sha256(bytes(row["signed_xml"])).hexdigest() != row["sha256"]:
        raise ValueError("Integridade da transmissão comprometida.")
    row["action"] = "submit" if row["prior"] == "queued" else "query"
    if row["action"] == "submit":
        from cryptography.hazmat.primitives import hashes

        from app.fiscal import signature, xml

        source = xml.parse(bytes(row["signed_xml"]))
        signed_by = signature.verify(source, source.find(sales_xml.NS + "infNFe"))
        if certificate is None or signed_by.fingerprint(
            hashes.SHA256()
        ) != certificate.fingerprint(hashes.SHA256()):
            raise ValueError("O certificado não corresponde ao XML.")
    return row


async def record(db, tenant, row, reply):
    if row["tenant_id"] != tenant:
        raise ValueError("Empresa divergente.")
    if reply and reply.authorized:
        sales_xml.processed(
            bytes(row["signed_xml"]),
            reply.proof,
            row["model"],
            row["access_key"],
            row["digest"],
            reply.protocol,
        )
    code = reply.code if reply else None
    if reply and reply.authorized:
        state = "authorized"
    elif code in REFUSED and row["action"] == "submit":
        state = "rejected"
    elif (code is not None and code not in UNRESOLVED) or row["attempts"] >= 8:
        state = "needs_review"
    else:
        state = "uncertain"
    proof = reply.proof if reply else None
    seconds = (
        3600 if code == "656" else min(3600, 60 * 2 ** min(6, row["attempts"] - 1))
    )
    params = {
        "t": tenant,
        "e": row["establishment_id"],
        "d": row["draft_id"],
        "lease": row["lease_id"],
        "state": state,
        "code": code,
        "reason": reply.reason
        if reply
        else "Resposta não confirmada. Consultar a chave original.",
        "protocol": reply.protocol if reply and reply.authorized else None,
        "delay": seconds,
        "action": row["action"],
        "proof": proof,
        "hash": sha256(proof).hexdigest() if proof else None,
    }
    updated = await db.scalar(
        text("""UPDATE fiscal_submissions SET state=:state,last_code=:code,reason=:reason,
        protocol=:protocol,next_check=now()+CAST(:delay AS int)*interval '1 second',lease_until=NULL,lease_id=NULL
        WHERE tenant_id=:t AND establishment_id=:e AND draft_id=:d AND lease_id=:lease AND state='uncertain'
        RETURNING draft_id"""),
        params,
    )
    if not updated:
        return False
    await db.execute(
        text("""INSERT INTO fiscal_submission_evidence(tenant_id,establishment_id,draft_id,attempt_id,action,cstat,xml,sha256)
        VALUES(:t,:e,:d,:lease,:action,:code,:proof,:hash)"""),
        params,
    )
    return True


async def transact(tenant, operation, *args):
    async with get_session_factory()() as db:
        async with tenant_transaction(db, tenant):
            return await operation(db, tenant, *args)


async def process(tenant, draft, tls, certificate):
    # Commit the claim before any network call. On a crash the next claimant can only query.
    row = await transact(tenant, claim, draft, certificate)
    if row is None:
        return "Nenhuma tentativa disponível."
    raw = bytes(row["signed_xml"])
    sale = sales_xml.Sale(
        row["access_key"],
        row["model"],
        row["series"],
        row["number"],
        row["digest"],
        row["sha256"],
    )
    reply = None
    try:
        if row["action"] == "submit":
            target, packet = sales_xml.batch(row["model"], raw)
            response = await asyncio.to_thread(authorizer.exchange, target, packet, tls)
            reply = sales_xml.batch_response(response, target, sale)
        else:
            reply = await asyncio.to_thread(
                authorizer.consult,
                row["model"],
                tls,
                key=sale.key,
                expected_digest=sale.digest,
            )
    except (ConnectionError, ValueError):
        pass
    recorded = await transact(tenant, record, row, reply)
    if not recorded:
        return "A tentativa pertence a outra execução. Consulte o registro."
    return (
        f"{reply.code} · {reply.reason}"
        if reply
        else "Situação incerta. A próxima tentativa consulta a mesma chave."
    )
