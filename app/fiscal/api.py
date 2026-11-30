"""Delivery entry points for the shared fiscal workspace."""

import json
from base64 import b64decode
from binascii import Error as Base64Error
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.catalog_api import Actor, authenticate
from app.delivery_api import run as delivery_run
from app.fiscal import receipts, store
from app.fiscal.domain import (
    DraftOrder,
    Establishment,
    ProductProfile,
    Series,
    TaxProfile,
)
from app.fiscal.rtc import ClassificationQuery, lookup
from app.fiscal.xml import LIMIT
from app.plan_permissions import plan_state
from app.workspace_policy import fiscal_workspace_enabled


async def run(actor, tenant, operation, *args, **options):
    async def checked(db, tenant, *args):
        if not (await plan_state(db, tenant, lock=None)).get("fiscal_workspace"):
            raise HTTPException(403, "Área fiscal indisponível para esta empresa.")
        return await operation(db, tenant, *args)

    return await delivery_run(actor, tenant, checked, *args, **options)


def enabled():
    if not fiscal_workspace_enabled():
        raise HTTPException(404, "Área fiscal indisponível.")


router = APIRouter(
    prefix="/api/v1/tenants/{tenant_id}/delivery/fiscal", tags=["Fiscal"], dependencies=[Depends(enabled)]
)


@router.get("")
async def overview(
    tenant_id: UUID,
    period: Literal["today", "7", "30", "all"] = "30",
    offset: int = Query(0, ge=0, le=100000),
    actor: Actor = Depends(authenticate),
):
    return await run(actor, tenant_id, store.workspace, period, offset, publish=True)


@router.get("/setup")
async def setup(tenant_id: UUID, actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, store.setup, publish=True)


@router.get("/open-manifests")
async def last_manifest_check(tenant_id: UUID, actor: Actor = Depends(authenticate)):
    from app.fiscal.open_manifests import latest

    async def fetch(db, tenant):
        est = await store.establishment(db, tenant)
        result = await latest(db, tenant, est, include_documents=True)
        if result is None:
            raise HTTPException(404, "Nenhuma consulta de MDF-e disponível.")
        return result

    return await run(actor, tenant_id, fetch, publish=True)


@router.put("/setup")
async def save_setup(tenant_id: UUID, payload: Establishment, actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, store.save_setup, payload, write=True, publish=True)


@router.post("/series", status_code=201)
async def create_series(tenant_id: UUID, payload: Series, actor: Actor = Depends(authenticate)):
    return await run(
        actor, tenant_id, store.add_series, payload, write=True, publish=True, response_status=201
    )


@router.post("/profiles", status_code=201)
async def create_profile(tenant_id: UUID, payload: TaxProfile, actor: Actor = Depends(authenticate)):
    return await run(
        actor, tenant_id, store.add_profile, payload, write=True, publish=True, response_status=201
    )


@router.put("/variants/{variant_id}")
async def set_profile(
    tenant_id: UUID, variant_id: UUID, payload: ProductProfile, actor: Actor = Depends(authenticate)
):
    return await run(actor, tenant_id, store.link_profile, variant_id, payload, write=True, publish=True)


@router.post("/orders/{order_id}/draft")
async def create_draft(
    tenant_id: UUID, order_id: UUID, payload: DraftOrder, actor: Actor = Depends(authenticate)
):
    return await run(actor, tenant_id, store.prepare_order, order_id, payload, write=True, publish=True)


@router.get("/orders/{order_id}/readiness")
async def order_readiness(tenant_id: UUID, order_id: UUID, actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, store.order_readiness, order_id, publish=True)


async def body_json(request, limit):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise HTTPException(413, "O arquivo excede o tamanho permitido.")
        data.extend(chunk)
    try:
        value = json.loads(data)
    except (ValueError, UnicodeError, RecursionError):
        raise HTTPException(422, "Formato de upload inválido.") from None
    if not isinstance(value, dict):
        raise HTTPException(422, "Formato de upload inválido.")
    return value


@router.post("/incoming")
async def import_xml(tenant_id: UUID, request: Request, actor: Actor = Depends(authenticate)):
    async def upload(db, tenant, access):
        body = await body_json(request, 4 * ((LIMIT + 2) // 3) + 128)
        if set(body) != {"xml"} or not isinstance(body["xml"], str):
            raise HTTPException(422, "Selecione um XML de NF-e.")
        try:
            data = b64decode(body["xml"], validate=True)
        except (Base64Error, ValueError):
            raise HTTPException(422, "Arquivo XML inválido.") from None
        return await store.import_xml(db, tenant, access, data)

    return await run(actor, tenant_id, upload, write=True, publish=True)


@router.get("/incoming/{identity}/xml")
async def original(tenant_id: UUID, identity: UUID, actor: Actor = Depends(authenticate)):
    async def download(db, tenant, access):
        name, data = await store.archive(db, tenant, access, identity)
        return Response(
            data,
            media_type="application/xml",
            headers={
                "Content-Disposition": f'attachment; filename="{name}"',
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "sandbox",
            },
        )

    return await run(actor, tenant_id, download, write=True, publish=True)


@router.post("/incoming/{identity}/purchase")
async def receive(
    tenant_id: UUID, identity: UUID, payload: receipts.Review, actor: Actor = Depends(authenticate)
):
    return await run(actor, tenant_id, receipts.post, identity, payload, write=True, publish=True)


@router.get("/incoming/{identity}/conference.pdf")
async def conference(tenant_id: UUID, identity: UUID, actor: Actor = Depends(authenticate)):
    from app.fiscal.pdf import conference_preview

    async def fetch_original(db, tenant, access):
        _, raw = await store.archive(db, tenant, access, identity, "incoming.preview_requested")
        return Response(raw, media_type="application/xml")

    source = await run(actor, tenant_id, fetch_original, write=True, publish=True)
    try:
        pdf = await conference_preview(source.body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from None
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="conferencia-{identity}.pdf"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        },
    )


@router.get("/drafts/{identity}/homologation/{layout}")
async def homologated_artifact(
    tenant_id: UUID,
    identity: UUID,
    layout: Literal["xml", "a4", "58", "80"],
    actor: Actor = Depends(authenticate),
):
    from app.fiscal.pdf import conference_preview

    async def fetch_document(db, tenant, access):
        key, model, raw = await store.authorized_sale(db, tenant, access, identity)
        if layout!="xml":
            from sqlalchemy import text
            cancelled=await db.scalar(text("""SELECT 1 FROM fiscal_sale_events WHERE tenant_id=:t AND draft_id=:d
                                      AND kind='cancel' AND state='registered'"""),{"t":tenant,"d":identity})
            if cancelled:raise HTTPException(409,"Documento cancelado em homologação. Consulte o XML e o evento.")
        if layout != "xml" and ((model == "55" and layout != "a4") or (model == "65" and layout == "a4")):
            raise HTTPException(422, "Formato de impressão incompatível com o modelo.")
        return Response(
            raw,
            media_type="application/xml",
            headers={
                "Content-Disposition": f'attachment; filename="homologacao-{key}.xml"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    source = await run(actor, tenant_id, fetch_document, write=True, publish=True)
    if layout == "xml":
        return source
    try:
        pdf = await conference_preview(source.body, layout)
    except (ValueError, RuntimeError):
        raise HTTPException(
            503, "A impressão do documento de homologação não ficou disponível."
        ) from None
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="homologacao-{identity}.pdf"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/accounting/received.zip")
async def export(tenant_id: UUID, start: date, end: date, actor: Actor = Depends(authenticate)):
    async def download(db, tenant, access):
        data = await store.export_incoming(db, tenant, access, start, end)
        return Response(
            data,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="recebidos-{start}-{end}.zip"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    return await run(actor, tenant_id, download, write=True, publish=True)


@router.get("/accounting/homologation.zip")
async def export_homologation(tenant_id: UUID, start: date, end: date, actor: Actor = Depends(authenticate)):
    from app.fiscal.accounting import homologation_package

    async def download(db, tenant, access):
        data = await homologation_package(db, tenant, access, start, end)
        return Response(data, media_type="application/zip", headers={
            "Content-Disposition": f'attachment; filename="homologacao-{start}-{end}.zip"',
            "X-Content-Type-Options": "nosniff",
        })

    return await run(actor, tenant_id, download, write=True, publish=True)


@router.get("/{kind}/{identity}")
async def get_detail(
    tenant_id: UUID,
    kind: Literal["drafts", "incoming"],
    identity: UUID,
    actor: Actor = Depends(authenticate),
):
    return await run(actor, tenant_id, store.detail, kind, identity, publish=True)


@router.post("/certificate/manage")
async def certificate(tenant_id: UUID, request: Request, actor: Actor = Depends(authenticate)):
    from asyncio import to_thread

    from argon2.exceptions import InvalidHashError, VerificationError
    from sqlalchemy import text

    from app import account_auth
    from app.fiscal import certificates

    async def manage(db, tenant, access):
        est = await store.establishment(db, tenant)
        await account_auth._throttle(request, "fiscal-a1", str(actor.account_id), count=5, window=900)
        data = await body_json(request, 95000)
        action = data.get("action")
        required = (
            {"action", "password"} if action == "remove" else {"action", "password", "pfx", "passphrase"}
        )
        if (
            action not in {"replace", "remove"}
            or set(data) != required
            or not all(isinstance(v, str) for v in data.values())
            or not 0 < len(data["password"]) <= 128
        ):
            raise HTTPException(422, "Confira os dados para gerenciar o certificado.")
        async with account_auth._storage()() as credentials:
            stored = (
                await credentials.execute(
                    text("""SELECT password_hash FROM panel_accounts WHERE id=:a
                AND NOT registration_pending AND COALESCE(to_jsonb(panel_accounts)->>'auth_provider','password')='password'"""),
                    {"a": actor.account_id},
                )
            ).scalar_one_or_none()
            try:
                authenticated = stored and await to_thread(
                    account_auth._hasher.verify, stored, data.pop("password")
                )
            except (VerificationError, InvalidHashError):
                authenticated = False
        if not authenticated:
            raise HTTPException(403, "Não foi possível confirmar a senha da conta.")
        params = {"t": tenant, "e": est["id"]}
        if action == "remove":
            await db.execute(
                text("DELETE FROM fiscal_certificates WHERE tenant_id=:t AND establishment_id=:e"), params
            )
        else:
            try:
                raw = b64decode(data["pfx"], validate=True)
            except (Base64Error, ValueError):
                raise HTTPException(422, "Formato de certificado inválido.") from None
            try:
                result = await to_thread(
                    certificates.protect, raw, data["passphrase"], tenant, est["id"], est["cnpj"]
                )
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
            except RuntimeError as exc:
                raise HTTPException(503, str(exc)) from None
            await db.execute(
                text("""INSERT INTO fiscal_certificates(tenant_id,establishment_id,fingerprint,
                key_id,sealed,expires_at,revocation) VALUES(:t,:e,:fingerprint,:key_id,:sealed,:expires_at,:revocation)
                ON CONFLICT(tenant_id,establishment_id) DO UPDATE SET fingerprint=:fingerprint,key_id=:key_id,
                sealed=:sealed,expires_at=:expires_at,revocation=:revocation"""),
                {**params, **result},
            )
        await store.audit(db, tenant, est["id"], access, "certificate." + action)
        return {"saved": action == "replace"}

    return await run(actor, tenant_id, manage, write=True, publish=True)


@router.post("/classification")
async def lookup_classification(
    tenant_id: UUID, payload: ClassificationQuery, actor: Actor = Depends(authenticate)
):
    async def query(db, tenant):
        return lookup(payload)

    return await run(actor, tenant_id, query, publish=True)

@router.get("/drafts/{identity}/events/{kind}/{sequence}.xml")
async def registered_event(tenant_id: UUID, identity:UUID, kind:Literal["cancel","correction"], sequence:int, actor:Actor=Depends(authenticate)):
    from app.fiscal.event_store import download
    async def fetch(db,tenant,access):
        data=await download(db,tenant,access,identity,kind,sequence)
        return Response(data,media_type="application/xml",headers={"X-Content-Type-Options":"nosniff",
            "Content-Disposition":f'attachment; filename="homologacao-{kind}-{sequence}.xml"'})
    return await run(actor,tenant_id,fetch,write=True,publish=True)
