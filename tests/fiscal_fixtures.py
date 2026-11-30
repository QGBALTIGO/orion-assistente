"""Synthetic test-only NF-e and A1, with no government communication."""

from datetime import datetime, timedelta, timezone
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from lxml import etree

from app.fiscal.certificates import OID_CNPJ
from app.fiscal.domain import check_digit
from app.fiscal.signature import sign

BUYER = "12ABC34501DE35"
ISSUER = "12345678000195"


def manifest_inquiry_reply(code="111", issuer=ISSUER, environment="2", count=1):
    from lxml import etree
    from app.fiscal import authorizer, open_manifests
    from app.fiscal.domain import check_digit

    ns = open_manifests.NS
    payload = etree.Element(ns + "retConsMDFeNaoEnc", nsmap={None: ns[1:-1]}, versao="3.00")
    for name, value in (("tpAmb", environment), ("verAplic", "TESTE"), ("cStat", code),
                        ("xMotivo", "Resposta de teste controlado"), ("cUF", "43")):
        etree.SubElement(payload, ns + name).text = value
    for number in range(1, count + 1):
        base = f"502611{issuer}580010000000011{number:08d}"
        item = etree.SubElement(payload, ns + "infMDFe")
        etree.SubElement(item, ns + "chMDFe").text = base + check_digit(base)
        etree.SubElement(item, ns + "nProt").text = "143000000000001"
    envelope = etree.Element(etree.QName(authorizer.SOAP, "Envelope"))
    body = etree.SubElement(envelope, etree.QName(authorizer.SOAP, "Body"))
    etree.SubElement(body, etree.QName(open_manifests.SERVICE.namespace, "mdfeConsNaoEncResult")).append(payload)
    return etree.tostring(envelope)


def certificate(holder=ISSUER, expired=False):
    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "CA local de teste Orion")]
    )

    def base(name, issuer, public):
        return (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(issuer)
            .public_key(public)
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=4))
        )

    ca = (
        base(ca_name, ca_name, ca_key.public_key())
        .not_valid_after(now + timedelta(days=100))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    dn = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "Emitente sintético Orion")]
    )
    leaf = (
        base(dn, ca.subject, key.public_key())
        .not_valid_after(now + timedelta(days=-1 if expired else 30))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(True, True, False, False, False, False, False, None, None),
            critical=True,
        )
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.OtherName(OID_CNPJ, b"\x04\x0e" + holder.encode())]
            ),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    pfx = pkcs12.serialize_key_and_certificates(
        None,
        key,
        leaf,
        [ca],
        serialization.BestAvailableEncryption(b"fixture-password"),
    )
    return key, leaf, ca, pfx


def incoming(key, certificate, recipient=BUYER, environment="2"):
    body = "502611" + ISSUER + "55" + "001" + "000000001" + "1" + "12345678"
    access = body + check_digit(body)
    ns = "http://www.portalfiscal.inf.br/nfe"
    root = etree.Element("{%s}nfeProc" % ns, nsmap={None: ns}, versao="4.00")

    def group(parent, name, values=(), **attrs):
        node = etree.SubElement(parent, "{%s}%s" % (ns, name), **attrs)
        for k, v in values:
            etree.SubElement(node, "{%s}%s" % (ns, k)).text = v
        return node

    nfe = group(root, "NFe")
    info = group(nfe, "infNFe", Id="NFe" + access, versao="4.00")
    group(
        info,
        "ide",
        [
            ("cUF", "50"),
            ("cNF", "12345678"),
            ("natOp", "OPERACAO SINTETICA"),
            ("mod", "55"),
            ("serie", "1"),
            ("nNF", "1"),
            ("dhEmi", "2026-11-29T10:00:00-04:00"),
            ("tpNF", "1"),
            ("idDest", "1"),
            ("cMunFG", "5002704"),
            ("tpImp", "1"),
            ("tpEmis", "1"),
            ("cDV", access[-1]),
            ("tpAmb", environment),
            ("finNFe", "1"),
            ("indFinal", "1"),
            ("indPres", "1"),
            ("procEmi", "0"),
            ("verProc", "TESTE"),
        ],
    )
    address = [
        ("xLgr", "Rua de homologacao"),
        ("nro", "1"),
        ("xBairro", "Centro"),
        ("cMun", "5002704"),
        ("xMun", "Campo Grande"),
        ("UF", "MS"),
    ]
    emit = group(info, "emit", [("CNPJ", ISSUER), ("xNome", "EMITENTE SINTETICO")])
    group(emit, "enderEmit", address + [("CEP", "79000000")])
    group(emit, "IE").text = "000000000"
    group(emit, "CRT").text = "1"
    dest = group(
        info,
        "dest",
        [
            ("CNPJ", recipient),
            ("xNome", "NF-E EMITIDA EM AMBIENTE DE HOMOLOGACAO - SEM VALOR FISCAL"),
        ],
    )
    group(dest, "enderDest", address)
    group(dest, "indIEDest").text = "9"
    item = group(info, "det", nItem="1")
    group(
        item,
        "prod",
        [
            ("cProd", "TESTE"),
            ("cEAN", "SEM GTIN"),
            ("xProd", "ITEM SINTETICO"),
            ("NCM", "00000000"),
            ("CFOP", "5102"),
            ("uCom", "UN"),
            ("qCom", "1.0000"),
            ("vUnCom", "1.0000000000"),
            ("vProd", "1.00"),
            ("cEANTrib", "SEM GTIN"),
            ("uTrib", "UN"),
            ("qTrib", "1.0000"),
            ("vUnTrib", "1.0000000000"),
            ("indTot", "1"),
        ],
    )
    tax = group(item, "imposto")
    group(group(tax, "ICMS"), "ICMSSN102", [("orig", "0"), ("CSOSN", "102")])
    totals = [
        "vBC",
        "vICMS",
        "vICMSDeson",
        "vFCP",
        "vBCST",
        "vST",
        "vFCPST",
        "vFCPSTRet",
        "vProd",
        "vFrete",
        "vSeg",
        "vDesc",
        "vII",
        "vIPI",
        "vIPIDevol",
        "vPIS",
        "vCOFINS",
        "vOutro",
        "vNF",
    ]
    group(
        group(info, "total"),
        "ICMSTot",
        [(i, "1.00" if i in {"vProd", "vNF"} else "0.00") for i in totals],
    )
    group(info, "transp", [("modFrete", "9")])
    group(group(info, "pag"), "detPag", [("tPag", "01"), ("vPag", "1.00")])
    sign(nfe, info, key, certificate)
    proof = group(root, "protNFe", versao="4.00")
    digest = nfe.findtext(".//{http://www.w3.org/2000/09/xmldsig#}DigestValue")
    group(
        proof,
        "infProt",
        [
            ("tpAmb", environment),
            ("verAplic", "TESTE"),
            ("chNFe", access),
            ("dhRecbto", "2026-11-29T10:01:00-04:00"),
            ("nProt", "150000000000001"),
            ("digVal", digest),
            ("cStat", "100"),
            ("xMotivo", "Exemplo sintetico"),
        ],
    )
    return etree.tostring(root, encoding="utf-8", xml_declaration=True)


def signed_sale(key, cert, variant_id, model="55", series=1, number=1, unit_cents=100):
    """Local homologation packets, detached from any supplier or official service."""
    from copy import deepcopy

    ns = "{http://www.portalfiscal.inf.br/nfe}"
    incoming_root = etree.fromstring(incoming(key, cert))
    root = deepcopy(incoming_root.find(ns + "NFe"))
    root.remove(root.find("{http://www.w3.org/2000/09/xmldsig#}Signature"))
    info = root.find(ns + "infNFe")
    ide = info.find(ns + "ide")
    body = "502611" + ISSUER + model + f"{series:03d}{number:09d}" + "1" + "12345678"
    access = body + check_digit(body)
    info.set("Id", "NFe" + access)
    for label, value in (
        ("mod", model),
        ("serie", str(series)),
        ("nNF", str(number)),
        ("cDV", access[-1]),
        ("tpImp", "4" if model == "65" else "1"),
    ):
        ide.find(ns + label).text = value
    prod = info.find(ns + "det/" + ns + "prod")
    prod.find(ns + "cProd").text = str(variant_id)
    from decimal import Decimal

    val = f"{Decimal(unit_cents) / 100:.2f}"
    for label in ("vUnCom", "vProd", "vUnTrib"):
        prod.find(ns + label).text = val
    for label in ("vProd", "vNF"):
        info.find(ns + "total/" + ns + "ICMSTot/" + ns + label).text = val
    info.find(ns + "pag/" + ns + "detPag/" + ns + "vPag").text = val
    if model == "65":
        supl = etree.SubElement(root, ns + "infNFeSupl")
        etree.SubElement(supl, ns + "qrCode").text = (
            "http://www.dfe.ms.gov.br/nfce/qrcode?p=" + access + "|3|2"
        )
        etree.SubElement(supl, ns + "urlChave").text = "www.dfe.ms.gov.br/nfce/consulta"
    sign(root, info, key, cert)
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True)


def event_reply(model, kind, packet, status="135", other_key=None):
    from app.fiscal import events, xml

    ns = events.NS
    root = xml.parse(packet)
    original = root.find(ns + "evento/" + ns + "infEvento")
    answer = etree.Element(ns + "retEnvEvento", nsmap={None: ns[1:-1]}, versao="1.00")

    def fields(parent, pairs):
        for k, v in pairs:
            etree.SubElement(parent, ns + k).text = v

    fields(
        answer,
        [
            ("idLote", root.findtext(ns + "idLote")),
            ("tpAmb", "2"),
            ("verAplic", "ORION-TESTE"),
            ("cOrgao", "50"),
            ("cStat", "128"),
            ("xMotivo", "Lote processado em ensaio"),
        ],
    )
    record = etree.SubElement(
        etree.SubElement(answer, ns + "retEvento", versao="1.00"), ns + "infEvento"
    )
    fields(
        record,
        [
            ("tpAmb", "2"),
            ("verAplic", "ORION-TESTE"),
            ("cOrgao", "50"),
            ("cStat", status),
            ("xMotivo", "Resultado de ensaio fiscal"),
            ("chNFe", other_key or original.findtext(ns + "chNFe")),
            ("tpEvento", events.CODES[kind]),
            ("nSeqEvento", original.findtext(ns + "nSeqEvento")),
            ("dhRegEvento", "2026-11-29T14:12:00-04:00"),
            ("nProt", "150000000000002"),
        ],
    )
    target, _ = events.envelope(model, packet)
    from app.fiscal.authorizer import SOAP

    doc = etree.Element(etree.QName(SOAP, "Envelope"))
    msg = etree.SubElement(
        etree.SubElement(doc, etree.QName(SOAP, "Body")),
        etree.QName(target.namespace, "nfeResultMsg"),
    )
    msg.append(answer)
    return etree.tostring(doc)


def synthetic_technical_contact(monkeypatch):
    import json

    monkeypatch.setenv(
        "ORION_FISCAL_TECHNICAL_CONTACT_MS",
        json.dumps(
            {
                "cnpj": ISSUER,
                "contact": "Responsável fictício",
                "email": "orion@example.test",
                "phone": "67000000000",
            }
        ),
    )


def add_technical_contact(raw, key, cert):
    from app.fiscal import signature, xml
    from app.fiscal.technical_contact import identify, NS

    root = xml.parse(raw)
    root.remove(root.find("{" + signature.DS + "}Signature"))
    info = root.find(NS + "infNFe")
    identify(info, fill=True)
    signature.sign(root, info, key, cert)
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True)
