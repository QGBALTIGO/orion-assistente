"""Actual Orion panel and courier assets with synthetic API responses."""
from pathlib import Path
import json
from urllib.parse import urlsplit
import pytest
from playwright.sync_api import sync_playwright,expect
from scripts.plan_fixture import synthetic_plan_state
from test_finance_responsive import HTML,CSS,JS,FIELDS_CSS,FIELDS_JS,MOCK
STATIC=Path(__file__).resolve().parents[2]/"app/static"
TENANT="10000000-0000-4000-8000-000000000001"
VARIANT="23000000-0000-4000-8000-000000000003"

@pytest.mark.parametrize("engine,width,theme",[("webkit",320,"light"),("webkit",390,"dark"),("chromium",430,"light"),("chromium",1440,"dark")])
def test_vehicle_editor(engine,width,theme):
    plan=synthetic_plan_state(TENANT);plan["delivery_catalog_preview"]=True
    with sync_playwright() as pw:
        browser=getattr(pw,engine).launch()
        page=browser.new_page(viewport={"width":width,"height":850})
        errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        def route(r):
            path=urlsplit(r.request.url).path
            if path.startswith("/panel-assets/delivery-vehicles/"):
                return r.fulfill(status=200,content_type="image/webp",body=(STATIC/"delivery-vehicles"/path.rsplit("/",1)[-1]).read_bytes())
            if path=="/panel":return r.fulfill(status=200,content_type="text/html",body=HTML.replace('data-theme="dark"',f'data-theme="{theme}"'))
            return r.abort()
        page.route("https://orion.test/**",route);page.goto("https://orion.test/panel")
        for css in [CSS,FIELDS_CSS,(STATIC/"orion-delivery-dashboard.css").read_text(),(STATIC/"orion-delivery-editor.css").read_text()]:
            page.add_style_tag(content=css)
        page.add_script_tag(content=FIELDS_JS);page.evaluate("()=>window.OrionFields.bind(document)")
        page.add_script_tag(path=STATIC/"orion-delivery-logistics.js");page.add_script_tag(content=JS)
        mock=MOCK.replace("initialRoute:'financeiro'","initialRoute:'entregadores-delivery'").replace("    return [];","""    if(path.includes('/logistics/couriers/access-directory?'))return {items:[],limit:25,offset:0,has_more:false,summary:{total:0,active:0,authorized:0,in_shift:0}};
    if(path.includes('/delivery/catalog?'))return {items:[{variant_id:'23000000-0000-4000-8000-000000000003',name:'Gás',variant_name:'P13'}],has_more:false,limit:25};
    if(path.endsWith('/logistics/couriers')&&method==='POST'){window.savedFleet=data;return {id:'23000000-0000-4000-8000-000000000001'};}
    return [];""")
        page.evaluate(mock,{"effectivePlan":plan})
        page.locator("[data-os-action=logistics-new-courier]").click()
        dlg=page.locator("#osDialog")
        expect(dlg.locator("[data-fleet-add]")).to_have_count(9)
        dlg.locator("[name=logistics_courier_name]").fill("Entregador sintético")
        dlg.locator("[data-fleet-add=sidecar]").click()
        dlg.locator("[data-fleet-index='0'] select").locator(f"option[value='{VARIANT}']").wait_for(state="attached")
        dlg.locator("[data-fleet-add=pickup]").click()
        for index in (0,1):
            card=dlg.locator(f"[data-fleet-index='{index}']")
            card.locator("[data-fleet-field=max_weight_g]").fill("112" if not index else "250")
            card.locator("[data-fleet-field=variant_id]").select_option(VARIANT)
            card.locator("[data-fleet-field=max_units]").fill("4")
            card.locator("[data-fleet-field=unit_weight_g]").fill("28")
            card.locator("[data-fleet-field=confirmed]").check()
        assert dlg.evaluate("e=>e.scrollWidth<=e.clientWidth+2")
        assert dlg.locator(".od-fleet-fields,.od-fleet-rule,.od-fleet-vehicle").evaluate_all("nodes=>nodes.every(n=>n.scrollWidth<=n.clientWidth+2)")
        page.wait_for_function("Array.from(document.querySelectorAll('.od-fleet-head img')).every(n=>n.complete&&n.naturalWidth>0)")
        dlg.locator("button[type=submit]").click()
        page.wait_for_function("window.savedFleet?.vehicles?.length===2")
        assert page.evaluate("window.savedFleet.vehicles[0].rules[0].max_units")==4
        assert not errors,errors
        browser.close()

@pytest.mark.parametrize("engine,width",[("webkit",390),("chromium",320),("chromium",1440)])
def test_courier_selection_capacity(engine,width):
    with sync_playwright() as pw:
        browser=getattr(pw,engine).launch()
        context=browser.new_context(viewport={"width":width,"height":850},service_workers="block")
        page=context.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.add_init_script("""(()=>{
          window.confirm=()=>true;
          const point=()=>({coords:{latitude:-20.45,longitude:-54.6,accuracy:15},timestamp:Date.now()});
          Object.defineProperty(navigator,'geolocation',{value:{watchPosition(ok){setTimeout(()=>ok(point()),20);return 7;},clearWatch(){},getCurrentPosition(ok){setTimeout(()=>ok(point()),10);}}});
        })()""")
        vehicle={"id":"23000000-0000-4000-8000-000000000001","kind":"sidecar","label":"Moto com sidecar","plate":"ABC1D23","image_url":"/panel-assets/delivery-vehicles/sidecar.webp","max_weight_g":112000,"allow_mixed":False,"rules":[{"variant_id":VARIANT,"unit_weight_g":28000,"return_weight_g":15000,"max_units":4}]}
        orders=[{"id":"23000000-0000-4000-8000-00000000000"+str(i),"revision":1,"total_cents":1250,"address":{"neighborhood":"Centro"},"items":[{"variant_id":VARIANT,"name":"P13","quantity":q}],"capacity_eligible":q<=4,"capacity_reason":"Limite de carga atingido"} for i,q in [(4,3),(5,2),(6,5)]]
        state={"managed":True,"vehicles":[vehicle],"active_vehicle":vehicle,"return_ids":[],"open_orders":0,"can_switch":True,"weight_g":0,"remaining_g":112000,"used_percent":0,"space_percent":0,"full_quantities":{},"return_quantities":{},"allowed":True}
        api=f"/api/v1/entregador/{TENANT}"
        def route(r):
            path=urlsplit(r.request.url).path
            def send(d):return r.fulfill(status=200,content_type="application/json",body=json.dumps(d))
            if path=="/auth/me":return send({"csrf":"synthetic","account_id":"synthetic"})
            if path==api+"/queue":return send({"name":"João Silva","state":"available","orders":[],"available_orders":orders,"route_v2":True,"max_stops":5,"vehicle_capacity":state})
            if path==api+"/history":return send({"items":[],"totals":{},"has_more":False})
            if path==api+"/location":
                if r.request.method=="POST":return send({"sharing_key":r.request.post_data_json["sharing_key"]})
                if r.request.method=="PUT":return send({"ok":True,"accepted":True})
            if path.startswith("/entregador/") and not path.endswith(".webmanifest"):return r.fulfill(status=200,content_type="text/html",body=(STATIC/"orion-delivery-driver.html").read_bytes())
            if path.startswith("/panel-assets/delivery-vehicles/"):return r.fulfill(status=200,content_type="image/webp",body=(STATIC/"delivery-vehicles"/path.rsplit("/",1)[-1]).read_bytes())
            if path.startswith("/panel-assets/"):
                f=STATIC/path.rsplit("/",1)[-1]
                if f.is_file():return r.fulfill(status=200,content_type="text/javascript" if f.suffix==".js" else "text/css",body=f.read_bytes())
            return r.fulfill(status=404,body="")
        page.route("https://orion.test/**",route)
        page.goto("https://orion.test/entregador/"+TENANT+"/")
        expect(page.locator("#driver-vehicle")).to_contain_text("112 kg")
        expect(page.locator("#driver-vehicle img")).to_be_visible()
        page.get_by_role("navigation").get_by_role("button",name="Pedidos").click()
        expect(page.locator("input[name=pick]")).to_have_count(3)
        picks=page.locator("input[name=pick]")
        expect(picks.nth(2)).to_be_disabled()
        picks.nth(0).check();picks.nth(1).check()
        expect(page.locator("#claim-button")).to_be_disabled()
        picks.nth(1).uncheck();expect(page.locator("#claim-button")).to_be_enabled()
        page.get_by_role("button",name="Sugerir pedidos").click()
        expect(page.locator("input[name=pick]:checked")).to_have_count(1)
        expect(page.locator("#claim-button")).to_be_enabled()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
        assert not errors,errors
        browser.close()
