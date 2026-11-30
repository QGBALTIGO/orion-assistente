"""Post a physically reviewed, exact-unit commercial receipt through the existing purchasing ledger."""

import json
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field, StrictBool, StrictInt, model_validator
from sqlalchemy import text

from app import delivery_purchasing as purchasing
from app.fiscal import store
from app.fiscal.domain import Payload


class Mapping(Payload):
    line: StrictInt = Field(ge=1, le=990)
    variant_id: UUID


class Review(Payload):
    supplier_id: UUID
    items: list[Mapping] = Field(min_length=1, max_length=60)
    counted: StrictBool
    due_on: date | None = None
    payment_method: (
        Literal["cash", "pix", "debit_card", "credit_card", "bank_transfer", "other"] | None
    ) = None

    @model_validator(mode="after")
    def complete(self):
        if not self.counted or (self.due_on is None) == (self.payment_method is None):
            raise ValueError("Confirme o recebimento físico e a condição financeira da compra.")
        if len({i.line for i in self.items}) != len(self.items) or len(
            {i.variant_id for i in self.items}
        ) != len(self.items):
            raise ValueError("Associe cada item e cada variação uma única vez.")
        return self


async def post(db, tenant, actor, identity, payload):
    est = await store.establishment(db, tenant)
    params = {"t": tenant, "e": est["id"], "i": identity}
    # Serialize only identical XML receipts. The legacy purchase operation keeps its normal locks.
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock,0))"),
        {"lock": f"fiscal-receipt/{tenant}/{identity}"},
    )
    doc = await store.detail(db, tenant, "incoming", identity)
    recorded = await db.execute(
        text("""SELECT purchase_id,review FROM fiscal_purchase_links
          WHERE tenant_id=:t AND establishment_id=:e AND incoming_id=:i"""),
        params,
    )
    previous = recorded.mappings().one_or_none()
    data = payload.model_dump(mode="json")
    data["items"] = sorted(data["items"], key=lambda i: i["line"])
    if previous:
        if previous["review"] != data:
            raise HTTPException(409, "Esta NF-e já foi vinculada a uma compra com outros dados.")
        return {"purchase_id": previous["purchase_id"]}
    if doc["environment"] != "1":
        raise HTTPException(409, "XML de homologação não movimenta estoque nem financeiro.")
    if doc["details"]["reported_status"] not in {"100", "150"}:
        raise HTTPException(409, "O XML não informa protocolo de autorização de uso.")
    supplier = await db.scalar(
        text("""SELECT cnpj FROM delivery_suppliers WHERE tenant_id=:t AND id=:s AND active FOR SHARE"""),
        {"t": tenant, "s": payload.supplier_id},
    )
    if supplier != doc["issuer"]:
        raise HTTPException(422, "Selecione um fornecedor ativo com o CNPJ do emitente da NF-e.")
    original = doc["details"]["items"]
    if sorted(i.line for i in payload.items) != list(range(1, len(original) + 1)):
        raise HTTPException(422, "Associe todos os itens da NF-e ao catálogo.")
    params["v"] = [i.variant_id for i in payload.items]
    units = dict(
        (
            await db.execute(
                text("""SELECT f.variant_id, p.data->>'unit' FROM fiscal_variants f
        JOIN fiscal_profiles p ON (p.tenant_id,p.establishment_id,p.id)=(f.tenant_id,f.establishment_id,f.profile_id)
        WHERE f.tenant_id=:t AND f.establishment_id=:e AND f.variant_id=ANY(CAST(:v AS uuid[]))"""),
                params,
            )
        ).all()
    )
    lines = []
    for item in payload.items:
        source = original[item.line - 1]
        if units.get(item.variant_id, "").upper() != source["uCom"].upper():
            raise HTTPException(
                422, f"Item {item.line}: confira a unidade comercial no perfil do produto."
            )
        quantity, unit_cost, extended = (
            Decimal(source["qCom"]),
            Decimal(source["vUnCom"]) * 100,
            Decimal(source["vProd"]) * 100,
        )
        if (
            quantity != quantity.to_integral_value()
            or unit_cost != unit_cost.to_integral_value()
            or quantity * unit_cost != extended
            or not 1 <= quantity <= purchasing.catalog.MAX_QUANTITY
            or not 0 <= unit_cost <= 100_000_000
        ):
            raise HTTPException(
                422, f"Item {item.line}: a quantidade ou o custo requer conversão ou rateio."
            )
        lines.append(
            purchasing.Line(
                variant_id=item.variant_id, quantity=int(quantity), unit_cost_cents=int(unit_cost)
            )
        )
    total = sum(i.quantity * i.unit_cost_cents for i in lines)
    if total != doc["details"]["total_cents"] or not 0 < total <= purchasing.MAX_MONEY:
        raise HTTPException(
            422,
            "O total dos itens diverge do total da NF-e. Confira frete, descontos e tributos antes do lançamento.",
        )
    if payload.due_on and not 1900 <= payload.due_on.year <= 2100:
        raise HTTPException(422, "Data de vencimento fora do intervalo.")
    command = purchasing.Purchase(
        supplier_id=payload.supplier_id,
        reference="NF-e " + doc["access_key"],
        items=lines,
        payment_method=payload.payment_method,
        due_on=payload.due_on,
        idempotency_key="fiscal-" + identity.hex,
    )
    purchased = await purchasing.receive(db, tenant, actor, command)
    await db.execute(
        text("""INSERT INTO fiscal_purchase_links(tenant_id,establishment_id,incoming_id,purchase_id,reviewed_by,review)
        VALUES(:t,:e,:i,:p,:a,CAST(:review AS jsonb))"""),
        {**params, "p": purchased["id"], "a": actor.account_id, "review": json.dumps(data)},
    )
    await store.audit(db, tenant, est["id"], actor, "incoming.physically_received", identity)
    return {"purchase_id": purchased["id"]}
