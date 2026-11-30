"""Enveloped XMLDSig for DF-e. Verification authenticates bytes, not SEFAZ authorization."""

from base64 import b64decode, b64encode
from hmac import compare_digest

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from lxml import etree


DS = "http://www.w3.org/2000/09/xmldsig#"
C14N = "http://www.w3.org/TR/2001/REC-xml-c14n-20010315"
ENV = DS + "enveloped-signature"
ALG = {
    DS + "rsa-sha1": (DS + "sha1", hashes.SHA1),
    "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256": (
        "http://www.w3.org/2001/04/xmlenc#sha256",
        hashes.SHA256,
    ),
}


def canonical(node):
    return etree.tostring(node, method="c14n", exclusive=False, with_comments=False)


def digest(node, algorithm):
    hasher = hashes.Hash(algorithm)
    hasher.update(canonical(node))
    return hasher.finalize()


def sign(container, info, key, cert, algorithm=DS + "rsa-sha1"):
    if (
        info.getparent() is not container
        or not info.get("Id")
        or container.find("{%s}Signature" % DS) is not None
    ):
        raise ValueError("Identificação fiscal inválida para assinatura.")
    digest_uri, hash_class = ALG[algorithm]

    def child(parent, name, **attrs):
        return etree.SubElement(parent, etree.QName(DS, name), **attrs)

    sig = etree.SubElement(container, etree.QName(DS, "Signature"), nsmap={None: DS})
    signed = child(sig, "SignedInfo")
    child(signed, "CanonicalizationMethod", Algorithm=C14N)
    child(signed, "SignatureMethod", Algorithm=algorithm)
    ref = child(signed, "Reference", URI="#" + info.get("Id"))
    transforms = child(ref, "Transforms")
    for uri in (ENV, C14N):
        child(transforms, "Transform", Algorithm=uri)
    child(ref, "DigestMethod", Algorithm=digest_uri)
    child(ref, "DigestValue").text = b64encode(digest(info, hash_class())).decode()
    child(sig, "SignatureValue").text = b64encode(
        key.sign(canonical(signed), padding.PKCS1v15(), hash_class())
    ).decode()
    child(child(child(sig, "KeyInfo"), "X509Data"), "X509Certificate").text = b64encode(
        cert.public_bytes(serialization.Encoding.DER)
    ).decode()


def verify(container, info):
    ns = "{" + DS + "}"

    def one(node, name):
        values = node.findall(ns + name)
        if len(values) != 1:
            raise ValueError
        return values[0]

    def decoded(node):
        return b64decode("".join((node.text or "").split()), validate=True)

    try:
        sig = one(container, "Signature")
        signed = one(sig, "SignedInfo")
        ref = one(signed, "Reference")
        if (
            info.getparent() is not container
            or not info.get("Id")
            or ref.get("URI") != "#" + info.get("Id")
            or one(signed, "CanonicalizationMethod").get("Algorithm") != C14N
        ):
            raise ValueError
        digest_uri, hash_class = ALG[one(signed, "SignatureMethod").attrib["Algorithm"]]
        transforms = one(ref, "Transforms")
        if [v.get("Algorithm") for v in transforms] != [ENV, C14N] or one(ref, "DigestMethod").get(
            "Algorithm"
        ) != digest_uri:
            raise ValueError
        if not compare_digest(decoded(one(ref, "DigestValue")), digest(info, hash_class())):
            raise ValueError
        cert = x509.load_der_x509_certificate(
            decoded(one(one(one(sig, "KeyInfo"), "X509Data"), "X509Certificate"))
        )
        public = cert.public_key()
        if not isinstance(public, rsa.RSAPublicKey):
            raise ValueError
        public.verify(
            decoded(one(sig, "SignatureValue")), canonical(signed), padding.PKCS1v15(), hash_class()
        )
        return cert
    except (InvalidSignature, KeyError, ValueError, TypeError):
        raise ValueError("Assinatura XML divergente ou não suportada.") from None
