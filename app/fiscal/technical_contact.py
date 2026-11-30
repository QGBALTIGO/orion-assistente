"""MS issuer software identification owned exclusively by Orion operations."""

import base64
import hashlib
import hmac
import json
import os
import re

from lxml import etree

from app.fiscal.domain import cnpj

NS = "{http://www.portalfiscal.inf.br/nfe}"


def fields(access):
    try:
        configured = json.loads(os.environ["ORION_FISCAL_TECHNICAL_CONTACT_MS"])
        if not isinstance(configured, dict) or set(configured) != {
            "cnpj",
            "contact",
            "email",
            "phone",
        }:
            raise ValueError
        profile = {
            "CNPJ": cnpj(configured["cnpj"]),
            "xContato": configured["contact"].strip(),
            "email": configured["email"].strip(),
            "fone": configured["phone"].strip(),
        }
        if (
            not 2 <= len(profile["xContato"]) <= 60
            or not re.fullmatch(r"[0-9]{6,14}", profile["fone"])
            or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", profile["email"])
            or len(profile["email"]) > 60
        ):
            raise ValueError
        secret = os.getenv("ORION_FISCAL_CSRT_MS_HOMOLOGATION", "")
        identifier = os.getenv("ORION_FISCAL_CSRT_ID_MS_HOMOLOGATION", "")
        if secret or identifier:
            if not re.fullmatch(r"[0-9A-Za-z]{16,36}", secret) or not re.fullmatch(
                r"[0-9]{2}", identifier
            ):
                raise ValueError
            profile.update(
                idCSRT=identifier,
                hashCSRT=base64.b64encode(
                    hashlib.sha1((secret + access).encode("ascii")).digest()
                ).decode(),
            )
        return profile
    except (KeyError, AttributeError, TypeError, ValueError):
        raise ValueError(
            "A Orion precisa configurar o responsável técnico do emissor para MS."
        ) from None


def identify(info, *, fill=False):
    values = fields(info.get("Id", "")[3:])
    node = info.find(NS + "infRespTec")
    if fill and node is None:
        node = etree.Element(NS + "infRespTec")
        later = next(
            (
                child
                for child in info
                if child.tag in {NS + "infSolicNFF", NS + "agropecuario"}
            ),
            None,
        )
        if later is None:
            info.append(node)
        else:
            info.insert(info.index(later), node)
        for key, value in values.items():
            etree.SubElement(node, NS + key).text = value
    if (
        node is None
        or len(node) != len(values)
        or any(
            not hmac.compare_digest(
                node.findtext(NS + key, "").encode(), value.encode()
            )
            for key, value in values.items()
        )
    ):
        raise ValueError(
            "A identificação do responsável técnico diverge da configuração privada da Orion."
        )
