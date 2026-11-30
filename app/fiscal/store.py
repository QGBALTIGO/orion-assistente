"""Fiscal data access. All methods run in Orion's existing tenant transaction."""

import json
from datetime import datetime, time, timedelta
from hashlib import sha256
from io import BytesIO
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import text

from app import delivery_orders
from app.fiscal.xml import read_incoming


async def rows(db, sql, **params):
    return [dict(row) for row in (await db.execute(text(sql), params)).mappings()]


async def establishment(db, tenant, *, required=True):
    data = await rows(
        db,
        "SELECT id,cnpj,data,revision FROM fiscal_establishments WHERE tenant_id=:t AND main",
        t=tenant,
    )
    if not data and required:
        raise HTTPException(409, "Salve o estabelecimento na configuração fiscal.")
    return data[0] if data else None


async def audit(db, tenant, owner, actor, action, subject=None):
    await db.execute(
        text("""INSERT INTO fiscal_audit(tenant_id,establishment_id,id,account_id,action,subject_id)
        VALUES(:t,:e,:i,:a,:action,:subject)"""),
        {
            "t": tenant,
            "e": owner,
            "i": uuid4(),
            "a": actor.account_id,
            "action": action,
            "subject": subject,
        },
    )


async def setup(db, tenant):
    saved = await establishment(db, tenant, required=False)
    business = (
        await rows(
            db,
            """SELECT t.name,p.preferences->'business' AS business,
        b.configuration->'private_address' AS address FROM tenants t LEFT JOIN management_preferences p ON p.tenant_id=t.id
        LEFT JOIN business_onboarding b ON b.tenant_id=t.id WHERE t.id=:t""",
            t=tenant,
        )
    )[0]
    preferences = business["business"] or {}
    address = business["address"] or {}
    initial = {
        "legal_name": preferences.get("legal_name") or business["name"],
        "trade_name": preferences.get("trade_name") or business["name"],
        "cnpj": preferences.get("tax_document", "")
        if preferences.get("tax_document_kind") == "cnpj"
        else "",
        "city": address.get("city", ""),
        "street": address.get("street", ""),
        "number": address.get("number", ""),
        "neighborhood": address.get("neighborhood", ""),
        "cep": (address.get("postal_code") or "").replace("-", ""),
        "uf": address.get("state") or "MS",
        "phone": preferences.get("contact_phone") or "",
        "models": [],
        "revision": 0,
    }
    settings = (
        {**saved["data"], "cnpj": saved["cnpj"], "revision": saved["revision"]} if saved else initial
    )
    series, profiles = [], []
    if saved:
        series = await rows(
            db,
            """SELECT model,environment,series,next_number FROM fiscal_series
            WHERE tenant_id=:t AND establishment_id=:e ORDER BY model,environment,series""",
            t=tenant,
            e=saved["id"],
        )
        profiles = await rows(
            db,
            """SELECT id,name,data FROM fiscal_profiles WHERE tenant_id=:t
            AND establishment_id=:e ORDER BY name,id LIMIT 250""",
            t=tenant,
            e=saved["id"],
        )
    from app.fiscal.certificates import vault_ready

    certs = (
        await rows(
            db,
            """SELECT fingerprint,expires_at,revocation FROM fiscal_certificates
        WHERE tenant_id=:t AND establishment_id=:e""",
            t=tenant,
            e=saved["id"],
        )
        if saved
        else []
    )
    return {
        "certificate": certs[0] if certs else None,
        "vault_ready": vault_ready(),
        "settings": settings,
        "series": series,
        "profiles": profiles,
        "production_enabled": False,
        "official_homologation": False,
        "configured": bool(saved),
    }


async def save_setup(db, tenant, actor, payload):
    record = await establishment(db, tenant, required=False)
    data = payload.model_dump(exclude={"cnpj", "revision"})
    params = {
        "t": tenant,
        "id": uuid4(),
        "cnpj": payload.cnpj,
        "data": json.dumps(data),
        "version": payload.revision,
    }
    if record:
        if payload.cnpj != record["cnpj"]:
            raise HTTPException(
                409, "A troca de CNPJ requer um novo estabelecimento para preservar o histórico."
            )
        sql = """UPDATE fiscal_establishments SET data=CAST(:data AS jsonb),revision=revision+1
            WHERE tenant_id=:t AND main AND revision=:version RETURNING id"""
    elif payload.revision == 0:
        sql = """INSERT INTO fiscal_establishments(tenant_id,id,cnpj,data) VALUES(:t,:id,:cnpj,CAST(:data AS jsonb))
            ON CONFLICT DO NOTHING RETURNING id"""
    else:
        raise HTTPException(409, "Reabra a configuração fiscal antes de salvar.")
    changed = (await db.execute(text(sql), params)).scalar_one_or_none()
    if changed is None:
        raise HTTPException(409, "Outra pessoa salvou esta configuração. Reabra para revisar.")
    await audit(db, tenant, changed, actor, "establishment.saved")
    return await setup(db, tenant)


async def add_series(db, tenant, actor, payload):
    est = await establishment(db, tenant)
    if payload.model not in est["data"]["models"]:
        raise HTTPException(422, "Selecione o modelo na configuração do estabelecimento.")
    params = {"t": tenant, "e": est["id"], **payload.model_dump()}
    result = await db.execute(
        text("""INSERT INTO fiscal_series(tenant_id,establishment_id,model,environment,series,next_number)
        VALUES(:t,:e,:model,:environment,:series,:next_number) ON CONFLICT DO NOTHING RETURNING series"""),
        params,
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(409, "A série já está cadastrada neste ambiente. Seu número foi preservado.")
    await audit(db, tenant, est["id"], actor, "series.created")
    return payload.model_dump()


async def add_profile(db, tenant, actor, payload):
    est = await establishment(db, tenant)
    identity = uuid4()
    await db.execute(
        text("""INSERT INTO fiscal_profiles(tenant_id,establishment_id,id,name,data)
        VALUES(:t,:e,:id,:name,CAST(:data AS jsonb))"""),
        {
            "t": tenant,
            "e": est["id"],
            "id": identity,
            "name": payload.name,
            "data": payload.model_dump_json(),
        },
    )
    await audit(db, tenant, est["id"], actor, "profile.created", identity)
    return {"id": identity, **payload.model_dump()}


async def link_profile(db, tenant, actor, variant_id, payload):
    est = await establishment(db, tenant)
    result = await db.execute(
        text("""INSERT INTO fiscal_variants(tenant_id,establishment_id,variant_id,profile_id)
        SELECT :t,:e,v.id,p.id FROM commercial_variants v JOIN fiscal_profiles p ON p.tenant_id=v.tenant_id
          AND p.establishment_id=:e AND p.id=:p WHERE v.tenant_id=:t AND v.id=:v
        ON CONFLICT(tenant_id,establishment_id,variant_id) DO UPDATE SET profile_id=excluded.profile_id
        RETURNING variant_id"""),
        {"t": tenant, "e": est["id"], "v": variant_id, "p": payload.profile_id},
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(404, "Produto ou perfil fiscal indisponível.")
    await audit(db, tenant, est["id"], actor, "variant.profile", variant_id)
    return {"variant_id": variant_id, "profile_id": payload.profile_id}


async def order_readiness(db, tenant, order_id):
    """Explain whether an existing Delivery/PDV sale can enter fiscal review.

    This is deliberately read-only.  It does not reserve a number, alter stock or
    infer tax treatment.  PDV, counter, WhatsApp and storefront sales all use the
    same commercial order, so the result is stable across those entry points.
    """
    est = await establishment(db, tenant)
    state = await rows(
        db,
        """SELECT status,revision,sales_channel,mode FROM commercial_orders
        WHERE tenant_id=:t AND id=:o AND origin='delivery' FOR SHARE""",
        t=tenant,
        o=order_id,
    )
    if not state:
        raise HTTPException(404, "Pedido não encontrado.")
    order = state[0]
    sale = await delivery_orders.detail(db, tenant, order_id)
    variant_ids = [item["variant_id"] for item in sale["items"]]
    linked = await rows(
        db,
        """SELECT v.variant_id,p.id AS profile_id,p.name FROM fiscal_variants v
        JOIN fiscal_profiles p ON (p.tenant_id,p.establishment_id,p.id)=
          (v.tenant_id,v.establishment_id,v.profile_id)
        WHERE v.tenant_id=:t AND v.establishment_id=:e
          AND v.variant_id=ANY(CAST(:ids AS uuid[]))""",
        t=tenant,
        e=est["id"],
        ids=variant_ids,
    )
    linked_ids = {str(item["variant_id"]) for item in linked}
    missing = [
        {
            "variant_id": str(item["variant_id"]),
            "product_name": item["product_name"],
            "variant_name": item["variant_name"],
        }
        for item in sale["items"]
        if str(item["variant_id"]) not in linked_ids
    ]
    series = await rows(
        db,
        """SELECT model,series,next_number FROM fiscal_series
        WHERE tenant_id=:t AND establishment_id=:e AND environment='2'
          AND model IN ('55','65') ORDER BY model,series""",
        t=tenant,
        e=est["id"],
    )
    series_by_model = {row["model"]: row for row in series}
    existing = await rows(
        db,
        """SELECT id,order_id,model,status,order_revision,total_cents,created_at FROM fiscal_drafts
        WHERE tenant_id=:t AND establishment_id=:e AND order_id=:o""",
        t=tenant,
        e=est["id"],
        o=order_id,
    )
    invalid_state = order["status"] in {"draft", "cancelled", "returned"}
    models = []
    for model in ("65", "55"):
        blockers = []
        if model not in est["data"].get("models", []):
            blockers.append({"code": "model_disabled", "message": "Modelo não habilitado no estabelecimento."})
        if invalid_state:
            blockers.append({"code": "order_state", "message": "A situação atual do pedido não permite a preparação fiscal."})
        if not sale["items"]:
            blockers.append({"code": "empty_order", "message": "O pedido não possui itens para revisão fiscal."})
        if missing:
            blockers.append({
                "code": "product_profile",
                "message": f"{len(missing)} produto(s) sem perfil fiscal revisado.",
            })
        if model not in series_by_model:
            blockers.append({
                "code": "homologation_series",
                "message": "Cadastre a série de homologação antes de preparar este modelo.",
            })
        if existing:
            blockers.append({"code": "existing_draft", "message": "Este pedido já possui um rascunho fiscal imutável."})
        models.append(
            {
                "model": model,
                "can_prepare": not blockers,
                "blockers": blockers,
                "homologation_series": series_by_model.get(model),
            }
        )
    return {
        "order_id": order_id,
        "order_revision": order["revision"],
        "order_status": order["status"],
        "sales_channel": order["sales_channel"],
        "mode": order["mode"],
        "items": len(sale["items"]),
        "missing_profiles": missing,
        "existing_draft": existing[0] if existing else None,
        "models": models,
        "production_enabled": False,
        "tax_review_required": True,
    }


async def prepare_order(db, tenant, actor, order_id, payload):
    readiness = await order_readiness(db, tenant, order_id)
    if readiness["existing_draft"]:
        draft = readiness["existing_draft"]
        if draft["model"] != payload.model or draft["order_revision"] != readiness["order_revision"]:
            raise HTTPException(
                409,
                "Já existe um rascunho para outra versão ou modelo deste pedido. Revise o histórico fiscal.",
            )
        return draft
    selected = next((item for item in readiness["models"] if item["model"] == payload.model), None)
    if selected is None or not selected["can_prepare"]:
        reason = selected["blockers"][0]["message"] if selected and selected["blockers"] else "Modelo fiscal indisponível."
        raise HTTPException(409, reason)
    est = await establishment(db, tenant)
    if payload.model not in est["data"]["models"]:
        raise HTTPException(422, "Selecione o modelo na configuração do estabelecimento.")
    state = await rows(
        db,
        """SELECT status,revision FROM commercial_orders WHERE tenant_id=:t AND id=:o
        AND origin='delivery' FOR SHARE""",
        t=tenant,
        o=order_id,
    )
    if not state:
        raise HTTPException(404, "Pedido não encontrado.")
    if state[0]["status"] in {"draft", "cancelled", "returned"}:
        raise HTTPException(409, "Confira a situação do pedido antes de preparar a venda.")
    sale = await delivery_orders.detail(db, tenant, order_id)
    fields = (
        "id",
        "revision",
        "sales_channel",
        "mode",
        "total_cents",
        "delivery_fee_cents",
        "receipt_status",
        "payment_method",
        "tender_preference",
        "collected_cents",
        "outstanding_cents",
        "customer_id",
        "customer_name",
        "address",
    )
    snapshot = {k: sale.get(k) for k in fields}
    profiles = await rows(
        db,
        """SELECT v.variant_id,p.id,p.data FROM fiscal_variants v
        JOIN fiscal_profiles p ON (p.tenant_id,p.establishment_id,p.id)=(v.tenant_id,v.establishment_id,v.profile_id)
        WHERE v.tenant_id=:t AND v.establishment_id=:e AND v.variant_id=ANY(CAST(:ids AS uuid[]))""",
        t=tenant,
        e=est["id"],
        ids=[i["variant_id"] for i in sale["items"]],
    )
    by_variant = {
        str(p["variant_id"]): {"id": str(p["id"]), "classification": p["data"]} for p in profiles
    }
    snapshot["items"] = [
        {
            **{
                k: i.get(k)
                for k in (
                    "variant_id",
                    "product_name",
                    "variant_name",
                    "quantity",
                    "unit_price_cents",
                    "total_cents",
                )
            },
            "fiscal_profile": by_variant.get(str(i["variant_id"])),
        }
        for i in sale["items"]
    ]
    snapshot["issuer"] = {**est["data"], "cnpj": est["cnpj"], "revision": est["revision"]}
    identity = uuid4()
    inserted = await db.execute(
        text("""INSERT INTO fiscal_drafts(tenant_id,establishment_id,id,order_id,
        order_revision,model,snapshot,total_cents) VALUES(:t,:e,:id,:o,:r,:m,CAST(:s AS jsonb),:total)
        ON CONFLICT(tenant_id,order_id) DO NOTHING RETURNING id"""),
        {
            "t": tenant,
            "e": est["id"],
            "id": identity,
            "o": order_id,
            "r": state[0]["revision"],
            "m": payload.model,
            "s": json.dumps(snapshot, default=str),
            "total": sale["total_cents"],
        },
    )
    if inserted.scalar_one_or_none():
        await audit(db, tenant, est["id"], actor, "draft.prepared", identity)
    draft = (
        await rows(
            db,
            """SELECT id,order_id,model,status,order_revision,total_cents,created_at FROM fiscal_drafts
        WHERE tenant_id=:t AND establishment_id=:e AND order_id=:o""",
            t=tenant,
            e=est["id"],
            o=order_id,
        )
    )[0]
    if draft["model"] != payload.model or draft["order_revision"] != state[0]["revision"]:
        raise HTTPException(
            409,
            "Já existe um rascunho para outra versão ou modelo deste pedido. Revise o histórico fiscal.",
        )
    return draft


async def import_xml(db, tenant, actor, data):
    est = await establishment(db, tenant)
    try:
        doc = read_incoming(data, est["cnpj"])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    identity = uuid4()
    params = {
        "t": tenant,
        "e": est["id"],
        "id": identity,
        "key": doc.key,
        "env": doc.environment,
        "issuer": doc.issuer,
        "recipient": doc.recipient,
        "prot": doc.protocol,
        "details": json.dumps(doc.data),
        "xml": data,
        "hash": doc.digest,
    }
    result = await db.execute(
        text("""INSERT INTO fiscal_inbox(tenant_id,establishment_id,id,access_key,environment,model,
        issuer,recipient,reported_protocol,details,xml,sha256) VALUES(:t,:e,:id,:key,:env,'55',:issuer,:recipient,:prot,
        CAST(:details AS jsonb),:xml,:hash) ON CONFLICT DO NOTHING RETURNING id"""),
        params,
    )
    if result.scalar_one_or_none():
        await audit(db, tenant, est["id"], actor, "incoming.imported", identity)
    else:
        existing = (
            await rows(
                db,
                """SELECT id,sha256 FROM fiscal_inbox WHERE tenant_id=:t AND establishment_id=:e
            AND access_key=:key AND environment=:env""",
                t=tenant,
                e=est["id"],
                key=doc.key,
                env=doc.environment,
            )
        )[0]
        if existing["sha256"] != doc.digest:
            raise HTTPException(
                409, "Esta chave já possui outro XML neste ambiente. O original foi preservado."
            )
        identity = existing["id"]
    return {"id": identity, "sha256": doc.digest, "verification": "unconfirmed"}


async def workspace(db, tenant, period, offset):
    est = await establishment(db, tenant, required=False)
    result = {
        "configured": bool(est),
        "models": est["data"]["models"] if est else [],
        "drafts": [],
        "received": [],
        "draft_count": 0,
        "received_count": 0,
        "has_more": False,
        "production_enabled": False,
    }
    if not est:
        return result
    if "58" in est["data"]["models"]:
        from app.fiscal.open_manifests import latest
        result["open_manifests"] = await latest(db, tenant, est)
    tenant_tz = (
        await db.execute(text("SELECT timezone FROM tenants WHERE id=:t"), {"t": tenant})
    ).scalar_one()
    zone = ZoneInfo(tenant_tz)
    today = datetime.now(zone).date()
    days = {"today": 1, "7": 7, "30": 30}.get(period)
    since = datetime.combine(today - timedelta(days=days - 1), time.min, zone) if days else None
    end = datetime.combine(today + timedelta(days=1), time.min, zone)
    params = {"t": tenant, "e": est["id"], "since": since, "end": end, "offset": offset}
    for table, key, count, stamp, columns in (
        (
            "fiscal_drafts",
            "drafts",
            "draft_count",
            "created_at",
            """id,order_id,model,status,total_cents,created_at,(SELECT x.state FROM fiscal_submissions x WHERE
              (x.tenant_id,x.establishment_id,x.draft_id)=(fiscal_drafts.tenant_id,fiscal_drafts.establishment_id,fiscal_drafts.id)) AS homologation_state,
               EXISTS(SELECT 1 FROM fiscal_sale_events v WHERE (v.tenant_id,v.establishment_id,v.draft_id)=
               (fiscal_drafts.tenant_id,fiscal_drafts.establishment_id,fiscal_drafts.id)
               AND v.kind='cancel' AND v.state='registered') AS cancelled_homologation""",
        ),
        (
            "fiscal_inbox",
            "received",
            "received_count",
            "received_at",
            """id,access_key,environment,model,issuer,received_at,details->>'supplier' AS supplier,(details->>'total_cents')::bigint AS total_cents,
             (SELECT x.purchase_id FROM fiscal_purchase_links x WHERE (x.tenant_id,x.establishment_id,x.incoming_id)=
             (fiscal_inbox.tenant_id,fiscal_inbox.establishment_id,fiscal_inbox.id)) AS purchase_id""",
        ),
    ):
        where = f"FROM {table} WHERE tenant_id=:t AND establishment_id=:e AND (CAST(:since AS timestamptz) IS NULL OR {stamp}>=:since) AND {stamp}<:end"
        result[count] = (await db.execute(text("SELECT count(*) " + where), params)).scalar_one()
        result[key] = await rows(
            db,
            f"SELECT {columns} " + where + f" ORDER BY {stamp} DESC,id LIMIT 25 OFFSET :offset",
            **params,
        )
        result["has_more"] |= result[count] > offset + 25
    result["homologation_metrics"]=await rows(db,
        """SELECT CASE WHEN cancel.state IS NOT NULL THEN 'cancelled' ELSE s.state END AS state,
             count(*) AS quantity, sum(d.total_cents)::bigint AS total_cents
             FROM fiscal_submissions s JOIN fiscal_drafts d ON (d.tenant_id,d.establishment_id,d.id)=(s.tenant_id,s.establishment_id,s.draft_id)
             LEFT JOIN fiscal_sale_events cancel ON (cancel.tenant_id,cancel.establishment_id,cancel.draft_id)=(s.tenant_id,s.establishment_id,s.draft_id)
             AND cancel.kind='cancel' AND cancel.state='registered'
             WHERE s.tenant_id=:t AND s.establishment_id=:e AND (CAST(:since AS timestamptz) IS NULL OR d.created_at>=:since)
             AND d.created_at<:end GROUP BY 1 ORDER BY 1""",**params)
    return result


async def detail(db, tenant, kind, identity):
    est = await establishment(db, tenant)
    statement = (
        "SELECT id,order_id,order_revision,model,snapshot,total_cents,status,created_at FROM fiscal_drafts"
        if kind == "drafts"
        else "SELECT id,access_key,issuer,recipient,environment,reported_protocol,details,sha256,received_at FROM fiscal_inbox"
    )
    result = await rows(
        db,
        statement + " WHERE tenant_id=:t AND establishment_id=:e AND id=:i",
        t=tenant,
        e=est["id"],
        i=identity,
    )
    if not result:
        raise HTTPException(404, "Documento não encontrado.")
    record = result[0]
    if kind == "incoming":
        record["purchase_id"] = await db.scalar(
            text("""SELECT purchase_id FROM fiscal_purchase_links
            WHERE tenant_id=:t AND establishment_id=:e AND incoming_id=:i"""),
            {"t": tenant, "e": est["id"], "i": identity},
        )
    if kind == "drafts":
        hml = await rows(
            db,
            """SELECT state,access_key,number,series,last_code,reason,protocol,attempts
          FROM fiscal_submissions WHERE tenant_id=:t AND establishment_id=:e AND draft_id=:d""",
            t=tenant,
            e=est["id"],
            d=identity,
        )
        record["homologation"] = hml[0] if hml else None
        if hml:
            record["homologation"]["events"]=await rows(db,
                """SELECT kind,sequence,state,code,reason,protocol,created_at FROM fiscal_sale_events
                   WHERE tenant_id=:t AND establishment_id=:e AND draft_id=:d ORDER BY created_at,kind,sequence""",
                t=tenant,e=est["id"],d=identity)

    return record


async def official_sale(db, tenant, identity):
    from app.fiscal.sales_xml import processed

    est = await establishment(db, tenant)
    found = await rows(
        db,
        """SELECT s.signed_xml,s.access_key,s.protocol,s.digest,s.model,
        s.sha256 AS signed_sha,e.xml AS evidence,e.sha256 AS evidence_sha FROM fiscal_submissions s
        JOIN fiscal_submission_evidence e USING(tenant_id,establishment_id,draft_id)
        WHERE s.tenant_id=:t AND s.establishment_id=:est AND s.draft_id=:d AND s.state='authorized'
        AND e.cstat IN ('100','150') ORDER BY e.created_at DESC LIMIT 1""",
        t=tenant,
        est=est["id"],
        d=identity,
    )
    if not found:
        raise HTTPException(404, "Documento autorizado de homologação não encontrado.")
    row = found[0]
    raw, proof = bytes(row["signed_xml"]), bytes(row["evidence"])
    if sha256(raw).hexdigest() != row["signed_sha"] or sha256(proof).hexdigest() != row["evidence_sha"]:
        raise HTTPException(503, "Falha de integridade do documento fiscal.")
    try:
        data = processed(raw, proof, row["model"], row["access_key"], row["digest"], row["protocol"])
    except ValueError:
        raise HTTPException(503, "Falha na conferência do protocolo.") from None
    return row["access_key"], row["model"], data


async def authorized_sale(db, tenant, actor, identity):
    result=await official_sale(db,tenant,identity)
    est=await establishment(db,tenant)
    await audit(db,tenant,est["id"],actor,"homologation.download",identity)
    return result


async def archive(db, tenant, actor, identity, action="incoming.downloaded"):
    est = await establishment(db, tenant)
    found = await rows(
        db,
        """SELECT access_key,sha256,xml FROM fiscal_inbox
        WHERE tenant_id=:t AND establishment_id=:e AND id=:i""",
        t=tenant,
        e=est["id"],
        i=identity,
    )
    if not found:
        raise HTTPException(404, "XML não encontrado.")
    row = found[0]
    data = bytes(row["xml"])
    if sha256(data).hexdigest() != row["sha256"]:
        raise HTTPException(503, "Falha de integridade do XML arquivado.")
    await audit(db, tenant, est["id"], actor, action, identity)
    return row["access_key"] + ".xml", data


async def export_window(db, tenant, start, end):
    if end < start or (end - start).days > 30 or end == datetime.max.date():
        raise HTTPException(422, "Selecione até 31 dias para exportar.")
    est = await establishment(db, tenant)
    zone = ZoneInfo(
        (await db.execute(text("SELECT timezone FROM tenants WHERE id=:t"), {"t": tenant})).scalar_one()
    )
    return {
        "t": tenant,
        "e": est["id"],
        "start": datetime.combine(start, time.min, zone),
        "end": datetime.combine(end + timedelta(days=1), time.min, zone),
    }


async def export_incoming(db, tenant, actor, start, end):
    params = await export_window(db, tenant, start, end)
    found = await rows(
        db,
        """SELECT id,access_key,environment,sha256,octet_length(xml) AS size FROM fiscal_inbox
        WHERE tenant_id=:t AND establishment_id=:e AND received_at>=:start AND received_at<:end
        ORDER BY received_at,id LIMIT 251""",
        **params,
    )
    if not found:
        raise HTTPException(404, "Não há XML recebido no período.")
    if len(found) > 250 or sum(r["size"] for r in found) > 12 * 1024 * 1024:
        raise HTTPException(422, "Escolha um período menor para exportar até 250 XMLs e 12 MiB.")
    file = BytesIO()
    manifest = []
    with ZipFile(file, "w", ZIP_DEFLATED) as output:
        for row in found:
            data = bytes(
                (
                    await db.execute(
                        text("""SELECT xml FROM fiscal_inbox
                WHERE tenant_id=:t AND establishment_id=:e AND id=:id"""),
                        {**params, "id": row["id"]},
                    )
                ).scalar_one()
            )
            if sha256(data).hexdigest() != row["sha256"]:
                raise HTTPException(503, "Falha de integridade. A exportação foi interrompida.")
            path = f"recebidos/{'producao' if row['environment'] == '1' else 'homologacao'}/{row['access_key']}.xml"
            output.writestr(path, data)
            manifest.append(
                {"arquivo": path, "sha256": row["sha256"], "autorizacao": "pendente_de_consulta"}
            )
        output.writestr("indice.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    await audit(db, tenant, params["e"], actor, "incoming.exported")
    return file.getvalue()
