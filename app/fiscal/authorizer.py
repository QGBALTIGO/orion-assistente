"""Read-only MS homologation transport. No URL, SOAP action or operation comes from the customer."""

import os
import ssl
from contextlib import ExitStack
from dataclasses import dataclass
from hmac import compare_digest

import httpx
from cryptography.hazmat.primitives import serialization
from lxml import etree

from app.fiscal import xml

SOAP = "http://www.w3.org/2003/05/soap-envelope"


@dataclass(frozen=True)
class Service:
    url: str
    namespace: str
    method: str
    prefix: str


def service(model: str, by_key: bool) -> Service:
    family, _, _ = xml.FAMILIES[model]
    if model in {"55", "65"}:
        host = "hom.nfe.sefaz.ms.gov.br" if model == "55" else "hom.nfce.sefaz.ms.gov.br"
        name, method = (
            ("NFeConsultaProtocolo4", "nfeConsultaNF")
            if by_key
            else ("NFeStatusServico4", "nfeStatusServicoNF")
        )
        url = f"https://{host}/ws/{name}"
    elif model == "57":
        name, method = (
            ("CTeConsultaV4", "cteConsultaCT")
            if by_key
            else ("CTeStatusServicoV4", "cteStatusServicoCT")
        )
        url = f"https://homologacao.cte.ms.gov.br/ws/{name}"
    else:
        name, method = (
            ("MDFeConsulta", "mdfeConsultaMDF")
            if by_key
            else ("MDFeStatusServico", "mdfeStatusServicoMDF")
        )
        url = f"https://mdfe-homologacao.svrs.rs.gov.br/ws/{name}/{name}.asmx"
    return Service(url, f"http://www.portalfiscal.inf.br/{family}/wsdl/{name}", method, family)


def envelope(model, key=None):
    target = service(model, bool(key))
    return target, soap_message(target, xml.parse(xml.query_xml(model, "2", key)))


def soap_message(target, payload):
    envelope = etree.Element(etree.QName(SOAP, "Envelope"), nsmap={"soap12": SOAP})
    body = etree.SubElement(envelope, etree.QName(SOAP, "Body"))
    message = etree.SubElement(
        body, etree.QName(target.namespace, target.prefix + "DadosMsg"), nsmap={None: target.namespace}
    )
    message.append(payload)
    return etree.tostring(envelope, encoding="utf-8", xml_declaration=True)


@dataclass(frozen=True)
class Reply:
    code: str
    reason: str
    protocol: str | None
    proof: bytes
    authorized: bool


def response_body(raw, target):
    doc = xml.parse(raw)
    body = doc.find("{%s}Body" % SOAP)
    if doc.tag != "{%s}Envelope" % SOAP or body is None or len(body) != 1:
        raise ValueError("Envelope SOAP incompatível.")
    wrapper = body[0]
    if wrapper.tag == "{%s}Fault" % SOAP:
        raise ValueError("O autorizador retornou uma falha SOAP.")
    qualified = "{" + target.namespace + "}"
    if wrapper.tag == qualified + target.method + "Response" and len(wrapper) == 1:
        wrapper = wrapper[0]
    if (
        wrapper.tag
        not in {qualified + target.prefix + "ResultMsg", qualified + target.method + "Result"}
        or len(wrapper) != 1
    ):
        raise ValueError("Resposta fora do contrato do serviço.")
    return wrapper[0]


def interpret(raw, model, key=None, expected_digest=None):
    target = service(model, bool(key))
    answer = response_body(raw, target)
    xml.validate(model, "response" if key else "service_response", answer)
    family, prefix, _ = xml.FAMILIES[model]
    ns = "{http://www.portalfiscal.inf.br/" + family + "}"
    allowed_uf = {"43", "50"} if model == "58" else {"50"}
    if answer.findtext(ns + "tpAmb") != "2" or answer.findtext(ns + "cUF") not in allowed_uf:
        raise ValueError("Ambiente ou UF da resposta divergente.")
    code = answer.findtext(ns + "cStat")
    reason = answer.findtext(ns + "xMotivo")
    proof = answer.find(ns + "prot" + prefix + "/" + ns + "infProt")
    if key and answer.findtext(ns + "ch" + prefix, key) != key:
        raise ValueError("A chave consultada diverge da resposta.")
    accepted = False
    protocol = None
    if proof is not None:
        if not key or proof.findtext(ns + "ch" + prefix) != key or proof.findtext(ns + "tpAmb") != "2":
            raise ValueError("Protocolo de outro documento ou ambiente.")
        protocol = proof.findtext(ns + "nProt")
        if code in xml.STATUS_CODES:
            official = proof.findtext(ns + "digVal") or ""
            if not expected_digest or not official or not compare_digest(official, expected_digest):
                raise ValueError("O digest do documento diverge do protocolo.")
            if proof.findtext(ns + "cStat") not in xml.STATUS_CODES or not protocol:
                raise ValueError("Protocolo incompleto.")
            accepted = True
    elif key and code in xml.STATUS_CODES:
        raise ValueError("Autorização sem protocolo.")
    return Reply(code, reason, protocol, etree.tostring(answer, encoding="utf-8"), accepted)


def tls_context(key, certificate, chain):
    """OpenSSL loads private material from anonymous RAM-backed descriptors on Linux."""
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    with ExitStack() as stack:

        def material(data):
            fd = os.memfd_create("orion-fiscal-a1", flags=os.MFD_CLOEXEC)
            stream = stack.enter_context(os.fdopen(fd, "wb"))
            stream.write(data)
            stream.flush()
            return "/proc/self/fd/" + str(fd)

        certificate_path = material(
            b"".join(c.public_bytes(serialization.Encoding.PEM) for c in [certificate, *chain])
        )
        key_path = material(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        context.load_cert_chain(certificate_path, key_path)
    return context


def consult(model, context, *, key=None, expected_digest=None):
    if key and not key.startswith("50"):
        raise ValueError("O piloto consulta documentos de MS.")
    if key and not expected_digest:
        raise ValueError("Informe o digest do XML original para conciliar a chave.")
    target, data = envelope(model, key)
    return interpret(exchange(target, data, context), model, key, expected_digest)


def exchange(target, data, context):
    headers = {
        "Content-Type": f'application/soap+xml; charset=utf-8; action="{target.namespace}/{target.method}"',
        "Accept-Encoding": "identity",
    }
    # A single read request. No redirects, environment proxies or implicit retries.
    try:
        with httpx.Client(
            verify=context, follow_redirects=False, trust_env=False, timeout=httpx.Timeout(12, connect=5)
        ) as client:
            with client.stream("POST", target.url, content=data, headers=headers) as response:
                response.raise_for_status()
                if response.headers.get("content-encoding", "identity") != "identity":
                    raise ValueError("Codificação de transporte não prevista.")
                answer = bytearray()
                for chunk in response.iter_raw():
                    if len(answer) + len(chunk) > xml.LIMIT:
                        raise ValueError("Resposta do autorizador excede o limite.")
                    answer.extend(chunk)
    except httpx.HTTPError:
        raise ConnectionError("Consulta não confirmada. Preserve a chave original.") from None
    return bytes(answer)
