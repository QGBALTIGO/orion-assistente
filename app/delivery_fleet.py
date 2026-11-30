"""Tenant-scoped vehicle profiles and conservative transactional load limits.

Mutations share the exclusive logistics advisory lock. Orders and assignments
are authoritative; collected exchange containers occupy space until unloading.
"""
from collections import Counter
from fractions import Fraction
import json
import re
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field, StrictBool, StrictInt, field_validator, model_validator
from sqlalchemy import text
from app.business_profile_schemas import ProfileModel

VehicleKind=Literal["sidecar","tricycle","motocar","pickup","utility","light-truck","medium-truck","heavy-truck","tractor-trailer"]
MODELS={"sidecar":"Moto com sidecar","tricycle":"Triciclo de carga","motocar":"Motocar elétrico",
    "pickup":"Picape","utility":"Utilitário","light-truck":"Caminhão leve",
    "medium-truck":"Caminhão toco","heavy-truck":"Caminhão truck","tractor-trailer":"Carreta"}


class LoadRule(ProfileModel):
    variant_id: UUID
    unit_weight_g: StrictInt=Field(ge=1,le=50_000_000)
    max_units: StrictInt=Field(ge=1,le=150_000)
    return_weight_g: StrictInt|None=Field(default=None,ge=1,le=50_000_000)

    @model_validator(mode="after")
    def valid_return(self):
        if self.return_weight_g is not None and self.return_weight_g>self.unit_weight_g:
            raise ValueError("O peso vazio não pode superar o peso cheio")
        return self


class Vehicle(ProfileModel):
    id: UUID
    kind: VehicleKind
    name: str|None=Field(default=None,max_length=80)
    plate: str|None=Field(default=None,max_length=12)
    max_weight_g: StrictInt=Field(ge=1,le=100_000_000)
    allow_mixed: StrictBool=False
    rules: list[LoadRule]=Field(min_length=1,max_length=150)
    confirmed: StrictBool

    @field_validator("plate")
    @classmethod
    def normalized_plate(cls,value):
        if value is None or not value.strip():return None
        plate=re.sub(r"[\s-]","",value.upper())
        if not re.fullmatch(r"[A-Z]{3}[0-9][A-Z0-9][0-9]{2}",plate):
            raise ValueError("Informe uma placa brasileira válida ou deixe em branco")
        return plate

    @model_validator(mode="after")
    def validate_rules(self):
        if not self.confirmed:raise ValueError("Confirme os limites reais e a compatibilidade da carga")
        if len({r.variant_id for r in self.rules})!=len(self.rules):
            raise ValueError("Cadastre cada variação uma única vez por veículo")
        if any(r.unit_weight_g>self.max_weight_g for r in self.rules):
            raise ValueError("O peso de uma unidade supera a capacidade do veículo")
        return self


class Selection(ProfileModel):
    vehicle_id: UUID


class Unload(ProfileModel):
    orders: list[UUID]=Field(min_length=1,max_length=150)
    checked: StrictBool

    @model_validator(mode="after")
    def valid(self):
        if not self.checked or len(set(self.orders))!=len(self.orders):
            raise ValueError("Confirme a descarga física e não repita os registros")
        return self


def public_vehicle(v):
    return {**v,"label":v.get("name") or MODELS[v["kind"]],"image_url":"/panel-assets/delivery-vehicles/"+v["kind"]+".webp"}


async def config(db,tenant,courier):
    row=(await db.execute(text("""SELECT vehicles,active_id FROM delivery_vehicle_profiles
        WHERE tenant_id=:t AND courier_id=:c"""),{"t":tenant,"c":courier})).mappings().first()
    return dict(row) if row else None


def selected(profile):
    if not profile or not profile["active_id"]:return None
    return next((v for v in profile["vehicles"] if v["id"]==str(profile["active_id"])),None)


async def attach(db,tenant,rows):
    if not rows:return []
    profiles=(await db.execute(text("""SELECT courier_id,vehicles,active_id FROM delivery_vehicle_profiles
        WHERE tenant_id=:t AND courier_id=ANY(CAST(:ids AS uuid[]))"""),
        {"t":tenant,"ids":[r["id"] for r in rows]})).mappings().all()
    indexed={r["courier_id"]:r for r in profiles}
    return [{**r,"vehicles":[public_vehicle(v) for v in indexed[r["id"]]["vehicles"]],
        "active_vehicle_id":indexed[r["id"]]["active_id"],"vehicle_capacity_managed":True}
        if r["id"] in indexed else {**r,"vehicles":[],"active_vehicle_id":None,"vehicle_capacity_managed":False} for r in rows]


LIVE="""SELECT DISTINCT o.id,o.quote_id FROM commercial_orders o
    JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
    LEFT JOIN delivery_driver_assignments a ON (a.tenant_id,a.order_id)=(o.tenant_id,o.id)
    WHERE o.tenant_id=:t AND o.origin='delivery' AND d.mode='delivery'
    AND ((o.status='dispatched' AND d.courier_id=:c)
      OR (o.status='confirmed' AND a.courier_id=:c AND
      (a.status='reserved' OR (a.status='offered' AND a.expires_at>now()))))"""


async def live_orders(db,tenant,courier):
    return list((await db.execute(text("SELECT id FROM ("+LIVE+") live"),{"t":tenant,"c":courier})).scalars())


async def live_items(db,tenant,courier,extra=None):
    rows=(await db.execute(text("""WITH live AS ("""+LIVE+"""),
        combined AS (SELECT quote_id,id FROM live UNION
        SELECT quote_id,id FROM commercial_orders WHERE tenant_id=:t AND id=CAST(:extra AS uuid))
        SELECT i.variant_id,sum(i.quantity) AS quantity FROM combined
        JOIN commercial_quote_items i ON i.tenant_id=:t AND i.quote_id=combined.quote_id
        GROUP BY i.variant_id"""),{"t":tenant,"c":courier,"extra":extra})).mappings().all()
    return Counter({str(r["variant_id"]):int(r["quantity"]) for r in rows})


async def return_holds(db,tenant,courier):
    rows=(await db.execute(text("""SELECT order_id,items FROM delivery_vehicle_return_holds
        WHERE tenant_id=:t AND courier_id=:c AND unloaded_at IS NULL ORDER BY order_id"""),
        {"t":tenant,"c":courier})).mappings().all()
    returned=Counter()
    for row in rows:
        for variant,qty in row["items"].items():returned[variant]+=int(qty)
    return returned,[str(r["order_id"]) for r in rows]


def evaluate(vehicle,full,empty):
    """Integer grams; shared space uses exact fractions of confirmed limits."""
    rules={r["variant_id"]:r for r in vehicle["rules"]}
    counts=Counter(full)+Counter(empty)
    missing=sorted(set(counts)-set(rules))
    base={"weight_g":None,"remaining_g":None,"used_percent":None,"space_percent":None,
        "quantities":dict(counts),"return_quantities":dict(empty),"full_quantities":dict(full),
        "allowed":False,"reason":None}
    if missing:return {**base,"reason":"Produto sem peso ou capacidade cadastrada neste veículo."}
    weight=sum(q*rules[k]["unit_weight_g"] for k,q in full.items())+sum(
        q*(rules[k].get("return_weight_g") or rules[k]["unit_weight_g"]) for k,q in empty.items())
    space=sum((Fraction(q,rules[k]["max_units"]) for k,q in counts.items()),Fraction(0))
    limit=vehicle["max_weight_g"]
    reason=None
    if weight>limit:reason="O pedido excede a capacidade de peso do veículo."
    elif any(q>rules[k]["max_units"] for k,q in counts.items()):reason="O pedido excede a capacidade por produto do veículo."
    elif len(counts)>1 and not vehicle["allow_mixed"]:reason="Este veículo não está configurado para carga mista."
    elif space>1:reason="O pedido excede o espaço de carga configurado do veículo."
    return {**base,"weight_g":weight,"remaining_g":max(0,limit-weight),
        "used_percent":round(weight*100/limit,1),"space_percent":round(float(space*100),1),
        "allowed":reason is None,"reason":reason}


async def status(db,tenant,courier,extra=None):
    profile=await config(db,tenant,courier)
    if profile is None:return {"managed":False,"vehicles":[],"active_vehicle":None,"allowed":True}
    vehicle=selected(profile)
    full=await live_items(db,tenant,courier,extra)
    empty,return_ids=await return_holds(db,tenant,courier)
    orders=await live_orders(db,tenant,courier)
    base={"managed":True,"vehicles":[public_vehicle(v) for v in profile["vehicles"]],
        "active_vehicle":public_vehicle(vehicle) if vehicle else None,
        "return_ids":return_ids,"open_orders":len(orders),"can_switch":not orders and not return_ids}
    if not vehicle:return {**base,"allowed":False,"reason":"Selecione um veículo com capacidade configurada antes de assumir pedidos."}
    return {**base,**evaluate(vehicle,full,empty)}


async def ensure_order(db,tenant,courier,order):
    state=await status(db,tenant,courier,order)
    if state["managed"] and not state["allowed"]:raise HTTPException(409,state["reason"])


async def ensure_registered_dispatch(db,tenant,courier):
    if courier is None and await db.scalar(text("SELECT 1 FROM delivery_vehicle_profiles WHERE tenant_id=:t LIMIT 1"),{"t":tenant}):
        raise HTTPException(409,"Selecione um entregador cadastrado para conferir a capacidade do veículo.")


async def ensure_idle(db,tenant,courier):
    if await live_orders(db,tenant,courier) or (await return_holds(db,tenant,courier))[1]:
        raise HTTPException(409,"Conclua ou libere os pedidos e confirme a descarga antes de alterar o veículo.")


async def save_config(db,tenant,courier,vehicles,active_id):
    old=await config(db,tenant,courier)
    if vehicles is None:return old
    if not vehicles:
        if old:raise HTTPException(422,"Mantenha ao menos um veículo configurado para controlar a carga.")
        return None
    if len({v.id for v in vehicles})!=len(vehicles):raise HTTPException(422,"Não repita o identificador de um veículo.")
    plates=[v.plate for v in vehicles if v.plate]
    if len(set(plates))!=len(plates):raise HTTPException(422,"Não repita a placa de um veículo.")
    values=[v.model_dump(mode="json") for v in vehicles]
    ids={v.id for v in vehicles}
    if active_id is not None and active_id not in ids:raise HTTPException(422,"O veículo em uso deve pertencer ao entregador.")
    next_id=active_id or (old["active_id"] if old and old["active_id"] in ids else None)
    if next_id is None and len(vehicles)==1:next_id=vehicles[0].id
    if old and old["vehicles"]==values and old["active_id"]==next_id:return old
    await ensure_idle(db,tenant,courier)
    variants={r.variant_id for v in vehicles for r in v.rules}
    if variants:
        found=set((await db.execute(text("""SELECT id FROM commercial_variants WHERE tenant_id=:t
            AND id=ANY(CAST(:ids AS uuid[]))"""),{"t":tenant,"ids":list(variants)})).scalars())
        if found!=variants:raise HTTPException(422,"Há produtos que não pertencem ao catálogo desta empresa.")
    if plates and await db.scalar(text("""SELECT 1 FROM delivery_vehicle_profiles p
        CROSS JOIN LATERAL jsonb_array_elements(p.vehicles) AS v
        WHERE p.tenant_id=:t AND p.courier_id<>:c AND v->>'plate'=ANY(CAST(:plates AS text[])) LIMIT 1"""),
        {"t":tenant,"c":courier,"plates":plates}):
        raise HTTPException(409,"Esta placa já está cadastrada para outro entregador.")
    await db.execute(text("""INSERT INTO delivery_vehicle_profiles(tenant_id,courier_id,vehicles,active_id)
        VALUES(:t,:c,CAST(:vehicles AS jsonb),:active)
        ON CONFLICT(tenant_id,courier_id) DO UPDATE SET vehicles=excluded.vehicles,active_id=excluded.active_id,updated_at=now()"""),
        {"t":tenant,"c":courier,"vehicles":json.dumps(values),"active":next_id})
    return await config(db,tenant,courier)


async def choose(db,tenant,courier,vehicle_id):
    from app import delivery_logistics as logistics
    await logistics.lock_policy(db,tenant,exclusive=True)
    profile=await config(db,tenant,courier)
    if not profile or not any(v["id"]==str(vehicle_id) for v in profile["vehicles"]):
        raise HTTPException(404,"Veículo não encontrado para este entregador.")
    if profile["active_id"]!=vehicle_id:
        await ensure_idle(db,tenant,courier)
        await db.execute(text("""UPDATE delivery_vehicle_profiles SET active_id=:v,updated_at=now()
            WHERE tenant_id=:t AND courier_id=:c"""),{"t":tenant,"c":courier,"v":vehicle_id})
    return await status(db,tenant,courier)


async def end_shift(db,tenant,courier):
    profile=await config(db,tenant,courier)
    if profile:
        await ensure_idle(db,tenant,courier)
        if len(profile["vehicles"])!=1:
            await db.execute(text("""UPDATE delivery_vehicle_profiles SET active_id=NULL,updated_at=now()
                WHERE tenant_id=:t AND courier_id=:c"""),{"t":tenant,"c":courier})


async def hold_returns(db,tenant,order):
    courier=order.get("courier_id")
    if courier is None:return
    vehicle=selected(await config(db,tenant,courier))
    if not vehicle:return
    rows=(await db.execute(text("""SELECT variant_id,sum(exchange_quantity) AS quantity
        FROM delivery_order_container_plans WHERE tenant_id=:t AND order_id=:o
        AND exchange_quantity>0 GROUP BY variant_id"""),{"t":tenant,"o":order["id"]})).mappings().all()
    items={str(r["variant_id"]):int(r["quantity"]) for r in rows}
    if items:
        await db.execute(text("""INSERT INTO delivery_vehicle_return_holds(tenant_id,courier_id,order_id,vehicle_id,items)
            VALUES(:t,:c,:o,:v,CAST(:items AS jsonb)) ON CONFLICT(tenant_id,order_id) DO NOTHING"""),
            {"t":tenant,"c":courier,"o":order["id"],"v":UUID(vehicle["id"]),"items":json.dumps(items)})


async def unload(db,tenant,courier,payload):
    from app import delivery_logistics as logistics
    await logistics.lock_policy(db,tenant,exclusive=True)
    if await live_orders(db,tenant,courier):
        raise HTTPException(409,"Conclua ou libere a carga em rota antes de confirmar a descarga.")
    rows=(await db.execute(text("""SELECT order_id FROM delivery_vehicle_return_holds
        WHERE tenant_id=:t AND courier_id=:c AND order_id=ANY(CAST(:ids AS uuid[]))"""),
        {"t":tenant,"c":courier,"ids":payload.orders})).scalars().all()
    if set(rows)!=set(payload.orders):raise HTTPException(404,"Registro de descarga não encontrado.")
    await db.execute(text("""UPDATE delivery_vehicle_return_holds SET unloaded_at=now()
        WHERE tenant_id=:t AND courier_id=:c AND unloaded_at IS NULL AND order_id=ANY(CAST(:ids AS uuid[]))"""),
        {"t":tenant,"c":courier,"ids":payload.orders})
    return await status(db,tenant,courier)


def annotate_available(state,rows):
    if not state["managed"]:return rows
    vehicle=state.get("active_vehicle")
    for row in rows:
        if not vehicle:
            row.update(capacity_eligible=False,capacity_reason=state["reason"]);continue
        full=Counter(state["full_quantities"])
        for item in row.get("items") or []:full[str(item["variant_id"])]+=int(item["quantity"])
        result=evaluate(vehicle,full,Counter(state["return_quantities"]))
        row.update(capacity_eligible=result["allowed"],capacity_reason=result["reason"])
    return rows


async def admin_status(db,tenant,courier):
    from app import delivery_logistics as logistics
    await logistics.lock_policy(db,tenant)
    await logistics.active_courier(db,tenant,courier)
    return await status(db,tenant,courier)


async def admin_choose(db,tenant,access,courier,payload):
    result=await choose(db,tenant,courier,payload.vehicle_id)
    from app.management_models import audit
    await audit(db,tenant,"delivery_vehicle_selected","delivery_courier",courier)
    return result


async def admin_unload(db,tenant,access,courier,payload):
    result=await unload(db,tenant,courier,payload)
    from app.management_models import audit
    await audit(db,tenant,"delivery_vehicle_unloaded","delivery_courier",courier)
    return result
