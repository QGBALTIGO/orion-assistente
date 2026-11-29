"""Export only archived MS homologation documents, protocols and registered events."""

import json
from hashlib import sha256
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import HTTPException
from lxml import etree

from app.fiscal import event_store, store, xml


async def homologation_package(db, tenant, actor, start, end):
    scope = await store.export_window(db, tenant, start, end)
    entries = await store.rows(
        db,
        """
        WITH archived AS (
          SELECT s.draft_id,s.model,s.access_key,s.protocol,'sale' AS kind,0 AS sequence,
                 evidence.created_at AS archived_at
          FROM fiscal_submissions s JOIN LATERAL (
            SELECT created_at FROM fiscal_submission_evidence a
            WHERE (a.tenant_id,a.establishment_id,a.draft_id)=(s.tenant_id,s.establishment_id,s.draft_id)
              AND a.cstat IN ('100','150') ORDER BY a.created_at DESC LIMIT 1
          ) evidence ON true
          WHERE s.tenant_id=:t AND s.establishment_id=:e AND s.state='authorized' AND s.environment='2'
          UNION ALL
          SELECT e.draft_id,s.model,s.access_key,e.protocol,e.kind,e.sequence,proof.attempted_at AS archived_at
          FROM fiscal_sale_events e JOIN fiscal_submissions s USING(tenant_id,establishment_id,draft_id)
          JOIN LATERAL (
            SELECT attempted_at FROM fiscal_sale_event_attempts a
            WHERE (a.tenant_id,a.establishment_id,a.draft_id,a.kind,a.sequence)=
                  (e.tenant_id,e.establishment_id,e.draft_id,e.kind,e.sequence)
              AND a.reply_sha IS NOT NULL ORDER BY a.attempted_at DESC LIMIT 1
          ) proof ON true
          WHERE e.tenant_id=:t AND e.establishment_id=:e AND s.environment='2' AND e.state='registered'
        )
        SELECT * FROM archived WHERE archived_at>=:start AND archived_at<:end
        ORDER BY archived_at,draft_id,kind,sequence LIMIT 251
        """,
        **scope,
    )
    if not entries:
        raise HTTPException(
            404, "Nenhum documento ou evento de homologação arquivado no período."
        )
    too_large = "Reduza o período. O limite é de 250 registros e 12 MiB por exportação."
    if len(entries) > 250:
        raise HTTPException(422, too_large)

    archive = BytesIO()
    index = []
    total = 0
    with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
        for row in entries:
            key, kind = row["access_key"], row["kind"]
            if kind == "sale":
                _, _, data = await store.official_sale(db, tenant, row["draft_id"])
                path = f"homologacao/emitidos/{key}-procNFe.xml"
                protocol_node = "protNFe"
            else:
                data = await event_store.download(
                    db, tenant, actor, row["draft_id"], kind, row["sequence"]
                )
                path = (
                    f"homologacao/eventos/{key}-{kind}-{row['sequence']}-procEvento.xml"
                )
                protocol_node = "retEvento"
            protocol = xml.parse(data).find(
                "{http://www.portalfiscal.inf.br/nfe}" + protocol_node
            )
            if protocol is None:
                raise HTTPException(503, "Protocolo ausente no XML arquivado.")
            proof = etree.tostring(protocol, encoding="UTF-8", xml_declaration=True)
            total += len(data) + len(proof)
            if total > 12 * 1024 * 1024:
                raise HTTPException(422, too_large)
            proof_path = (
                f"homologacao/protocolos/{key}-{kind}-{row['sequence']}-protocolo.xml"
            )
            bundle.writestr(path, data)
            bundle.writestr(proof_path, proof)
            index.append(
                {
                    "ambiente": "homologacao",
                    "modelo": row["model"],
                    "chave": key,
                    "protocolo": row["protocol"],
                    "registro": kind,
                    "sequencia_evento": row["sequence"] or None,
                    "arquivado_em": row["archived_at"].isoformat(),
                    "arquivo": path,
                    "sha256": sha256(data).hexdigest(),
                    "arquivo_protocolo": proof_path,
                    "sha256_protocolo": sha256(proof).hexdigest(),
                }
            )
        bundle.writestr("indice.json", json.dumps(index, ensure_ascii=False, indent=2))
    await store.audit(db, tenant, scope["e"], actor, "homologation.accounting.exported")
    return archive.getvalue()
