"""A1 inspection and authenticated encryption. Only the fiscal caller unwraps private material."""

import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import ObjectIdentifier

from app.fiscal.domain import cnpj


OID_CNPJ = ObjectIdentifier("2.16.76.1.3.3")


def holder(cert):
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        values = [v.value for v in san.get_values_for_type(x509.OtherName) if v.type_id == OID_CNPJ]
        if (
            len(values) != 1
            or len(values[0]) != 16
            or values[0][0] not in {4, 12, 19, 22}
            or values[0][1] != 14
        ):
            raise ValueError
        return cnpj(values[0][2:].decode("ascii"))
    except (x509.ExtensionNotFound, ValueError, UnicodeError):
        raise ValueError("O certificado não identifica o CNPJ do titular no padrão ICP-Brasil.") from None


def keyring():
    try:
        keys = {
            k: base64.b64decode(v, validate=True)
            for k, v in json.loads(os.environ["ORION_FISCAL_KEYRING"]).items()
        }
        active = os.environ["ORION_FISCAL_ACTIVE_KEY"]
        if active not in keys or any(len(v) != 32 for v in keys.values()):
            raise ValueError
        return active, keys
    except (KeyError, ValueError, TypeError, AttributeError):
        raise RuntimeError("Proteção de certificados ainda não configurada.") from None


def vault_ready():
    try:
        keyring()
        return Path(os.environ["ORION_FISCAL_CA_FILE"]).is_file()
    except (KeyError, RuntimeError):
        return False


def verify_chain(leaf, chain, ca_file, crl_file=None):
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "leaf.pem").write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
        command = ["openssl", "verify", "-no-CApath", "-no-CAstore", "-CAfile", str(ca_file)]
        if chain:
            (base / "chain.pem").write_bytes(
                b"".join(c.public_bytes(serialization.Encoding.PEM) for c in chain)
            )
            command.extend(["-untrusted", str(base / "chain.pem")])
        if crl_file:
            command.extend(["-crl_check_all", "-CRLfile", str(crl_file)])
        try:
            out = subprocess.run(
                command + [str(base / "leaf.pem")], capture_output=True, timeout=5, check=False
            )
        except (OSError, subprocess.TimeoutExpired):
            raise RuntimeError("Validação da cadeia temporariamente indisponível.") from None
        if out.returncode:
            raise ValueError("A cadeia ou a lista de revogação não validou o certificado.")


def binding(tenant, establishment, fingerprint):
    return f"orion/fiscal/a1/v1/{tenant}/{establishment}/{fingerprint}".encode("ascii")


def cipher(key, scope):
    secret = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=scope).derive(key)
    return AESGCM(secret)


def inspect_a1(data, password, expected_cnpj):
    if not 0 < len(data) <= 65536 or not 0 < len(password) <= 256:
        raise ValueError("Selecione um A1 de até 64 KiB e informe sua senha.")
    try:
        key, cert, chain = pkcs12.load_key_and_certificates(data, password.encode())
    except (ValueError, TypeError):
        raise ValueError("Arquivo A1 ou senha inválidos.") from None
    if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048 or cert is None:
        raise ValueError("Certificado A1 RSA com chave privada compatível é obrigatório.")
    if (
        key.public_key().public_numbers() != cert.public_key().public_numbers()
        or holder(cert) != expected_cnpj
    ):
        raise ValueError("O certificado não corresponde ao estabelecimento.")
    now = datetime.now(timezone.utc)
    if not cert.not_valid_before_utc <= now < cert.not_valid_after_utc:
        raise ValueError("O certificado está fora de sua validade.")
    usage = (
        cert.extensions.get_extension_for_class(x509.KeyUsage).value
        if any(x.oid == x509.ExtensionOID.KEY_USAGE for x in cert.extensions)
        else None
    )
    if not usage or not usage.digital_signature:
        raise ValueError("O certificado não permite assinatura digital.")
    ca_file = os.environ.get("ORION_FISCAL_CA_FILE")
    if not ca_file:
        raise RuntimeError("A cadeia de confiança ainda não foi configurada.")
    crl = os.environ.get("ORION_FISCAL_CRL_FILE")
    verify_chain(cert, chain, ca_file, crl)
    return key, cert, chain or [], bool(crl)


def protect(data, password, tenant, establishment, expected_cnpj):
    key, cert, chain, crl = inspect_a1(data, password, expected_cnpj)
    active, keys = keyring()
    fingerprint = cert.fingerprint(hashes.SHA256()).hex()
    plaintext = pkcs12.serialize_key_and_certificates(
        None, key, cert, chain or [], serialization.NoEncryption()
    )
    scope = binding(tenant, establishment, fingerprint)
    nonce = os.urandom(12)
    return {
        "key_id": active,
        "fingerprint": fingerprint,
        "expires_at": cert.not_valid_after_utc,
        "revocation": "verified_at_upload" if crl else "unverified",
        "sealed": nonce + cipher(keys[active], scope).encrypt(nonce, plaintext, scope),
    }


def rotate(sealed, old_key_id, tenant, establishment, fingerprint):
    active, keys = keyring()
    scope = binding(tenant, establishment, fingerprint)
    plaintext = cipher(keys[old_key_id], scope).decrypt(sealed[:12], sealed[12:], scope)
    nonce = os.urandom(12)
    return active, nonce + cipher(keys[active], scope).encrypt(nonce, plaintext, scope)
