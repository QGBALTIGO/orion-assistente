"""Real courier startup and borderless theme toggle; synthetic sessions."""
import json
import mimetypes
from urllib.parse import urlsplit
import pytest
from playwright.sync_api import sync_playwright, expect
from test_driver_order_discovery import fixture, STATIC, TENANT, API

@pytest.mark.parametrize("engine,width,height,theme,mode", [
    ("webkit",320,568,"dark","expired"),
    ("webkit",390,844,"light","ok"),
    ("chromium",430,932,"dark","unavailable"),
    ("chromium",768,1024,"light","expired"),
    ("chromium",1440,900,"dark","ok"),
])
def test_driver_session_visual(engine,width,height,theme,mode):
    data=fixture()
    data.update(orders=[],available_orders=[],state="off",name="Entregador Sintético")
    pending=[]; errors=[]; account={"csrf":"synthetic","account_id":"synthetic","email":"driver@example.test"}
    with sync_playwright() as pw:
        browser=getattr(pw,engine).launch()
        ctx=browser.new_context(viewport={"width":width,"height":height},color_scheme=theme,
                                reduced_motion="reduce" if width==320 else "no-preference",service_workers="block")
        page=ctx.new_page()
        page.on("pageerror",lambda e:errors.append(str(e)))
        def route(r):
            path=urlsplit(r.request.url).path
            def send(d,status=200):
                return r.fulfill(status=status,content_type="application/json",body=json.dumps(d))
            if path=="/auth/me":
                pending.append(r)
                return
            if path==API+"/queue":return send(data)
            if path==API+"/history":return send({"items":[],"totals":{},"has_more":False})
            if path.startswith("/entregador/") and not path.endswith(".webmanifest"):
                return r.fulfill(status=200,content_type="text/html",body=(STATIC/"orion-delivery-driver.html").read_bytes())
            if path.startswith(("/panel-assets/","/brand/")):
                f=STATIC/path.rsplit("/",1)[-1]
                if f.is_file():return r.fulfill(status=200,content_type=mimetypes.guess_type(str(f))[0] or "application/octet-stream",body=f.read_bytes())
            return r.fulfill(status=404,body="")
        page.route("https://orion.test/**",route)
        page.goto("https://orion.test/entregador/"+TENANT+"/",wait_until="domcontentloaded")
        boot=page.locator("#auth-loading")
        expect(boot).to_be_visible()
        expect(boot).to_have_attribute("aria-busy","true")
        expect(boot.get_by_role("heading",name="Preparando suas entregas")).to_be_visible()
        expect(boot.locator(".driver-session-brand-"+theme)).to_be_visible()
        expect(boot.locator(".driver-session-brand-"+("light" if theme=="dark" else "dark"))).to_be_hidden()
        expect(page.locator(".driver-auth-card")).to_be_hidden()
        expect(page.locator("#workspace")).to_be_hidden()
        box=boot.locator(".driver-session-content").bounding_box()
        assert abs(box["x"]+box["width"]/2-width/2)<3
        assert abs(box["y"]+box["height"]/2-height/2)<height*.06
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
        assert boot.evaluate("n=>getComputedStyle(n).backgroundColor")==("rgb(11, 11, 11)" if theme=="dark" else "rgb(245, 248, 252)")
        assert boot.locator(".driver-session-progress").evaluate("n=>getComputedStyle(n).height")=="3px"
        if width==320:
            assert boot.locator(".driver-session-progress").evaluate("n=>getComputedStyle(n,'::before').animationName")=="none"
        for _ in range(30):
            if pending:break
            page.wait_for_timeout(50)
        assert pending
        code={"ok":200,"expired":401,"unavailable":503}[mode]
        pending.pop(0).fulfill(status=code,content_type="application/json",body=json.dumps(account if code==200 else {"detail":"Falha de conexão" if code==503 else "Sessão expirada"}))
        expect(boot).to_be_hidden()
        expect(boot).to_have_attribute("aria-busy","false")
        assert page.locator("body").evaluate("n=>!n.classList.contains('auth-booting')")
        if mode=="ok":expect(page.locator("#workspace")).to_be_visible()
        else:
            expect(page.locator("#login")).to_be_visible()
            if mode=="unavailable":
                expect(page.locator("#auth-retry")).to_be_visible()
                expect(page.locator("#auth-feedback")).to_contain_text("Falha")
        button=page.locator("#theme")
        expect(button).to_be_visible()
        expect(button).to_have_attribute("aria-label","Ativar modo claro" if theme=="dark" else "Ativar modo escuro")
        assert button.evaluate("n=>{const s=getComputedStyle(n);return s.borderTopWidth==='0px' && s.backgroundColor==='rgba(0, 0, 0, 0)' && s.boxShadow==='none' && n.offsetWidth>=44 && n.offsetHeight>=44}")
        button.click()
        expect(page.locator("html")).to_have_attribute("data-theme","light" if theme=="dark" else "dark")
        assert page.evaluate("localStorage.getItem('orion-driver-theme')")==("light" if theme=="dark" else "dark")
        assert not errors, errors
        ctx.close();browser.close()
