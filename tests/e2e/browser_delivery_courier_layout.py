"""Courier directory browser regression, using actual Orion components and synthetic data."""
from pathlib import Path
import re
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
STATIC=ROOT/"app/static"
ART=ROOT/"artifacts/delivery-courier-card-polish"
ART.mkdir(parents=True,exist_ok=True)
legacy_css="\n".join(re.findall(r"<style(?:\s[^>]*)?>(.*?)</style>",(STATIC/"panel.html").read_text(encoding="utf-8"),re.S))

def run(browser,width,theme):
    page=browser.new_page(viewport={"width":width,"height":900},has_touch=width<768,is_mobile=width<768)
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    html=f'''<!doctype html><html lang="pt-BR" data-theme="{theme}"><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body><div id="appView" class="app"><aside class="sidebar"><div class="brand">Orion</div></aside><main class="content"><section id="page-original" class="page">Original</section></main></div></body></html>'''
    page.route("https://orion.test/**",lambda route:route.fulfill(status=200,content_type="text/html",body=html) if route.request.is_navigation_request() else route.abort())
    page.route("https://tile.openstreetmap.org/**",lambda route:route.fulfill(status=200,content_type="image/svg+xml",body='<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect width="256" height="256" fill="#e6eadf"/><path d="M0 60L256 125 M0 190L256 210 M70 0L120 256" stroke="#fff" stroke-width="12" fill="none"/><path d="M0 60L256 125 M0 190L256 210 M70 0L120 256" stroke="#c7cabe" stroke-width="1" fill="none"/></svg>'))
    page.goto("https://orion.test/painel")
    page.add_style_tag(content=legacy_css)
    for name in ("orion-suite.css","orion-delivery-dashboard.css","orion-delivery-editor.css","orion-focus.css"):
        page.add_style_tag(path=STATIC/name)
    page.add_style_tag(content="body{margin:0} #appView .content{min-width:0}")
    for name in ("orion-delivery-logistics.js","orion-fields.js","orion-appointment-communications.js","orion-subscription-dashboard.js","orion-suite.js"):
        page.add_script_tag(path=STATIC/name)
    page.evaluate("""()=>{
      window.OrionFields.bind(document);
      const tenant='10000000-0000-4000-8000-000000000001';
      const features=['plan.manage','account.manage','business.setup'];
      const effective_plan={code:'none',name:'Sem acesso ativo',source:'none',status:'inactive',active:false,valid_until:null,version:1,revision:'synthetic-none',features,permissions:Object.fromEntries(features.map(f=>[f,true])),limits:{max_professionals:0,active_professionals:0,excess_professionals:0},manual_assignment:null,commercial_subscription:null,trial:null,platform_workspace:false,delivery_catalog_preview:true};
      const rows=[
        {id:'23000000-0000-4000-8000-000000000001',name:'Ana Maria Souza',active:true,phone:'+5567999999901',email:'ana.entregas@example.test',linked:true,shift_started_at:'2026-11-28T12:00:00Z',available:true,open_orders:2,revision:1},
        {id:'23000000-0000-4000-8000-000000000002',name:'Bruno Lima de Albuquerque',active:true,phone:'+5567999999902',email:'bruno.entregador.comercial@example.test',linked:false,open_orders:0,revision:1},
        {id:'23000000-0000-4000-8000-000000000003',name:'Carlos Mendes',active:false,revision:1}
      ];
      window.qa=[];
      const snapshot=active=>({items:[{courier_id:rows[0].id,name:rows[0].name,available:true,location_at:active?new Date().toISOString():null,latitude:active?-20.45:null,longitude:active?-54.6:null,stale:!active,on_route:active?2:0}],summary:{observed_at:new Date().toISOString(),on_route:active?2:0}});
      window.EventSource=class{constructor(url){this.url=url;this.handlers={};window.qaStream=this;}addEventListener(n,f){this.handlers[n]=f;}close(){this.closed=true;}};
      window.qaFleetUpdate=active=>window.qaStream.handlers.positions({data:JSON.stringify(snapshot(active))});
      window.OrionSuite.mount({user:{role:'member',name:'Synthetic',email:'synthetic@example.invalid'},tenants:[{id:tenant,name:'Empresa A',slug:'empresa-a',timezone:'America/Sao_Paulo',role:'owner'}],tenantId:tenant,initialRoute:'entregadores-delivery',openLegacy(){},onRouteChange(){},
      async request(path,method='GET',data){
        if(path.endsWith('/management/permissions'))return {effective_plan};
        if(path.includes('/logistics/couriers/access-directory?')){
          window.qa.push(path);const p=new URL(path,location.href).searchParams;
          return {items:rows.filter(c=>(p.get('active_only')!=='true'||c.active)&&c.name.toLowerCase().includes((p.get('search')||'').toLowerCase())),offset:0,limit:25,has_more:false,portal_path:'/entregador/'+tenant+'/',summary:{total:3,active:2,authorized:2,in_shift:1}};
        }
        if(path.endsWith('/logistics/positions'))return snapshot(false);
        if(path.endsWith('/portal'))return {email:rows[0].email,revision:1,portal_path:'/entregador/'+tenant+'/'};
        if(path==='/api/v1/admin/accounts/companies/unassigned')return {companies:[]};
        return [];
      }});
    }""")
    host=page.locator("#osPageBody")
    team=host.locator(".od-courier-team")
    expect(team).to_be_visible()
    assert team.evaluate("e=>getComputedStyle(e).paddingLeft==='0px'"),width
    expect(team.locator(".od-courier-row")).to_have_count(3)
    expect(host.locator(".od-courier-metrics .os-metric")).to_have_count(4)
    expect(host.locator('[data-os-action="logistics-new-courier"]')).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),width
    if width>=1024:
        assert host.bounding_box()["x"]>=page.locator("#osSidebar").bounding_box()["width"]-2,width
    for sel in (".od-courier-team",".od-courier-row",".od-courier-actions",".od-courier-profile",".od-courier-details",".od-courier-toolbar",".od-courier-filters"):
        assert team.locator(sel).count() == 0 or team.locator(sel).evaluate_all("es=>es.every(e=>e.scrollWidth<=e.clientWidth+2)"),(width,sel)
    fleet=host.locator('.od-live-fleet')
    expect(fleet).to_be_visible()
    expect(fleet.locator('[data-live-connection]')).to_have_text('Atualizado')
    expect(fleet.locator('.od-live-empty')).to_have_text('Nenhum GPS ativo')
    expect(fleet.locator('.od-live-map-tools')).to_be_hidden()
    expect(fleet.locator('.od-live-credit')).to_be_hidden()
    assert fleet.locator('.od-live-map').bounding_box()['height'] <= 100,(width,theme)
    assert fleet.evaluate('e=>e.scrollWidth<=e.clientWidth+2'),width
    assert 'posição expira' not in fleet.inner_text() and 'corrigir mapa' not in fleet.inner_text()
    assert fleet.locator('.od-live-title svg path').count()==1
    page.evaluate('window.qaFleetUpdate(true)')
    expect(fleet.locator('[data-live-connection]')).to_have_text('Ao vivo')
    expect(fleet.locator('.od-live-marker')).to_have_count(1)
    expect(fleet.locator('.od-live-credit a')).to_have_text('© OpenStreetMap')
    expect(fleet.locator('.od-live-credit')).to_be_visible()
    expect(fleet.locator('[data-live-fit]')).to_be_visible()
    assert fleet.locator('.od-live-map').bounding_box()['height']>=220
    expect(team.locator('[data-live-focus]')).to_have_count(1)
    fleet.locator('.od-live-marker').click()
    expect(fleet.locator('[data-live-selected]')).to_contain_text('Ana Maria Souza')
    fleet.screenshot(path=ART/f'{browser.browser_type.name}-{width}-{theme}-map.png',animations='disabled')
    page.evaluate('window.qaFleetUpdate(false)')
    expect(fleet.locator('.od-live-marker')).to_have_count(0)
    expect(fleet.locator('.od-live-map-tools')).to_be_hidden()
    expect(team.locator('[data-live-focus]')).to_have_count(0)
    first=team.locator(".od-courier-row").first
    assert first.locator(".od-courier-status .os-badge>.os-icon").count()==1
    assert first.locator(".od-courier-access .os-badge>.os-icon").count()==1
    assert first.locator(".od-courier-status .os-badge").evaluate("e=>parseFloat(getComputedStyle(e).fontSize)<=12")
    actions=first.locator(".od-courier-actions .os-button")
    assert actions.count()==2
    a,b=actions.nth(0).bounding_box(),actions.nth(1).bounding_box()
    assert abs(a["y"]-b["y"])<=2 and abs(a["height"]-b["height"])<=2,(width,a,b)
    if width<768:
        assert abs(a["width"]-b["width"])<=2,(width,a,b)
        assert first.locator(".od-courier-details").evaluate("e=>parseFloat(getComputedStyle(e).borderTopWidth)===1")
    form=team.locator("form")
    search=form.locator('[name=logistics_courier_search]')
    status=form.locator('[name=logistics_courier_status]')
    assert abs(search.bounding_box()["y"]-status.bounding_box()["y"])<=2,width
    search.fill("Ana")
    expect(team.locator(".od-courier-row")).to_have_count(1)
    assert search.evaluate("e=>e===document.activeElement")
    search.fill("")
    status.select_option("active")
    expect(team.locator(".od-courier-row")).to_have_count(2)
    status.select_option("all")
    expect(team.locator(".od-courier-row")).to_have_count(3)
    team.locator(".od-courier-help summary").click()
    expect(team.locator(".od-courier-help")).to_have_attribute("open","")
    team.locator(".od-courier-help summary").click()
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}.png",full_page=True,animations="disabled")
    host.locator('[data-os-action="logistics-new-courier"]').click()
    dialog=page.locator("#osDialog")
    expect(dialog.locator('[name=logistics_courier_name]')).to_be_visible()
    expect(dialog.locator('[name=driver_email]')).to_be_visible()
    assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+2"),width
    dialog.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}-new.png",animations="disabled")
    page.keyboard.press("Escape")
    if dialog.is_visible():
        dialog.locator('button[data-os-action="close-dialog"]').click()
    expect(dialog).not_to_be_visible()
    team.locator('[data-os-action=logistics-driver-access]').first.click()
    expect(dialog.locator('[name=driver_portal]')).to_be_visible()
    expect(dialog.locator('[data-copy-driver]')).to_be_enabled()
    assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+2"),width
    dialog.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}-access.png",animations="disabled")
    assert not errors,errors
    page.close()

with sync_playwright() as p:
    for engine in (p.chromium,p.webkit):
        browser=engine.launch(headless=True)
        for width,theme in ((320,"light"),(390,"dark"),(430,"light"),(768,"light"),(1440,"dark")):
            run(browser,width,theme)
            print("PASS",engine.name,width,theme,flush=True)
        browser.close()
