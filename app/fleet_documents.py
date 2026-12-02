"""Private fleet documents stored alongside the financial entry in PostgreSQL."""

import asyncio
import base64
import binascii
from hashlib import sha256
import hmac
from io import BytesIO
import os
import secrets
from typing import Literal
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from pydantic import Field, ValidationError
from sqlalchemy import text

from app.catalog_api import audit
from app.fleet_expenses import check_owner, vehicle_row
from app.management_models import get_row
from app.management_schemas import CleanModel
from app.private_documents import MAX_DOCUMENT_BYTES, document_response, read_document


DOCUMENT_LABELS = {
    "quote": "Orçamento", "invoice": "Nota fiscal", "coupon": "Cupom fiscal",
    "receipt": "Recibo", "payment": "Comprovante de pagamento", "photo": "Fotografia",
    "service_order": "Ordem de serviço",
}
DocumentSubject = Literal["vehicles", "entries"]
DocumentKind = Literal["vehicle_photo", "quote", "invoice", "coupon", "receipt", "payment", "photo", "service_order"]
MAX_ENCODED = 4 * ((MAX_DOCUMENT_BYTES + 2) // 3)
MAX_FILES = 8
META = "id,kind,filename,media_type,byte_count,created_at"


class DocumentUpload(CleanModel):
    kind: DocumentKind
    filename: str = Field(min_length=1, max_length=180)
    media_type: Literal["application/pdf", "image/png", "image/jpeg"]
    data_base64: str = Field(min_length=4, max_length=MAX_ENCODED)


async def read_upload(request):
    size = request.headers.get("content-length")
    limit = MAX_ENCODED + 2048
    if size is not None and (not size.isascii() or not size.isdecimal() or len(size) > 8 or int(size) > limit):
        raise HTTPException(413, "Envie arquivos de até 8 MB")
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Formato da requisição de arquivo inválido")
    body = bytearray()
    try:
        async with asyncio.timeout(45):
            async for chunk in request.stream():
                if len(body) + len(chunk) > limit:
                    raise HTTPException(413, "Envie arquivos de até 8 MB")
                body.extend(chunk)
        return DocumentUpload.model_validate_json(body)
    except TimeoutError:
        raise HTTPException(408, "O envio demorou demais. Tente novamente") from None
    except ValidationError:
        raise HTTPException(422, "Confira o nome, o tipo e o tamanho do arquivo") from None


def cipher():
    try:
        key = base64.b64decode(os.environ["INTEGRATION_FERNET_KEY"], altchars=b"-_", validate=True)
        if len(key) != 32:
            raise ValueError
    except (KeyError, ValueError, binascii.Error):
        raise HTTPException(503, "Armazenamento protegido indisponível") from None
    return AESGCM(hmac.digest(key, b"orion:fleet-documents:v1", "sha256"))


def content(payload, subject):
    if subject == "vehicles":
        if payload.kind != "vehicle_photo" or payload.media_type == "application/pdf":
            raise HTTPException(422, "Selecione uma foto JPG ou PNG do veículo")
    elif payload.kind == "vehicle_photo":
        raise HTTPException(422, "Selecione o tipo de documento da despesa")
    raw, name = read_document(payload.filename, payload.media_type, payload.data_base64)
    try:
        if payload.media_type == "application/pdf":
            if b"%%EOF" not in raw[-2048:]:
                raise ValueError
            pdf = PdfReader(BytesIO(raw), strict=True)
            if "/Root" not in pdf.trailer:
                raise ValueError
        else:
            with Image.open(BytesIO(raw), formats=["PNG", "JPEG"]) as picture:
                if picture.width * picture.height > 25_000_000:
                    raise ValueError
                picture.verify()
    except (OSError, ValueError, PdfReadError, Image.DecompressionBombError, SyntaxError, RecursionError):
        raise HTTPException(422, "O arquivo está incompleto ou não pode ser lido") from None
    return raw, name


async def scope(db, tenant, subject, subject_id, *, lock=False):
    if subject == "vehicles":
        await vehicle_row(db, tenant, subject_id, lock=lock)
        return "vehicle_id"
    entry = await get_row(db, tenant, "financial_entries", subject_id, lock=lock)
    if not entry.get("fleet_vehicle_id"):
        raise HTTPException(404, "Despesa de frota não encontrada nesta empresa")
    return "entry_id"


def context(tenant, subject, subject_id, identity, filename, media_type, kind):
    return f"orion:fleet:v1:{tenant}:{subject}:{subject_id}:{identity}:{kind}:{media_type}:{filename}".encode()


async def list_files(db, tenant, subject, subject_id):
    column = await scope(db, tenant, subject, subject_id)
    rows = (await db.execute(text(f"""
        SELECT {META} FROM delivery_fleet_files
        WHERE tenant_id=:tenant AND {column}=:subject AND deleted_at IS NULL
        ORDER BY created_at DESC,id
    """), {"tenant": tenant, "subject": subject_id})).mappings().all()
    return {"items": [dict(row) for row in rows]}


async def upload(db, tenant, subject, subject_id, payload):
    column = await scope(db, tenant, subject, subject_id, lock=True)
    raw, name = await asyncio.to_thread(content, payload, subject)
    digest = sha256(raw).hexdigest()
    params = {"tenant": tenant, "subject": subject_id, "kind": payload.kind, "digest": digest}
    existing = (await db.execute(text(f"""
        SELECT {META} FROM delivery_fleet_files WHERE tenant_id=:tenant AND {column}=:subject
            AND kind=:kind AND digest=:digest AND deleted_at IS NULL
    """), params)).mappings().one_or_none()
    if existing:
        return dict(existing)
    if subject == "vehicles":
        await db.execute(text("""
            UPDATE delivery_fleet_files SET deleted_at=clock_timestamp()
            WHERE tenant_id=:tenant AND vehicle_id=:subject AND deleted_at IS NULL
        """), params)
    else:
        count = (await db.execute(text("""
            SELECT count(*) FROM delivery_fleet_files WHERE tenant_id=:tenant
                AND entry_id=:subject AND deleted_at IS NULL
        """), params)).scalar_one()
        if count >= MAX_FILES:
            raise HTTPException(409, "Cada despesa comporta até oito anexos")
    identity, nonce = uuid4(), secrets.token_bytes(12)
    media_type = payload.media_type
    encrypted = cipher().encrypt(nonce, raw, context(tenant, subject, subject_id, identity, name, media_type, payload.kind))
    row = (await db.execute(text(f"""
        INSERT INTO delivery_fleet_files (tenant_id,id,{column},kind,filename,media_type,byte_count,digest,
                                           nonce,encrypted_content,authored_by)
        VALUES (:tenant,:id,:subject,:kind,:filename,:mime,:count,:digest,:nonce,:data,:actor)
        RETURNING {META}
    """), {**params, "id": identity, "filename": name, "mime": media_type, "count": len(raw),
            "nonce": nonce, "data": encrypted, "actor": db.info["management_actor_account_id"]})).mappings().one()
    await audit(db, tenant, "fleet_document_uploaded", "delivery_fleet_files", identity)
    return dict(row)


async def download(db, tenant, subject, subject_id, document_id):
    column = await scope(db, tenant, subject, subject_id)
    row = (await db.execute(text(f"""
        SELECT {META},nonce,encrypted_content,digest FROM delivery_fleet_files
        WHERE tenant_id=:tenant AND {column}=:subject AND id=:id AND deleted_at IS NULL
    """), {"tenant": tenant, "subject": subject_id, "id": document_id})).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Documento não encontrado nesta despesa ou veículo")
    try:
        raw = cipher().decrypt(bytes(row["nonce"]), bytes(row["encrypted_content"]), context(
            tenant, subject, subject_id, document_id, row["filename"], row["media_type"], row["kind"],
        ))
        if len(raw) != row["byte_count"] or not hmac.compare_digest(sha256(raw).hexdigest(), row["digest"]):
            raise InvalidTag
    except (InvalidTag, ValueError):
        raise HTTPException(503, "Arquivo não pôde ser validado") from None
    await audit(db, tenant, "fleet_document_downloaded", "delivery_fleet_files", document_id)
    return document_response(raw, row["media_type"], row["filename"], inline=row["media_type"].startswith("image/"))


async def remove(db, tenant, subject, subject_id, document_id):
    check_owner(db)
    column = await scope(db, tenant, subject, subject_id, lock=True)
    row = (await db.execute(text(f"""
        UPDATE delivery_fleet_files SET deleted_at=COALESCE(deleted_at,clock_timestamp())
        WHERE tenant_id=:tenant AND {column}=:subject AND id=:id RETURNING id
    """), {"tenant": tenant, "subject": subject_id, "id": document_id})).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "Documento não encontrado nesta despesa ou veículo")
    await audit(db, tenant, "fleet_document_removed", "delivery_fleet_files", document_id)
    return {"removed": True}
