"""Delivery fleet admin routes protected by the Financeiro permission."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import Field
from sqlalchemy import text

from app import fleet_documents as documents, fleet_expenses as fleet
from app.catalog_api import Actor, authenticate
from app.http_json import json_response
from app.management_api import MAX_EXPORT_ROWS, csv_response, management_session
from app.management_schemas import FLEET_EXPENSE_TYPES


router = APIRouter(prefix="/api/v1/tenants/{tenant_id}/management/finance/fleet", tags=["Controle de Frota"])


class VehicleQuery(fleet.FleetFilters):
    search: str = Field(default="", max_length=120)
    state: fleet.VehicleState = "all"
    offset: int = Field(default=0, ge=0, le=100_000)


class ExpenseQuery(fleet.FleetFilters):
    offset: int = Field(default=0, ge=0, le=100_000)


async def run(actor, tenant_id, operation, *args, write=False, response_status=200, **kwargs):
    async with management_session(tenant_id, actor, write=write) as db:
        await fleet.require_workspace(db, tenant_id)
        result = await operation(db, tenant_id, *args, **kwargs)
    response = result if isinstance(result, Response) else json_response(result, status_code=response_status)
    response.headers.setdefault("Cache-Control", "no-store")
    return response


@router.get("/options")
async def get_options(tenant_id: UUID, actor: Actor = Depends(authenticate)):
    async def options(_db, _tenant):
        return {"categories": FLEET_EXPENSE_TYPES, "vehicle_types": fleet.VEHICLE_LABELS,
                "document_types": documents.DOCUMENT_LABELS}
    return await run(actor, tenant_id, options)


@router.get("/vehicle-options")
async def vehicle_options(tenant_id: UUID, search: str = Query(default="", max_length=120),
                          active_only: bool = True, selected: UUID | None = None,
                          actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, fleet.vehicle_options, search=search, active_only=active_only, selected=selected)


@router.get("/courier-options")
async def courier_options(tenant_id: UUID, search: str = Query(default="", max_length=120),
                          selected: UUID | None = None, actor: Actor = Depends(authenticate)):
    async def options(db, tenant):
        rows = (await db.execute(text("""
            SELECT id,name,active FROM delivery_couriers WHERE tenant_id=:tenant
                AND ((active AND strpos(lower(name),lower(:search))>0) OR id=:selected
                     OR (active AND :search=''))
            ORDER BY (id IS NOT DISTINCT FROM :selected) DESC,lower(name),id LIMIT 100
        """), {"tenant": tenant, "selected": selected, "search": search.strip()})).mappings().all()
        return {"items": [dict(row) for row in rows]}
    return await run(actor, tenant_id, options)


@router.get("/overview")
async def overview(tenant_id: UUID, filters: Annotated[fleet.FleetFilters, Query()],
                   actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, fleet.overview, filters)


@router.get("/vehicles")
async def list_vehicles(tenant_id: UUID, filters: Annotated[VehicleQuery, Query()],
                        actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, fleet.list_vehicles, filters,
                     search=filters.search, state=filters.state, offset=filters.offset)


@router.post("/vehicles", status_code=201)
async def create_vehicle(tenant_id: UUID, payload: fleet.VehicleCreate, actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, fleet.add_vehicle, payload, write=True, response_status=201)


@router.get("/vehicles/{vehicle_id}")
async def vehicle_detail(tenant_id: UUID, vehicle_id: UUID, actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, fleet.vehicle_details, vehicle_id)


@router.put("/vehicles/{vehicle_id}")
async def update_vehicle(tenant_id: UUID, vehicle_id: UUID, payload: fleet.VehicleUpdate,
                         actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, fleet.change_vehicle, vehicle_id, payload, write=True)


@router.get("/expenses")
async def expenses(tenant_id: UUID, filters: Annotated[ExpenseQuery, Query()], actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, fleet.expenses, filters, offset=filters.offset)


@router.get("/expenses/export.csv")
async def export(tenant_id: UUID, filters: Annotated[fleet.FleetFilters, Query()],
                 actor: Actor = Depends(authenticate)):
    async def export_rows(db, tenant, query):
        result = await fleet.expenses(db, tenant, query, limit=MAX_EXPORT_ROWS)
        if result["total"] > MAX_EXPORT_ROWS:
            raise HTTPException(422, "Reduza o período ou aplique filtros antes de exportar")
        labels = {"paid": "Pago", "pending": "Aguardando pagamento", "cancelled": "Cancelado",
                  "quote": "Orçamento pendente", "approved": "Aprovado"}
        def format_money(cents):
            return f"{cents // 100},{cents % 100:02}"

        def row(entry):
            situation = entry["status"]
            if situation == "pending" and entry["fleet_phase"] in {"quote", "approved"}:
                situation = entry["fleet_phase"]
            return (entry["id"], entry["occurred_at"], entry["fleet_vehicle_name"], entry["fleet_plate"],
                    entry["category"], entry["fleet_expense_type"], entry["description"],
                    entry["fleet_supplier"], entry["fleet_odometer_km"], format_money(entry["amount_cents"]),
                    labels[situation], entry["file_count"])
        return csv_response(
            "orion-despesas-frota.csv",
            ("Lançamento", "Data", "Veículo", "Placa", "Categoria", "Tipo", "Descrição", "Fornecedor",
             "Quilometragem", "Valor (R$)", "Situação", "Anexos"),
            (row(entry) for entry in result["items"]),
        )
    return await run(actor, tenant_id, export_rows, filters)


@router.get("/documents/{subject}/{subject_id}")
async def list_documents(tenant_id: UUID, subject: documents.DocumentSubject, subject_id: UUID,
                         actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, documents.list_files, subject, subject_id)


@router.post("/documents/{subject}/{subject_id}", status_code=201)
async def upload_document(tenant_id: UUID, subject: documents.DocumentSubject, subject_id: UUID,
                          request: Request, actor: Actor = Depends(authenticate)):
    payload = await documents.read_upload(request)
    return await run(actor, tenant_id, documents.upload, subject, subject_id, payload, write=True, response_status=201)


@router.get("/documents/{subject}/{subject_id}/{document_id}")
async def download_document(tenant_id: UUID, subject: documents.DocumentSubject, subject_id: UUID,
                            document_id: UUID, actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, documents.download, subject, subject_id, document_id)


@router.delete("/documents/{subject}/{subject_id}/{document_id}")
async def delete_document(tenant_id: UUID, subject: documents.DocumentSubject, subject_id: UUID,
                          document_id: UUID, actor: Actor = Depends(authenticate)):
    return await run(actor, tenant_id, documents.remove, subject, subject_id, document_id, write=True)
