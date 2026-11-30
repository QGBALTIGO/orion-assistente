"""Data-only Delivery attachments. Extract a narrow observation outside the SQL transaction.

File contents are processed locally in a process with memory and CPU limits. They never
enter the commercial interpreter as a customer command or an assertion of payment.
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from datetime import date
from hashlib import sha256
from typing import Literal

from pydantic import Field, model_validator

from app.catalog_schemas import StrictModel

MAX_ATTACHMENT = 2_000_000
FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
MIME_TYPES = {*FORMATS, "application/pdf"}
MAX_AUDIO_SECONDS = 300
MEDIA_SLOTS = asyncio.Semaphore(2)


class DeliveryMedia(StrictModel):
    type: Literal[
        "audio",
        "image",
        "document",
        "location",
        "live_location",
        "view_once",
        "sticker",
    ]
    caption: str | None = Field(default=None, max_length=400)
    status: (
        Literal["readable", "unreadable", "unsupported", "unavailable", "too_large"]
        | None
    ) = None
    subject: (
        Literal[
            "receipt",
            "scheduled_receipt",
            "unsettled_receipt",
            "product",
            "address",
            "unknown",
        ]
        | None
    ) = None
    product: Literal["água", "gás", "regulador", "mangueira"] | None = None
    amount_cents: int | None = Field(default=None, strict=True, ge=1, le=99_999_999_999)
    payment_date: date | None = None
    payment_time: str | None = Field(
        default=None, pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$"
    )
    transfer_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    latitude: float | None = Field(
        default=None, strict=True, ge=-90, le=90, allow_inf_nan=False
    )
    longitude: float | None = Field(
        default=None, strict=True, ge=-180, le=180, allow_inf_nan=False
    )

    @model_validator(mode="after")
    def typed(self):
        if (
            (self.latitude is None) != (self.longitude is None)
            or self.latitude is not None
            and self.type != "location"
        ):
            raise ValueError("Coordenadas incompatíveis com a mensagem.")
        if self.type not in {"image", "document"} and any(
            v is not None
            for v in (self.subject, self.product, self.caption, self.status)
        ):
            raise ValueError("Observação incompatível com a mensagem.")
        if (
            self.subject
            and self.status != "readable"
            or self.product
            and self.subject != "product"
        ):
            raise ValueError("A observação exige conteúdo legível.")
        if any(
            v is not None
            for v in (
                self.amount_cents,
                self.payment_date,
                self.payment_time,
                self.transfer_digest,
            )
        ) and self.subject not in {"receipt", "scheduled_receipt", "unsettled_receipt"}:
            raise ValueError("Comprovante legível obrigatório.")
        return self


def _receipt_fields(value: str) -> dict[str, int | str]:
    result: dict[str, int | str] = {}
    # Emit one unambiguous value per field. OCR and customer files are only evidence.
    amounts = set(
        re.findall(r"(?<![a-z])r\$\s*(\d{1,9}(?:\.\d{3})*,\d{2})(?!\d)", value)
    )
    if len(amounts) == 1:
        amount = int(amounts.pop().replace(".", "").replace(",", ""))
        if 0 < amount <= 99_999_999_999:
            result["amount_cents"] = amount
    dates = set(re.findall(r"\b(\d{2})/(\d{2})/(20\d{2})\b", value))
    if len(dates) == 1:
        day, month, year = map(int, dates.pop())
        try:
            result["payment_date"] = date(year, month, day).isoformat()
        except ValueError:
            pass
    times = set(re.findall(r"\b((?:[01]\d|2[0-3]):[0-5]\d)(?::[0-5]\d)?\b", value))
    if len(times) == 1:
        result["payment_time"] = times.pop()
    # Full end-to-end Pix IDs contain 32 alphanumerics. Never transport the ID itself.
    references = set(re.findall(r"\be[0-9]{8}[0-9a-z]{23}\b", value))
    if len(references) == 1:
        result["transfer_digest"] = sha256(references.pop().encode()).hexdigest()
    return result


def _subject(raw):
    value = " ".join(
        unicodedata.normalize("NFKD", raw.casefold())
        .encode("ascii", "ignore")
        .decode()
        .split()
    )
    financial = re.search(r"\b(?:pix|transferencia|pagamento|ted|deposito)\b", value)
    if financial and re.search(
        r"\b(?:cancelad[oa]|recusad[oa]|estornad[oa]|pendente|falhou|devolvid[oa]|nao (?:efetuad[oa]|processad[oa]|concluid[oa]))\b",
        value,
    ):
        return {"subject": "unsettled_receipt", **_receipt_fields(value)}
    if financial and re.search(r"\b(?:agendad[oa]|agendamento|programad[oa])\b", value):
        return {"subject": "scheduled_receipt", **_receipt_fields(value)}
    if financial and re.search(
        r"\b(?:comprovante|efetuad[oa]|concluid[oa]|realizad[oa]|pago|recebedor|beneficiario)\b",
        value,
    ):
        return {"subject": "receipt", **_receipt_fields(value)}
    if re.search(r"\b(?:rua|avenida|travessa|estrada) [a-z]", value):
        return {"subject": "address"}
    products = {
        word
        for word in ("agua", "botijao", "regulador", "mangueira")
        if re.search(r"\b" + word + r"\b", value)
    }
    if len(products) == 1:
        word = products.pop()
        return {
            "subject": "product",
            "product": {"agua": "água", "botijao": "gás"}.get(word, word),
        }
    return {"subject": "unknown"}


def _decode(raw, media_type):
    if media_type == "application/pdf":
        from pypdf import PdfReader, apply_configuration

        if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-128:]:
            return {"status": "unreadable"}
        with apply_configuration(
            zlib_maximum_output_length=4_000_000,
            maximum_declared_stream_length=MAX_ATTACHMENT,
            page_tree_maximum_entries=128,
            jbig2dec_binary=None,
        ):
            with PdfReader(
                io.BytesIO(raw),
                strict=True,
                root_object_recovery_limit=0,
                xref_stream_maximum_entries=2000,
            ) as reader:
                if reader.is_encrypted or not 1 <= len(reader.pages) <= 8:
                    return {"status": "unreadable"}
                chunks = [page.extract_text() or "" for page in reader.pages]
            if sum(map(len, chunks)) > 24_000:
                return {"status": "too_large"}
            words = "\n".join(chunks)
    else:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(raw), formats=[FORMATS[media_type]]) as source:
            if (
                source.width * source.height > 12_000_000
                or getattr(source, "n_frames", 1) != 1
            ):
                return {"status": "too_large"}
            source.load()
            if not shutil.which("tesseract"):
                return {"status": "unavailable"}
            prepared = ImageOps.exif_transpose(source).convert("L")
            prepared.thumbnail((1800, 1800))
            encoded = io.BytesIO()
            prepared.save(encoded, format="PNG")
            result = subprocess.run(
                ["tesseract", "stdin", "stdout", "-l", "por+eng", "--psm", "6"],
                input=encoded.getvalue(),
                capture_output=True,
                timeout=5,
                check=False,
                env={**os.environ, "OMP_THREAD_LIMIT": "1"},
            )
        words = (
            result.stdout[:24_000].decode(errors="replace")
            if result.returncode == 0
            else ""
        )
    if len(words.strip()) < 3:
        return {"status": "unreadable"}
    return {"status": "readable", **_subject(words)}


def _worker():
    import resource

    for which, cap in (
        (resource.RLIMIT_AS, 512 * 1024 * 1024),
        (resource.RLIMIT_CPU, 7),
        (resource.RLIMIT_CORE, 0),
    ):
        resource.setrlimit(which, (cap, cap))
    raw = sys.stdin.buffer.read(MAX_ATTACHMENT + 1)
    result = (
        _decode(raw, sys.argv[2])
        if len(raw) <= MAX_ATTACHMENT
        else {"status": "too_large"}
    )
    print(json.dumps(result))


def inspect_content(raw, media_type):
    if media_type not in MIME_TYPES:
        return {"status": "unsupported"}
    if not raw:
        return {"status": "unreadable"}
    if len(raw) > MAX_ATTACHMENT:
        return {"status": "too_large"}
    try:
        process = subprocess.run(
            [
                sys.executable,
                "-m",
                "app.delivery_inbound_media",
                "--inspect",
                media_type,
            ],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
        return (
            json.loads(process.stdout)
            if process.returncode == 0
            else {"status": "unreadable"}
        )
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return {"status": "unavailable"}


async def read_attachment(request):
    mime = request.headers.get("content-type", "").partition(";")[0].lower()
    if mime not in MIME_TYPES:
        return {"status": "unsupported"}
    length = request.headers.get("content-length")
    if length is not None and (not length.isdecimal() or int(length) > MAX_ATTACHMENT):
        return {"status": "too_large"}
    data = bytearray()
    processing = None
    try:
        try:
            await asyncio.wait_for(MEDIA_SLOTS.acquire(), timeout=0.15)
        except TimeoutError:
            return {"status": "unavailable"}
        try:
            async with asyncio.timeout(8):
                async for chunk in request.stream():
                    if len(data) + len(chunk) > MAX_ATTACHMENT:
                        return {"status": "too_large"}
                    data.extend(chunk)
            processing = asyncio.create_task(
                asyncio.to_thread(inspect_content, bytes(data), mime)
            )
            processing.add_done_callback(lambda _: MEDIA_SLOTS.release())
            return await asyncio.shield(processing)
        finally:
            if processing is None:
                MEDIA_SLOTS.release()
    except TimeoutError:
        return {"status": "unavailable"}
    finally:
        data[:] = b"\0" * len(data)


def media_reply(media, state):
    if state.get("paused"):
        return None, state
    if media.type == "audio":
        return (
            "Não consegui transcrever esse áudio com segurança. Pode escrever o que precisa ou enviar um áudio curto, com a voz mais perto do microfone?",
            state,
        )
    if media.type == "view_once":
        return (
            "Essa mídia é de visualização única. Pode escrever a informação que quer compartilhar?",
            state,
        )
    if media.type == "sticker":
        return None, state
    if media.type in {"location", "live_location"}:
        if media.type == "live_location":
            if state.get("delivery_live_pin_requested"):
                return None, state
            if state.get("mode") == "delivery" and state.get("items"):
                from app.delivery_conversation_address import restart_destination

                state = restart_destination(state)
            return (
                "Recebi sua localização em movimento. Envie um ponto fixo do destino ou o endereço onde a entrega deve chegar.",
                {**state, "delivery_live_pin_requested": True},
            )
        if media.latitude is None:
            return (
                "O ponto chegou sem coordenadas válidas. Pode reenviar a localização fixa ou escrever o endereço?",
                state,
            )
        if state.get("mode") == "delivery" and state.get("items"):
            from app.delivery_conversation_address import restart_destination

            state = restart_destination(state)
        state = {
            **state,
            "delivery_location_hint": {
                "latitude": media.latitude,
                "longitude": media.longitude,
            },
        }
        state.pop("delivery_live_pin_requested", None)
        return (
            "Recebi o ponto fixo. Para conferir a área de entrega, me diga a rua, o número e o bairro desse destino.",
            state,
        )
    if media.subject in {"receipt", "scheduled_receipt", "unsettled_receipt"}:
        if media.transfer_digest and media.transfer_digest in state.get(
            "delivery_receipt_refs", []
        ):
            return (
                "O mesmo identificador Pix já apareceu nesta conversa. A equipe precisa conferir o crédito no extrato.",
                state,
            )
        receipt = {
            key: value
            for key, value in media.model_dump(mode="json").items()
            if key in {"amount_cents", "payment_date", "payment_time"}
            and value is not None
        }
        if receipt or media.transfer_digest:
            state = {**state, "delivery_receipt_observation": receipt}
            if media.transfer_digest:
                state["delivery_receipt_refs"] = [
                    *state.get("delivery_receipt_refs", [])[-3:],
                    media.transfer_digest,
                ]
    if media.subject in {"receipt", "scheduled_receipt", "unsettled_receipt"}:
        from app.delivery_customer_requests import receipt_reply

        message, state = receipt_reply(
            state,
            attachment=True,
            body="Pix agendado" if media.subject == "scheduled_receipt" else "",
        )
        if media.subject == "unsettled_receipt":
            message = (
                "O arquivo informa um pagamento pendente ou sem conclusão. "
                + message.removeprefix("Recebi o arquivo. ")
            )
        return message, state
    if media.status == "too_large":
        return (
            "Esse arquivo excede o limite de leitura. Pode enviar uma foto menor ou escrever a informação principal?",
            state,
        )
    if media.subject == "product" and media.product:
        return (
            f"Consegui ler a referência a {media.product}. Qual tamanho ou modelo você procura?",
            state,
        )
    if media.subject == "address":
        return (
            "O arquivo parece mostrar um endereço. Pode confirmar por escrito a rua, o número e o bairro da entrega?",
            state,
        )
    if media.caption and _subject(media.caption).get("subject") in {
        "receipt",
        "scheduled_receipt",
    }:
        return (
            "Vi que a legenda menciona um pagamento. Não consegui conferir os dados do arquivo. A equipe precisa verificar o crédito.",
            state,
        )
    if state.get("stage") == "address":
        return (
            "Pode me dizer a rua e o número que essa imagem indica? Vou usar sua confirmação para conferir a entrega.",
            state,
        )
    if state.get("stage") == "payment" or state.get("payment_preference") == "pix":
        return (
            "Recebi o arquivo. Ele é um comprovante ou você quer mostrar outra coisa? O Pix passa pela conferência da equipe.",
            state,
        )
    return (
        "Recebi o arquivo. Você quer identificar um produto, indicar um endereço ou mostrar um comprovante?",
        state,
    )


if (
    __name__ == "__main__"
    and len(sys.argv) == 3
    and sys.argv[1] == "--inspect"
    and sys.argv[2] in MIME_TYPES
):
    _worker()


def audio_enabled(row):
    return (
        row["settings"].get("delivery_assistant_enabled") is True
        and row["settings"].get("delivery_audio_enabled") is True
    )


async def can_transcribe(db, device, payload):
    from app.subscription_audience_store import preferences
    from app.subscription_device_audio import FORMATS as AUDIO_FORMATS
    from app.subscription_device_audio import MAX_AUDIO_BYTES
    from app.subscription_devices import audio_capable

    meta = payload.audio
    if (
        not audio_enabled(device)
        or not audio_capable()
        or not meta
        or meta.media_type not in AUDIO_FORMATS
        or not 0 < (meta.size or 0) <= MAX_AUDIO_BYTES
        or not 0 < (meta.seconds or 0) <= MAX_AUDIO_SECONDS
    ):
        return False
    prefs = await preferences(db, device["tenant_id"], payload.phone)
    return prefs["audio_transcription_enabled"]


async def audio_grant(db, device, event_id, payload):
    from app.subscription_device_audio import MAX_AUDIO_BYTES
    from app.subscription_devices import _insert_effect

    ident = await _insert_effect(
        db,
        device,
        event_id,
        "delivery-transcription",
        {
            "type": "transcribe",
            "purpose": "delivery_reply",
            "payload": {
                "phone": payload.phone,
                "message_id": payload.message_id,
                "max_bytes": MAX_AUDIO_BYTES,
                "max_seconds": MAX_AUDIO_SECONDS,
            },
        },
    )
    return {
        "effects": [{"operation_id": str(ident), "type": "transcribe"}],
        "duplicate": False,
    }


async def audio_authorized(db, row, effect):
    from sqlalchemy import text

    from app.subscription_audience_store import preferences
    from app.subscription_devices import audio_capable

    if not audio_enabled(row) or not audio_capable():
        return False
    phone = effect["payload"]["phone"]
    prefs = await preferences(db, row["tenant_id"], phone)
    if not prefs["audio_transcription_enabled"]:
        return False
    return bool(
        await db.scalar(
            text("""SELECT EXISTS (SELECT 1 FROM subscription_device_events e
        WHERE e.id=:event AND e.tenant_id=:t AND e.device_id=:d AND e.generation=:g
          AND e.payload->>'delivery_audio'='true' AND e.payload->>'phone'=:phone
          AND e.payload->>'message_id'=:message AND NOT EXISTS (SELECT 1 FROM subscription_device_events newer
              WHERE newer.tenant_id=e.tenant_id AND newer.device_id=e.device_id AND newer.generation=e.generation
              AND newer.payload->>'phone'=:phone AND newer.payload->>'delivery'='true'
              AND (newer.received_at,newer.id)>(e.received_at,e.id)))
        AND NOT COALESCE((SELECT revoked FROM subscription_campaign_permissions WHERE tenant_id=:t AND phone=:phone),false)"""),
            {
                "event": effect["event_id"],
                "t": row["tenant_id"],
                "d": row["id"],
                "g": row["generation"],
                "phone": phone,
                "message": effect["payload"]["message_id"],
            },
        )
    )


async def audio_result(db, row, effect, transcript):
    """An authenticated ASR result may prepare a draft, never stand in for a sent confirmation."""
    from hashlib import sha256

    from sqlalchemy import text

    from app.delivery_whatsapp import record_event
    from app.subscription_device_schemas import DeviceEvent

    if not await audio_authorized(db, row, effect):
        return []
    original = await db.scalar(
        text("""SELECT occurred_at FROM subscription_device_events
        WHERE tenant_id=:t AND id=:id"""),
        {"t": row["tenant_id"], "id": effect["event_id"]},
    )
    identity = "audio-result:" + sha256(str(effect["event_id"]).encode()).hexdigest()
    content = (
        {"text": transcript}
        if transcript and len(transcript) <= 1500
        else {"delivery_media": DeliveryMedia(type="audio")}
    )
    event = DeviceEvent(
        device_id=row["id"],
        generation=row["generation"],
        settings_revision=row["revision"],
        event_id=identity,
        message_id=identity,
        phone=effect["payload"]["phone"],
        kind="text",
        occurred_at=original,
        **content,
    )
    return (
        await record_event(
            db,
            row,
            event,
            recognized_voice=bool(content.get("text")),
            voice_source_id=effect["payload"]["message_id"]
            if content.get("text")
            else None,
        )
    )["effects"]


VOICE_REVIEW = "delivery_voice_review"
VOICE_YES = frozenset(
    (
        "sim",
        "isso",
        "isso mesmo",
        "certo",
        "correto",
        "exatamente",
        "esta certo",
        "ta certo",
    )
)
VOICE_NO = frozenset(
    ("nao", "nao e isso", "entendeu errado", "nao foi isso", "esta errado", "ta errado")
)


def _voice_words(body):
    return " ".join(
        re.findall(
            r"[a-z0-9]+",
            unicodedata.normalize("NFKD", body.casefold())
            .encode("ascii", "ignore")
            .decode(),
        )
    )


def is_voice_price_question(body):
    return bool(
        re.fullmatch(
            r"(?:oi )?(?:qual (?:e )?o preco (?:d[ao])|quanto (?:custa|ta|esta)) (?:a |o |uma? )?(?:agua|gas|botijao)(?: (?:de )?(?:cinco|dez|vinte|5|10|20|p13|p20|p45)(?: litros?)?)?",
            _voice_words(body),
        )
    )


def readback_prompt(phrase):
    return f"Ouvi “{phrase}”. Se estiver certo, responda *sim* por escrito. Se ouvi errado, diga o que devo corrigir."


def voice_turn(body, state, *, recognized_voice, review_delivered):
    """A read-back must have been sent before a customer can use it as order input."""
    from app.delivery_customer_requests import control_intent
    from app.delivery_whatsapp import emergency

    if emergency(body) or recognized_voice and control_intent(body) == "human":
        return (
            body,
            None,
            {key: val for key, val in state.items() if key != VOICE_REVIEW},
        )
    if recognized_voice and state.get("paused"):
        return None, None, state
    clean = " ".join(body.split())
    words = _voice_words(clean)
    if recognized_voice and is_voice_price_question(body):
        return body, None, state
    pending = state.get(VOICE_REVIEW)
    if pending:
        if recognized_voice and words in VOICE_YES | VOICE_NO:
            # A second ASR result cannot authorize or reject a proposed commercial change.
            return None, readback_prompt(pending), state
        state = {key: val for key, val in state.items() if key != VOICE_REVIEW}
        if words in VOICE_YES:
            if review_delivered:
                return pending, None, state
            return (
                None,
                readback_prompt(pending),
                {**state, VOICE_REVIEW: pending},
            )
        if words in VOICE_NO:
            return (
                None,
                "Qual parte devo corrigir? Pode escrever o produto, a quantidade ou o endereço correto.",
                state,
            )
    if not recognized_voice:
        return body, None, state
    if len(clean) > 280:
        return (
            None,
            "Ouvi várias informações no áudio. Pode confirmar primeiro os produtos e as quantidades?",
            state,
        )
    if words in VOICE_YES | VOICE_NO:
        return (
            None,
            "Pode escrever o que deseja confirmar ou corrigir? Preciso ter certeza antes de alterar seu pedido.",
            state,
        )
    if not words:
        return (
            None,
            "Não consegui distinguir as palavras. Pode escrever o que precisa?",
            state,
        )
    return None, readback_prompt(clean), {**state, VOICE_REVIEW: clean}
