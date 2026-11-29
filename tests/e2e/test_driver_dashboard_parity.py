"""Real driver portal with the actual shared dashboard CSS, synthetic data."""
from pathlib import Path
import json
import mimetypes
from urllib.parse import urlsplit
import pytest
from playwright.sync_api import sync_playwright, expect

STATIC=Path(__file__).resolve().parents[2]/"app/static"
TENANT="10000000-0000-4000-8000-000000000001"
API=f"/api/v1/entregador/{TENANT}"
VEHICLE="23000000-0000-4000-8000-000000000001"
VARIANT="23000000-0000-4000-8000-000000000003"
ORDER="23000000-0000-4000-8000-000000000004"
ARTIFACTS=Path("artifacts/driver-dashboard")
ARTIFACTS.mkdir(parents=True,exist_ok=True)

@pytest.mark.parametrize("engine,width,height,theme",[
    ("webkit",320,568,"dark"),("webkit",390,844,"light"),("chromium",430,932,"dark"),
    ("chromium",768,1024,"light"),("chromium",1440,900,"dark")])
def test_home_states_and_layout(engine,width,height,theme):
    vehicle={"id":VEHICLE,"kind":"sidecar","label":"Moto com sidecar","plate":"ABC1D23",
        "image_url":"/panel-assets/delivery-vehicles/sidecar.webp","max_weight_g":112000,
        "allow_mixed":False,"rules":[{"variant_id":VARIANT,"unit_weight_g":28000,"return_weight_g":15000,"max_units":4}]}
    order={"id":ORDER,"revision":1,"total_cents":123456,"address":{"neighborhood":"Centro","street":"Rua de nome muito longo","number":"10","city":"Campo Grande","state":"MS"},"items":[{"variant_id":VARIANT,"name":"Gás P13","quantity":1}],"capacity_eligible":True,"customer_name":"Cliente com nome bastante comprido","status":"accepted"}
    state={"managed":True,"vehicles":[vehicle],"active_vehicle":None,"return_ids":[],"open_orders":0,"can_switch":True,"allowed":False,"reason":"Selecione um veículo com capacidade configurada antes de assumir pedidos."}
    data={"name":"EntregadorComUmNomeExcepcionalmenteComprido Silva","state":"off","orders":[],"available_orders":[],"max_stops":5,"route_v2":True,"vehicle_capacity":state}
    calls=[];errors=[]
    with sync_playwright() as pw:
        browser=getattr(pw,engine).launch()
        context=browser.new_context(viewport={"width":width,"height":height},color_scheme=theme,service_workers="block",has_touch=width<768)
        page=context.new_page()
        page.add_init_script("""Object.defineProperty(navigator,\'geolocation\',{value:{watchPosition(ok){setTimeout(()=>ok({coords:{latitude:-20.45,longitude:-54.6,accuracy:15},timestamp:Date.now()}),20);return 7;},clearWatch(){},getCurrentPosition(ok){ok({coords:{latitude:-20.45,longitude:-54.6,accuracy:15},timestamp:Date.now()});}}})""")
        page.on("pageerror",lambda e:errors.append(str(e)))
        def route(r):
            path=urlsplit(r.request.url).path
            def send(d):return r.fulfill(status=200,content_type="application/json",body=json.dumps(d))
            if path=="/auth/me":return send({"csrf":"synthetic","account_id":"synthetic"})
            if path==API+"/queue":return send(data)
            if path==API+"/history":return send({"items":[{"id":ORDER,"total_cents":1250,"completed_at":"2026-11-29T14:00:00Z","payments":[]}],"totals":{},"has_more":True})
            if path==API+"/vehicle":
                calls.append((path,r.request.post_data_json))
                state.update(active_vehicle=vehicle,allowed=True,reason=None,weight_g=0,remaining_g=112000,used_percent=0,space_percent=0,full_quantities={},return_quantities={})
                return send(state)
            if path==API+"/shift":
                calls.append((path,r.request.post_data_json))
                data["state"]=r.request.post_data_json["state"]
                return send({"state":data["state"]})
            if path==API+"/location":
                calls.append((path,r.request.method))
                return send({"sharing_key":VEHICLE,"ok":True})
            if path==API+"/vehicle/unload":
                calls.append((path,r.request.post_data_json))
                state.update(return_ids=[],return_quantities={},weight_g=0,remaining_g=112000,used_percent=0,space_percent=0,can_switch=True)
                return send(state)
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
        page.on("dialog",lambda d:d.accept())
        page.goto("https://orion.test/entregador/"+TENANT+"/")
        home=page.locator("#view-home")
        expect(home.locator("#stats>button")).to_have_count(4)
        expect(home.locator("#stats")).to_contain_text("100+")
        expect(home.locator("#shift-state")).to_have_text("Fora do expediente")
        expect(home.get_by_role("button",name="Selecionar veículo")).to_be_visible()
        expect(home.locator("#next-delivery")).to_contain_text("Nenhuma rota em andamento")
        assert not home.get_by_text("Tudo pronto").count()
        assert not home.get_by_text("Meu caixa").count()
        assert not home.locator("#stats p,#stats small").count()
        def fit():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2")
            assert home.locator(".os-delivery-dashboard-header,#stats,#driver-vehicle,#next-delivery").evaluate_all("ns=>ns.every(n=>n.scrollWidth<=n.clientWidth+2)")
            assert home.locator("#stats>button").evaluate_all("ns=>ns.every(n=>n.scrollWidth<=n.clientWidth+2)")
            assert home.locator("#stats").evaluate("n=>getComputedStyle(n).gridTemplateColumns.split(' ').length")== (4 if width>=1000 else 2)
            if width<860:
                nav=page.locator(".nav").bounding_box()
                assert nav["y"]+nav["height"]<=height+2,nav
        fit()
        page.screenshot(path=str(ARTIFACTS/f"{engine}-{width}-{theme}-off.png"),full_page=True)
        home.get_by_role("button",name="Selecionar veículo").click()
        expect(home.locator("#vehicle-form select")).to_be_focused()
        home.locator("#vehicle-form select").select_option(VEHICLE)
        home.get_by_role("button",name="Confirmar veículo").click()
        expect(home.get_by_role("button",name="Iniciar expediente")).to_be_visible()
        expect(home.locator("#driver-vehicle")).to_contain_text("112 kg")
        expect(home.locator("#driver-vehicle img")).to_be_visible()
        expect(home.locator("#driver-vehicle img")).to_have_js_property("complete",True)
        assert home.locator("#driver-vehicle img").evaluate("n=>n.naturalWidth>0")
        assert not home.locator("#driver-vehicle details").evaluate("n=>n.open")
        home.get_by_role("button",name="Iniciar expediente").click()
        expect(home.locator("#shift-state")).to_have_text("Disponível para pedidos")
        expect(home.get_by_role("button",name="Pausar pedidos")).to_be_visible()
        page.wait_for_function("()=>document.querySelector(\"#shift-state\").dataset.gps===\"normal\"")
        page.wait_for_timeout(300)
        assert (API+"/location","POST") in calls and (API+"/location","PUT") in calls
        expect(home.locator("#home-geo-status")).to_be_hidden()
        assert page.get_by_role("button",name="Parar GPS",exact=True).count()==0
        data["available_orders"]=[order,{**order,"id":"00000000-0000-4000-8000-000000000099","capacity_eligible":False}]
        # Exercise the normal online refresh event without waiting for the polling interval.
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(home.locator("#stats>button").first.locator("strong")).to_have_text("1")
        expect(home.locator("#next-delivery")).to_contain_text("1 pedido(s) disponível(is)")
        data["max_stops"]=0
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(home.locator("#stats>button").first.locator("strong")).to_have_text("0")
        data["max_stops"]=5
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(home.locator("#stats>button").first.locator("strong")).to_have_text("1")
        fit()
        data["orders"]=[order];data["available_orders"]=[]
        state.update(open_orders=1,can_switch=False,weight_g=112000,remaining_g=0,used_percent=100,space_percent=100,full_quantities={VARIANT:4})
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(home.locator("#next-delivery")).to_contain_text(order["customer_name"])
        expect(home.locator("#driver-vehicle progress")).to_have_count(2)
        expect(home.locator("#driver-vehicle progress").first).to_have_attribute("value","100")
        assert home.locator("#vehicle-form").count()==0
        fit()
        page.screenshot(path=str(ARTIFACTS/f"{engine}-{width}-{theme}-route.png"),full_page=True)
        home.get_by_role("button",name="Continuar entrega").click()
        expect(page.locator("#view-focus")).to_be_visible()
        page.get_by_role("button",name="Voltar à rota").click()
        page.get_by_role("navigation").get_by_role("button",name="Dashboard").click()
        data["orders"]=[];state.update(open_orders=0,return_ids=[ORDER],return_quantities={VARIANT:2},full_quantities={},weight_g=30000,remaining_g=82000,used_percent=26.8,space_percent=50)
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(home.locator("#driver-vehicle")).to_contain_text("2 vasilhame(s) a descarregar")
        home.get_by_role("button",name="Confirmar descarga").click()
        expect(home.locator("#driver-vehicle")).not_to_contain_text("vasilhame(s) a descarregar")
        assert calls[-1]==(API+"/vehicle/unload",{"orders":[ORDER],"checked":True})
        home.get_by_role("button",name="Pausar pedidos").click()
        expect(home.locator("#shift-state")).to_have_text("Indisponível para novos pedidos")
        expect(home.locator("#home-geo-status")).to_be_hidden()
        home.get_by_role("button",name="Ficar disponível").click()
        expect(home.locator("#shift-state")).to_have_text("Disponível para pedidos")
        data["vehicle_capacity"]={"managed":False,"allowed":True,"vehicles":[],"active_vehicle":None}
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(home.locator("#driver-vehicle")).to_contain_text("Veículo não cadastrado")
        fit()
        assert not errors,errors
        context.close();browser.close()


@pytest.mark.parametrize("engine",["chromium","webkit"])
def test_unified_gps_reload_offline_pause_and_permission(engine):
    data={"name":"Entregador Sintético","state":"available","orders":[],"available_orders":[],"max_stops":5,"route_v2":True,"vehicle_capacity":{"managed":False,"allowed":True,"vehicles":[],"active_vehicle":None}}
    calls=[];errors=[];server={"key":None,"reject":False,"fail_shift":False}
    with sync_playwright() as pw:
        browser=getattr(pw,engine).launch()
        context=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=context.new_page()
        page.add_init_script("""(()=>{
          let online=true,watcher=null,deny=false;
          window.qaGPS={watch:0,clear:0,reads:0,confirms:0};
          window.confirm=()=>{window.qaGPS.confirms++;return true;};
          Object.defineProperty(navigator,'onLine',{configurable:true,get:()=>online});
          window.qaOnline=v=>{online=v;dispatchEvent(new Event(v?'online':'offline'));};
          const point=()=>({coords:{latitude:-20.45,longitude:-54.6,accuracy:10},timestamp:Date.now()});
          window.qaFix=()=>watcher?.ok(point());
          window.qaDeny=()=>{deny=true;watcher?.fail({code:1});};
          Object.defineProperty(navigator,'geolocation',{value:{
            watchPosition(ok,fail){window.qaGPS.watch++;watcher={ok,fail};setTimeout(()=>deny?fail({code:1}):ok(point()),15);return 1;},
            clearWatch(){window.qaGPS.clear++;watcher=null;},
            getCurrentPosition(ok,fail){window.qaGPS.reads++;setTimeout(()=>deny?fail({code:1}):ok(point()),10);}
          }});
        })()""")
        page.on("pageerror",lambda e:errors.append(str(e)))
        def route(r):
            path=urlsplit(r.request.url).path
            def send(d,status=200):return r.fulfill(status=status,content_type="application/json",body=json.dumps(d))
            if path=="/auth/me":return send({"csrf":"synthetic","account_id":"synthetic"})
            if path==API+"/queue":return send(data)
            if path==API+"/history":return send({"items":[],"totals":{},"has_more":False})
            if path==API+"/shift":
                payload=r.request.post_data_json;calls.append(("shift",payload["state"]))
                if server["fail_shift"]:return send({"detail":"Falha temporária"},503)
                data["state"]=payload["state"]
                if data["state"]!="available":server["key"]=None
                return send({"state":data["state"]})
            if path==API+"/location":
                method=r.request.method;payload=r.request.post_data_json;calls.append((method,payload))
                if data["state"]!="available":return send({"detail":"Pausado"},409)
                if method=="POST":
                    server["key"]=payload["sharing_key"]
                    return send({"sharing_key":server["key"]})
                if server["reject"]:
                    server["reject"]=False
                    return send({"detail":{"code":"gps_session_changed","message":"Sessão alterada"}},409)
                if payload["sharing_key"]!=server["key"]:return send({"detail":"Sessão alterada"},409)
                return send({"ok":True,"accepted":True})
            if path.startswith("/entregador/"):return r.fulfill(status=200,content_type="text/html",body=(STATIC/"orion-delivery-driver.html").read_bytes())
            f=STATIC/path.rsplit("/",1)[-1]
            if f.is_file():return r.fulfill(status=200,content_type=mimetypes.guess_type(str(f))[0] or "application/octet-stream",body=f.read_bytes())
            return r.fulfill(status=404,body="")
        page.route("https://orion.test/**",route)
        url="https://orion.test/entregador/"+TENANT+"/"
        page.goto(url);home=page.locator("#view-home")
        expect(home.get_by_role("button",name="Pausar pedidos")).to_be_visible()
        page.wait_for_timeout(400)
        assert any(m=="PUT" for m,_ in calls),calls
        assert page.evaluate("qaGPS.confirms")==1
        assert page.evaluate("qaGPS.watch")==1
        assert not page.get_by_text("Localização em tempo real",exact=True).count()
        assert not page.get_by_role("button",name="Parar GPS",exact=True).count()
        first_key=server["key"];calls.clear()
        page.reload();expect(home.get_by_role("button",name="Pausar pedidos")).to_be_visible()
        page.wait_for_timeout(400)
        assert page.evaluate("qaGPS.confirms")==0
        assert any(m=="PUT" for m,_ in calls),calls
        assert server["key"]==first_key
        assert page.evaluate("qaGPS.watch")==1
        page.evaluate("qaOnline(false)")
        expect(home.locator("#home-geo-status")).to_have_text("Sem internet")
        calls.clear();page.evaluate("qaFix()");page.wait_for_timeout(100)
        assert not calls
        assert page.evaluate("qaGPS.clear")==0
        expect(home.get_by_role("button",name="Pausar pedidos")).to_be_enabled()
        home.get_by_role("button",name="Pausar pedidos").click()
        expect(home.locator("#shift-state")).to_have_text("Pedidos pausados")
        expect(home.locator("#home-geo-status")).to_have_text("Pausa aguardando conexão")
        assert page.evaluate("qaGPS.clear")==1
        assert data["state"]=="available"
        assert page.evaluate("localStorage.getItem('orion-driver-pause:"+TENANT+":synthetic')")=="unavailable"
        server["fail_shift"]=True
        page.evaluate("qaOnline(true)")
        page.wait_for_timeout(250)
        assert calls==[("shift","unavailable")],calls
        assert data["state"]=="available"
        assert page.evaluate("qaGPS.clear")==1
        server["fail_shift"]=False
        page.evaluate("qaOnline(true)")
        expect(home.locator("#shift-state")).to_have_text("Indisponível para novos pedidos")
        assert calls==[("shift","unavailable"),("shift","unavailable")],calls
        expect(home.locator("#home-geo-status")).to_be_hidden()
        calls.clear()
        home.get_by_role("button",name="Ficar disponível").click()
        expect(home.get_by_role("button",name="Pausar pedidos")).to_be_visible()
        page.wait_for_timeout(400)
        assert calls[0]==("shift","available")
        assert any(m=="PUT" for m,_ in calls),calls
        assert server["key"]!=first_key
        page.evaluate("qaDeny()")
        expect(home.locator("#shift-state")).to_have_text("Indisponível para novos pedidos")
        expect(home.locator("#home-geo-status")).to_contain_text("Permita a localização")
        assert data["state"]=="unavailable"
        assert page.evaluate("qaGPS.clear")==2
        assert not errors,errors
        context.close();browser.close()
