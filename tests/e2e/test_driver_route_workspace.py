"""Driver route workspace with synthetic delivery batches, no live customers."""
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit
import json,mimetypes
import pytest
from playwright.sync_api import sync_playwright,expect
from test_driver_order_discovery import fixture,STATIC,TENANT,API,GAS,WATER,VEHICLE,IDS

ARTIFACTS=Path("artifacts/driver-route-workspace")
ARTIFACTS.mkdir(parents=True,exist_ok=True)
BATCH="00000000-0000-4000-8000-000000000099"

@pytest.mark.parametrize("engine,width,height,theme",[
    ("webkit",320,740,"dark"),("webkit",390,844,"light"),("chromium",430,932,"dark"),
    ("chromium",768,1024,"light"),("chromium",1440,900,"dark")])
def test_route_workspace(engine,width,height,theme):
    data=fixture()
    orders={o["id"]:o for o in data["available_orders"]}
    data["available_orders"]=[]
    # Three stops, two kinds of product, 98 kg and 83.3% configured space.
    rows=[]
    for idx,i,lat,name in [(0,3,-20.48,"Comercial de teste com nome comprido"),(1,0,-20.451,"Maria Sintética"),(2,1,-20.46,"João Sintético")]:
        row={**orders[IDS[i]],"status":"reserved","revision":2,"customer_name":name,
             "route_point":{"latitude":lat,"longitude":-54.6},
             "address":{**orders[IDS[i]]["address"],"street":"Rua de teste com nome bastante longo","number":"42","complement":"Portão azul"},
             "phone":"+5500000000000","operator_note":"Entregar na recepção."}
        if i==0:row.update(containers=True,container_items=[{"name":"Botijão P13","exchange":1,"loan":0}])
        rows.append(row)
    rows[2]["pix_state"]="pending"
    data.update(orders=[],route_progress=[],route_origin={"latitude":-20.45,"longitude":-54.6,"observed_at":datetime.now(timezone.utc).isoformat()})
    cap=data["vehicle_capacity"];cap.update(open_orders=0,weight_g=0,remaining_g=112000,space_percent=0,used_percent=0,full_quantities={})
    calls=[];errors=[];server={"fail":False}
    with sync_playwright() as p:
        browser=getattr(p,engine).launch()
        ctx=browser.new_context(viewport={"width":width,"height":height},color_scheme=theme,service_workers="block",has_touch=width<768)
        page=ctx.new_page()
        page.add_init_script("""(()=>{
          window.confirm=()=>true;
          const point=()=>({coords:{latitude:-20.45,longitude:-54.6,accuracy:15},timestamp:Date.now()});
          Object.defineProperty(navigator,'geolocation',{value:{watchPosition(ok){setTimeout(()=>ok(point()),20);return 7;},clearWatch(){},getCurrentPosition(ok){setTimeout(()=>ok(point()),10);}}});
        })()""")
        page.on("pageerror",lambda error:errors.append(str(error)))
        def handle(r):
            path=urlsplit(r.request.url).path
            def send(d,status=200):return r.fulfill(status=status,content_type="application/json",body=json.dumps(d))
            if path=="/auth/me":return send({"csrf":"synthetic","account_id":"synthetic"})
            if path==API+"/queue":
                if server["fail"]:return send({"detail":"Sem conexão"},503)
                data["route_origin"]["observed_at"]=datetime.now(timezone.utc).isoformat()
                return send(data)
            if path==API+"/history":return send({"items":[],"totals":{},"has_more":False})
            if path==API+"/location":return send({"sharing_key":VEHICLE,"ok":True,"accepted":True})
            if path==API+"/routes/start":
                body=r.request.post_data_json;calls.append(("start",body))
                assert body["checked"] is True
                assert {v["variant_id"]:v["quantity"] for v in body["load"]}=={GAS:2,WATER:2}
                assert [o["order_id"] for o in body["orders"]]==[IDS[0],IDS[1],IDS[3]]
                for pos,ref in enumerate(body["orders"],1):
                    o=next(o for o in data["orders"] if o["id"]==ref["order_id"])
                    assert o["revision"]==ref["expected_revision"]
                    o.update(status="accepted",route_position=pos,route_batch_id=BATCH,revision=o["revision"]+1)
                data["orders"].sort(key=lambda o:o["route_position"])
                data["route_progress"]=[{"id":BATCH,"total":3,"completed":0,"remaining":3}]
                return send({"route_batch_id":BATCH,"orders":data["orders"]})
            if path.endswith("/actions") and path.startswith(API):
                body=r.request.post_data_json;calls.append((body["action"],body))
                o=next(o for o in data["orders"] if o["id"]==path.split("/")[-2])
                assert body["expected_revision"]==o["revision"]
                if body["action"]=="arrive":o.update(status="arrived",revision=o["revision"]+1)
                elif body["action"]=="complete":
                    if o["pix_state"]=="pending":return send({"detail":"Pix pendente"},409)
                    if o.get("containers"):assert body["containers_confirmed"] is True
                    data["orders"].remove(o)
                    progress=data["route_progress"][0];progress["completed"]+=1;progress["remaining"]-=1
                    cap["open_orders"]=len(data["orders"])
                return send({"status":"ok"})
            if path==API+"/vehicle/unload":
                calls.append(("unload",r.request.post_data_json))
                cap.update(return_ids=[],return_quantities={})
                return send(cap)
            if path.startswith("/entregador/") and not path.endswith(".webmanifest"):
                return r.fulfill(status=200,content_type="text/html",body=(STATIC/"orion-delivery-driver.html").read_bytes())
            if path.startswith("/panel-assets/delivery-vehicles/"):
                f=STATIC/"delivery-vehicles"/path.rsplit("/",1)[-1]
            elif path.startswith(("/panel-assets/","/brand/")):
                f=STATIC/path.rsplit("/",1)[-1]
            else:return r.fulfill(status=404,body="")
            if f.is_file():return r.fulfill(status=200,content_type=mimetypes.guess_type(str(f))[0] or "application/octet-stream",body=f.read_bytes())
            return r.fulfill(status=404,body="")
        page.route("https://orion.test/**",handle)
        page.goto("https://orion.test/entregador/"+TENANT+"/")
        page.get_by_role("navigation").get_by_role("button",name="Em rota").click()
        view=page.locator("#view-route")
        expect(view.get_by_text("Nenhuma entrega em rota",exact=True)).to_be_visible()
        expect(view.locator("#route-metrics .os-card")).to_have_count(4)
        def fits(v=view):
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),width
            assert v.locator(".driver-route-header,.driver-route-next,.driver-load-panel,.driver-load-line,.driver-load-stop,.driver-route-payment,.driver-focus-card,#route-metrics").evaluate_all("ns=>ns.every(n=>n.scrollWidth<=n.clientWidth+2)"),width
        def shot(name):
            page.screenshot(path=str(ARTIFACTS/f"{engine}-{width}-{theme}-{name}.png"),full_page=True,animations="disabled")
        fits();shot("vazio")
        data["orders"]=rows[:]
        cap.update(open_orders=3,weight_g=98000,remaining_g=14000,space_percent=83.3,used_percent=87.5,full_quantities={GAS:2,WATER:2})
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(view.get_by_role("heading",name="Conferir carga")).to_be_visible()
        expect(view.locator("#route-state")).to_have_text("Preparação da rota")
        expect(view.locator("#load-sequence article")).to_have_count(3)
        expect(view.locator("#queue article")).to_have_count(0)
        expect(view.locator(".driver-route-capacity")).to_contain_text("98 kg")
        gas=view.get_by_label("Quantidade carregada de Gás P13")
        water=view.get_by_label("Quantidade carregada de Água 20 L")
        start=view.get_by_role("button",name="Iniciar rota")
        gas.fill("1");water.fill("2")
        expect(view.locator("#load-count")).to_have_text("1/2")
        view.get_by_text("Conferi a carga e a capacidade do veículo.").click()
        expect(start).to_be_disabled()
        view.get_by_role("button",name="Aumentar Gás P13").click()
        expect(gas).to_have_value("2")
        expect(view.locator("#load-count")).to_have_text("2/2")
        expect(start).to_be_disabled()
        view.get_by_role("button",name="Sugerir ordem").click()
        expect(view.locator("#route-suggestion")).to_contain_text("linha reta")
        expect(view.locator("#load-sequence article").first).to_have_attribute("data-id",IDS[0])
        expect(view.locator("#load-sequence article").last).to_have_attribute("data-id",IDS[3])
        view.get_by_text("Conferi a carga e a capacidade do veículo.").click()
        expect(start).to_be_enabled()
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(gas).to_have_value("2")
        expect(start).to_be_enabled()
        fits();shot("carga")
        # A changed reservation invalidates the physical confirmation.
        rows[0]["revision"]+=1
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(gas).to_have_value("")
        expect(start).to_be_disabled()
        gas.fill("2");water.fill("2")
        view.get_by_text("Conferi a carga e a capacidade do veículo.").click()
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,get:()=>false});dispatchEvent(new Event('offline'))")
        expect(view.locator("#route-sync")).to_have_text("Sem conexão")
        expect(start).to_be_disabled()
        assert not calls
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,get:()=>true});dispatchEvent(new Event('online'))")
        expect(start).to_be_enabled()
        start.click()
        focus=page.locator("#view-focus")
        expect(focus.get_by_role("heading",name="Maria Sintética")).to_be_visible()
        expect(focus.get_by_text("Levar troco",exact=False)).to_be_visible()
        expect(focus.get_by_text("Recolher",exact=False)).to_be_visible()
        expect(focus.get_by_role("link",name="Navegar")).to_have_attribute("href","https://www.google.com/maps/dir/?api=1&destination=-20.451%2C-54.6")
        fits(focus);shot("entrega")
        focus.get_by_role("button",name="Voltar à rota").click()
        expect(view.locator(".driver-route-progress strong")).to_have_text("0 de 3 entregas concluídas")
        expect(view.locator(".driver-route-stop")).to_have_count(2)
        fits();shot("rota")
        view.get_by_role("button",name="Abrir entrega",exact=True).click()
        focus.get_by_role("button",name="Cheguei ao endereço").click()
        focus.get_by_label("Pagamento recebido").select_option("cash")
        focus.get_by_text("Confirmo o recebimento",exact=False).click()
        focus.get_by_text("Conferi os vasilhames",exact=False).click()
        focus.get_by_role("button",name="Concluir entrega").click()
        expect(focus.get_by_role("heading",name="João Sintético")).to_be_visible()
        focus.get_by_role("button",name="Voltar à rota").click()
        expect(view.locator(".driver-route-progress strong")).to_have_text("1 de 3 entregas concluídas")
        view.get_by_role("button",name="Abrir entrega",exact=True).click()
        focus.get_by_role("button",name="Cheguei ao endereço").click()
        expect(focus.get_by_role("button",name="Concluir entrega")).to_be_disabled()
        rows[2]["pix_state"]="confirmed";rows[2]["revision"]+=1
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(focus.get_by_role("button",name="Concluir entrega")).to_be_enabled()
        # Paused availability does not prevent completing an already dispatched delivery.
        data["state"]="unavailable"
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(focus.get_by_role("button",name="Concluir entrega")).to_be_enabled()
        focus.get_by_role("button",name="Concluir entrega").click()
        expect(focus.get_by_role("heading",name="Comercial de teste com nome comprido")).to_be_visible()
        focus.get_by_role("button",name="Voltar à rota").click()
        expect(view.locator(".driver-route-progress strong")).to_have_text("2 de 3 entregas concluídas")
        assert not errors,errors
        assert [action for action,_ in calls]==["start","arrive","complete","arrive","complete"],calls
        ctx.close();browser.close()
