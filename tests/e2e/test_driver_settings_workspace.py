"""Real browser settings using synthetic identities; no live credentials."""
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from datetime import datetime, timezone
import json,mimetypes
import pytest
from playwright.sync_api import sync_playwright,expect
from test_driver_order_discovery import fixture,STATIC,TENANT,API,VEHICLE,IDS

ART=Path("artifacts/driver-settings-workspace")
ART.mkdir(parents=True,exist_ok=True)
EMAIL="entregador-sintetico@example.test"
OLD="Senha#Sintética123"
NEW="Nova#SenhaSintética456"

@pytest.mark.parametrize("engine,width,height,theme",[
    ("webkit",320,740,"dark"),("webkit",390,844,"light"),("chromium",430,932,"dark"),
    ("chromium",768,1024,"light"),("chromium",1440,900,"dark")])
def test_settings_workspace(engine,width,height,theme):
    data=fixture();order={**data["available_orders"][0],"status":"accepted","customer_name":"Cliente de teste","revision":2,"route_position":1,
        "address":{"street":"Rua de teste","number":"123","city":"Campo Grande","state":"MS"},"route_point":{"latitude":-20.451,"longitude":-54.6}}
    data.update(orders=[],available_orders=[],state="unavailable",name="Entregador com nome de teste muito comprido")
    account={"csrf":"synthetic-csrf","account_id":"synthetic","email":EMAIL,"name":"Entregador Sintético","email_verified":True,"role":"member"}
    profile={"name":data["name"],"company_name":"Distribuidora Sintética Orion","company_phone":"+5567000000000"}
    state={"authenticated":True,"password":OLD,"wrong":False};calls=[];errors=[]
    with sync_playwright() as p:
        browser=getattr(p,engine).launch()
        ctx=browser.new_context(viewport={"width":width,"height":height},color_scheme=theme,service_workers="block")
        page=ctx.new_page();page.on("pageerror",lambda error:errors.append(str(error)))
        page.add_init_script("""(()=>{
          window.confirm=()=>true;
          const point=()=>({coords:{latitude:-20.45,longitude:-54.6,accuracy:15},timestamp:Date.now()});
          Object.defineProperty(navigator,'geolocation',{value:{watchPosition(ok){setTimeout(()=>ok(point()),20);return 7;},clearWatch(){},getCurrentPosition(ok){setTimeout(()=>ok(point()),10);}}});
        })()""")
        def route(r):
            u=urlsplit(r.request.url);path=u.path
            def send(d,status=200):return r.fulfill(status=status,content_type="application/json",body=json.dumps(d))
            if path=="/auth/me":return send(account) if state["authenticated"] else send({"detail":"Sessão expirada"},401)
            if path=="/auth/login":
                payload=r.request.post_data_json
                if payload["username"]==EMAIL and payload["password"]==state["password"]:
                    state["authenticated"]=True
                    return send({"ok":True,"csrf":account["csrf"]})
                return send({"detail":"E-mail ou senha incorretos"},401)
            if path=="/auth/account/password":
                payload=r.request.post_data_json;calls.append("password")
                assert r.request.headers["x-orion-csrf"]==account["csrf"]
                assert set(payload)=={"current_password","new_password","confirm_password"}
                if payload["current_password"]!=state["password"]:return send({"detail":"Senha atual incorreta"},403)
                assert payload["new_password"]==payload["confirm_password"]==NEW
                state["password"]=NEW;state["authenticated"]=False
                return send({"ok":True,"requires_login":True})
            if path==API+"/profile":return send(profile)
            if path==API+"/queue":return send(data) if state["authenticated"] else send({"detail":"Sessão expirada"},401)
            if path==API+"/history":return send({"items":[],"totals":{},"has_more":False})
            if path==API+"/location":return send({"sharing_key":VEHICLE,"ok":True,"accepted":True})
            if path==API+"/shift":data["state"]=r.request.post_data_json["state"];return send({"state":data["state"]})
            if path==API+"/cash":
                q=parse_qs(u.query)
                return send({"period":q["period"][0],"method":q["method"][0],"offset":int(q["offset"][0]),"limit":25,"timezone":"America/Campo_Grande","start_date":"2026-11-29","end_date":"2026-11-29","total_cents":0,"order_count":0,"filtered_count":0,"unreceived_count":0,"totals":{},"items":[],"has_more":False})
            if path.startswith("/entregador/") and not path.endswith(".webmanifest"):
                return r.fulfill(status=200,content_type="text/html",body=(STATIC/"orion-delivery-driver.html").read_bytes())
            if path.startswith("/panel-assets/delivery-vehicles/"):f=STATIC/"delivery-vehicles"/path.rsplit("/",1)[-1]
            elif path.startswith(("/panel-assets/","/brand/")):f=STATIC/path.rsplit("/",1)[-1]
            else:return r.fulfill(status=404,body="")
            if f.is_file():return r.fulfill(status=200,content_type=mimetypes.guess_type(str(f))[0] or "application/octet-stream",body=f.read_bytes())
            return r.fulfill(status=404,body="")
        page.route("https://orion.test/**",route)
        page.goto("https://orion.test/entregador/"+TENANT+"/")
        nav=page.get_by_role("navigation")
        nav.get_by_role("button",name="Caixa").click()
        cash=page.locator("#view-cash")
        expect(cash.locator(".driver-cash-metric")).to_have_count(4)
        assert "Por data da entrega" not in cash.inner_text()
        pix=cash.locator('[data-cash-method="pix"] svg path')
        expect(pix).to_have_attribute("fill","currentColor")
        expect(pix).to_have_attribute("stroke","none")
        assert pix.get_attribute("d").startswith("M5.283 18.36")
        nav.get_by_role("button",name="Mais").click()
        v=page.locator("#view-more")
        expect(v.get_by_role("heading",name="Configurações")).to_be_visible()
        expect(v.locator("#settings-company")).to_have_text(profile["company_name"])
        expect(v.locator("#settings-email")).to_have_text(EMAIL)
        expect(v.locator("#settings-avatar")).to_have_text("EC")
        expect(v.locator("#settings-contact")).to_have_attribute("href","tel:"+profile["company_phone"])
        expect(v.locator("#settings-verified")).to_be_visible()
        def fits():
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),width
            assert v.locator(".driver-settings-header,.driver-settings-profile,.driver-settings-panel,.driver-settings-row,.driver-settings-map,.driver-settings-themes").evaluate_all("ns=>ns.every(n=>n.scrollWidth<=n.clientWidth+2)"),width
        def shot(name):page.screenshot(path=str(ART/f"{engine}-{width}-{theme}-{name}.png"),full_page=True,animations="disabled")
        fits();shot("configuracoes")
        v.get_by_role("button",name="Escuro",exact=True).click()
        expect(page.locator("html")).to_have_attribute("data-theme","dark")
        v.get_by_role("button",name="Alto contraste").click()
        expect(page.locator("html")).to_have_attribute("data-contrast","high")
        v.get_by_role("button",name="Alto contraste").click()
        v.locator("#settings-navigation").select_option("waze")
        data["orders"]=[order]
        page.evaluate("dispatchEvent(new Event('online'))")
        nav.get_by_role("button",name="Em rota").click()
        expect(page.locator("#view-route").get_by_role("link",name="Navegar")).to_have_attribute("href","https://waze.com/ul?ll=-20.451%2C-54.6&navigate=yes&utm_source=orion")
        nav.get_by_role("button",name="Mais").click()
        v.locator("#settings-password summary").click()
        expect(v.locator("#password-block")).to_contain_text("Conclua ou libere")
        expect(v.locator("#settings-password-form")).to_be_hidden()
        data["orders"]=[]
        page.evaluate("dispatchEvent(new Event('online'))")
        expect(v.locator("#settings-password-form")).to_be_visible()
        v.locator("#settings-navigation").select_option("apple")
        page.reload();nav.get_by_role("button",name="Mais").click()
        expect(v.locator("#settings-navigation")).to_have_value("apple")
        v.locator("#settings-diagnostics summary").click()
        expect(v.locator("#diagnostic-network")).to_have_text("Conectada")
        expect(v.locator("#diagnostic-gps")).to_have_text("Pausada")
        v.locator("#settings-diagnostics summary").click()
        v.get_by_role("button",name="Ficar disponível").click()
        expect(v.locator("#settings-shift")).to_have_text("Disponível para pedidos")
        v.locator("#settings-password summary").click()
        expect(v.locator("#password-block")).to_contain_text("Pause os pedidos")
        v.get_by_role("button",name="Pausar pedidos").click()
        expect(v.locator("#settings-password-form")).to_be_visible()
        form=v.locator("#settings-password-form")
        current=form.locator("#settings-current-password");new=form.locator("#settings-new-password");confirm=form.locator("#settings-confirm-password")
        current.fill(OLD)
        form.locator('[data-password-toggle="settings-current-password"]').click()
        expect(current).to_have_attribute("type","text")
        form.locator('[data-password-toggle="settings-current-password"]').click()
        expect(current).to_have_attribute("type","password")
        new.fill(NEW);confirm.fill("OutraSenha123")
        form.get_by_role("button",name="Salvar nova senha").click()
        expect(form.locator("#password-feedback")).to_contain_text("não coincidem")
        assert not calls
        current.fill("SenhaErrada123");new.fill(NEW);confirm.fill(NEW)
        form.get_by_role("button",name="Salvar nova senha").click()
        expect(form.locator("#password-feedback")).to_contain_text("Senha atual incorreta")
        expect(current).to_have_value("")
        assert calls==["password"]
        current.fill(OLD);new.fill(NEW);confirm.fill(NEW)
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,get:()=>false});dispatchEvent(new Event('offline'))")
        expect(form).to_be_hidden()
        expect(v.locator("#password-block")).to_contain_text("Reconecte")
        expect(current).to_have_value("")
        assert calls==["password"]
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,get:()=>true});dispatchEvent(new Event('online'))")
        expect(form).to_be_visible()
        fits();shot("seguranca")
        current.fill(OLD);new.fill(NEW);confirm.fill(NEW)
        form.get_by_role("button",name="Salvar nova senha").click()
        expect(page.locator("#login")).to_be_visible()
        expect(page.locator("#auth-feedback")).to_contain_text("Senha alterada com sucesso")
        assert calls==["password","password"]
        assert page.evaluate("Object.values(localStorage).every(x=>!x.includes('SenhaSintética')&&!x.includes('Senha#Sintética'))")
        expect(current).to_have_value("")
        expect(new).to_have_value("")
        expect(confirm).to_have_value("")
        page.locator("#login input[name=password]").fill(NEW)
        page.locator("#login button[type=submit]").click()
        expect(page.locator("#view-home")).to_be_visible()
        nav.get_by_role("button",name="Mais").click()
        expect(v.locator("#settings-navigation")).to_have_value("apple")
        assert not errors,errors
        ctx.close();browser.close()
