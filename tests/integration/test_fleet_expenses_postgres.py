"""Fleet and Financeiro exercise the same persisted rows under the runtime role."""

import asyncio
import base64
from io import BytesIO
from types import SimpleNamespace
from uuid import UUID, uuid4

from cryptography.fernet import Fernet
from fastapi import APIRouter, FastAPI, Request
import httpx
from PIL import Image
from pypdf import PdfWriter
import pytest
import pytest_asyncio
from sqlalchemy import text

from app.catalog_api import Actor, authenticate, scoped_account_actor
from app.database import tenant_transaction
from app.fleet_expenses_api import router as fleet_router
from app.management_api import router as management_router
from app.plan_routing import TENANT_PREFIX, feature_for_path, include_plan_router
from plan_fixtures import seed_fixture_plan
from test_delivery_catalog_postgres import business, client as delivery_client, complete_delivery_setup
from test_onboarding_postgres import onboarding_db  # noqa: F401


pytestmark = pytest.mark.integration
PERIOD = {"start_date": "2026-12-01", "end_date": "2026-12-31"}

def sample_pdf():
    buffer = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=160, height=200)
    writer.write(buffer)
    return buffer.getvalue()


PDF = sample_pdf()


def test_fleet_routes_are_registered_with_finance_permission():
    prefix = TENANT_PREFIX + "/management/finance/fleet"
    assert fleet_router.routes
    for route in fleet_router.routes:
        assert route.path.startswith(prefix)
        assert {feature_for_path(route.path[len(TENANT_PREFIX):], method) for method in route.methods} == {"finance.basic"}


def client(actor):
    app = FastAPI()
    api = APIRouter()
    api.include_router(management_router)
    api.include_router(fleet_router)
    include_plan_router(app, api)

    async def synthetic_session(request: Request):
        return await scoped_account_actor(actor.role, actor.account_id, request.path_params.get("tenant_id"))

    app.dependency_overrides[authenticate] = synthetic_session
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://orion.test")


def paths(tenant):
    finance = f"/api/v1/tenants/{tenant}/management/finance"
    return finance, finance + "/fleet"


@pytest_asyncio.fixture
async def workspace(onboarding_db, monkeypatch):
    ctx = onboarding_db
    tenant, owner = await business(ctx, monkeypatch)
    outsider, ctx.fleet_viewer = uuid4(), uuid4()
    async with ctx.migration.begin() as db:
        for identity in (outsider, ctx.fleet_viewer):
            await db.execute(text("""
                INSERT INTO panel_accounts(id,name,email,password_hash)
                VALUES(:id,'Pessoa sintética',:email,'unused-synthetic')
            """), {"id": identity, "email": f"fleet-{identity}@example.test"})
    ctx.accounts.extend((outsider, ctx.fleet_viewer))
    other_ctx = SimpleNamespace(new_actor=Actor("member", account_id=outsider))
    other_tenant, other_owner = await business(other_ctx, monkeypatch, "Outra distribuidora sintética")
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS", f"{tenant},{other_tenant}")
    monkeypatch.setenv("INTEGRATION_FERNET_KEY", Fernet.generate_key().decode())
    for identity in (tenant, other_tenant):
        await complete_delivery_setup(ctx, identity)
    async with ctx.migration.begin() as db:
        ctx.plan_admins.append(await seed_fixture_plan(db, (tenant, other_tenant)))
        for account, role in ((ctx.other, "editor"), (ctx.fleet_viewer, "viewer")):
            await db.execute(text("""
                INSERT INTO tenant_memberships(tenant_id,account_id,role) VALUES(:tenant,:account,:role)
            """), {"tenant": tenant, "account": account, "role": role})
    try:
        yield ctx, tenant, owner, other_tenant, other_owner
    finally:
        async with ctx.migration.begin() as db:
            for table in ("delivery_fleet_files", "financial_entries", "delivery_fleet_vehicles", "delivery_couriers"):
                for identity in (tenant, other_tenant):
                    await db.execute(text(f"DELETE FROM {table} WHERE tenant_id=:tenant"), {"tenant": identity})


def vehicle(plate="ABC-1d23", name="Moto Start 01"):
    return {"name": name, "plate": plate, "kind": "motorcycle", "make": "Honda", "model": "CG 160 Start",
            "active": True, "odometer_km": 12400, "idempotency_key": uuid4().hex}


def expense(vehicle_id, category="Manutenção", expense_type="Troca de óleo", amount=6500, **extra):
    return {"kind": "expense", "description": expense_type, "amount_cents": amount, "category": category,
            "occurred_at": "2026-12-01T12:00:00-04:00", "payment_method": "pix", "status": "paid",
            "fleet_vehicle_id": vehicle_id, "fleet_phase": "expense", "fleet_expense_type": expense_type,
            "fleet_supplier": "Oficina sintética", "idempotency_key": uuid4().hex, **extra}


def successful(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


async def test_costs_history_and_finance_share_each_entry(workspace):
    ctx, tenant, owner, _, _ = workspace
    finance, fleet = paths(tenant)
    vehicle_route = fleet + "/vehicles"
    async with client(owner) as http, delivery_client(owner) as delivery:
        courier = successful(await delivery.post(f"/api/v1/tenants/{tenant}/delivery/logistics/couriers", json={
            "name": "Entregador de avaliação", "idempotency_key": uuid4().hex,
        }), 201)
        options = successful(await http.get(fleet + "/courier-options", params={"search": "avaliação"}))
        assert [row["id"] for row in options["items"]] == [courier["id"]]
        assert successful(await http.get(fleet + "/overview", params=PERIOD))["totals"]["count"] == 0
        assert (await http.post(vehicle_route, json=vehicle("ABC12X4"))).status_code == 422
        request = {**vehicle(), "courier_id": courier["id"]}
        one, two = await asyncio.gather(http.post(vehicle_route, json=request), http.post(vehicle_route, json=request))
        start = successful(one, 201)
        assert start == successful(two, 201) and start["plate"] == "ABC1D23"
        assert (await http.post(vehicle_route, json=vehicle("abc1d23"))).status_code == 409
        fan = successful(await http.post(vehicle_route, json=vehicle("DEF4G56", "Moto Fan")), 201)
        biz = successful(await http.post(vehicle_route, json=vehicle("HIJ-7890", "Moto Biz")), 201)
        changed = await http.put(vehicle_route + "/" + biz["id"], json={
            **{k: v for k, v in vehicle("HIJ7K89", "Moto Biz").items() if k != "idempotency_key"},
            "model": "Biz 125", "expected_version": biz["version"],
        })
        assert successful(changed)["plate"] == "HIJ7K89"
        found = successful(await http.get(vehicle_route, params={**PERIOD, "search": "HIJ-7K89"}))
        assert [item["id"] for item in found["items"]] == [biz["id"]]
        ids = [v["id"] for v in (start, fan, biz)]
        rows = [
            expense(ids[0], "Abastecimento", "Gasolina", 32000, fleet_fuel_ml=50800, fleet_unit_price_mills=6299),
            expense(ids[0]),
            expense(ids[0], "Manutenção", "Pneu", 19000),
            expense(ids[1], "Abastecimento", "Etanol", 28000),
            expense(ids[1], "Manutenção", "Câmara de ar", 4500),
            expense(ids[2], "Abastecimento", "Gasolina", 18000),
        ]
        assert (await http.post(finance, json={**rows[1], "amount_cents": -1})).status_code == 422
        assert (await http.post(finance, json={**rows[1], "fleet_expense_type": "Gasolina"})).status_code == 422
        assert (await http.post(finance, json={**rows[1], "fleet_vehicle_id": str(uuid4())})).status_code == 404
        entries = [successful(await http.post(finance, json=row), 201) for row in rows]
        retry = expense(ids[0], "Outras despesas", "Lavagem", 1400, status="pending")
        duplicates = await asyncio.gather(*(http.post(finance, json=retry) for _ in range(2)))
        other = successful(duplicates[0], 201)
        assert other == successful(duplicates[1], 201)
        assert (await http.post(finance, json={**retry, "amount_cents": 1500})).status_code == 409
        totals = successful(await http.get(fleet + "/overview", params=PERIOD))
        assert totals["totals"]["expense_cents"] == 108000 and totals["totals"]["pending_expense_cents"] == 1400
        assert totals["totals"]["vehicles"] == totals["totals"]["active_vehicles"] == 3
        assert {row["category"]: row["expense_cents"] for row in totals["categories"]} == {
            "Abastecimento": 78000, "Manutenção": 30000, "Outras despesas": 0,
        }
        assert totals["months"][0]["expense_cents"] == 108000
        assert {row["plate"]: row["expense_cents"] for row in totals["vehicles"]} == {
            "ABC1D23": 57500, "DEF4G56": 32500, "HIJ7K89": 18000,
        }
        general = successful(await http.get(finance + "/summary", params=PERIOD))
        assert general["summary"]["expense_cents"] == 108000
        history = successful(await http.get(fleet + "/expenses", params={
            **PERIOD, "plate": "ABC-1D23", "category": "Manutenção", "expense_type": "Troca de óleo",
            "supplier": "oficina", "situation": "paid",
        }))
        assert history["total"] == 1 and history["items"][0]["id"] == entries[1]["id"]
        listing = successful(await http.get(finance, params={**PERIOD, "fleet_only": True, "fleet_vehicle_id": ids[0]}))
        assert {row["id"] for row in listing["items"]} == {entries[i]["id"] for i in (0, 1, 2)} | {other["id"]}
        csv = await http.get(fleet + "/expenses/export.csv", params={**PERIOD, "vehicle_id": ids[0]})
        assert csv.status_code == 200 and "ABC1D23" in csv.text and "DEF4G56" not in csv.text
        entry_path = finance + "/" + entries[1]["id"]
        edit = successful(await http.patch(entry_path, json={"expected_version": 1, "amount_cents": 9000}))
        assert edit["id"] == entries[1]["id"] and edit["version"] == 2
        assert (await http.patch(entry_path, json={"expected_version": 1, "amount_cents": 8000})).status_code == 409
        paid = successful(await http.patch(finance + "/" + other["id"], json={
            "expected_version": 1, "status": "paid",
        }))
        assert paid["status"] == "paid"
        assert successful(await http.get(fleet + "/overview", params=PERIOD))["totals"]["expense_cents"] == 111900
        cancel = await http.request("DELETE", entry_path, json={"expected_version": 2})
        assert successful(cancel)["status"] == "cancelled"
        assert successful(await http.get(finance + "/summary", params=PERIOD))["summary"]["expense_cents"] == 102900
        disable = await http.put(vehicle_route + "/" + ids[0], json={
            **{k: v for k, v in request.items() if k != "idempotency_key"},
            "active": False, "expected_version": start["version"],
        })
        assert successful(disable)["active"] is False
        assert (await http.post(finance, json=expense(ids[0]))).status_code == 409
        assert successful(await http.post(finance, json=rows[0]), 201)["id"] == entries[0]["id"]
        detail = successful(await http.get(vehicle_route + "/" + ids[0]))
        assert detail["lifetime_cents"] == 52400 and detail["courier_name"] == "Entregador de avaliação"
        inactive = successful(await http.get(vehicle_route, params={**PERIOD, "state": "inactive"}))
        assert [row["id"] for row in inactive["items"]] == [ids[0]]
        legacy = {k: v for k, v in expense(None, "Geral", "Conta anterior", 500).items()
                  if not k.startswith("fleet_")}
        old = successful(await http.post(finance, json=legacy), 201)
        assert all(not field.startswith("fleet_") for field in old)
        assert successful(await http.get(finance + "/summary", params=PERIOD))["summary"]["expense_cents"] == 103400
    async with ctx.migration.connect() as db:
        counts = (await db.execute(text("""
            SELECT count(*),count(fleet_vehicle_id) FROM financial_entries WHERE tenant_id=:tenant
        """), {"tenant": tenant})).one()
        assert tuple(counts) == (8, 7)


def document(kind, filename, media_type, raw):
    return {"kind": kind, "filename": filename, "media_type": media_type, "data_base64": base64.b64encode(raw).decode()}


async def test_quote_and_private_documents_share_permissions_and_history(workspace):
    ctx, tenant, owner, other_tenant, other_owner = workspace
    finance, fleet = paths(tenant)
    other_finance, other_fleet = paths(other_tenant)
    picture = BytesIO()
    Image.new("RGB", (8, 8), "#2878ff").save(picture, "PNG")
    png = picture.getvalue()
    pdf = document("quote", "Orçamento sintético.pdf", "application/pdf", PDF)
    image = document("photo", "Serviço.png", "image/png", png)
    async with client(owner) as http, client(other_owner) as foreign, client(ctx.actor) as standard, \
            client(Actor("member", account_id=ctx.other)) as editor, \
            client(Actor("member", account_id=ctx.fleet_viewer)) as viewer:
        vehicle_row = successful(await editor.post(fleet + "/vehicles", json=vehicle()), 201)
        assert (await viewer.post(fleet + "/vehicles", json=vehicle("XYZ-6789"))).status_code == 403
        assert (await editor.put(fleet + "/vehicles/" + vehicle_row["id"], json={
            **{k: v for k, v in vehicle().items() if k != "idempotency_key"},
            "active": False, "expected_version": 1,
        })).status_code == 403
        successful(await foreign.post(other_fleet + "/vehicles", json=vehicle()), 201)
        assert (await foreign.get(fleet + "/overview")).status_code == 403
        assert (await foreign.get(other_fleet + "/vehicles/" + vehicle_row["id"])).status_code == 404
        assert (await foreign.post(other_finance, json=expense(vehicle_row["id"]))).status_code == 404
        assert (await standard.get(paths(ctx.a)[1] + "/options")).status_code == 403
        assert (await http.post(finance, json=expense(vehicle_row["id"], fleet_phase="approved"))).status_code == 422
        quote = successful(await editor.post(finance, json=expense(
            vehicle_row["id"], amount=15000, fleet_phase="quote", status="pending",
        )), 201)
        approved_payload = {"expected_version": 1, "fleet_phase": "approved"}
        entry_path = finance + "/" + quote["id"]
        files = fleet + "/documents/entries/" + quote["id"]
        quote_totals = successful(await http.get(fleet + "/overview", params=PERIOD))["totals"]
        assert (quote_totals["quote_count"], quote_totals["quoted_cents"], quote_totals["expense_cents"]) == (1, 15000, 0)
        assert successful(await http.get(finance + "/summary", params=PERIOD))["summary"]["pending_expense_cents"] == 0
        assert (await editor.patch(entry_path, json=approved_payload)).status_code == 403
        assert (await editor.patch(entry_path, json={"expected_version": 1, "status": "paid"})).status_code == 422
        assert (await editor.request("DELETE", entry_path, json={"expected_version": 1})).status_code == 403
        assert (await viewer.post(files, json=pdf)).status_code == 403
        assert (await http.post(files, json={**pdf, "data_base64": "dGV4dA=="})).status_code == 422
        malformed = document("quote", "Incompleto.pdf", "application/pdf", b"%PDF-1.4\n%%EOF\n")
        assert (await http.post(files, json=malformed)).status_code == 422
        assert (await http.post(files, json=document("photo", "x.svg", "image/svg+xml", b"<svg/>"))).status_code == 422
        assert (await http.post(files, headers={"Content-Length": "12000000"}, json=pdf)).status_code == 413
        receipt = successful(await editor.post(files, json=pdf), 201)
        assert successful(await editor.post(files, json=pdf), 201)["id"] == receipt["id"]
        photo = successful(await editor.post(files, json=image), 201)
        photo_path = fleet + "/documents/vehicles/" + vehicle_row["id"]
        assert (await http.post(photo_path, json=pdf)).status_code == 422
        vehicle_photo = successful(await http.post(photo_path, json={**image, "kind": "vehicle_photo"}), 201)
        assert (await http.get(photo_path + "/" + vehicle_photo["id"])).content == png
        assert len(successful(await viewer.get(files))["items"]) == 2
        assert (await viewer.get(files + "/" + photo["id"])).headers["Content-Disposition"].startswith("inline")
        assert (await editor.delete(files + "/" + photo["id"])).status_code == 403
        assert (await foreign.get(files + "/" + photo["id"])).status_code == 403
        assert (await foreign.get(other_fleet + "/documents/entries/" + quote["id"] + "/" + photo["id"])).status_code == 404
        approval = successful(await http.patch(entry_path, json=approved_payload))
        assert approval["id"] == quote["id"] and approval["version"] == 2
        approved = successful(await http.get(fleet + "/overview", params={**PERIOD, "situation": "approved"}))["totals"]
        assert (approved["pending_expense_cents"], approved["expense_cents"], approved["quote_count"]) == (15000, 0, 0)
        paid = successful(await editor.patch(entry_path, json={"expected_version": 2, "status": "paid"}))
        assert paid["id"] == quote["id"] and paid["version"] == 3
        ledger = successful(await http.get(finance, params={**PERIOD, "fleet_only": True}))
        assert [row["id"] for row in ledger["items"]] == [quote["id"]]
        assert successful(await http.get(fleet + "/expenses", params=PERIOD))["items"][0]["file_count"] == 2
    async with client(owner) as restarted_http:
        response = await restarted_http.get(files + "/" + receipt["id"])
        assert response.status_code == 200 and response.content == PDF
        assert response.headers["Content-Disposition"].startswith("attachment")
        assert "no-store" in response.headers["Cache-Control"]
        assert (await restarted_http.get(files + "/" + photo["id"])).content == png
        new_row = successful(await restarted_http.post(finance, json=expense(vehicle_row["id"])), 201)
        other_files = fleet + "/documents/entries/" + new_row["id"]
        assert (await restarted_http.get(other_files + "/" + receipt["id"])).status_code == 404
        successful(await restarted_http.delete(files + "/" + photo["id"]))
        assert (await restarted_http.get(files + "/" + photo["id"])).status_code == 404
    async with ctx.runtime() as db:
        async with tenant_transaction(db, UUID(str(tenant))):
            stored = (await db.execute(text("""
                SELECT encrypted_content FROM delivery_fleet_files WHERE id=CAST(:id AS uuid)
            """), {"id": receipt["id"]})).scalar_one()
            assert PDF not in stored and len(stored) == len(PDF) + 16
        async with tenant_transaction(db, other_tenant):
            invisible = (await db.execute(text("""
                SELECT count(*) FROM delivery_fleet_files WHERE id=CAST(:id AS uuid)
            """), {"id": receipt["id"]})).scalar_one()
            assert invisible == 0
