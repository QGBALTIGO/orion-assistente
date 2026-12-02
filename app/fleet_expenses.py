"""Fleet records and reports sharing the tenant's financial ledger."""

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field, StrictBool, StrictInt, field_validator
from sqlalchemy import text

from app import management_models as ledger
from app.catalog_api import audit
from app.delivery_fleet import Vehicle as LoadVehicle
from app.management_schemas import CleanModel, CreateOperation, VersionedOperation
from app.plan_permissions import lock_plan
from app.tenant_access import check_access
from app.workspace_policy import delivery_preview_enabled


VEHICLE_LABELS = {
    "motorcycle": "Motocicleta", "tricycle": "Triciclo", "car": "Carro",
    "van": "Utilitário", "truck": "Caminhão", "other": "Outro",
}
VehicleKind = Literal["motorcycle", "tricycle", "car", "van", "truck", "other"]
FleetSituation = Literal["all", "quote", "approved", "pending", "paid", "cancelled"]
VehicleState = Literal["all", "active", "inactive"]
PAGE = 30


class VehicleFields(CleanModel):
    name: str = Field(min_length=1, max_length=100)
    make: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=100)
    plate: str = Field(min_length=1, max_length=12)
    kind: VehicleKind
    active: StrictBool = True
    model_year: StrictInt | None = Field(default=None, ge=1900, le=2100)
    color: str | None = Field(default=None, max_length=60)
    odometer_km: StrictInt | None = Field(default=None, ge=0, le=9_999_999)
    acquired_on: date | None = None
    courier_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=2_000)

    @field_validator("plate")
    @classmethod
    def plate_format(cls, value):
        normalized = LoadVehicle.normalized_plate(value)
        if normalized is None:
            raise ValueError("Informe a placa do veículo")
        return normalized

    @field_validator("acquired_on")
    @classmethod
    def acquisition_date(cls, value):
        if value is not None and not 1900 <= value.year <= 2100:
            raise ValueError("Informe uma data de aquisição entre 1900 e 2100")
        return value


class VehicleCreate(VehicleFields, CreateOperation):
    pass


class VehicleUpdate(VehicleFields, VersionedOperation):
    pass


class FleetFilters(CleanModel):
    start_date: date | None = None
    end_date: date | None = None
    vehicle_id: UUID | None = None
    plate: str | None = Field(default=None, max_length=12)
    category: str | None = Field(default=None, max_length=64)
    expense_type: str | None = Field(default=None, max_length=40)
    supplier: str | None = Field(default=None, max_length=160)
    situation: FleetSituation = "all"


async def require_workspace(db, tenant):
    if db.info.get("management_actor_role") not in {"owner", "editor", "viewer"}:
        raise HTTPException(403, "Use uma conta vinculada à empresa de Delivery e Distribuição")
    await lock_plan(db, tenant)
    niche = (await db.execute(text("""
        SELECT configuration->>'niche' FROM business_onboarding WHERE tenant_id=:tenant
    """), {"tenant": tenant})).scalar_one_or_none()
    if not delivery_preview_enabled(tenant, niche):
        raise HTTPException(403, "Controle de Frota está disponível no nicho Delivery e Distribuição")


def check_owner(db):
    check_access(db.info["management_actor_role"], "publish")


async def vehicle_row(db, tenant, vehicle_id, *, lock=False):
    row = (await db.execute(text("""
        SELECT * FROM delivery_fleet_vehicles WHERE tenant_id=:tenant AND id=:vehicle
    """ + (" FOR UPDATE" if lock else "")), {"tenant": tenant, "vehicle": vehicle_id})).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Veículo não encontrado nesta empresa")
    return row


async def validate_vehicle_link(db, tenant, vehicle_id):
    active = (await db.execute(text("""
        SELECT active FROM delivery_fleet_vehicles WHERE tenant_id=:tenant AND id=:vehicle FOR SHARE
    """), {"tenant": tenant, "vehicle": vehicle_id})).scalar_one_or_none()
    if active is None:
        raise HTTPException(404, "Veículo não encontrado nesta empresa")
    if not active:
        raise HTTPException(409, "Escolha um veículo ativo para vincular a despesa")


async def validate_courier(db, tenant, courier_id):
    if courier_id and (await db.execute(text("""
        SELECT id FROM delivery_couriers WHERE tenant_id=:tenant AND id=:courier FOR SHARE
    """), {"tenant": tenant, "courier": courier_id})).scalar_one_or_none() is None:
        raise HTTPException(404, "Entregador não encontrado nesta empresa")


async def add_vehicle(db, tenant, payload):
    values = payload.model_dump(exclude={"idempotency_key"})
    if not payload.active:
        check_owner(db)
    identity, replay = await ledger.request_identity(db, tenant, "fleet_vehicle", payload.idempotency_key, values)
    if not replay:
        await validate_courier(db, tenant, payload.courier_id)
        await db.execute(text("""
            INSERT INTO delivery_fleet_vehicles
                (tenant_id,id,name,make,model,plate,kind,active,model_year,color,odometer_km,acquired_on,courier_id,notes)
            VALUES (:tenant,:id,:name,:make,:model,:plate,:kind,:active,:model_year,:color,
                    :odometer_km,:acquired_on,:courier_id,:notes)
        """), {**values, "tenant": tenant, "id": identity})
        await audit(db, tenant, "fleet_vehicle_created", "delivery_fleet_vehicles", identity)
    return ledger.clean_row(await vehicle_row(db, tenant, identity))


async def change_vehicle(db, tenant, vehicle_id, payload):
    current = await vehicle_row(db, tenant, vehicle_id, lock=True)
    if current["active"] != payload.active:
        check_owner(db)
    await validate_courier(db, tenant, payload.courier_id)
    row = (await db.execute(text("""
        UPDATE delivery_fleet_vehicles SET name=:name,make=:make,model=:model,plate=:plate,kind=:kind,
            active=:active,model_year=:model_year,color=:color,odometer_km=:odometer_km,acquired_on=:acquired_on,
            courier_id=:courier_id,notes=:notes,version=version+1,updated_at=clock_timestamp()
        WHERE tenant_id=:tenant AND id=:vehicle AND version=:expected_version RETURNING *
    """), {**payload.model_dump(), "tenant": tenant, "vehicle": vehicle_id})).mappings().one_or_none()
    if row is None:
        raise HTTPException(409, "O veículo foi alterado. Atualize a tela antes de salvar")
    await audit(db, tenant, "fleet_vehicle_updated", "delivery_fleet_vehicles", vehicle_id)
    return ledger.clean_row(row)


async def update_expense_scope(db, tenant, current, changes):
    if not current.get("fleet_vehicle_id") and not changes.get("fleet_vehicle_id"):
        return
    await require_workspace(db, tenant)
    after = {**current, **changes}
    if not after["fleet_vehicle_id"]:
        raise HTTPException(422, "Mantenha o vínculo da despesa com um veículo para preservar seu histórico")
    if after["fleet_vehicle_id"] != current.get("fleet_vehicle_id"):
        await validate_vehicle_link(db, tenant, after["fleet_vehicle_id"])
    if after["status"] != current["status"] and (
        current["status"] == "cancelled" or after["status"] == "cancelled"
    ):
        check_owner(db)
    if after["fleet_phase"] != current.get("fleet_phase"):
        old = current.get("fleet_phase")
        if old is None and after["fleet_phase"] == "approved":
            raise HTTPException(422, "Registre o orçamento antes de aprová-lo")
        if old == "quote":
            check_owner(db)
            if current["status"] == "cancelled" or after["fleet_phase"] != "approved":
                raise HTTPException(422, "Aprove o orçamento original para convertê-lo em despesa")
        elif old is not None:
            raise HTTPException(422, "A situação de orçamento não pode substituir uma despesa existente")


def vehicle_filter(tenant, *, search="", state="all"):
    conditions = ["v.tenant_id=:tenant"]
    params = {"tenant": tenant}
    if search.strip():
        params["search"] = search.strip()
        params["plate_search"] = search.strip().replace("-", "").replace(" ", "")
        conditions.append("""(
            strpos(lower(v.name),lower(:search))>0 OR strpos(lower(v.make),lower(:search))>0
            OR strpos(lower(v.model),lower(:search))>0 OR strpos(v.plate,upper(:plate_search))>0
        )""")
    if state != "all":
        conditions.append("v.active=:active")
        params["active"] = state == "active"
    return " AND ".join(conditions), params


def cost_scope(tenant, lower, upper, filters):
    where, params = ledger.finance_filter(tenant, lower, upper, kind="expense", category=filters.category)
    where += " AND e.fleet_vehicle_id IS NOT NULL"
    if filters.vehicle_id:
        where += " AND e.fleet_vehicle_id=:vehicle_id"
        params["vehicle_id"] = filters.vehicle_id
    if filters.expense_type:
        where += " AND lower(e.fleet_expense_type)=lower(:expense_type)"
        params["expense_type"] = filters.expense_type
    if filters.plate:
        where += " AND strpos(v.plate,upper(:plate))>0"
        params["plate"] = filters.plate.replace(" ", "").replace("-", "")
    if filters.supplier:
        where += " AND strpos(lower(e.fleet_supplier),lower(:supplier))>0"
        params["supplier"] = filters.supplier
    if filters.situation in {"quote", "approved", "pending"}:
        where += " AND e.status='pending' AND e.fleet_phase=:phase"
        params["phase"] = "expense" if filters.situation == "pending" else filters.situation
    elif filters.situation != "all":
        where += " AND e.status=:fleet_status"
        params["fleet_status"] = filters.situation
    return where, params


COSTS = ledger.FINANCE_TOTALS + """,
    COALESCE(sum(amount_cents) FILTER (WHERE status='pending' AND fleet_phase='quote'),0) AS quoted_cents,
    COALESCE(sum(amount_cents) FILTER (WHERE status='cancelled'),0) AS cancelled_cents,
    count(*) FILTER (WHERE status='pending' AND fleet_phase='quote') AS quote_count
"""
ENTRY_SCOPE = """
    FROM financial_entries e JOIN delivery_fleet_vehicles v ON v.tenant_id=e.tenant_id AND v.id=e.fleet_vehicle_id
"""


async def list_vehicles(db, tenant, filters, *, search="", state="all", offset=0):
    period, lower, upper = await ledger.period_for(db, tenant, filters.start_date, filters.end_date)
    where, params = vehicle_filter(tenant, search=search, state=state)
    total = (await db.execute(text("SELECT count(*) FROM delivery_fleet_vehicles v WHERE " + where), params)).scalar_one()
    costs_where, costs_params = cost_scope(tenant, lower, upper, filters)
    records = (await db.execute(text(f"""
        WITH page AS (
            SELECT v.* FROM delivery_fleet_vehicles v WHERE {where}
            ORDER BY lower(v.name),v.id LIMIT :limit OFFSET :offset
        ), totals AS (
            SELECT e.fleet_vehicle_id,
                COALESCE(sum(e.amount_cents) FILTER (WHERE e.status='paid'),0) AS expense_cents,
                COALESCE(sum(e.amount_cents) FILTER (WHERE e.status='paid' AND e.category='Abastecimento'),0) AS fuel_cents,
                COALESCE(sum(e.amount_cents) FILTER (WHERE e.status='paid' AND e.category='Manutenção'),0) AS maintenance_cents
            FROM financial_entries e JOIN page v ON v.tenant_id=e.tenant_id AND v.id=e.fleet_vehicle_id
            WHERE {costs_where} GROUP BY e.fleet_vehicle_id
        )
        SELECT v.*,c.name AS courier_name,coalesce(t.expense_cents,0) AS expense_cents,
            coalesce(t.fuel_cents,0) AS fuel_cents,coalesce(t.maintenance_cents,0) AS maintenance_cents
        FROM page v
        LEFT JOIN delivery_couriers c ON c.tenant_id=v.tenant_id AND c.id=v.courier_id
        LEFT JOIN totals t ON t.fleet_vehicle_id=v.id
        ORDER BY lower(v.name),v.id
    """), {**params, **costs_params, "limit": PAGE, "offset": offset})).mappings().all()
    return {"items": [ledger.clean_row(row) for row in records], "total": total, "limit": PAGE,
            "offset": offset, "period": period}


async def vehicle_options(db, tenant, *, search="", active_only=True, selected=None):
    where, params = vehicle_filter(tenant, search=search, state="active" if active_only else "all")
    rows = (await db.execute(text("""
        SELECT id,name,plate,active FROM delivery_fleet_vehicles v
        WHERE (""" + where + """) OR (v.tenant_id=:tenant AND v.id=:selected)
        ORDER BY (v.id IS NOT DISTINCT FROM :selected) DESC,lower(v.name),v.id LIMIT 100
    """), {**params, "selected": selected})).mappings().all()
    return {"items": [dict(row) for row in rows]}


async def vehicle_details(db, tenant, vehicle_id):
    row = ledger.clean_row(await vehicle_row(db, tenant, vehicle_id))
    if row["courier_id"]:
        row["courier_name"] = (await db.execute(text("""
            SELECT name FROM delivery_couriers WHERE tenant_id=:tenant AND id=:courier
        """), {"tenant": tenant, "courier": row["courier_id"]})).scalar_one_or_none()
    period, lower, upper = await ledger.period_for(db, tenant)
    amounts = (await db.execute(text("""
        SELECT COALESCE(sum(amount_cents),0) AS lifetime_cents,
            COALESCE(sum(amount_cents) FILTER (WHERE COALESCE(received_at,occurred_at)>=:lower
                    AND COALESCE(received_at,occurred_at)<:upper),0) AS month_cents,
            COALESCE(sum(amount_cents) FILTER (WHERE category='Abastecimento'),0) AS fuel_cents,
            COALESCE(sum(amount_cents) FILTER (WHERE category='Manutenção'),0) AS maintenance_cents
        FROM financial_entries
        WHERE tenant_id=:tenant AND fleet_vehicle_id=:vehicle AND kind='expense' AND status='paid'
    """), {"tenant": tenant, "vehicle": vehicle_id, "lower": lower, "upper": upper})).mappings().one()
    return {**row, **amounts, "month": period}


async def overview(db, tenant, filters):
    period, lower, upper = await ledger.period_for(db, tenant, filters.start_date, filters.end_date)
    where, params = cost_scope(tenant, lower, upper, filters)
    grouped = (await db.execute(text("""
        SELECT v.id AS vehicle_id,v.name AS vehicle_name,v.plate,e.category,
            date_trunc('month',COALESCE(e.received_at,e.occurred_at) AT TIME ZONE :tz)::date AS month,
    """ + COSTS + ENTRY_SCOPE + " WHERE " + where + """
        GROUP BY GROUPING SETS ((v.id,v.name,v.plate),(e.category),(month),())
        ORDER BY month NULLS LAST,v.plate NULLS LAST,e.category NULLS LAST
    """), {**params, "tz": period["timezone"]})).mappings().all()
    vehicle_count = (await db.execute(text("""
        SELECT count(*) AS vehicles,count(*) FILTER (WHERE active) AS active_vehicles
        FROM delivery_fleet_vehicles v WHERE tenant_id=:tenant
            AND (CAST(:selected AS uuid) IS NULL OR id=:selected)
            AND (:plate='' OR strpos(v.plate,upper(:plate))>0)
    """), {"tenant": tenant, "selected": filters.vehicle_id,
            "plate": (filters.plate or "").replace(" ", "").replace("-", "")})).mappings().one()
    total = next(row for row in grouped if not any(row[key] for key in ("vehicle_id", "category", "month")))
    return {"period": period, "totals": {**total, **vehicle_count},
            "vehicles": [dict(row) for row in grouped if row["vehicle_id"]],
            "categories": [dict(row) for row in grouped if row["category"]],
            "months": [dict(row) for row in grouped if row["month"]]}


async def expenses(db, tenant, filters, *, limit=PAGE, offset=0):
    period, lower, upper = await ledger.period_for(db, tenant, filters.start_date, filters.end_date)
    where, params = cost_scope(tenant, lower, upper, filters)
    summary = (await db.execute(text("SELECT " + COSTS + ENTRY_SCOPE + " WHERE " + where), params)).mappings().one()
    records = (await db.execute(text("""
        SELECT e.*,v.name AS fleet_vehicle_name,v.plate AS fleet_plate,
            (SELECT count(*) FROM delivery_fleet_files d
             WHERE d.tenant_id=e.tenant_id AND d.entry_id=e.id AND d.deleted_at IS NULL) AS file_count
    """ + ENTRY_SCOPE + " WHERE " + where + """
        ORDER BY COALESCE(e.received_at,e.occurred_at) DESC,e.id
        LIMIT :limit OFFSET :offset
    """), {**params, "limit": limit, "offset": offset})).mappings().all()
    return {"items": [ledger.clean_row(row) for row in records],
            "summary": dict(summary), "total": summary["count"], "limit": limit, "offset": offset, "period": period}
