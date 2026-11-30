"""CEP provider contract exercised by the store and operator endpoint. No address is sent to a third party."""
import httpx
import pytest
from fastapi import HTTPException

from app import delivery_address

PUBLIC_CEP = {"cep": "01001-000", "uf": "SP", "localidade": "São Paulo", "logradouro": "Praça da Sé", "bairro": "Sé"}


@pytest.mark.parametrize(("payload", "status", "expected"), [
    (PUBLIC_CEP, 200, "ok"), ({**PUBLIC_CEP, "cep": "01001-001"}, 200, 503),
    ({**PUBLIC_CEP, "uf": ""}, 200, 503), ({**PUBLIC_CEP, "uf": "ZZ"}, 200, 503),
    ({**PUBLIC_CEP, "localidade": " "}, 200, 503), ({"erro": "true"}, 200, 404),
    ([PUBLIC_CEP], 200, 503), (None, 503, 503),
])
async def test_public_postal_lookup_rejects_mismatched_or_incomplete_provider_responses(monkeypatch, payload, status, expected):
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(status, json=payload)

    monkeypatch.setattr(delivery_address, "AsyncClient",
                        lambda **kwargs: httpx.AsyncClient(transport=httpx.MockTransport(handle), trust_env=False, **kwargs))
    if expected == "ok":
        actual = await delivery_address.lookup("01001000")
        assert actual == {"postal_code": "01001-000", "city": "São Paulo", "state": "SP", "street": "Praça da Sé", "neighborhood": "Sé"}
    else:
        with pytest.raises(HTTPException) as raised:
            await delivery_address.lookup("01001000")
        assert raised.value.status_code == expected
    assert [(request.method, str(request.url), request.content) for request in calls] == [
        ("GET", "https://viacep.com.br/ws/01001000/json/", b"")
    ]


async def test_missing_optional_proxy_transport_leaves_manual_address_available(monkeypatch):
    def proxy_adapter_missing(**_kwargs):
        raise ImportError("transport unavailable")
    monkeypatch.setattr(delivery_address, "AsyncClient", proxy_adapter_missing)
    with pytest.raises(HTTPException) as raised:
        await delivery_address.lookup("01001-000")
    assert raised.value.status_code == 503 and "manualmente" in raised.value.detail
