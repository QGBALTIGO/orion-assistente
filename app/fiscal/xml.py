"""Bounded XML parsing and offline validation using a fixed local schema bundle."""

from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from zipfile import ZipFile

from lxml import etree

from app.fiscal.domain import access_key, cnpj

LIMIT = 512 * 1024
FAMILIES = {
    "55": ("nfe", "NFe", "4.00"),
    "65": ("nfe", "NFe", "4.00"),
    "57": ("cte", "CTe", "4.00"),
    "58": ("mdfe", "MDFe", "3.00"),
}
STATUS_CODES = {"100", "150"}


def parse(data: bytes):
    if not 0 < len(data) <= LIMIT:
        raise ValueError("O XML deve ter até 512 KiB.")
    parser = etree.XMLParser(
        resolve_entities=False, load_dtd=False, no_network=True, huge_tree=False, recover=False
    )
    try:
        root = etree.fromstring(data, parser)
    except etree.XMLSyntaxError:
        raise ValueError("XML inválido ou incompleto.") from None
    if root.getroottree().docinfo.doctype:
        raise ValueError("Declarações DTD não são aceitas.")
    return root


class LocalBundle(etree.Resolver):
    def __init__(self, files):
        self.files = files

    def resolve(self, url, public_id, context):
        if url not in self.files:
            raise ValueError("Referência ausente no pacote XSD.")
        return self.resolve_string(self.files[url], context, base_url=url)


@lru_cache(maxsize=18)
def schema(model: str, operation: str):
    family, prefix, version = FAMILIES[model]
    service = "" if family == "nfe" else prefix
    names = {
        "received": "proc" + prefix,
        "batch": "enviNFe",
        "batch_response": "retEnviNFe",
        "document": family,
        "status": "consStatServ" + service,
        "query": "consSit" + prefix,
        "response": "retConsSit" + prefix,
        "service_response": "retConsStatServ" + service,
        "open_manifests": "consMDFeNaoEnc",
        "open_manifest_result": "retConsMDFeNaoEnc",
    }
    event_names = {"cancel_request":"envEventoCancNFe","cancel_reply":"retEnvEventoCancNFe","cancel_processed":"procEventoCancNFe",
                   "correction_request":"envCCe","correction_reply":"retEnvCCe","correction_processed":"procCCeNFe"}
    filename = (event_names[operation]+"_v1.00.xsd" if operation in event_names and family=="nfe"
                else names[operation]+"_v"+version+".xsd")
    with ZipFile(Path(__file__).with_name("resources") / "schemas.zip") as bundle:
        files = {
            name.split("/", 1)[1]: bundle.read(name)
            for name in bundle.namelist()
            if name.startswith(family + "/") and name.endswith(".xsd")
        }
    parser = etree.XMLParser(load_dtd=False, no_network=True, resolve_entities=False)
    parser.resolvers.add(LocalBundle(files))
    return etree.XMLSchema(etree.fromstring(files[filename], parser, base_url=filename))


def validate(model, operation, root):
    try:
        schema(model, operation).assertValid(root)
    except etree.DocumentInvalid as exc:
        line = exc.error_log.last_error
        raise ValueError(
            f"Leiaute incompatível com o XSD de {model} na linha {line.line if line else 1}."
        ) from None


def query_xml(model, environment, key=None):
    if environment not in {"1", "2"}:
        raise ValueError("Ambiente fiscal inválido.")
    family, prefix, version = FAMILIES[model]
    ns = "http://www.portalfiscal.inf.br/" + family
    name = "consSit" + prefix if key else "consStatServ" + ("" if family == "nfe" else prefix)
    root = etree.Element(etree.QName(ns, name), nsmap={None: ns}, versao=version)

    def add(name, value):
        etree.SubElement(root, etree.QName(ns, name)).text = value

    add("tpAmb", environment)
    if not key and family != "mdfe":
        add("cUF", "50")
    add("xServ", "CONSULTAR" if key else "STATUS")
    if key:
        add("ch" + prefix, access_key(key, model))
    validate(model, "query" if key else "status", root)
    return etree.tostring(root, encoding="utf-8", xml_declaration=True)


@dataclass(frozen=True)
class Incoming:
    key: str
    environment: str
    issuer: str
    recipient: str
    protocol: str | None
    digest: str
    data: dict


def read_incoming(data: bytes, expected_recipient: str) -> Incoming:
    root = parse(data)
    ns = "{http://www.portalfiscal.inf.br/nfe}"
    if root.tag != ns + "nfeProc":
        raise ValueError("Envie o XML processado da NF-e de compra (nfeProc).")
    validate("55", "received", root)
    invoice = root.find(ns + "NFe/" + ns + "infNFe")
    from app.fiscal.signature import verify

    verify(invoice.getparent(), invoice)
    ide = invoice.find(ns + "ide")
    if ide.findtext(ns + "mod") != "55":
        raise ValueError("A entrada de fornecedor requer NF-e modelo 55.")
    key = access_key(invoice.attrib["Id"].removeprefix("NFe"), "55")
    if (
        key[0:2] != ide.findtext(ns + "cUF")
        or key[22:25] != ide.findtext(ns + "serie").zfill(3)
        or key[25:34] != ide.findtext(ns + "nNF").zfill(9)
        or key[34] != ide.findtext(ns + "tpEmis")
        or key[35:43] != ide.findtext(ns + "cNF")
        or key[43] != ide.findtext(ns + "cDV")
        or key[2:6] != (ide.findtext(ns + "dhEmi")[2:4] + ide.findtext(ns + "dhEmi")[5:7])
    ):
        raise ValueError("Numeração ou UF divergente da chave de acesso.")
    issuer = cnpj(invoice.findtext(ns + "emit/" + ns + "CNPJ", ""))
    recipient = cnpj(invoice.findtext(ns + "dest/" + ns + "CNPJ", ""))
    if recipient != expected_recipient or issuer != key[6:20]:
        raise ValueError("Confira emitente e destinatário do documento.")
    proof = root.find(ns + "protNFe/" + ns + "infProt")
    environment = ide.findtext(ns + "tpAmb")
    if proof.findtext(ns + "chNFe") != key or proof.findtext(ns + "tpAmb") != environment:
        raise ValueError("Protocolo, chave ou ambiente divergentes.")
    declared_digest = proof.findtext(ns + "digVal")
    signed_digest = invoice.getparent().findtext(".//{http://www.w3.org/2000/09/xmldsig#}DigestValue")
    if declared_digest and not compare_digest(declared_digest, signed_digest):
        raise ValueError("O digest do protocolo diverge do XML assinado.")
    items = []
    for item in invoice.findall(ns + "det"):
        prod = item.find(ns + "prod")
        items.append(
            {
                name: prod.findtext(ns + name)
                for name in ("cProd", "xProd", "NCM", "CFOP", "uCom", "qCom", "vUnCom", "vProd")
            }
        )
    legacy_total = invoice.findtext(ns + "total/" + ns + "ICMSTot/" + ns + "vNF")
    rtc_total = invoice.findtext(ns + "total/" + ns + "vNFTot")
    amount = Decimal(rtc_total if rtc_total is not None else legacy_total)
    details = {
        "supplier": invoice.findtext(ns + "emit/" + ns + "xNome"),
        "items": items,
        "vNF": legacy_total,
        "vNFTot": rtc_total,
        "signed_digest": signed_digest,
        "total_cents": int(amount * 100),
        "issued_at": ide.findtext(ns + "dhEmi"),
        "reported_status": proof.findtext(ns + "cStat"),
        "verification": "unconfirmed",
    }
    return Incoming(
        key,
        environment,
        issuer,
        recipient,
        proof.findtext(ns + "nProt"),
        sha256(data).hexdigest(),
        details,
    )
