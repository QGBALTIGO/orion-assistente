"""Synthetic orders in real browser engines. Never uses production customer data."""
from pathlib import Path
from datetime import datetime,timedelta,timezone
from urllib.parse import urlsplit
import json,mimetypes
import pytest
from playwright.sync_api import sync_playwright,expect

STATIC=Path(__file__).resolve().parents[2]/"app/static"
ARTIFACTS=Path("artifacts/driver-order-discovery")
ARTIFACTS.mkdir(parents=True,exist_ok=True)
TENANT="10000000-0000-4000-8000-000000000001"
API=f"/api/v1/entregador/{TENANT}"
GAS="23000000-0000-4000-8000-000000000003"
WATER="23000000-0000-4000-8000-000000000004"
LARGE="23000000-0000-4000-8000-000000000005"
VEHICLE="23000000-0000-4000-8000-000000000001"
IDS=[f"a000000{i}-0000-4000-8000-000000000001" for i in range(1,7)]

def fixture():
    now=datetime.now(timezone.utc)
    vehicle={"id":VEHICLE,"kind":"sidecar","label":"Moto com sidecar","plate":"ABC1D23",
        "image_url":"/panel-assets/delivery-vehicles/sidecar.webp","max_weight_g":112000,
        "allow_mixed":True,"rules":[{"variant_id":GAS,"unit_weight_g":28000,"return_weight_g":15000,"max_units":4},
        {"variant_id":WATER,"unit_weight_g":21000,"return_weight_g":1000,"max_units":6}]}
    cases=[("Centro",GAS,"Gás P13",1,11500,35,1,"cash"),("Centro",GAS,"Gás P13",1,11500,20,3,"pix"),
           ("Centro",GAS,"Gás P13",3,34500,10,10,"cash"),("São Cristóvão",WATER,"Água 20 L",2,4800,8,5,"credit_card"),
           ("Alto",LARGE,"Gás P45",1,42000,6,10,"pix"),("Guanandy",WATER,"Água 20 L",1,1600,3,None,"cash")]
    orders=[]
    for i,(area,variant,name,qty,total,age,band,pay) in enumerate(cases):
        orders.append({"id":IDS[i],"revision":1,"total_cents":total,"created_at":(now-timedelta(minutes=age)).isoformat(),
            "scheduled_at":(now-timedelta(minutes=1)).isoformat() if i in (2,5) else None,
            "address":{"neighborhood":area,"city":"Aquidauana","state":"MS"},
            "items":[{"variant_id":variant,"name":name,"quantity":qty}],"distance_band":band,
            "payment_preference":pay,"pix_state":"confirmed" if i==1 else None,
            "return_units":1 if i==0 else 0,"change_for_cents":15000 if i==0 else None,
            "capacity_eligible":i!=4,"capacity_reason":"Produto sem peso ou capacidade cadastrada neste veículo." if i==4 else None})
    cap={"managed":True,"vehicles":[vehicle],"active_vehicle":vehicle,"return_ids":[],"open_orders":0,"can_switch":True,
         "allowed":True,"weight_g":0,"remaining_g":112000,"used_percent":0,"space_percent":0,"full_quantities":{},"return_quantities":{}}
    return {"name":"Entregador de teste","state":"available","orders":[],"available_orders":orders,"max_stops":5,"route_v2":True,"vehicle_capacity":cap}

@pytest.mark.parametrize("engine,width,height,theme",[
    ("webkit",320,700,"dark"),("webkit",390,844,"light"),("chromium",430,932,"dark"),
    ("chromium",768,1024,"light"),("chromium",1440,900,"dark")])
def test_order_discovery(engine,width,height,theme):
    data=fixture();errors=[];claims=[];state={"reject":False,"fail_queue":False}
    with sync_playwright() as p:
        browser=getattr(p,engine).launch()
        context=browser.new_context(viewport={"width":width,"height":height},color_scheme=theme,service_workers="block",has_touch=width<768)
        page=context.new_page()
        page.add_init_script("""(()=>{
          window.confirm=()=>true;
          const point=()=>({coords:{latitude:-20.45,longitude:-54.6,accuracy:15},timestamp:Date.now()});
          Object.defineProperty(navigator,'geolocation',{value:{watchPosition(ok){setTimeout(()=>ok(point()),20);return 7;},clearWatch(){},getCurrentPosition(ok){setTimeout(()=>ok(point()),10);}}});
        })()""")
        page.on("pageerror",lambda error:errors.append(str(error)))
        def route(r):
            path=urlsplit(r.request.url).path
            def send(d,status=200):return r.fulfill(status=status,content_type="application/json",body=json.dumps(d))
            if path=="/auth/me":return send({"csrf":"synthetic","account_id":"synthetic"})
            if path==API+"/queue":return send({"detail":"Sem conexão"},503) if state["fail_queue"] else send(data)
            if path==API+"/history":return send({"items":[],"totals":{},"has_more":False})
            if path==API+"/location":
                return send({"sharing_key":VEHICLE,"ok":True,"accepted":True})
            if path==API+"/reservations":
                payload=r.request.post_data_json;claims.append(payload)
                selected_ids=[o["order_id"] for o in payload["orders"]]
                if state["reject"]:
                    data["available_orders"]=[o for o in data["available_orders"] if o["id"]!=selected_ids[0]]
                    return send({"detail":"Pedido não está mais disponível. Atualize a fila."},409)
                selected=[o for o in data["available_orders"] if o["id"] in selected_ids]
                if len(selected)!=len(selected_ids):return send({"detail":"Pedido indisponível"},409)
                for o in selected:
                    data["orders"].append({**o,"status":"reserved","revision":o["revision"]+1,"customer_name":"Cliente sintético","address":{**o["address"],"street":"Rua fictícia","number":"1"}})
                data["available_orders"]=[o for o in data["available_orders"] if o["id"] not in selected_ids]
                return send({"orders":data["orders"]})
            if path.startswith("/entregador/") and not path.endswith(".webmanifest"):
                return r.fulfill(status=200,content_type="text/html",body=(STATIC/"orion-delivery-driver.html").read_bytes())
            if path.startswith("/panel-assets/delivery-vehicles/"):
                f=STATIC/"delivery-vehicles"/path.rsplit("/",1)[-1]
            elif path.startswith(("/panel-assets/","/brand/")):
                f=STATIC/path.rsplit("/",1)[-1]
            else:return r.fulfill(status=404,body="")
            if f.is_file():return r.fulfill(status=200,content_type=mimetypes.guess_type(str(f))[0] or "application/octet-stream",body=f.read_bytes())
            return r.fulfill(status=404,body="")
        page.route("https://orion.test/**",route)
        page.goto("https://orion.test/entregador/"+TENANT+"/")
        expect(page.locator("#view-home")).to_be_visible()
        page.get_by_role("navigation").get_by_role("button",name="Pedidos").click()
        view=page.locator("#view-orders")
        cards=view.locator("[data-available-id]")
        card=lambda i:view.locator(f'[data-available-id="{IDS[i]}"]')
        metric=lambda k:view.locator(f'#order-metrics [data-order-filter="{k}"] strong')
        expect(cards).to_have_count(6)
        expect(metric("all")).to_have_text("6")
        expect(metric("fit")).to_have_text("5")
        expect(metric("scheduled")).to_have_text("2")
        expect(metric("groupable")).to_have_text("3")
        expect(card(4).locator("input")).to_be_disabled()
        expect(card(4)).to_contain_text("Não cabe")
        expect(card(0)).to_contain_text("28 kg")
        expect(card(0)).to_contain_text("Recolher 1")
        expect(card(1)).to_contain_text("Pix conferido")
        expect(card(0)).to_contain_text("Até 1 km")
        assert "Rua fictícia" not in view.inner_text()
        assert "Cliente sintético" not in view.inner_text()
        def fits():
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),width
            assert view.locator(".driver-available-card,.driver-order-controls,.driver-order-destination,.driver-order-actions,#order-metrics,.driver-orders-header").evaluate_all("ns=>ns.every(n=>n.scrollWidth<=n.clientWidth+2)"),width
        fits()
        page.screenshot(path=str(ARTIFACTS/f"{engine}-{width}-{theme}-fila.png"),full_page=True,animations="disabled")
        view.locator('#order-metrics [data-order-filter="fit"]').click()
        expect(cards).to_have_count(5)
        view.locator('#order-metrics [data-order-filter="scheduled"]').click()
        expect(cards).to_have_count(2)
        view.locator('#order-metrics [data-order-filter="all"]').click()
        search=view.locator("#available-filter");search.fill("sao cristovao")
        expect(cards).to_have_count(1)
        assert search.evaluate("n=>document.activeElement===n")
        search.fill("xyz");expect(view.get_by_text("Nenhum resultado",exact=True)).to_be_visible()
        view.get_by_role("button",name="Limpar filtros").click()
        expect(cards).to_have_count(6)
        view.locator("#order-sort").select_option("distance")
        expect(cards.first).to_have_attribute("data-available-id",IDS[0])
        expect(cards.last).to_have_attribute("data-available-id",IDS[5])
        view.get_by_role("button",name="Agrupar",exact=True).click()
        expect(view.locator(".driver-order-group")).to_have_count(4)
        view.get_by_role("button",name="Agrupar",exact=True).click()
        card(0).locator("input").check()
        card(2).locator("input").check()
        expect(view.locator("#claim-button")).to_be_enabled()
        card(1).locator("input").check()
        expect(view.locator("#claim-button")).to_be_disabled()
        expect(view.locator("#selection-warning")).to_be_visible()
        view.get_by_role("button",name="Limpar",exact=True).click()
        view.get_by_role("button",name="Sugerir pedidos").click()
        expect(view.locator('input[name="pick"]:checked')).to_have_count(2)
        expect(view.locator("#selection-projection")).to_contain_text("56 kg")
        expect(view.locator("#claim-button")).to_be_enabled()
        page.screenshot(path=str(ARTIFACTS/f"{engine}-{width}-{theme}-selecao.png"),full_page=True,animations="disabled")
        # Lost network must disable mutation and preserve checked selections.
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,get:()=>false});dispatchEvent(new Event('offline'))")
        expect(view.locator("#orders-sync")).to_have_text("Sem conexão")
        expect(view.locator("#claim-button")).to_be_disabled()
        assert not claims
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,get:()=>true});dispatchEvent(new Event('online'))")
        expect(view.locator("#claim-button")).to_be_enabled()
        # A newer revision cannot silently replace a selected order.
        data["available_orders"][0]["revision"]=2
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(card(0).locator("input")).not_to_be_checked()
        expect(view.locator('input[name="pick"]:checked')).to_have_count(1)
        # Competing courier wins; do not navigate or assume an unavailable order.
        state["reject"]=True
        view.locator("#claim-button").click()
        expect(cards).to_have_count(5)
        expect(view).to_be_visible()
        expect(view.locator('input[name="pick"]:checked')).to_have_count(0)
        assert len(claims)==1 and "idempotency_key" in claims[0]
        state["reject"]=False
        view.get_by_role("button",name="Sugerir pedidos").click()
        expect(view.locator("#claim-button")).to_be_enabled()
        view.locator("#claim-button").click()
        expect(page.locator("#view-route")).to_be_visible()
        expect(page.get_by_role("heading",name="Conferir carga")).to_be_visible()
        assert len(claims)==2
        assert all(o["expected_revision"]>=1 for o in claims[-1]["orders"])
        assert not errors,errors
        # A genuinely empty or paused queue has a compact state, not fake data.
        data["available_orders"]=[]
        page.get_by_role("navigation").get_by_role("button",name="Pedidos").click()
        expect(view.get_by_text("Nenhum pedido disponível",exact=True)).to_be_visible()
        expect(view.locator("#order-controls")).to_be_hidden()
        data["state"]="unavailable"
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(view.get_by_text("Pedidos pausados",exact=True)).to_be_visible()
        fits()
        assert not errors,errors
        page.screenshot(path=str(ARTIFACTS/f"{engine}-{width}-{theme}-pausado.png"),full_page=True,animations="disabled")
        context.close();browser.close()
