"""Verified NF-e/NFC-e homologation packets. All real tax fields require explicit review."""

from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from hmac import compare_digest
from urllib.parse import parse_qs, urlsplit

from lxml import etree

from app.fiscal import signature, xml
from app.fiscal.authorizer import SOAP, Reply, Service
from app.fiscal.certificates import holder
from app.fiscal.domain import access_key

NS = "{http://www.portalfiscal.inf.br/nfe}"


@dataclass(frozen=True)
class Sale:
    key: str
    model: str
    series: int
    number: int
    digest: str
    hash: str


def validate_sale(raw, issuer, model, snapshot, total_cents):
    root = xml.parse(raw)
    xml.validate(model, "document", root)
    info = root.find(NS + "infNFe")
    if root.tag != NS + "NFe" or info is None:
        raise ValueError("Envie somente a NF-e assinada.")
    cert = signature.verify(root, info)
    ide = info.find(NS + "ide")

    def field(name):
        return ide.findtext(NS + name)

    if (
        field("tpAmb") != "2"
        or field("cUF") != "50"
        or field("mod") != model
        or field("tpEmis") != "1"
        or field("tpNF") != "1"
        or field("finNFe") != "1"
    ):
        raise ValueError(
            "O piloto transmite apenas vendas normais de MS em homologação online."
        )
    if (
        info.findtext(NS + "emit/" + NS + "CNPJ") != issuer
        or holder(cert)[:8] != issuer[:8]
    ):
        raise ValueError("Emitente ou titular do certificado divergente.")
    key = access_key(info.get("Id", "").removeprefix("NFe"), model)
    date = field("dhEmi")
    series, number = int(field("serie")), int(field("nNF"))
    if key != "50" + date[2:4] + date[
        5:7
    ] + issuer + model + f"{series:03d}{number:09d}" + field("tpEmis") + field(
        "cNF"
    ) + field("cDV"):
        raise ValueError("A chave não corresponde à identificação da venda.")
    if (
        model == "55"
        and info.findtext(NS + "dest/" + NS + "xNome")
        != "NF-E EMITIDA EM AMBIENTE DE HOMOLOGACAO - SEM VALOR FISCAL"
    ):
        raise ValueError("Use a identificação de destinatário de homologação.")
    total = info.find(NS + "total")
    amount = total.findtext(NS + "vNFTot")
    amount = (
        amount if amount is not None else total.findtext(NS + "ICMSTot/" + NS + "vNF")
    )
    if Decimal(amount) * 100 != total_cents:
        raise ValueError("Valor da venda divergente do pedido.")
    lines = info.findall(NS + "det")
    items = snapshot["items"]
    if len(lines) != len(items):
        raise ValueError("Conferência de itens incompleta.")
    for line, item in zip(lines, items, strict=True):
        prod = line.find(NS + "prod")
        profile = item.get("fiscal_profile") or {}
        classification = profile.get("classification") or {}
        for configured, tag in (
            ("anp", "comb/cProdANP"),
            ("cest", "CEST"),
            ("gtin", "cEAN"),
            ("tax_unit", "uTrib"),
        ):
            expected = classification.get(configured)
            actual = prod.findtext("/".join(NS + x for x in tag.split("/")), "")
            if expected and actual.upper() != expected.upper():
                raise ValueError(
                    "Classificação fiscal da variação diverge do XML revisado."
                )
        origin = classification.get("origin")
        if (
            origin is not None
            and line.findtext(".//" + NS + "ICMS//" + NS + "orig") != origin
        ):
            raise ValueError("Origem da mercadoria divergente do perfil fiscal.")
        if (
            prod.findtext(NS + "cProd") != str(item["variant_id"])
            or not classification
            or prod.findtext(NS + "NCM") != classification.get("ncm")
            or prod.findtext(NS + "uCom", "").upper()
            != classification.get("unit", "").upper()
            or Decimal(prod.findtext(NS + "qCom")) != item["quantity"]
            or Decimal(prod.findtext(NS + "vUnCom")) * 100 != item["unit_price_cents"]
        ):
            raise ValueError(
                "Código, classificação, unidade, quantidade ou preço diverge do rascunho."
            )
    if model == "65":
        qr = urlsplit(root.findtext(NS + "infNFeSupl/" + NS + "qrCode", ""))
        if (
            qr.scheme not in {"https", "http"}
            or qr.netloc != "www.dfe.ms.gov.br"
            or qr.path.lower() != "/nfce/qrcode"
            or qr.fragment
            or parse_qs(qr.query) != {"p": [key + "|3|2"]}
            or root.findtext(NS + "infNFeSupl/" + NS + "urlChave", "")
            .removeprefix("https://")
            .removeprefix("http://")
            .rstrip("/")
            != "www.dfe.ms.gov.br/nfce/consulta"
        ):
            raise ValueError(
                "O QR Code online v3 de homologação não confere com esta NFC-e."
            )
    digest = root.findtext(
        "{"
        + signature.DS
        + "}Signature/{"
        + signature.DS
        + "}SignedInfo/{"
        + signature.DS
        + "}Reference/{"
        + signature.DS
        + "}DigestValue"
    )
    return Sale(key, model, series, number, digest, sha256(raw).hexdigest())


def batch(model, raw):
    name = "NFeAutorizacao4"
    host = "hom.nfe.sefaz.ms.gov.br" if model == "55" else "hom.nfce.sefaz.ms.gov.br"
    target = Service(
        "https://" + host + "/ws/" + name,
        NS[1:-1] + "/wsdl/" + name,
        "nfeAutorizacaoLote",
        "nfe",
    )
    root = etree.Element(NS + "enviNFe", nsmap={None: NS[1:-1]}, versao="4.00")
    # A stable ID per signed packet avoids changing the lot after response loss.
    etree.SubElement(root, NS + "idLote").text = str(
        int(sha256(raw).hexdigest()[:12], 16)
    )
    etree.SubElement(root, NS + "indSinc").text = "1"
    root.append(xml.parse(raw))
    xml.validate(model, "batch", root)
    doc = etree.Element(etree.QName(SOAP, "Envelope"), nsmap={None: SOAP})
    body = etree.SubElement(doc, etree.QName(SOAP, "Body"))
    msg = etree.SubElement(
        body,
        etree.QName(target.namespace, "nfeDadosMsg"),
        nsmap={None: target.namespace},
    )
    msg.append(root)
    return target, etree.tostring(doc, encoding="utf-8", xml_declaration=True)


def batch_response(data, target, sale):
    doc = xml.parse(data)
    body = doc.find("{%s}Body" % SOAP)
    if (
        doc.tag != "{%s}Envelope" % SOAP
        or body is None
        or len(body) != 1
        or len(body[0]) != 1
        or body[0].tag != "{%s}nfeResultMsg" % target.namespace
    ):
        raise ValueError("Resposta de autorização fora do contrato.")
    answer = body[0][0]
    xml.validate(sale.model, "batch_response", answer)
    if answer.findtext(NS + "tpAmb") != "2" or answer.findtext(NS + "cUF") != "50":
        raise ValueError("Retorno de outra UF ou ambiente.")
    code = answer.findtext(NS + "cStat")
    reason = answer.findtext(NS + "xMotivo")
    protocol = None
    authorized = False
    if code == "104":
        proof = answer.find(NS + "protNFe/" + NS + "infProt")
        if (
            proof is None
            or proof.findtext(NS + "chNFe") != sale.key
            or proof.findtext(NS + "tpAmb") != "2"
        ):
            raise ValueError("Lote sem protocolo compatível com o documento enviado.")
        code = proof.findtext(NS + "cStat")
        reason = proof.findtext(NS + "xMotivo")
        protocol = proof.findtext(NS + "nProt")
        if code in xml.STATUS_CODES:
            if not protocol or not compare_digest(
                proof.findtext(NS + "digVal", ""), sale.digest
            ):
                raise ValueError("Autorização não corresponde ao XML assinado.")
            authorized = True
    return Reply(
        code, reason, protocol, etree.tostring(answer, encoding="utf-8"), authorized
    )


def sign_reviewed(raw, private_key, cert, issuer, model, snapshot, total):
    """Sign only a reviewed MS sale for this issuer. Reject all other roots and purposes."""
    source = xml.parse(raw)
    if source.tag != NS + "NFe" or len(source.findall(NS + "infNFe")) != 1:
        raise ValueError("Somente uma venda fiscal pode ser assinada.")
    info = source.find(NS + "infNFe")
    if source.find("{" + signature.DS + "}Signature") is not None:
        validate_sale(raw, issuer, model, snapshot, total)
        return raw
    ide = info.find(NS + "ide")
    if (
        ide is None
        or info.findtext(NS + "emit/" + NS + "CNPJ") != issuer
        or holder(cert)[:8] != issuer[:8]
        or any(
            ide.findtext(NS + k) != v
            for k, v in {
                "tpAmb": "2",
                "cUF": "50",
                "finNFe": "1",
                "tpNF": "1",
                "tpEmis": "1",
                "mod": model,
            }.items()
        )
    ):
        raise ValueError("Operação não admitida para assinatura de homologação.")
    if model == "65" and source.find(NS + "infNFeSupl") is None:
        key = access_key(info.get("Id", "").removeprefix("NFe"), model)
        supl = etree.SubElement(source, NS + "infNFeSupl")
        etree.SubElement(supl, NS + "qrCode").text = (
            "http://www.dfe.ms.gov.br/nfce/qrcode?p=" + key + "|3|2"
        )
        etree.SubElement(supl, NS + "urlChave").text = "www.dfe.ms.gov.br/nfce/consulta"
    from app.fiscal.technical_contact import identify

    identify(info, fill=True)
    signature.sign(source, info, private_key, cert)
    result = etree.tostring(source, encoding="UTF-8", xml_declaration=True)
    validate_sale(result, issuer, model, snapshot, total)
    return result


def processed(raw, proof_bytes, model, key, digest, protocol):
    """Assemble nfeProc without trusting a protocol uploaded by an operator."""
    document = xml.parse(raw)
    info = document.find(NS + "infNFe")
    signature.verify(document, info)
    if (
        info.get("Id") != "NFe" + key
        or info.findtext(NS + "ide/" + NS + "tpAmb") != "2"
    ):
        raise ValueError("O XML assinado diverge do documento.")
    reply = xml.parse(proof_bytes)
    op = {"retConsSitNFe": "response", "retEnviNFe": "batch_response"}.get(
        etree.QName(reply).localname
    )
    if not op:
        raise ValueError("Resposta fiscal desconhecida.")
    xml.validate(model, op, reply)
    expected_status = {"104"} if op == "batch_response" else xml.STATUS_CODES
    signed_digest = document.findtext(
        ".//{" + signature.DS + "}Reference/{" + signature.DS + "}DigestValue", ""
    )
    if (
        reply.findtext(NS + "cStat") not in expected_status
        or reply.findtext(NS + "cUF") != "50"
        or reply.findtext(NS + "chNFe", key) != key
        or not compare_digest(digest, signed_digest)
    ):
        raise ValueError("A situação fiscal ou o digest original diverge do protocolo.")
    proof = reply.find(NS + "protNFe")
    details = proof.find(NS + "infProt") if proof is not None else None
    if (
        details is None
        or reply.findtext(NS + "tpAmb") != "2"
        or details.findtext(NS + "tpAmb") != "2"
    ):
        raise ValueError("Protocolo de outro ambiente.")
    if (
        details.findtext(NS + "chNFe") != key
        or details.findtext(NS + "nProt") != protocol
        or details.findtext(NS + "cStat") not in xml.STATUS_CODES
        or not compare_digest(details.findtext(NS + "digVal", ""), digest)
    ):
        raise ValueError("Protocolo oficial divergente do XML original.")
    root = etree.Element(NS + "nfeProc", nsmap={None: NS[1:-1]}, versao="4.00")
    root.extend((document, proof))
    xml.validate(model, "received", root)
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True)
