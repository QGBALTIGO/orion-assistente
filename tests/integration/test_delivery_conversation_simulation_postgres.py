"""Run opt-in buyer simulations against a disposable database, never a production tenant."""

import json
import os
from contextlib import AsyncExitStack
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text
from test_delivery_catalog_postgres import business, complete_delivery_setup
from test_onboarding_postgres import onboarding_db  # noqa: F401

from app import (
    delivery_catalog as catalog,
)
from app import (
    delivery_containers as containers,
)
from app import (
    delivery_logistics as logistics,
)
from app import delivery_manual_pix
from app import (
    delivery_storefront as store,
)
from app.catalog_api import Actor
from app.database import tenant_transaction
from app.tenant_access import TenantAccess
from scripts.delivery_simulation_cases import NEIGHBORHOODS, PRODUCTS, SHOPS, STANDARD_PRODUCTS
from scripts.simulate_delivery_conversations import (
    local_database_environment,
    record_operations,
    run_campaign,
)

pytestmark = pytest.mark.integration


@pytest.fixture
def local_simulation():
    output = os.environ.get("ORION_SIMULATION_OUTPUT")
    if not output:
        pytest.skip(
            "Run the explicit simulation CLI to select a disposable database and output directory"
        )
    if not local_database_environment(os.environ):
        pytest.fail("Each role must point to the same supported local test database")
    return Path(output)


async def configure(db, tenant, owner, company):
    profile = SHOPS.get(company)
    delivery = company == "bairros" or (profile is not None and profile.mode == "delivery")
    access = TenantAccess("owner", owner.account_id)
    pix_key = f"recebimento-{company}@orion.invalid"
    await delivery_manual_pix.save_settings(
        db,
        tenant,
        access,
        delivery_manual_pix.Settings(
            expected_revision=0,
            key_type="email",
            key=pix_key,
            holder="Distribuidora sintética " + company,
        ),
    )
    if delivery:
        await logistics.save_policy(
            db,
            tenant,
            access,
            logistics.PolicyUpdate(
                expected_revision=0,
                coverage_mode="areas",
                scheduling_enabled=True,
                windows=[{"weekday": day, "start": "08:00", "end": "18:00"} for day in range(7)],
                areas=[
                    {
                        "city": "Campo Grande",
                        "state": "MS",
                        "neighborhood": n,
                        "fee_cents": c,
                    }
                    for n, c in NEIGHBORHOODS.items()
                ]
                + [
                    {
                        "city": "Campo Grande",
                        "state": "MS",
                        "neighborhood": "Bairro de Encomendas",
                        "fee_cents": 800,
                        "minimum_cents": 5000,
                        "free_from_cents": 15000,
                    },
                    {
                        "city": "Campo Grande",
                        "state": "MS",
                        "neighborhood": "Bairro Distante",
                        "kind": "excluded",
                    },
                ],
            ),
        )
    await store.save_store(
        db,
        tenant,
        access,
        store.Storefront(
            revision=0,
            slug="sim-" + uuid4().hex[:12],
            title=profile.name if profile else "Distribuidora sintética " + company,
            enabled=False,
            accepting_orders=profile.accepting_orders if profile else True,
            allow_delivery=delivery,
            allow_pickup=profile is None or profile.mode == "pickup",
            pickup_details="Rua do Depósito, 90, Campo Grande, MS",
            payment_methods=["cash", "pix", "debit_card"],
        ),
    )
    exchange_containers = {}
    if profile is None:
        jug = await containers.create(
            db, tenant, access,
            containers.ContainerCreate(
                kind="jug", name="Galão de teste de 20 litros", quantity=35,
                idempotency_key="sim-" + company + "-jug-20l",
            ),
        )
        cylinder = await containers.create(
            db, tenant, access,
            containers.ContainerCreate(
                kind="cylinder", name="Casco sintético P13", quantity=16,
                idempotency_key="sim-" + company + "-casco-p13",
            ),
        )
        exchange_containers = {"water20": jug["id"], "p13": cylinder["id"]}
    ids, prices = {}, {}
    offered = STANDARD_PRODUCTS if profile is None else {
        key: item for key, item in PRODUCTS.items() if key.startswith(company + "-")
    }
    for key, item in offered.items():
        price = item.cents + (110 if delivery else 0)
        result = await catalog.create_item(
            db,
            tenant,
            access,
            catalog.ProductCreate(
                product={"name": item.name, "active": key != "inactive"},
                variant={
                    "name": "Padrão",
                    "sku": "SIM-" + key,
                    "active": key != "inactive",
                    "unit_price_cents": price,
                    "price_kind": "fixed",
                },
                details={
                    "category": item.category,
                    "exchange_container_id": exchange_containers.get(key),
                },
                initial_quantity=item.quantity,
                idempotency_key="sim-" + company + "-product-" + key,
            ),
        )
        ids[str(result["variant_id"])] = key
        prices[key] = price
    carried_variant = next((variant for variant, sku in ids.items() if sku == "water20"), next(iter(ids)))
    for kind, capacity, units in (("sidecar", 60000, 2), ("pickup", 300000, 12)):
        vehicle = uuid4()
        courier = await logistics.create_courier(
            db,
            tenant,
            access,
            logistics.CourierCreate(
                idempotency_key="sim-" + company + "-courier-" + kind,
                name="Entregador de teste " + kind,
                active_vehicle_id=vehicle,
                vehicles=[
                    {
                        "id": vehicle,
                        "kind": kind,
                        "max_weight_g": capacity,
                        "allow_mixed": kind == "pickup",
                        "confirmed": True,
                        "rules": [
                            {
                                "variant_id": carried_variant,
                                "unit_weight_g": 21000 if profile is None else 1000,
                                "return_weight_g": 1000 if profile is None else None,
                                "max_units": units,
                            }
                        ],
                    }
                ],
            ),
        )
        assert courier["vehicle_capacity_managed"] and str(courier["active_vehicle_id"]) == str(vehicle)
    return {"tenant": tenant, "sku_by_id": ids, "prices": prices, "pix_key": pix_key}


async def test_adaptive_buyers(local_simulation, onboarding_db, monkeypatch):  # noqa: F811
    ctx = onboarding_db
    monkeypatch.setenv("INTEGRATION_FERNET_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("PUBLIC_SITE_SIGNING_KEY", "delivery-simulation-synthetic-" + uuid4().hex)
    extra_accounts = {company: uuid4() for company in SHOPS}
    async with ctx.migration.begin() as db:
        for company, account in extra_accounts.items():
            await db.execute(text("""INSERT INTO panel_accounts(id,name,email,password_hash)
                VALUES(:id,:name,:email,'unused-synthetic')"""),
                {"id": account, "name": SHOPS[company].name, "email": f"extreme-{account}@example.test"})
    ctx.accounts.extend(extra_accounts.values())
    companies = {}
    for name, actor in (
        ("balcao", ctx.new_actor),
        ("bairros", Actor("member", account_id=ctx.other)),
        *((company, Actor("member", account_id=account)) for company, account in extra_accounts.items()),
    ):
        tenant, owner = await business(
            SimpleNamespace(**{**vars(ctx), "new_actor": actor}),
            monkeypatch,
            "Distribuidora de simulação " + name,
        )
        await complete_delivery_setup(ctx, tenant)
        companies[name] = (tenant, owner)
    monkeypatch.setenv(
        "ORION_DELIVERY_PREVIEW_TENANTS",
        ",".join(str(t) for t, _ in companies.values()),
    )
    dbs, fixtures = {}, {}
    async with AsyncExitStack() as stack:
        stack.enter_context(record_operations())
        for company, (tenant, owner) in companies.items():
            db = await stack.enter_async_context(ctx.runtime())
            await stack.enter_async_context(tenant_transaction(db, tenant))
            await db.begin_nested()
            dbs[company] = db
            fixtures[company] = await configure(db, tenant, owner, company)
        summary = await run_campaign(
            dbs,
            fixtures,
            local_simulation,
            per_family=int(os.environ.get("ORION_SIMULATION_PER_FAMILY", "48")),
            text_limit=int(os.environ.get("ORION_SIMULATION_TEXT_LIMIT", "0")),
            seed=int(os.environ.get("ORION_SIMULATION_SEED", "409")),
            model=os.environ.get("ORION_SIMULATION_LOCAL_BUYER"),
        )
        for db in dbs.values():
            await db.get_nested_transaction().rollback()
    print(json.dumps(summary, ensure_ascii=False))
    assert not summary["failure_reasons"], f"See {local_simulation}/summary.json and conversations.jsonl"
