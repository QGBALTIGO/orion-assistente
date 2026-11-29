from base64 import b64encode
from decimal import Decimal
import json
from uuid import uuid4

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import serialization

from app.fiscal import certificates, domain, xml
from fiscal_fixtures import BUYER, ISSUER, certificate, incoming


@pytest.fixture(scope="module")
def material():
    return certificate()


@pytest.mark.parametrize("value,expected", [("12.ABC.345/01DE-35", BUYER), ("12.345.678/0001-95", ISSUER)])
def test_fiscal_cnpj(value, expected):
    assert domain.cnpj(value) == expected


@pytest.mark.parametrize(
    "value", ["12345678000196", "００００００００００００００", "11111111111111", "12.ABC.345/01DE-99"]
)
def test_invalid_cnpj(value):
    with pytest.raises(ValueError):
        domain.cnpj(value)


@pytest.mark.parametrize("model", ["55", "65", "57", "58"])
@pytest.mark.parametrize("environment", ["1", "2"])
def test_offline_contracts(model, environment):
    body = "502611" + BUYER + model + "001000000001112345678"
    key = body + domain.check_digit(body)
    for operation, generated in (
        ("status", xml.query_xml(model, environment)),
        ("query", xml.query_xml(model, environment, key)),
    ):
        root = xml.parse(generated)
        xml.validate(model, operation, root)
        root[0].text = "9"
        with pytest.raises(ValueError, match="XSD"):
            xml.validate(model, operation, root)
    for op in ("document", "received", "response", "service_response"):
        assert xml.schema(model, op)


def test_incoming_signed_with_reported_protocol_is_only_archived(material):
    data = incoming(*material[:2])
    assert xml.read_incoming(data, BUYER).data["verification"] == "unconfirmed"
    assert xml.read_incoming(data, BUYER).data["total_cents"] == 100
    with pytest.raises(ValueError, match="Assinatura"):
        xml.read_incoming(data.replace(b"ITEM SINTETICO", b"ITEM ALTERADO"), BUYER)
    with pytest.raises(ValueError, match="destinat"):
        xml.read_incoming(data, ISSUER)
    with pytest.raises(ValueError):
        xml.read_incoming(data.replace(b"nfeProc", b"outraRaiz"), BUYER)


def test_parser_limits_and_precision():
    for sample in (b"", b"<", b"<!DOCTYPE marker><marker/>", b" " * (xml.LIMIT + 1)):
        with pytest.raises(ValueError):
            xml.parse(sample)
    assert domain.money(Decimal("1.005")) == Decimal("1.01")


def test_a1_real_roundtrip_tenant_binding_rotation_and_bad_password(material, tmp_path, monkeypatch):
    _, _, ca, pfx = material
    certpath = tmp_path / "ca.pem"
    certpath.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    monkeypatch.setenv("ORION_FISCAL_CA_FILE", str(certpath))
    monkeypatch.setenv("ORION_FISCAL_ACTIVE_KEY", "old")
    monkeypatch.setenv(
        "ORION_FISCAL_KEYRING",
        json.dumps({a: b64encode(bytes([v]) * 32).decode() for v, a in enumerate(["old", "new"], 1)}),
    )
    tenant, est = uuid4(), uuid4()
    envelope = certificates.protect(pfx, "fixture-password", tenant, est, ISSUER)
    assert envelope["sealed"] != pfx and envelope["revocation"] == "unverified"
    monkeypatch.setenv("ORION_FISCAL_ACTIVE_KEY", "new")
    assert certificates.rotate(envelope["sealed"], "old", tenant, est, envelope["fingerprint"])[0] == "new"
    with pytest.raises(InvalidTag):
        certificates.rotate(envelope["sealed"], "old", uuid4(), est, envelope["fingerprint"])
    with pytest.raises(ValueError, match="senha"):
        certificates.protect(pfx, "incorreta", tenant, est, ISSUER)
    with pytest.raises(ValueError, match="estabelecimento"):
        certificates.protect(pfx, "fixture-password", tenant, est, BUYER)
    expired = certificate(expired=True)
    with pytest.raises(ValueError, match="validade"):
        certificates.protect(expired[-1], "fixture-password", tenant, est, ISSUER)
    other = certificate()
    with pytest.raises(ValueError, match="cadeia"):
        certificates.protect(other[-1], "fixture-password", tenant, est, ISSUER)
