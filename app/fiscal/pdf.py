"""Bounded, isolated A4 preview of the supplier's NF-e with its verification status on every page."""

import asyncio
import os
import sys
from io import BytesIO

SLOTS = asyncio.Semaphore(2)
LIMIT = 6 * 1024 * 1024


async def conference_preview(raw: bytes, layout="conference") -> bytes:
    try:
        await asyncio.wait_for(SLOTS.acquire(), timeout=1)
    except TimeoutError:
        raise RuntimeError("Prévia ocupada. Tente novamente.") from None
    try:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "app.fiscal.pdf",
            layout,
            env={"PATH": os.defpath, "LANG": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1"},
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            result, _ = await asyncio.wait_for(process.communicate(raw), timeout=12)
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
        if process.returncode or not result.startswith(b"%PDF-") or len(result) > LIMIT:
            raise ValueError("Não foi possível montar a prévia deste XML.")
        return result
    except TimeoutError:
        raise RuntimeError("O tempo para montar a prévia foi excedido.") from None
    finally:
        SLOTS.release()


def render(raw, layout="conference"):
    from brazilfiscalreport.danfe import Danfe
    from fpdf import FPDF
    from pypdf import PdfReader, PdfWriter

    from app.fiscal import xml

    doc = xml.parse(raw)
    ns = "{http://www.portalfiscal.inf.br/nfe}"
    model = doc.findtext(".//" + ns + "ide/" + ns + "mod")
    if doc.tag != ns + "nfeProc" or model not in {"55", "65"}:
        raise ValueError("Documento inválido.")
    if layout != "conference":
        if doc.findtext(".//" + ns + "ide/" + ns + "tpAmb") != "2":
            raise ValueError("A impressão de venda exige homologação.")
        if layout == "a4" and model == "55":
            return bytes(Danfe(xml=raw.decode("utf-8-sig")).output())
        if model == "65" and layout in {"58", "80"}:
            from brazilfiscalreport.danfce import Danfce, DanfceConfig

            receipt = Danfce(xml=raw.decode("utf-8-sig"), config=DanfceConfig(paper_width=int(layout)))
            return bytes(receipt.output())
        raise ValueError("Formato de impressão incompatível com o modelo.")
    if model != "55":
        raise ValueError("A conferência exige NF-e de compra.")
    original = bytes(Danfe(xml=raw.decode("utf-8-sig")).output())
    reader = PdfReader(BytesIO(original))
    if len(reader.pages) > 100:
        raise ValueError("Prévia excessivamente longa.")
    writer = PdfWriter()
    stamps = {}
    for page in reader.pages:
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        if (width, height) not in stamps:
            stamp = FPDF(unit="pt", format=(width, height))
            stamp.add_page()
            stamp.set_font("Helvetica", "B", 14)
            stamp.set_text_color(145, 35, 35)
            text = "CONFERÊNCIA / AUTORIZAÇÃO NÃO CONSULTADA"
            with stamp.rotation(29, width / 2, height / 2):
                stamp.text((width - stamp.get_string_width(text)) / 2, height / 2, text)
            stamps[width, height] = PdfReader(BytesIO(bytes(stamp.output()))).pages[0]
        page.merge_page(stamps[width, height])
        writer.add_page(page)
    writer.add_metadata({"/Title": "Orion | Conferência da NF-e recebida"})
    result = BytesIO()
    writer.write(result)
    if result.tell() > LIMIT:
        raise ValueError("Prévia excessivamente grande.")
    return result.getvalue()


if __name__ == "__main__":
    import resource

    from app.fiscal.xml import LIMIT as XML_LIMIT

    resource.setrlimit(resource.RLIMIT_CPU, (7, 8))
    resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, LIMIT))
    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2, 768 * 1024**2))
    sys.stdout.buffer.write(
        render(sys.stdin.buffer.read(XML_LIMIT + 1), sys.argv[1] if len(sys.argv) == 2 else "conference")
    )
