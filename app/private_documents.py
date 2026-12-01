"""Validation and private responses shared by persistent document uploads."""

import base64
import binascii
import re
from urllib.parse import quote

from fastapi import HTTPException
from fastapi.responses import Response


MAX_DOCUMENT_BYTES = 8 * 1024 * 1024
DOCUMENT_EXTENSIONS = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": (".jpg", ".jpeg")}
DOCUMENT_SIGNATURES = {"application/pdf": b"%PDF-", "image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}


def read_document(filename, media_type, data_base64, *, subject="arquivo"):
    try:
        raw = base64.b64decode(data_base64, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "Arquivo inválido") from None
    if not 0 < len(raw) <= MAX_DOCUMENT_BYTES:
        raise HTTPException(413, "Envie arquivos de até 8 MB")
    signature = DOCUMENT_SIGNATURES.get(media_type)
    if not signature or not raw.startswith(signature):
        raise HTTPException(422, "Formato real do arquivo não corresponde ao selecionado")
    name = filename.strip()
    if name in {".", ".."} or not re.fullmatch(r"[\w .()\[\]-]{1,180}", name, re.UNICODE):
        raise HTTPException(422, "Nome de arquivo inválido")
    if not name.lower().endswith(DOCUMENT_EXTENSIONS[media_type]):
        raise HTTPException(422, f"Extensão não corresponde ao conteúdo do {subject}")
    return raw, name


def document_response(content, media_type, filename, *, inline=False):
    disposition = "inline" if inline else "attachment"
    return Response(content=content, media_type=media_type, headers={
        "Cache-Control": "no-store, max-age=0", "Pragma": "no-cache",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "Content-Disposition": f"{disposition}; filename*=UTF-8''" + quote(filename),
    })
