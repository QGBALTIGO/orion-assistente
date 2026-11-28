"""Responsive layout and actual client-side filter behavior with a synthetic tenant."""
from pathlib import Path
import re
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
STATIC=ROOT/"app/static"
ART=ROOT/"artifacts/delivery-order-filters"
ART.mkdir(parents=True,exist_ok=True)
legacy_css="\n".join(re.findall(r"<style(?:\s[^>]*)?>(.*?)</style>",(STATIC/"panel.html").read_text(encoding="utf-8"),re.S))
def run(browser,width,theme):
    page=browser.new_page(viewport={"width":width,"height":900},has_touch=width<768,is_mobile=width<768)
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    html=f'''<!doctype html><html lang="pt-BR" data-theme="{theme}"><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body><div id="appView" class="app"><aside class="sidebar"><div class="brand">Orion</div></aside><main class="content"><section id="page-original" class="page">Original</section></main></div></body></html>'''
    page.route("https://orion.test/**",lambda route:route.fulfill(status=200,content_type="text/html",body=html) if route.request.is_navigation_request() else route.abort())
    page.goto("https://orion.test/painel")
    page.add_style_tag(content=legacy_css)
    for name in ("orion-suite.css","orion-delivery-dashboard.css","orion-focus.css"):
        page.add_style_tag(path=STATIC/name)
    page.add_style_tag(content="#appView{display:block!important;min-height:0} body{margin:0} #appView .content{min-width:0}")
    for name in ("orion-delivery-orders.js","orion-fields.js","orion-appointment-communications.js","orion-subscription-dashboard.js","orion-suite.js"):
        page.add_script_tag(path=STATIC/name)
    page.evaluate("""()=>{
      window.OrionFields.bind(document);
      const tenant='10000000-0000-4000-8000-000000000001';
      const features=['plan.manage','account.manage','business.setup'];
      const effective_plan={code:'none',name:'Sem acesso ativo',source:'none',status:'inactive',active:false,valid_until:null,version:1,revision:'synthetic-none',features,permissions:Object.fromEntries(features.map(f=>[f,true])),limits:{max_professionals:0,active_professionals:0,excess_professionals:0},manual_assignment:null,commercial_subscription:null,trial:null,platform_workspace:false,delivery_catalog_preview:true};
      window.qa=[];
      window.OrionSuite.mount({user:{role:'member',name:'Synthetic',email:'synthetic@example.invalid'},tenants:[{id:tenant,name:'Empresa A',slug:'empresa-a',timezone:'America/Sao_Paulo',role:'owner'}],tenantId:tenant,initialRoute:'pedidos-delivery',openLegacy(){},onRouteChange(){},
      async request(path,method='GET',data){
        if(path.endsWith('/management/permissions'))return {effective_plan};
        if(path.includes('/delivery/orders?')){window.qa.push(path);return {items:[],offset:0,limit:25,has_more:false};}
        if(path==='/api/v1/admin/accounts/companies/unassigned')return {companies:[]};
        return [];
      }});
    }""")
    form=page.locator("#osDeliveryOrderFilters")
    expect(form).to_be_visible()
    expect(form.locator("button[type=submit]")).to_have_count(1)
    summary=form.locator("summary")
    summary.click()
    expect(form.locator("details")).to_have_attribute("open","")
    def bounds(name):
        return form.locator(f'[name="{name}"]').bounding_box()
    state,channel,start,end=[bounds(name) for name in ("state","channel","start","end")]
    assert abs(state["y"]-channel["y"])<=2,(width,state,channel)
    assert abs(start["y"]-end["y"])<=2,(width,start,end)
    assert abs(start["height"]-end["height"])<=2,(width,start,end)
    box=form.bounding_box()
    for b in (state,channel,start,end):
        assert b["x"]>=box["x"]-1 and b["x"]+b["width"]<=box["x"]+box["width"]+1,(width,box,b)
    assert form.evaluate("el=>el.scrollWidth<=el.clientWidth+2"),width
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),width
    form.locator('[name="search"]').fill("Maria")
    page.wait_for_function("window.qa.some(p=>new URL(p,location.href).searchParams.get('search')==='Maria')")
    form.locator('[name="channel"]').select_option("whatsapp")
    form.locator('[name="start"]').fill("2026-11-01")
    form.locator('[name="end"]').fill("2026-11-28")
    form.locator('button[type=submit]').click()
    page.wait_for_function("""()=>{const p=new URL(window.qa.at(-1),location.href).searchParams;return p.get('channel')==='whatsapp'&&p.get('start')==='2026-11-01'&&p.get('end')==='2026-11-28';}""")
    form.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}.png",animations="disabled")
    form.locator('[data-os-action="delivery-order-clear"]').click()
    expect(form.locator('[name="search"]')).to_have_value("")
    expect(form.locator('[name="channel"]')).to_have_value("all")
    expect(form.locator("details")).not_to_have_attribute("open","")
    assert not errors,errors
    page.close()

with sync_playwright() as p:
    for engine in (p.chromium,p.webkit):
        browser=engine.launch(headless=True)
        for width,theme in ((320,"light"),(390,"dark"),(768,"light"),(1440,"dark")):
            run(browser,width,theme)
            print("PASS",engine.name,width,theme,flush=True)
        browser.close()
