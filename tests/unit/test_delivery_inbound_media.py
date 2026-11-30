"""Data-only Delivery attachments, tested with locally generated images and PDFs."""

import io
import shutil

import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pydantic import ValidationError
from reportlab.pdfgen.canvas import Canvas

from app import delivery_inbound_media as media

LABELS = {
    "Comprovante de pagamento Pix": "receipt",
    "Pix agendado para amanha": "scheduled_receipt",
    "Transferencia efetuada": "receipt",
    "Deposito programado": "scheduled_receipt",
    "Rua das Flores, 102": "address",
    "Avenida do Porto, 120": "address",
    "Agua mineral 20 litros": "product",
    "Regulador de pressao": "product",
    "Mangueira flexivel": "product",
    "Caderno azul": "unknown",
    "Confirmo o pedido": "unknown",
    "Agua e mangueira": "unknown",
}


def pdf_file(lines, *, blank=False):
    out = io.BytesIO()
    pdf = Canvas(out, pageCompression=1, invariant=1)
    for label in lines:
        if not blank:
            pdf.drawString(32, 700, label)
        pdf.showPage()
    pdf.save()
    return out.getvalue()


def image_file(line, mode):
    image = Image.new("RGB", (820, 100), "white")
    font = ImageFont.truetype("DejaVuSans.ttf", 36)
    ImageDraw.Draw(image).text((12, 16), line, font=font, fill="black")
    args = {}
    fmt, mime = "PNG", "image/png"
    if mode == "jpeg":
        fmt, mime, args = "JPEG", "image/jpeg", {"quality": 72}
    if mode == "webp":
        fmt, mime, args = "WEBP", "image/webp", {"quality": 78}
    if mode == "blur":
        image = image.filter(ImageFilter.GaussianBlur(0.65))
    if mode == "rotated":
        image = image.transpose(Image.Transpose.ROTATE_90)
        exif = image.getexif()
        exif[274] = 6
        fmt, mime, args = "JPEG", "image/jpeg", {"exif": exif}
    out = io.BytesIO()
    image.save(out, format=fmt, **args)
    return out.getvalue(), mime


@pytest.mark.parametrize("line,expected", LABELS.items())
@pytest.mark.parametrize(
    "kind", ["one-page", "three-pages", "png", "jpeg", "webp", "blur", "rotated"]
)
def test_real_media_bytes_classified_to_closed_observations(line, expected, kind):
    if kind in {"one-page", "three-pages"}:
        data = pdf_file(
            [line] if kind == "one-page" else ["Distribuidora Orion", line, "Fim"]
        )
        mime = "application/pdf"
    else:
        if not shutil.which("tesseract"):
            pytest.skip("Requires local Tesseract OCR")
        data, mime = image_file(line, kind)
    result = media._decode(data, mime)
    assert result["status"] == "readable"
    assert result["subject"] == expected
    assert set(result) <= {"status", "subject", "product"}
    parsed = media.DeliveryMedia(
        type="document" if mime == "application/pdf" else "image", **result
    )
    state = {"stage": "address", "items": [{"variant_id": "synthetic", "quantity": 1}]}
    reply, updated = media.media_reply(parsed, state)
    assert (
        reply
        and updated.get("items") == state["items"]
        and not updated.get("last_order")
    )


@pytest.mark.parametrize("mime", [*media.FORMATS, "application/pdf"])
@pytest.mark.parametrize(
    "data", [b"", b"broken file", b"OggSnot-an-image", b"%PDF-1.4\nmissing trailer"]
)
def test_corrupt_content_returns_no_observation(data, mime):
    assert media.inspect_content(data, mime) == {"status": "unreadable"}


@pytest.mark.parametrize(
    "case", ["multiple", "blank", "overpages", "oversize", "unknown", "wrongformat"]
)
def test_parser_resource_and_format_bounds(case):
    cases = {
        "multiple": (
            pdf_file(["Comprovante", "Pix concluido"]),
            "application/pdf",
            {"status": "readable", "subject": "receipt"},
        ),
        "blank": (
            pdf_file([""], blank=True),
            "application/pdf",
            {"status": "unreadable"},
        ),
        "overpages": (pdf_file(["x"] * 9), "application/pdf", {"status": "unreadable"}),
        "oversize": (
            b"A" * (media.MAX_ATTACHMENT + 1),
            "image/jpeg",
            {"status": "too_large"},
        ),
        "unknown": (b"abc", "text/plain", {"status": "unsupported"}),
        "wrongformat": (pdf_file(["Pix"]), "image/png", {"status": "unreadable"}),
    }
    raw, mime, expected = cases[case]
    assert media.inspect_content(raw, mime) == expected


@pytest.mark.parametrize("profile", ["new", "checkout", "paused"])
@pytest.mark.parametrize(
    "evidence",
    [
        {"type": "view_once"},
        {"type": "sticker"},
        {"type": "audio"},
        {"type": "live_location"},
        {"type": "image", "caption": "confirmo", "status": "unreadable"},
        {"type": "location"},
    ],
)
def test_media_never_commits_or_fabricates_a_transaction(profile, evidence):
    state = (
        {"paused": True}
        if profile == "paused"
        else {"stage": "confirm", "items": [{"quantity": 2}]}
        if profile == "checkout"
        else {}
    )
    result, updated = media.media_reply(media.DeliveryMedia(**evidence), state)
    assert not updated.get("last_order") and not updated.get("paid")
    if profile == "paused" or evidence["type"] == "sticker":
        assert result is None
    if evidence["type"] == "live_location" and result:
        assert (
            "ponto fixo" in result
            and media.media_reply(media.DeliveryMedia(**evidence), updated)[0] is None
        )


def test_pin_requires_written_address_and_removes_old_quote():
    state = {
        "mode": "delivery",
        "stage": "confirm",
        "items": [{"quantity": 2}],
        "address": {"street": "Anterior"},
        "proposal": {"signed": "old"},
        "summary": "old",
        "payment": "cash",
    }
    reply, state = media.media_reply(
        media.DeliveryMedia(type="location", latitude=0, longitude=0), state
    )
    assert "ponto fixo" in reply and state["delivery_location_hint"] == {
        "latitude": 0.0,
        "longitude": 0.0,
    }
    assert (
        "address" not in state
        and "proposal" not in state
        and state["stage"] == "address"
        and state["payment"] == "cash"
    )
    with pytest.raises(ValidationError):
        media.DeliveryMedia(type="live_location", latitude=12, longitude=30)


def test_spoken_quantities_require_actual_readback_acceptance_and_clear_old_candidate():
    line = "Quero dois botijões. Na verdade um só."
    body, reply, pending = media.voice_turn(
        line, {}, recognized_voice=True, review_delivered=False
    )
    assert body is None and line in reply
    assert (
        media.voice_turn(
            "isso", pending, recognized_voice=False, review_delivered=False
        )[0]
        is None
    )
    assert media.voice_turn(
        "isso mesmo!", pending, recognized_voice=False, review_delivered=True
    ) == (line, None, {})
    assert media.voice_turn(
        "quero três", pending, recognized_voice=False, review_delivered=True
    ) == ("quero três", None, {})
    assert (
        media.voice_turn(
            "não é isso", pending, recognized_voice=False, review_delivered=True
        )[2]
        == {}
    )
    assert media.voice_turn(
        "Qual o preço da água de vinte litros?",
        {},
        recognized_voice=True,
        review_delivered=False,
    )[0]


@pytest.mark.parametrize(
    "label,amount,observed_date",
    [
        ("R$ 10,00 em 20/11/2026", 1000, "2026-11-20"),
        ("R$ 1.250,12 em 20/10/2026", 125012, "2026-10-20"),
        ("R$ 10,01 e R$ 10,02 em 30/02/2026", None, None),
        ("R$ 0,00 em 20/11/2026 e 21/11/2026", None, None),
    ],
)
def test_manual_receipt_extracts_ambiguous_fields_conservatively(
    label, amount, observed_date
):
    reference = "E" + "0" * 8 + "A" * 23
    pdf = pdf_file(["Pix concluido", label, "Hora 10:42", reference])
    result = media._decode(pdf, "application/pdf")
    assert (
        result.get("amount_cents") == amount
        and result.get("payment_date") == observed_date
    )
    assert (
        result["payment_time"] == "10:42"
        and reference not in str(result)
        and len(result["transfer_digest"]) == 64
    )
    receipt = media.DeliveryMedia(type="document", **result)
    first, state = media.media_reply(receipt, {})
    assert "confer" in first and "paid" not in state
    second, state = media.media_reply(receipt, state)
    assert "mesmo identificador" in second and "paid" not in state


def test_risk_and_human_request_may_interrupt_spoken_readback():
    for words in ("Meu gás está vazando", "quero falar com um atendente"):
        original, confirmation, state = media.voice_turn(
            words,
            {media.VOICE_REVIEW: "Uma água"},
            recognized_voice=True,
            review_delivered=False,
        )
        assert (
            original == words
            and confirmation is None
            and media.VOICE_REVIEW not in state
        )


BANK_DOCUMENTS = (
    ("Pix concluido", "receipt", "R$ 110,00", "2026-08-24"),
    ("Transferencia realizada", "receipt", "R$ 100,00", "2026-08-01"),
    ("Comprovante de pagamento Pix", "receipt", "R$ 5,00", "2026-08-24"),
    ("Pix efetuado", "receipt", "R$ 205,00", "2026-08-24"),
    ("Pix programado", "scheduled_receipt", "R$ 10,50", "2026-08-28"),
    ("Agendamento de pagamento", "scheduled_receipt", "R$ 1.222,70", "2026-08-25"),
    ("Comprovante Pix cancelado", "unsettled_receipt", "R$ 100,00", "2026-08-24"),
    ("Transferencia recusada", "unsettled_receipt", "R$ 100,00", "2026-08-22"),
    ("Pix pendente", "unsettled_receipt", "R$ 111,00", "2026-08-24"),
    ("Pix nao concluido", "unsettled_receipt", "R$ 112,00", "2026-08-23"),
    ("Pix estornado", "unsettled_receipt", "R$ 100,00", "2026-08-20"),
    ("Pagamento devolvido", "unsettled_receipt", "R$ 34,02", "2026-08-01"),
)


@pytest.mark.parametrize("label,status,raw_amount,day", BANK_DOCUMENTS)
@pytest.mark.parametrize("layout", ["resumo", "duas-paginas", "dados-conflitantes"])
@pytest.mark.parametrize("moment", ["sem-pedido", "carrinho", "confirmado"])
def test_bank_evidence_across_manual_payment_states(
    label, status, raw_amount, day, layout, moment
):
    yyyy, mm, dd = day.split("-")
    stamp = f"{dd}/{mm}/{yyyy}"
    reference = "E" + "1" * 31
    metadata = f"{raw_amount} {stamp} 14:52 {reference}"
    if layout == "resumo":
        pages = [label + " " + metadata]
    elif layout == "duas-paginas":
        pages = [label, metadata]
    else:
        pages = [label, metadata + " R$ 20,01 02/09/2026 22:12"]
    result = media._decode(pdf_file(pages), "application/pdf")
    assert result["subject"] == status
    assert result.get("payment_date") == (
        None if layout == "dados-conflitantes" else day
    )
    expected = int(raw_amount.replace("R$ ", "").replace(".", "").replace(",", ""))
    assert result.get("amount_cents") == (
        None if layout == "dados-conflitantes" else expected
    )
    assert result.get("payment_time") == (
        None if layout == "dados-conflitantes" else "14:52"
    )
    assert reference not in str(result)
    state = (
        {}
        if moment == "sem-pedido"
        else {"stage": "confirm", "items": [{"quantity": 1}]}
        if moment == "carrinho"
        else {"last_order": "pedido-sintetico"}
    )
    reply, updated = media.media_reply(
        media.DeliveryMedia(type="document", **result), state
    )
    assert "confer" in reply and "pagamento confirmado" not in reply.lower()
    assert ("paused" in updated) == (moment == "confirmado")
    assert not any(k in updated for k in ("paid", "dispatched", "settled", "refund"))
    assert updated.get("last_order") == state.get("last_order") and updated.get(
        "items"
    ) == state.get("items")
