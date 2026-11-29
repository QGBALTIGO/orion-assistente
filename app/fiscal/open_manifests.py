"""Consult the SVRS open-manifest service for a single enabled MS establishment."""

import asyncio
from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException
from lxml import etree
from sqlalchemy import text

from app.fiscal import authorizer, certificates, store, submissions, xml
from app.fiscal.domain import access_key, cnpj

NS = "{http://www.portalfiscal.inf.br/mdfe}"
SERVICE = authorizer.Service(
    "https://mdfe-homologacao.svrs.rs.gov.br/ws/MDFeConsNaoEnc/MDFeConsNaoEnc.asmx",
    "http://www.portalfiscal.inf.br/mdfe/wsdl/MDFeConsNaoEnc",
    "mdfeConsNaoEnc",
    "mdfe",
)


def request(issuer):
    root = etree.Element(NS + "consMDFeNaoEnc", nsmap={None: NS[1:-1]}, versao="3.00")
    for name, value in (
        ("tpAmb", "2"),
        ("xServ", "CONSULTAR NÃO ENCERRADOS"),
        ("CNPJ", cnpj(issuer)),
    ):
        etree.SubElement(root, NS + name).text = value
    xml.validate("58", "open_manifests", root)
    return authorizer.soap_message(SERVICE, root)


def read(raw, issuer):
    root = authorizer.response_body(raw, SERVICE)
    xml.validate("58", "open_manifest_result", root)
    if root.findtext(NS + "tpAmb") != "2" or root.findtext(NS + "cUF") not in {
        "43",
        "50",
    }:
        raise ValueError("Ambiente ou UF da consulta de MDF-e divergente.")
    code = root.findtext(NS + "cStat")
    documents = {}
    for item in root.findall(NS + "infMDFe"):
        key = access_key(item.findtext(NS + "chMDFe"), "58")
        if key[6:20] != issuer or key in documents:
            raise ValueError("Manifesto duplicado ou de outro estabelecimento.")
        documents[key] = item.findtext(NS + "nProt")
    if (code == "111") != bool(documents):
        raise ValueError("A relação de manifestos diverge do retorno da SVRS.")
    return code, documents


async def reserve(db, tenant, issuer):
    if not submissions.permitted(tenant):
        raise PermissionError("Empresa fora da homologação de MDF-e.")
    est = await store.establishment(db, tenant)
    if (
        est["cnpj"] != issuer
        or "58" not in est["data"]["models"]
        or est["data"]["uf"] != "MS"
    ):
        raise ValueError("Confira o emitente, a UF e a habilitação de MDF-e.")
    # Commit the request before contacting SVRS. Concurrent operators share the same cooldown.
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k,0))"),
        {"k": f"mdfe-open/{tenant}/{est['id']}"},
    )
    scope = {"t": tenant, "e": est["id"], "id": uuid4()}
    recent = await db.scalar(
        text("""SELECT 1 FROM fiscal_manifest_checks WHERE tenant_id=:t
        AND establishment_id=:e AND requested_at>now()-interval '1 hour' LIMIT 1"""),
        scope,
    )
    if recent:
        raise ValueError("Aguarde uma hora entre consultas de manifestos no piloto.")
    await db.execute(
        text(
            "INSERT INTO fiscal_manifest_checks(tenant_id,establishment_id,id) VALUES(:t,:e,:id)"
        ),
        scope,
    )
    return scope


async def finish(db, tenant, scope, raw, code, count):
    if scope["t"] != tenant:
        raise ValueError("Empresa da consulta divergente.")
    await db.execute(
        text("""INSERT INTO fiscal_manifest_results(tenant_id,establishment_id,id,proof,sha256,code,quantity)
        VALUES(:t,:e,:id,:raw,:hash,:code,:quantity)"""),
        {
            **scope,
            "raw": raw,
            "hash": sha256(raw).hexdigest() if raw else None,
            "code": code,
            "quantity": count,
        },
    )


async def consult(tenant, cert, tls):
    issuer = certificates.holder(cert)
    packet = request(issuer)
    scope = await submissions.transact(tenant, reserve, issuer)
    try:
        raw = await asyncio.to_thread(authorizer.exchange, SERVICE, packet, tls)
        code, documents = read(raw, issuer)
    except (ValueError, ConnectionError):
        await submissions.transact(tenant, finish, scope, None, None, None)
        return "Resposta de homologação não confirmada. A quantidade de manifestos é desconhecida."
    count = len(documents) if code in {"111", "112"} else None
    await submissions.transact(tenant, finish, scope, raw, code, count)
    return f"Consulta arquivada em homologação. Código {code}."


async def latest(db, tenant, est, *, include_documents=False):
    if "58" not in est["data"]["models"]:
        return None
    proof = ",r.proof,r.sha256" if include_documents else ""
    found = await store.rows(
        db,
        """SELECT q.requested_at,r.recorded_at,r.code,r.quantity"""
        + proof
        + """
      FROM fiscal_manifest_checks q LEFT JOIN fiscal_manifest_results r USING(tenant_id,establishment_id,id)
      WHERE q.tenant_id=:t AND q.establishment_id=:e ORDER BY q.requested_at DESC LIMIT 1""",
        t=tenant,
        e=est["id"],
    )
    if not found:
        return None
    row = found[0]
    if include_documents:
        raw, digest = row.pop("proof"), row.pop("sha256")
        row["documents"] = []
        if raw is not None:
            if sha256(raw).hexdigest() != digest:
                raise HTTPException(
                    503,
                    "O arquivo desta consulta falhou na verificação de integridade.",
                )
            code, documents = read(bytes(raw), est["cnpj"])
            if code != row["code"] or (
                row["quantity"] is not None and len(documents) != row["quantity"]
            ):
                raise HTTPException(503, "A relação arquivada diverge da consulta.")
            row["documents"] = [
                {"access_key": key, "protocol": protocol}
                for key, protocol in documents.items()
            ]
    return row
