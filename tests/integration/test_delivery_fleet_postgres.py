"""Real PostgreSQL: vehicle limits apply to every reservation and dispatch path."""
import asyncio
from uuid import uuid4
import pytest
from sqlalchemy import text
from app.catalog_api import Actor
from app.database import tenant_transaction
from test_delivery_catalog_postgres import business,client,complete_delivery_setup,new_product
from test_delivery_orders_postgres import order_payload,stock
from test_delivery_order_containers_postgres import add_container,transition
from test_delivery_route_batches_postgres import driver_client
from test_onboarding_postgres import onboarding_db  # noqa: F401

pytestmark=pytest.mark.integration

def vehicle(variant,kind="sidecar",weight=112000,units=4,plate=None):
    return {"id":str(uuid4()),"kind":kind,"name":None,"plate":plate,
            "max_weight_g":weight,"allow_mixed":False,"confirmed":True,
            "rules":[{"variant_id":variant,"unit_weight_g":28000,"max_units":units,"return_weight_g":15000}]}

def refs(*orders):
    return {"orders":[{"order_id":o["id"],"expected_revision":o["revision"]} for o in orders],"idempotency_key":uuid4().hex}

async def post_order(admin,base,variant,quantity,customer,**extra):
    address={"street":"Rua sintética","number":"1","neighborhood":"Centro","city":"Campo Grande","state":"MS"}
    payload=await order_payload(admin,base,variant,quantity,mode="delivery",customer_id=customer,address=address,**extra)
    res=await admin.post(base+"/orders",json=payload)
    assert res.status_code==201,res.text
    return res.json()

async def setup(ctx,monkeypatch):
    tenant,actor=await business(ctx,monkeypatch)
    await complete_delivery_setup(ctx,tenant)
    return tenant,actor,f"/api/v1/tenants/{tenant}/delivery",f"/api/v1/entregador/{tenant}"

async def test_concurrent_reservation_and_switch_fences(onboarding_db,monkeypatch):
    ctx=onboarding_db
    tenant,actor,base,portal=await setup(ctx,monkeypatch)
    email="fleet-driver@example.test"
    claims={"role":"member","account_id":str(ctx.other),"email":email,"email_verified":True}
    monkeypatch.setenv("ORION_DELIVERY_ROUTE_V2_TENANTS",str(tenant))
    async with client(actor) as admin,driver_client(claims) as driver:
        product=await admin.post(base+"/catalog",json={**new_product("Gás P13 sintético"),"initial_quantity":16})
        assert product.status_code==201,product.text
        variant=product.json()["variant_id"]
        small,large=vehicle(variant,plate="ABC1D23"),vehicle(variant,"pickup",280000,10)
        courier=await admin.post(base+"/logistics/couriers/enroll",json={"name":"Motorista sintético","email":email,
            "vehicles":[small,large],"idempotency_key":uuid4().hex})
        assert courier.status_code==201,courier.text
        row=courier.json();cid=row["id"];path=base+"/logistics/couriers/"+cid
        assert len(row["vehicles"])==2 and row["active_vehicle_id"] is None
        assert (await driver.put(portal+"/shift",json={"state":"available"})).status_code==409
        assert (await driver.put(portal+"/vehicle",json={"vehicle_id":str(uuid4())})).status_code==404
        assert (await driver.put(portal+"/vehicle",json={"vehicle_id":small["id"]})).status_code==200
        assert (await driver.put(portal+"/shift",json={"state":"available"})).status_code==200
        customer=(await admin.post(base+"/order-customers",json={"name":"Cliente sintético","idempotency_key":uuid4().hex})).json()["id"]
        a,b=[await post_order(admin,base,variant,4,customer) for _ in range(2)]
        assert (await driver.post(portal+"/reservations",json=refs(a,b))).status_code==409
        assert not (await driver.get(portal+"/queue")).json()["orders"]
        attempts=[refs(a),refs(b)]
        result=await asyncio.gather(*[driver.post(portal+"/reservations",json=p) for p in attempts])
        assert sorted(r.status_code for r in result)==[200,409],[(r.status_code,r.text) for r in result]
        i=next(i for i,r in enumerate(result) if r.status_code==200)
        assert (await driver.post(portal+"/reservations",json=attempts[i])).json()==result[i].json()
        data=(await driver.get(portal+"/queue")).json()
        cap=data["vehicle_capacity"];assert cap["weight_g"]==112000 and cap["remaining_g"]==0 and cap["space_percent"]==100
        assert data["available_orders"][0]["capacity_eligible"] is False
        assert (await driver.put(portal+"/vehicle",json={"vehicle_id":large["id"]})).status_code==409
        assert (await driver.put(portal+"/shift",json={"state":"off"})).status_code==409
        assert (await admin.put(path,json={"name":"Motorista sintético","active":True,"expected_revision":row["revision"],"vehicles":[large]})).status_code==409
        reserved=data["orders"][0]
        assert (await driver.post(portal+"/reservations/release",json=refs(reserved))).status_code==200
        assert (await driver.put(portal+"/vehicle",json={"vehicle_id":large["id"]})).status_code==200
        data=(await driver.get(portal+"/queue")).json()
        assert data["vehicle_capacity"]["remaining_g"]==280000
        assert all(o["capacity_eligible"] for o in data["available_orders"])
        assert (await driver.post(portal+"/reservations",json=refs(*data["available_orders"]))).status_code==200
        assert (await driver.get(portal+"/queue")).json()["vehicle_capacity"]["weight_g"]==224000
        assert await stock(admin,base)==(16,8)
        async with client(Actor("member",account_id=ctx.other)) as foreign:
            assert (await foreign.get(path+"/vehicles")).status_code==403
        async with ctx.runtime() as db:
            async with tenant_transaction(db,ctx.a):
                assert not (await db.execute(text("SELECT 1 FROM delivery_vehicle_profiles WHERE courier_id=CAST(:c AS uuid)"),{"c":cid})).first()

async def test_manual_dispatch_offer_and_exchange_unload(onboarding_db,monkeypatch):
    ctx=onboarding_db
    tenant,actor,base,portal=await setup(ctx,monkeypatch)
    email="exchange-driver@example.test"
    claims={"role":"member","account_id":str(ctx.other),"email":email,"email_verified":True}
    async with client(actor) as admin,driver_client(claims) as driver:
        container=await add_container(admin,base,0)
        product=await admin.post(base+"/catalog",json={**new_product("Recipiente sintético"),"initial_quantity":10})
        assert product.status_code==201,product.text
        variant=product.json()["variant_id"]
        v=vehicle(variant,plate="ABC1234")
        response=await admin.post(base+"/logistics/couriers/enroll",json={"name":"Motorista sintético","email":email,
            "vehicles":[v],"idempotency_key":uuid4().hex})
        assert response.status_code==201,response.text
        cid=response.json()["id"];path=base+"/logistics/couriers/"+cid
        assert (await driver.put(portal+"/shift",json={"state":"available"})).status_code==200
        customer=(await admin.post(base+"/order-customers",json={"name":"Cliente sintético","idempotency_key":uuid4().hex})).json()["id"]
        a=await post_order(admin,base,variant,4,customer,container_plan=[{"variant_id":variant,"container_id":container,"exchange_quantity":4,"loan_quantity":0}])
        b=await post_order(admin,base,variant,1,customer)
        assert (await transition(admin,base,a["id"],"offer",a["revision"],courier_id=cid)).status_code==200
        assert (await transition(admin,base,b["id"],"offer",b["revision"],courier_id=cid)).status_code==409
        data=(await driver.get(portal+"/queue")).json()
        assert data["vehicle_capacity"]["weight_g"]==112000
        offered=data["orders"][0]
        response=await driver.post(portal+"/orders/"+a["id"]+"/actions",json={"action":"accept","expected_revision":offered["revision"],"idempotency_key":uuid4().hex})
        assert response.status_code==200,response.text
        data=(await driver.get(portal+"/queue")).json()
        active=data["orders"][0]
        assert (await transition(admin,base,b["id"],"dispatch",b["revision"],courier_id=cid)).status_code==409
        done=await driver.post(portal+"/orders/"+a["id"]+"/actions",json={"action":"complete","expected_revision":active["revision"],
            "received":True,"payment_method":"cash","containers_confirmed":True,"idempotency_key":uuid4().hex})
        assert done.status_code==200,done.text
        cap=(await admin.get(path+"/vehicles")).json()
        assert cap["weight_g"]==60000 and cap["space_percent"]==100 and cap["return_ids"]==[a["id"]]
        assert (await transition(admin,base,b["id"],"dispatch",b["revision"],courier_id=cid)).status_code==409
        assert (await driver.put(portal+"/shift",json={"state":"off"})).status_code==409
        assert (await driver.post(portal+"/vehicle/unload",json={"orders":[str(uuid4())],"checked":True})).status_code==404
        unload={"orders":cap["return_ids"],"checked":True}
        for _ in range(2):
            response=await driver.post(portal+"/vehicle/unload",json=unload)
            assert response.status_code==200,response.text
            assert response.json()["weight_g"]==0
        assert (await transition(admin,base,b["id"],"dispatch",b["revision"],courier_id=cid)).status_code==200
        cap=(await admin.get(path+"/vehicles")).json()
        assert cap["weight_g"]==28000 and cap["remaining_g"]==84000
        assert await stock(admin,base)==(6,1)

async def test_invalid_and_cross_tenant_vehicle_rules(onboarding_db,monkeypatch):
    ctx=onboarding_db
    _,actor,base,_=await setup(ctx,monkeypatch)
    async with client(actor) as admin:
        item=(await admin.post(base+"/catalog",json=new_product())).json()["variant_id"]
        body={"name":"Entregador","vehicles":[vehicle(item,plate="ABC1234")],"idempotency_key":uuid4().hex}
        first=await admin.post(base+"/logistics/couriers",json=body)
        assert first.status_code==201,first.text
        assert (await admin.post(base+"/logistics/couriers",json=body)).json()==first.json()
        duplicate=await admin.post(base+"/logistics/couriers",json={**body,"idempotency_key":uuid4().hex})
        assert duplicate.status_code==409,duplicate.text
        bad=await admin.post(base+"/logistics/couriers",json={**body,"vehicles":[vehicle(str(uuid4()))],"idempotency_key":uuid4().hex})
        assert bad.status_code==422,bad.text
        cid=first.json()["id"]
        assert (await admin.put(base+"/logistics/couriers/"+cid,json={"name":"Entregador","expected_revision":1,"vehicles":[]})).status_code==422
