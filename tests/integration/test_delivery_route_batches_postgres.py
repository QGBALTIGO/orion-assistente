"""Pilot route reservations and loading use real PostgreSQL, never live customers."""
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
from sqlalchemy import text

from fastapi import FastAPI
import httpx
import pytest

from app.delivery_driver_api import router
from app.panel_auth import panel_actor
from test_delivery_catalog_postgres import business, client, complete_delivery_setup, new_product
from test_delivery_orders_postgres import order_payload, stock
from test_onboarding_postgres import onboarding_db  # noqa: F401

pytestmark=pytest.mark.integration

def driver_client(claims):
    app=FastAPI()
    app.include_router(router)
    app.dependency_overrides[panel_actor]=lambda:claims
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="https://orion.test")


async def test_reserve_batch_exclusive_loading_and_legacy_stock(onboarding_db,monkeypatch):
    ctx=onboarding_db
    tenant,actor=await business(ctx,monkeypatch)
    await complete_delivery_setup(ctx,tenant)
    base=f"/api/v1/tenants/{tenant}/delivery"
    root=f"/api/v1/entregador/{tenant}"
    c1={"role":"member","account_id":str(ctx.other),"email":"driver1@example.test","email_verified":True}
    c2={"role":"member","account_id":str(ctx.actor.account_id),"email":"driver2@example.test","email_verified":True}
    address={"street":"Rua sintética","number":"1","neighborhood":"Centro","city":"Campo Grande","state":"MS"}
    def request(orders,**extra):
        return {"orders":orders,"idempotency_key":uuid4().hex,**extra}
    def ref(o):
        return {"order_id":o["id"],"expected_revision":o["revision"]}
    async with client(actor) as admin,driver_client(c1) as d1,driver_client(c2) as d2:
        for claims,driver in ((c1,d1),(c2,d2)):
            courier=await admin.post(base+"/logistics/couriers",json={"name":claims["email"],"idempotency_key":uuid4().hex})
            assert courier.status_code==201,courier.text
            grant=await admin.put(base+"/logistics/couriers/"+courier.json()["id"]+"/portal",json={"email":claims["email"],"expected_revision":0})
            assert grant.status_code==200,grant.text
            assert (await driver.put(root+"/shift",json={"state":"available"})).status_code==200
        # Profile only exposes verified driver's display name and company contact.
        profile=(await d1.get(root+"/profile")).json()
        assert profile["name"]==c1["email"] and profile["company_name"]
        assert set(profile)=={"name","company_name","company_phone"}
        assert (await d2.get(root+"/profile")).json()["name"]==c2["email"]
        async with driver_client({**c1,"email_verified":False}) as denied:
            assert (await denied.get(root+"/profile")).status_code==403
        assert (await d1.get(f"/api/v1/entregador/{ctx.b}/profile")).status_code in (403,404)
        # Both couriers publish simultaneously without cross-account key reuse.
        k1,k2=await asyncio.gather(d1.post(root+"/location"),d2.post(root+"/location"))
        assert k1.status_code==k2.status_code==200
        stamp=datetime.now(timezone.utc)
        gps1={"sharing_key":k1.json()["sharing_key"],"latitude":-20.45,"longitude":-54.60,"observed_at":stamp.isoformat()}
        gps2={**gps1,"sharing_key":k2.json()["sharing_key"],"latitude":-20.46}
        g1,g2=await asyncio.gather(d1.put(root+"/location",json=gps1),d2.put(root+"/location",json=gps2))
        assert g1.status_code==g2.status_code==200,(g1.text,g2.text)
        assert (await d2.put(root+"/location",json=gps1)).status_code==409
        assert (await d1.put(root+"/location",json={**gps1,"observed_at":(stamp-timedelta(minutes=1)).isoformat()})).status_code==422
        ops=(await admin.get(base+"/logistics/positions")).json()
        assert ops["summary"]["fresh_positions"]==2
        assert {row["latitude"] for row in ops["items"]}=={-20.45,-20.46}
        assert (await d1.put(root+"/shift",json={"state":"unavailable"})).status_code==200
        assert (await d1.put(root+"/location",json=gps1)).status_code==409
        ops=(await admin.get(base+"/logistics/positions")).json()
        assert ops["summary"]["fresh_positions"]==1
        assert {row["latitude"] for row in ops["items"]}=={None,-20.46}
        assert (await d1.put(root+"/shift",json={"state":"available"})).status_code==200
        variant=(await admin.post(base+"/catalog",json=new_product())).json()["variant_id"]
        customer=(await admin.post(base+"/order-customers",json={"name":"Cliente sintético","idempotency_key":uuid4().hex})).json()["id"]
        created=[]
        for _ in range(2):
            payload=await order_payload(admin,base,variant,1,mode="delivery",customer_id=customer,address=address)
            res=await admin.post(base+"/orders",json=payload)
            assert res.status_code==201,res.text
            created.append(res.json())
        assert await stock(admin,base)==(5,2)
        assert (await d1.get(root+"/queue")).json()["available_orders"]==[]
        assert (await d1.post(root+"/reservations",json=request([ref(created[0])]))).status_code==403
        monkeypatch.setenv("ORION_DELIVERY_ROUTE_V2_TENANTS",str(tenant))
        avail=(await d1.get(root+"/queue")).json()["available_orders"]
        assert len(avail)==2 and "street" not in avail[0]["address"] and "customer_name" not in avail[0]
        assert all(o["distance_band"] is None for o in avail)
        async with ctx.migration.begin() as db:
            await db.execute(text("""UPDATE delivery_order_details
                SET logistics_snapshot=coalesce(logistics_snapshot,'{}'::jsonb) || '{"tracking_destination":{"latitude":-20.451,"longitude":-54.60}}'::jsonb
                WHERE tenant_id=:t AND order_id=:o"""),{"t":tenant,"o":UUID(created[0]["id"])})
        newkey=(await d1.post(root+"/location")).json()["sharing_key"]
        point={**gps1,"sharing_key":newkey,"observed_at":datetime.now(timezone.utc).isoformat()}
        assert (await d1.put(root+"/location",json=point)).status_code==200
        avail=(await d1.get(root+"/queue")).json()["available_orders"]
        keyed={o["id"]:o for o in avail}
        assert keyed[created[0]["id"]]["distance_band"]==1
        assert keyed[created[1]["id"]]["distance_band"] is None
        assert all("private_destination" not in o and "tracking_destination" not in o and "latitude" not in o["address"]
                   and "street" not in o["address"] and "customer_name" not in o and "phone" not in o for o in avail)
        assert all(o["return_units"]==0 for o in avail)
        async with ctx.migration.begin() as db:
            await db.execute(text("""UPDATE delivery_driver_access SET location_at=now()-interval '31 seconds'
                WHERE tenant_id=:t AND email=:e"""),{"t":tenant,"e":c1["email"]})
        assert all(o["distance_band"] is None for o in (await d1.get(root+"/queue")).json()["available_orders"])
        body1=request([ref(o) for o in created])
        body2=request([ref(created[0])])
        first,second=await asyncio.gather(d1.post(root+"/reservations",json=body1),d2.post(root+"/reservations",json=body2))
        assert sorted([first.status_code,second.status_code])==[200,409],(first.text,second.text)
        if first.status_code!=200:
            row=(await d2.get(root+"/queue")).json()["orders"][0]
            assert (await d2.post(root+"/reservations/release",json=request([ref(row)]))).status_code==200
            avail=(await d1.get(root+"/queue")).json()["available_orders"]
            body1=request([ref(o) for o in avail])
            first=await d1.post(root+"/reservations",json=body1)
        assert first.status_code==200,first.text
        assert (await d1.post(root+"/reservations",json=body1)).json()==first.json()
        route_queue=(await d1.get(root+"/queue")).json()
        reserved=route_queue["orders"]
        assert len(reserved)==2 and all(o["status"]=="reserved" for o in reserved)
        assert route_queue["route_origin"] is None and route_queue["route_progress"]==[]
        byid={o["id"]:o for o in reserved}
        assert byid[created[0]["id"]]["route_point"]=={"latitude":-20.451,"longitude":-54.6}
        assert byid[created[1]["id"]]["route_point"] is None
        assert (await d1.put(root+"/location",json={**point,"observed_at":datetime.now(timezone.utc).isoformat()})).status_code==200
        assert (await d1.get(root+"/queue")).json()["route_origin"]["latitude"]==-20.45
        other_queue=(await d2.get(root+"/queue")).json()
        assert not other_queue["available_orders"] and not other_queue["orders"] and other_queue["route_origin"] is None and not other_queue["route_progress"]
        detail=(await admin.get(base+"/orders/"+reserved[0]["id"])).json()
        assert detail["status"]=="confirmed" and detail["assignment_status"]=="reserved"
        assert detail["assignment_courier_name"]==c1["email"]
        ops=(await admin.get(base+"/logistics/positions")).json()
        assert ops["summary"]["waiting_load"]==2 and ops["summary"]["on_route"]==0
        assert sum(row["waiting_load"] for row in ops["items"])==2
        assert await stock(admin,base)==(5,2)
        assert (await d1.put(root+"/shift",json={"state":"off"})).status_code==409
        bad=request([ref(o) for o in reserved],load=[{"variant_id":variant,"quantity":1}],checked=True)
        assert (await d1.post(root+"/routes/start",json=bad)).status_code==422
        assert all(o["status"]=="reserved" for o in (await d1.get(root+"/queue")).json()["orders"])
        good=request([ref(o) for o in reserved],load=[{"variant_id":variant,"quantity":2}],checked=True)
        assert (await d2.post(root+"/routes/start",json={**good,"idempotency_key":uuid4().hex})).status_code==409
        start=await d1.post(root+"/routes/start",json=good)
        assert start.status_code==200,start.text
        assert (await d1.post(root+"/routes/start",json=good)).json()==start.json()
        assert await stock(admin,base)==(5,2)
        started_queue=(await d1.get(root+"/queue")).json()
        route=started_queue["orders"]
        assert [o["route_position"] for o in route]==[1,2]
        batch=start.json()["route_batch_id"]
        assert started_queue["route_progress"]==[{"id":batch,"total":2,"completed":0,"remaining":2}]
        assert started_queue["route_origin"] is None
        assert not (await d2.get(root+"/queue")).json()["route_progress"]
        for o in route:
            assert (await admin.get(base+"/orders/"+o["id"])).json()["status"]=="dispatched"
        complete={"action":"complete","expected_revision":route[0]["revision"],"received":True,"payment_method":"cash","idempotency_key":uuid4().hex}
        done=await d1.post(root+"/orders/"+route[0]["id"]+"/actions",json=complete)
        assert done.status_code==200,done.text
        assert (await d1.post(root+"/orders/"+route[0]["id"]+"/actions",json=complete)).json()==done.json()
        assert await stock(admin,base)==(4,1)
        remaining=(await d1.get(root+"/queue")).json()
        assert remaining["route_progress"]==[{"id":batch,"total":2,"completed":1,"remaining":1}]
        assert len(remaining["orders"])==1 and remaining["orders"][0]["id"]==route[1]["id"]
        assert (await admin.get(base+"/orders/"+route[0]["id"])).json()["collected_cents"]==1250
        history=(await d1.get(root+"/history")).json()
        assert len(history["items"])==1 and history["totals"]=={"cash":1250}
        assert not (await d2.get(root+"/history")).json()["items"]
        split={"action":"complete","expected_revision":route[1]["revision"],"received":True,"tenders":[{"method":"cash","amount_cents":500},{"method":"debit_card","amount_cents":750}],"idempotency_key":uuid4().hex}
        rejected={**split,"idempotency_key":uuid4().hex,"tenders":[{"method":"pix","amount_cents":500},{"method":"debit_card","amount_cents":750}]}
        assert (await d1.post(root+"/orders/"+route[1]["id"]+"/actions",json=rejected)).status_code==422
        response=await d1.post(root+"/orders/"+route[1]["id"]+"/actions",json=split)
        assert response.status_code==200,response.text
        assert (await d1.post(root+"/orders/"+route[1]["id"]+"/actions",json=split)).json()==response.json()
        assert await stock(admin,base)==(3,0)
        assert (await d1.get(root+"/history")).json()["totals"]=={"cash":1750,"debit_card":750}
        report=(await d1.get(root+"/cash?period=all")).json()
        assert report["total_cents"]==2500 and report["order_count"]==2,report
        assert report["totals"]=={"cash":1750,"debit_card":750}
        assert report["unreceived_count"]==0 and report["filtered_count"]==2
        assert sum(o["received_cents"] for o in report["items"])==2500
        assert all("customer_name" not in o and "phone" not in o and "address" not in o for o in report["items"])
        mixed=(await d1.get(root+"/cash?period=all&method=mixed")).json()
        assert mixed["filtered_count"]==1 and len(mixed["items"][0]["payments"])==2
        assert mixed["total_cents"]==2500
        debit=(await d1.get(root+"/cash?period=all&method=debit_card")).json()
        assert debit["filtered_count"]==1 and debit["items"][0]["received_cents"]==1250
        page=(await d1.get(root+"/cash?period=all&offset=1")).json()
        assert page["total_cents"]==2500 and len(page["items"])==1
        empty=(await d2.get(root+"/cash?period=all")).json()
        assert empty["total_cents"]==0 and empty["order_count"]==0 and empty["items"]==[]
        assert (await d1.get(root+"/cash?period=bad")).status_code==422
        assert (await d1.get(root+"/cash?method=bad")).status_code==422
        assert (await d1.get(root+"/cash?offset=-1")).status_code==422
        async with ctx.migration.begin() as db:
            await db.execute(text("UPDATE delivery_driver_assignments SET updated_at=now()-interval '8 days' WHERE tenant_id=:t AND order_id=:o"),{"t":tenant,"o":UUID(route[0]["id"])})
        recent=(await d1.get(root+"/cash?period=7d")).json()
        assert recent["order_count"]==1 and recent["total_cents"]==1250
        month=(await d1.get(root+"/cash?period=30d")).json()
        assert month["order_count"]==2 and month["total_cents"]==2500
