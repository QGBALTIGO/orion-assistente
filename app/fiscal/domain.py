"""Fiscal identities, establishment preferences and exact arithmetic."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


DocumentModel = Literal["55", "65", "57", "58"]
Environment = Literal["1", "2"]
MODEL_NAMES = {"55": "NF-e", "65": "NFC-e", "57": "CT-e", "58": "MDF-e"}
CENTS = Decimal("0.01")


def check_digit(body: str) -> str:
    total = sum((ord(ch) - 48) * (2 + i % 8) for i, ch in enumerate(reversed(body)))
    remainder = total % 11
    return str(0 if remainder < 2 else 11 - remainder)


def cnpj(value: str) -> str:
    plain = re.sub(r"[./-]", "", value.strip().upper())
    if (
        not re.fullmatch(r"[A-Z0-9]{12}[0-9]{2}", plain, re.ASCII)
        or len(set(plain)) == 1
        or check_digit(plain[:12]) != plain[12]
        or check_digit(plain[:13]) != plain[13]
    ):
        raise ValueError("Confira os dígitos do CNPJ.")
    return plain


def access_key(value: str, model: str) -> str:
    if (
        not re.fullmatch(r"[0-9]{6}[A-Z0-9]{12}[0-9]{26}", value, re.ASCII)
        or value[20:22] != model
        or check_digit(value[:-1]) != value[-1]
    ):
        raise ValueError("A chave de acesso diverge do modelo ou do dígito verificador.")
    return value


def money(value: Decimal) -> Decimal:
    return value.quantize(CENTS, rounding=ROUND_HALF_UP)


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Establishment(Payload):
    revision: int = Field(ge=0)
    cnpj: str = Field(min_length=14, max_length=18)
    legal_name: str = Field(min_length=2, max_length=160)
    trade_name: str = Field(default="", max_length=160)
    ie: str = Field(default="", pattern=r"^[0-9A-Za-z. /-]{0,20}$")
    im: str = Field(default="", max_length=20)
    crt: Literal["", "1", "2", "3", "4"] = ""
    cnae: str = Field(default="", pattern=r"^(?:[0-9]{7})?$")
    uf: Literal["MS"] = "MS"
    ibge: str = Field(default="", pattern=r"^(?:50[0-9]{5})?$")
    city: str = Field(default="", max_length=80)
    street: str = Field(default="", max_length=160)
    number: str = Field(default="", max_length=20)
    neighborhood: str = Field(default="", max_length=80)
    complement: str = Field(default="", max_length=100)
    cep: str = Field(default="", pattern=r"^(?:[0-9]{8})?$")
    phone: str = Field(default="", pattern=r"^[+0-9 ()-]{0,22}$")
    email: str = Field(default="", pattern=r"^(?:[^@\s]+@[^@\s]+\.[^@\s]+)?$", max_length=180)
    models: list[DocumentModel] = Field(default_factory=list, max_length=4)
    third_party_transport: bool = False

    @field_validator("cnpj")
    @classmethod
    def normalize_cnpj(cls, value):
        return cnpj(value)

    @model_validator(mode="after")
    def selected_models(self):
        if len(self.models) != len(set(self.models)):
            raise ValueError("Selecione cada modelo uma vez.")
        if "57" in self.models and not self.third_party_transport:
            raise ValueError("CT-e exige prestação de transporte para terceiros.")
        return self


class DraftOrder(Payload):
    model: Literal["55", "65"]


class Series(Payload):
    model: DocumentModel
    environment: Environment
    series: int = Field(ge=0, le=999)
    next_number: int = Field(ge=1, le=999999999)


class TaxProfile(Payload):
    name: str = Field(min_length=2, max_length=100)
    ncm: str = Field(pattern=r"^[0-9]{8}$")
    cest: str = Field(default="", pattern=r"^(?:[0-9]{7})?$")
    gtin: str = Field(default="", pattern=r"^(?:[0-9]{8}|[0-9]{12,14}|SEM GTIN)?$")
    anp: str = Field(default="", pattern=r"^(?:[0-9]{9})?$")
    origin: str = Field(pattern=r"^[0-8]$")
    unit: str = Field(min_length=1, max_length=6)
    tax_unit: str = Field(min_length=1, max_length=6)


class ProductProfile(Payload):
    profile_id: UUID
