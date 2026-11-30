from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fiscal_fixtures import certificate, event_reply, incoming, signed_sale
from lxml import etree

from app.fiscal import events, xml

WHEN = datetime.fromisoformat("2026-11-29T10:12:00-04:00")
NS = events.NS


def synthetic_proc(key, cert, model):
    source = xml.parse(incoming(key, cert))
    if model == "55":
        return etree.tostring(source)
    nfe = xml.parse(signed_sale(key, cert, uuid4(), model))
    source.replace(source.find(NS + "NFe"), nfe)
    proof = source.find(NS + "protNFe/" + NS + "infProt")
    proof.find(NS + "chNFe").text = nfe.find(NS + "infNFe").get("Id")[3:]
    proof.find(NS + "digVal").text = nfe.findtext(
        ".//{http://www.w3.org/2000/09/xmldsig#}DigestValue"
    )
    return etree.tostring(source)


@pytest.mark.parametrize(
    "model,kind", [("55", "cancel"), ("65", "cancel"), ("55", "correction")]
)
def test_signed_event_and_evidence(model, kind):
    key, cert, _, _ = certificate()
    raw = synthetic_proc(key, cert, model)
    reason = "Texto de ensaio sem valor fiscal"
    packet = events.new_event(raw, kind, 1, reason, WHEN, key, cert)
    accepted = events.interpret(model, kind, packet, event_reply(model, kind, packet))
    assert accepted.protocol == "150000000000002"
    xml.validate(model, kind + "_processed", xml.parse(accepted.processed))
    assert (
        events.interpret(
            model, kind, packet, event_reply(model, kind, packet, "136")
        ).processed
        is None
    )
    access = xml.parse(raw).findtext(NS + "protNFe/" + NS + "infProt/" + NS + "chNFe")
    with pytest.raises(ValueError):
        events.interpret(
            model,
            kind,
            packet,
            event_reply(
                model,
                kind,
                packet,
                other_key=access[:-1] + str((int(access[-1]) + 1) % 10),
            ),
        )
    if kind == "cancel":
        with pytest.raises(ValueError, match="prazo"):
            events.new_event(raw, kind, 1, reason, WHEN + timedelta(days=2), key, cert)
    if model == "65":
        with pytest.raises(ValueError, match="modelo"):
            events.new_event(raw, "correction", 1, reason, WHEN, key, cert)
