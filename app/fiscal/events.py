"""Signed cancellation and CC-e packages for authorized MS homologation sales."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from lxml import etree

from app.fiscal import signature, xml
from app.fiscal.authorizer import SOAP, Service
from app.fiscal.certificates import holder
from app.fiscal.domain import access_key
from app.fiscal.sales_xml import NS

CODES = {"cancel": "110111", "correction": "110110"}


def conditions():
    # Return the literal prescribed by the versioned XSD for the correction event.
    with ZipFile(Path(__file__).parent / "resources/schemas.zip") as bundle:
        xsd = etree.fromstring(bundle.read("nfe/leiauteCCe_v1.00.xsd"))
    return xsd.xpath(
        "string(//xs:element[@name='xCondUso']//xs:enumeration[1]/@value)",
        namespaces={"xs": "http://www.w3.org/2001/XMLSchema"},
    )


def within_window(model, kind, authorized_at, when):
    if when.tzinfo is None or when.utcoffset() is None or when < authorized_at:
        raise ValueError("O evento deve ser posterior à autorização.")
    if kind == "cancel" and when - authorized_at > (
        timedelta(hours=24) if model == "55" else timedelta(minutes=30)
    ):
        raise ValueError(
            "O prazo de cancelamento normal do piloto expirou. Revise o procedimento aplicável."
        )


def new_event(proc, kind, seq, reason, when, private_key, certificate):
    sale = xml.parse(proc)
    info = sale.find(NS + "NFe/" + NS + "infNFe")
    proof = sale.find(NS + "protNFe/" + NS + "infProt")
    if sale.tag != NS + "nfeProc" or info is None or proof is None or kind not in CODES:
        raise ValueError(
            "Confira a venda autorizada de homologação e o tipo de evento."
        )
    ide = info.find(NS + "ide")
    issuer = info.findtext(NS + "emit/" + NS + "CNPJ")
    model = ide.findtext(NS + "mod")
    if model not in {"55", "65"} or (kind == "correction" and model != "55"):
        raise ValueError("Este modelo não admite o evento selecionado.")
    xml.validate(model, "received", sale)
    key = access_key(proof.findtext(NS + "chNFe"), model)
    if (
        not key.isdigit()
        or holder(certificate)[:8] != issuer[:8]
        or info.get("Id") != "NFe" + key
        or key[:2] != "50"
        or key[6:20] != issuer
        or proof.findtext(NS + "cStat") not in xml.STATUS_CODES
        or proof.findtext(NS + "tpAmb") != "2"
        or ide.findtext(NS + "tpAmb") != "2"
    ):
        raise ValueError("O vínculo, o titular ou o ambiente da autorização diverge.")
    source = sale.find(NS + "NFe")
    signature.verify(source, info)
    if source.findtext(".//{" + signature.DS + "}DigestValue") != proof.findtext(
        NS + "digVal"
    ):
        raise ValueError("O protocolo diverge da assinatura do documento.")
    within_window(
        model, kind, datetime.fromisoformat(proof.findtext(NS + "dhRecbto")), when
    )
    if (
        not 1 <= seq <= 20
        or (kind == "cancel" and seq != 1)
        or not 15 <= len(reason.strip()) <= (255 if kind == "cancel" else 1000)
    ):
        raise ValueError("Confira a sequência e o texto legal do evento.")
    root = etree.Element(NS + "envEvento", nsmap={None: NS[1:-1]}, versao="1.00")
    identity = "ID" + CODES[kind] + key + f"{seq:02d}"
    batch_id = str(int(sha256(identity.encode()).hexdigest()[:12], 16))
    etree.SubElement(root, NS + "idLote").text = batch_id
    event = etree.SubElement(root, NS + "evento", versao="1.00")
    details = etree.SubElement(event, NS + "infEvento", Id=identity)
    for k, v in (
        ("cOrgao", "50"),
        ("tpAmb", "2"),
        ("CNPJ", issuer),
        ("chNFe", key),
        ("dhEvento", when.isoformat(timespec="seconds")),
        ("tpEvento", CODES[kind]),
        ("nSeqEvento", str(seq)),
        ("verEvento", "1.00"),
    ):
        etree.SubElement(details, NS + k).text = v
    body = etree.SubElement(details, NS + "detEvento", versao="1.00")
    etree.SubElement(body, NS + "descEvento").text = (
        "Cancelamento" if kind == "cancel" else "Carta de Correção"
    )
    if kind == "cancel":
        etree.SubElement(body, NS + "nProt").text = proof.findtext(NS + "nProt")
        etree.SubElement(body, NS + "xJust").text = reason.strip()
    else:
        etree.SubElement(body, NS + "xCorrecao").text = reason.strip()
        etree.SubElement(body, NS + "xCondUso").text = conditions()
    signature.sign(event, details, private_key, certificate)
    xml.validate(model, kind + "_request", root)
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True)


def envelope(model, request):
    name = "NFeRecepcaoEvento4"
    if model not in {"55", "65"}:
        raise ValueError("Modelo indisponível.")
    host = "hom.nfe.sefaz.ms.gov.br" if model == "55" else "hom.nfce.sefaz.ms.gov.br"
    target = Service(
        "https://" + host + "/ws/" + name,
        NS[1:-1] + "/wsdl/" + name,
        "nfeRecepcaoEvento",
        "nfe",
    )
    root = etree.Element(etree.QName(SOAP, "Envelope"), nsmap={None: SOAP})
    msg = etree.SubElement(
        etree.SubElement(root, etree.QName(SOAP, "Body")),
        etree.QName(target.namespace, "nfeDadosMsg"),
        nsmap={None: target.namespace},
    )
    msg.append(xml.parse(request))
    return target, etree.tostring(root, encoding="UTF-8", xml_declaration=True)


@dataclass(frozen=True)
class EventResult:
    status: str
    reason: str
    protocol: str | None
    processed: bytes | None


def interpret(model, kind, request, response):
    target, _ = envelope(model, request)
    batch = xml.parse(request)
    xml.validate(model, kind + "_request", batch)
    original = batch.find(NS + "evento")
    sent = original.find(NS + "infEvento")
    cert = signature.verify(original, sent)
    if (
        holder(cert)[:8] != sent.findtext(NS + "CNPJ")[:8]
        or sent.findtext(NS + "tpAmb") != "2"
    ):
        raise ValueError("Assinatura ou ambiente do evento divergente.")
    packet = xml.parse(response)
    body = packet.find("{" + SOAP + "}Body")
    if (
        packet.tag != "{" + SOAP + "}Envelope"
        or body is None
        or len(body) != 1
        or body[0].tag != "{" + target.namespace + "}nfeResultMsg"
        or len(body[0]) != 1
    ):
        raise ValueError("Retorno de evento fora do contrato.")
    answer = body[0][0]
    xml.validate(model, kind + "_reply", answer)
    if (
        answer.findtext(NS + "tpAmb") != "2"
        or answer.findtext(NS + "cOrgao") != "50"
        or batch.findtext(NS + "idLote") != answer.findtext(NS + "idLote")
    ):
        raise ValueError("Ambiente, órgão ou lote de eventos divergente.")
    status = answer.findtext(NS + "cStat")
    reason = answer.findtext(NS + "xMotivo")
    if status != "128":
        return EventResult(status, reason, None, None)
    returned = answer.findall(NS + "retEvento")
    if len(returned) != 1:
        raise ValueError("A SEFAZ não identificou o evento individual.")
    return confirm(model, kind, original, returned[0])


def confirm(model, kind, original, returned):
    sent = original.find(NS + "infEvento")
    details = returned.find(NS + "infEvento")
    if any(
        details.findtext(NS + k) != sent.findtext(NS + k)
        for k in ("tpAmb", "cOrgao", "chNFe", "tpEvento", "nSeqEvento")
    ):
        raise ValueError("A confirmação não corresponde ao evento original.")
    status = details.findtext(NS + "cStat")
    reason = details.findtext(NS + "xMotivo")
    if status not in ({"135", "155"} if kind == "cancel" else {"135"}):
        return EventResult(status, reason, None, None)
    protocol = details.findtext(NS + "nProt")
    if not protocol:
        raise ValueError("Registro de evento sem protocolo.")
    processed = etree.Element(
        NS + "procEventoNFe", nsmap={None: NS[1:-1]}, versao="1.00"
    )
    processed.extend((original, returned))
    xml.validate(model, kind + "_processed", processed)
    return EventResult(
        status,
        reason,
        protocol,
        etree.tostring(processed, encoding="UTF-8", xml_declaration=True),
    )


def recover(model, kind, request, consultation):
    batch = xml.parse(request)
    xml.validate(model, kind + "_request", batch)
    original = batch.find(NS + "evento")
    sent = original.find(NS + "infEvento")
    cert = signature.verify(original, sent)
    root = xml.parse(consultation)
    xml.validate(model, "response", root)
    if (
        root.findtext(NS + "tpAmb") != "2"
        or root.findtext(NS + "cUF") != "50"
        or root.findtext(NS + "chNFe") != sent.findtext(NS + "chNFe")
    ):
        raise ValueError("A consulta não corresponde ao documento original.")
    for proc in root.findall(NS + "procEventoNFe"):
        event = proc.find(NS + "evento")
        signed = event.find(NS + "infEvento") if event is not None else None
        if signed is None or signed.get("Id") != sent.get("Id"):
            continue
        xml.validate(model, kind + "_processed", proc)
        from cryptography.hazmat.primitives import hashes

        try:
            signer = signature.verify(event, signed)
        except ValueError:
            # Detached SOAP results may inherit unused transport prefixes. Both paths
            # must verify the original signature and match the saved signed digest.
            event = xml.parse(etree.tostring(event))
            etree.cleanup_namespaces(event)
            signer = signature.verify(event, event.find(NS + "infEvento"))
        if cert.fingerprint(hashes.SHA256()) != signer.fingerprint(
            hashes.SHA256()
        ) or original.findtext(
            ".//{" + signature.DS + "}DigestValue"
        ) != event.findtext(".//{" + signature.DS + "}DigestValue"):
            raise ValueError("Outro evento foi registrado com esta sequência.")
        return confirm(model, kind, original, proc.find(NS + "retEvento"))
    return EventResult(
        root.findtext(NS + "cStat"),
        "A consulta ainda não contém o protocolo deste evento.",
        None,
        None,
    )
