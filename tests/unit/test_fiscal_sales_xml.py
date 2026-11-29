from uuid import uuid4

import pytest
from fiscal_fixtures import ISSUER, certificate, signed_sale
from lxml import etree
from test_fiscal_authorizer import soap

from app.fiscal import sales_xml, xml


@pytest.mark.parametrize("model", ["55", "65"])
def test_batch_validation_totals_binding_qr_and_protocol(model, monkeypatch):
    from fiscal_fixtures import synthetic_technical_contact

    synthetic_technical_contact(monkeypatch)
    variant = uuid4()
    test_key, cert, _, _ = certificate()
    raw = signed_sale(test_key, cert, variant, model)
    snapshot = {
        "items": [
            {
                "variant_id": str(variant),
                "quantity": 1,
                "unit_price_cents": 100,
                "fiscal_profile": {"classification": {"ncm": "00000000", "unit": "UN"}},
            }
        ]
    }
    sale = sales_xml.validate_sale(raw, ISSUER, model, snapshot, 100)
    target, payload = sales_xml.batch(model, raw)
    assert sale.key.encode() in payload and b"indSinc" in payload
    from app.fiscal import signature

    on_wire = xml.parse(payload).find(".//" + sales_xml.NS + "NFe")
    assert signature.verify(on_wire, on_wire.find(sales_xml.NS + "infNFe")) == cert
    with pytest.raises(ValueError, match="Valor"):
        sales_xml.validate_sale(raw, ISSUER, model, snapshot, 101)
    with pytest.raises(ValueError, match="itens"):
        sales_xml.validate_sale(raw, ISSUER, model, {"items": []}, 100)
    if model == "65":
        with pytest.raises(ValueError):
            sales_xml.validate_sale(
                raw.replace(b"|3|2", b"|3|1"), ISSUER, model, snapshot, 100
            )
    ns = sales_xml.NS
    result = etree.Element(ns + "retEnviNFe", nsmap={None: ns[1:-1]}, versao="4.00")
    for key, value in (
        ("tpAmb", "2"),
        ("verAplic", "TESTE"),
        ("cStat", "104"),
        ("xMotivo", "Lote processado"),
        ("cUF", "50"),
        ("dhRecbto", "2026-11-29T13:00:00-04:00"),
    ):
        etree.SubElement(result, ns + key).text = value
    prot = etree.SubElement(
        etree.SubElement(result, ns + "protNFe", versao="4.00"), ns + "infProt"
    )
    for key, value in (
        ("tpAmb", "2"),
        ("verAplic", "TESTE"),
        ("chNFe", sale.key),
        ("dhRecbto", "2026-11-29T13:00:00-04:00"),
        ("nProt", "150000000000001"),
        ("digVal", sale.digest),
        ("cStat", "100"),
        ("xMotivo", "Resultado de ensaio"),
    ):
        etree.SubElement(prot, ns + key).text = value
    response = sales_xml.batch_response(soap(target, result), target, sale)
    assert response.authorized
    proc = sales_xml.processed(
        raw, response.proof, model, sale.key, sale.digest, response.protocol
    )
    from io import BytesIO

    from pypdf import PdfReader

    from app.fiscal.pdf import render

    for size in ["a4"] if model == "55" else ["58", "80"]:
        pdf = PdfReader(BytesIO(render(proc, size)))
        assert pdf.pages and all(
            "SINTETICO" in page.extract_text() or "SEM VALOR" in page.extract_text()
            for page in pdf.pages
        )
        if size in ("58", "80"):
            assert abs(float(pdf.pages[0].mediabox.width) * 25.4 / 72 - int(size)) < 0.5
    source = xml.parse(raw)
    source.remove(source.find("{http://www.w3.org/2000/09/xmldsig#}Signature"))
    if model == "65":
        source.remove(source.find(ns + "infNFeSupl"))
    signed = sales_xml.sign_reviewed(
        etree.tostring(source), test_key, cert, ISSUER, model, snapshot, 100
    )
    assert sales_xml.validate_sale(signed, ISSUER, model, snapshot, 100).key == sale.key
    result.find(ns + "cStat").text = "101"
    with pytest.raises(ValueError, match="situação fiscal"):
        sales_xml.processed(
            raw, etree.tostring(result), model, sale.key, sale.digest, response.protocol
        )
    result.find(ns + "cStat").text = "104"
    prot.find(ns + "digVal").text = "YWFhYWFhYWFhYWFhYWFhYWFhYWE="
    with pytest.raises(ValueError, match="corresponde"):
        sales_xml.batch_response(soap(target, result), target, sale)


def test_software_identity_and_csrt_are_private_and_key_bound(monkeypatch):
    import base64
    import hashlib

    from fiscal_fixtures import synthetic_technical_contact

    from app.fiscal.technical_contact import identify

    ns = sales_xml.NS
    key, cert, _, _ = certificate()
    info = xml.parse(signed_sale(key, cert, uuid4(), "55")).find(ns + "infNFe")
    monkeypatch.delenv("ORION_FISCAL_TECHNICAL_CONTACT_MS", raising=False)
    with pytest.raises(ValueError, match="configurar"):
        identify(info, fill=True)
    synthetic_technical_contact(monkeypatch)
    token = "ONLYSYNTHETICTEST123"
    monkeypatch.setenv("ORION_FISCAL_CSRT_MS_HOMOLOGATION", token)
    monkeypatch.setenv("ORION_FISCAL_CSRT_ID_MS_HOMOLOGATION", "01")
    identify(info, fill=True)
    data = info.find(ns + "infRespTec")
    assert (
        data.findtext(ns + "hashCSRT")
        == base64.b64encode(
            hashlib.sha1((token + info.get("Id")[3:]).encode()).digest()
        ).decode()
    )
    assert token.encode() not in etree.tostring(info)
    data.find(ns + "email").text = "outro@example.test"
    with pytest.raises(ValueError, match="diverge"):
        identify(info)


@pytest.mark.parametrize(
    "values",
    [
        {"anp": "123456789"},
        {"cest": "1234567"},
        {"gtin": "12345678"},
        {"tax_unit": "KG"},
        {"origin": "1"},
    ],
)
def test_review_rejects_product_classification_that_differs_from_xml(values):
    key, cert, _, _ = certificate()
    variant = uuid4()
    raw = signed_sale(key, cert, variant, "55")
    item = {
        "variant_id": str(variant),
        "quantity": 1,
        "unit_price_cents": 100,
        "fiscal_profile": {
            "classification": {"ncm": "00000000", "unit": "UN", **values}
        },
    }
    with pytest.raises(ValueError, match="perfil fiscal|Classificação fiscal"):
        sales_xml.validate_sale(raw, ISSUER, "55", {"items": [item]}, 100)
