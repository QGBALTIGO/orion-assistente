"""Loopback client for the Receita Federal offline calculator's simulation endpoint."""

import hashlib
import json
from decimal import Decimal
from http.client import HTTPConnection

from app.fiscal.rtc import catalogue

VERSION = "1.7.3"
LIMIT = 2 * 1024 * 1024


def simulate(raw, port=8080):
    if not raw or len(raw) > 131072:
        raise ValueError("O arquivo de operação excede o limite de simulação.")
    payload = json.loads(raw, parse_float=Decimal)
    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("itens"), list)
        or not 1 <= len(payload["itens"]) <= 100
    ):
        raise ValueError("A operação deve conter de 1 a 100 itens.")
    session = HTTPConnection("127.0.0.1", port=port, timeout=15)
    try:
        session.request(
            "POST",
            "/api/calculadora/observabilidade/regime-geral",
            body=raw,
            headers={"Content-Type": "application/json", "Accept-Encoding": "identity"},
        )
        reply = session.getresponse()
        result = reply.read(LIMIT + 1)
        if reply.status != 200 or len(result) > LIMIT:
            raise ValueError("A calculadora não aceitou a simulação.")
        app_version = reply.getheader("X-CALC-APP-VERSION", "")
        db_version = reply.getheader("X-CALC-DB-VERSION", "")
        if (
            app_version != VERSION
            or db_version.lower() != catalogue()["version"].lower()
        ):
            raise ValueError(
                "A versão da calculadora ou das regras está fora da versão qualificada."
            )
        response = json.loads(result, parse_float=Decimal)
        if (
            not isinstance(response, dict)
            or not isinstance(response.get("objetos"), list)
            or len(response["objetos"]) != len(payload["itens"])
        ):
            raise ValueError("A memória retornada não cobre toda a operação.")
        return result, {
            "engine_version": app_version,
            "database_version": db_version,
            "source_revision": catalogue()["revision"],
            "input_sha256": hashlib.sha256(raw).hexdigest(),
            "output_sha256": hashlib.sha256(result).hexdigest(),
            "simulation": True,
            "official_warning": reply.getheader("x-warning-dados-simulados"),
        }
    finally:
        session.close()
