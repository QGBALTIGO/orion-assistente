from base64 import b64encode
from datetime import datetime, timedelta, timezone
from threading import Thread
from http.server import BaseHTTPRequestHandler, HTTPServer
import ssl

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from lxml import etree
import pytest

from app.fiscal import authorizer, xml
from fiscal_fixtures import certificate, incoming


def test_open_mdfe_contract_and_invalid_responses():
    from app.fiscal import open_manifests
    from fiscal_fixtures import ISSUER, manifest_inquiry_reply

    request = xml.parse(open_manifests.request(ISSUER))
    assert request.findtext(".//" + open_manifests.NS + "CNPJ") == ISSUER
    assert request.findtext(".//" + open_manifests.NS + "tpAmb") == "2"
    assert len(open_manifests.read(manifest_inquiry_reply(count=2), ISSUER)[1]) == 2
    assert open_manifests.read(manifest_inquiry_reply("112", count=0), ISSUER) == ("112", {})
    assert open_manifests.read(manifest_inquiry_reply("656", count=0), ISSUER) == ("656", {})
    for raw in (manifest_inquiry_reply(environment="1"), manifest_inquiry_reply(count=0),
                manifest_inquiry_reply("112", count=1), manifest_inquiry_reply(issuer="11222333000181")):
        with pytest.raises(ValueError):
            open_manifests.read(raw, ISSUER)


def soap(target, answer):
    root = etree.Element(etree.QName(authorizer.SOAP, "Envelope"), nsmap={"s": authorizer.SOAP})
    body = etree.SubElement(root, etree.QName(authorizer.SOAP, "Body"))
    name = target.method + "Result" if target.prefix == "mdfe" else target.prefix + "ResultMsg"
    wrapper = etree.SubElement(body, etree.QName(target.namespace, name))
    wrapper.append(answer)
    return etree.tostring(root)


def service_status(model):
    target, request = authorizer.envelope(model)
    root = xml.parse(request)
    assert etree.QName(root[0][0]).localname == target.prefix + "DadosMsg"
    family, prefix, version = xml.FAMILIES[model]
    ns = "http://www.portalfiscal.inf.br/" + family
    suffix = "" if family == "nfe" else prefix
    answer = etree.Element(etree.QName(ns, "retConsStatServ" + suffix), nsmap={None: ns}, versao=version)
    for name, text in [
        ("tpAmb", "2"),
        ("verAplic", "TESTE"),
        ("cStat", "107"),
        ("xMotivo", "Simulacao sintética"),
        ("cUF", "43" if model == "58" else "50"),
        ("dhRecbto", "2026-11-29T12:00:00-04:00"),
    ]:
        etree.SubElement(answer, etree.QName(ns, name)).text = text
    return soap(target, answer)


@pytest.mark.parametrize("model", ["55", "65", "57", "58"])
def test_read_only_status_is_never_authorization(model):
    reply = authorizer.interpret(service_status(model), model)
    assert reply.code == "107" and not reply.authorized and reply.protocol is None
    with pytest.raises(ValueError):
        authorizer.interpret(service_status(model).replace(b"<tpAmb>2", b"<tpAmb>1"), model)


def test_lost_response_binds_original_signed_digest():
    key, leaf, _, _ = certificate()
    doc = xml.parse(incoming(key, leaf))
    ns = "{http://www.portalfiscal.inf.br/nfe}"
    proof = doc.find(ns + "protNFe")
    original_key = proof.findtext(ns + "infProt/" + ns + "chNFe")
    original_digest = proof.findtext(ns + "infProt/" + ns + "digVal")
    target, raw = authorizer.envelope("55", original_key)
    assert original_key.encode() in raw
    answer = etree.Element(ns + "retConsSitNFe", nsmap={None: ns[1:-1]}, versao="4.00")
    for name, val in [
        ("tpAmb", "2"),
        ("verAplic", "TESTE"),
        ("cStat", "100"),
        ("xMotivo", "Resposta sintética"),
        ("cUF", "50"),
        ("dhRecbto", "2026-11-29T12:00:00-04:00"),
        ("chNFe", original_key),
    ]:
        etree.SubElement(answer, ns + name).text = val
    answer.append(proof)
    raw_reply = soap(target, answer)
    assert authorizer.interpret(raw_reply, "55", original_key, original_digest).authorized
    with pytest.raises(ValueError, match="digest"):
        authorizer.interpret(raw_reply, "55", original_key, b64encode(b"outro digest").decode())
    with pytest.raises(ValueError, match="chave"):
        authorizer.interpret(raw_reply, "55", original_key.replace("001", "003", 1), original_digest)
    answer.remove(proof)
    with pytest.raises(ValueError, match="sem protocolo"):
        authorizer.interpret(soap(target, answer), "55", original_key, original_digest)


def test_private_mutual_tls_to_synthetic_authorizer(tmp_path, monkeypatch):
    # An actual TLS handshake authenticates the A1 on loopback. Nothing contacts a taxpayer service.
    client_key, client_cert, client_ca, _ = certificate()
    server_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(timezone.utc)
    server_cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(server_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .sign(server_key, hashes.SHA256())
    )
    pem = serialization.Encoding.PEM
    certfile, keyfile = tmp_path / "srv.pem", tmp_path / "srv.key"
    certfile.write_bytes(server_cert.public_bytes(pem))
    keyfile.write_bytes(
        server_key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    response = service_status("55")
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as endpoint:
        server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_context.load_cert_chain(str(certfile), str(keyfile))
        server_context.verify_mode = ssl.CERT_REQUIRED
        server_context.load_verify_locations(cadata=client_ca.public_bytes(pem).decode())
        endpoint.socket = server_context.wrap_socket(endpoint.socket, server_side=True)
        thread = Thread(target=endpoint.serve_forever, daemon=True)
        thread.start()
        try:
            target = authorizer.service("55", False)
            local = authorizer.Service(
                f"https://localhost:{endpoint.server_port}/ws/test",
                target.namespace,
                target.method,
                target.prefix,
            )
            monkeypatch.setattr(authorizer, "service", lambda *args: local)
            tls = authorizer.tls_context(client_key, client_cert, [client_ca])
            tls.load_verify_locations(cadata=server_cert.public_bytes(pem).decode())
            assert authorizer.consult("55", tls).code == "107"
            assert len(received) == 1 and b"consStatServ" in received[0]
        finally:
            endpoint.shutdown()
            thread.join(timeout=3)
