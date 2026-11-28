"""Synthetic browser checks of the dedicated Delivery CRM, including footer after scrolling."""
from pathlib import Path
import re
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
STATIC=ROOT/"app/static"
ART=ROOT/"artifacts/delivery-crm"
ART.mkdir(parents=True,exist_ok=True)
legacy_css="\n".join(re.findall(r"<style(?:\s[^>]*)?>(.*?)</style>",(STATIC/"panel.html").read_text(encoding="utf-8"),re.S))

def run(browser,width,theme):
    page=browser.new_page(viewport={"width":width,"height":820},has_touch=width<768,is_mobile=width<768)
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    html=f'''<!doctype html><html lang="pt-BR" data-theme="{theme}"><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body><div id="appView" class="app"><aside class="sidebar"><div class="brand">Orion</div></aside><main class="content"><section id="page-original" class="page">Original</section></main></div></body></html>'''
    page.route("https://orion.test/**",lambda route:route.fulfill(status=200,content_type="text/html",body=html) if route.request.is_navigation_request() else route.abort())
    page.goto("https://orion.test/painel")
    page.add_style_tag(content=legacy_css)
    for name in ("orion-suite.css","orion-delivery-dashboard.css","orion-delivery-editor.css","orion-focus.css"):
        page.add_style_tag(path=STATIC/name)
    page.add_style_tag(content="body{margin:0} #appView .content{min-width:0}")
    for name in ("orion-fields.js","orion-appointment-communications.js","orion-subscription-dashboard.js","orion-delivery-crm.js","orion-suite.js"):
        page.add_script_tag(path=STATIC/name)
    page.evaluate("""()=>{
      window.OrionFields.bind(document);
      const tenant='10000000-0000-4000-8000-000000000001',id='54000000-0000-4000-8000-000000000101',aid='54000000-0000-4000-8000-000000000102';
      const features=['plan.manage','account.manage','business.setup','clients.manage'];
      const effective_plan={code:'none',name:'Sem acesso ativo',source:'none',status:'inactive',active:false,valid_until:null,version:1,revision:'synthetic-none',features,permissions:Object.fromEntries(features.map(f=>[f,true])),limits:{max_professionals:0,active_professionals:0,excess_professionals:0},manual_assignment:null,commercial_subscription:null,trial:null,platform_workspace:false,delivery_catalog_preview:true};
      const addr={id:aid,label:'Casa',revision:1,address:{postal_code:'79002000',street:'Rua de homologação',number:'42',neighborhood:'Centro',city:'Campo Grande',state:'MS',complement:'Portaria',no_number:false}};
      const rows=[{id,name:'Cliente com nome completo de avaliação',phone:'+5567999990012',active:true,version:1,notes:'Entregar na portaria.',completed:2,address_count:1,address_neighborhood:'Centro',address_city:'Campo Grande',last_purchase_at:'2026-11-27T12:00:00Z'}];
      window.qa=[];window.qaExports=[];
      window.OrionSuite.mount({user:{role:'member',name:'Synthetic',email:'synthetic@example.invalid'},tenants:[{id:tenant,name:'Empresa A',slug:'empresa-a',timezone:'America/Sao_Paulo',role:'owner'}],tenantId:tenant,initialRoute:'clientes',openLegacy(){},onRouteChange(){},exportRequest:async(path,name)=>{window.qaExports.push({path,name});},
      async request(path,method='GET',data){
        if(path.endsWith('/management/permissions'))return {effective_plan};
        window.qa.push({path,method,data});
        if(path.includes('/delivery/crm/customers?'))return {items:rows,total:rows.length,active_total:rows.length,limit:50,offset:0};
        if(path.includes('/delivery/cep/'))return addr.address;
        if(path.endsWith('/delivery/crm/customers')&&method==='POST')return {id,address_id:data.delivery_address?.id||null};
        if(path.includes('/profile?'))return {summary:{completed:2,purchased_cents:3250,outstanding_cents:0,open_orders:0,average_ticket_cents:1625,last_purchase_at:'2026-11-27T12:00:00Z'},favorites:[{product:'Água',variant:'20 L',quantity:2}],containers:[],addresses:[addr],address_labels:['Casa'],items:[{id,created_at:'2026-11-27T12:00:00Z',status:'fulfilled',mode:'delivery',sales_channel:'whatsapp',total_cents:1625,receipt_status:'paid',products:[{product:'Água mineral 20 L',variant:'Unidade',quantity:1}]}],offset:0,limit:25,has_more:false};
        if(path.includes('/addresses/'))return {...addr,revision:2};
        if(path==='/api/v1/admin/accounts/companies/unassigned')return {companies:[]};
        return [];
      }});
    }""")
    host=page.locator("#osPageBody")
    expect(host.locator(".od-crm-card")).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),width
    toolbar=page.locator(".od-crm-filter-row")
    tabs=toolbar.locator(".os-pill-tabs")
    export=toolbar.locator('[data-os-action=export-customers]')
    filters=tabs.locator(".os-pill-tab")
    expect(filters).to_have_count(3)
    def check_filters():
        g,e=tabs.bounding_box(),export.bounding_box()
        assert abs(g["y"]-e["y"])<=1.5,(width,g,e)
        assert abs(g["height"]-e["height"])<=1.5 and g["height"]==44,(width,g,e)
        bounds=[filters.nth(i).bounding_box() for i in range(3)]
        assert max(b["width"] for b in bounds)-min(b["width"] for b in bounds)<=1.5,(width,bounds)
        assert abs(bounds[-1]["x"]+bounds[-1]["width"]-(g["x"]+g["width"]))<=5,(width,g,bounds)
        assert all(abs(b["y"]-bounds[0]["y"])<=1 for b in bounds),(width,bounds)
        assert filters.evaluate_all("es=>es.every(e=>e.scrollWidth<=e.clientWidth+1)"),width
        assert toolbar.evaluate("e=>e.scrollWidth<=e.clientWidth+1"),width
    check_filters()
    for status in ("inactive","all","active"):
        chosen=toolbar.locator(f'[data-os-customer-status={status}]')
        chosen.click()
        expect(chosen).to_have_attribute("aria-pressed","true")
        page.wait_for_function("(status)=>window.qa.some(x=>x.path.includes('/delivery/crm/customers?')&&new URL(x.path,location.href).searchParams.get('status')===status)",arg=status)
        expect(host.locator(".od-crm-card")).to_have_count(1)
        check_filters()
    export.click()
    page.wait_for_function("window.qaExports.length===1")
    assert page.evaluate("window.qaExports[0].name==='clientes.csv'&&window.qaExports[0].path.includes('/customers/export.csv')"),width
    page.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}-list.png",full_page=True,animations="disabled")
    page.locator('[data-os-action="new-customer"]').first.click()
    dialog=page.locator("#osDialog")
    form=dialog.locator("form")
    expect(form.locator('[name=crm_street]')).to_be_visible()
    def check_footer():
        d=dialog.bounding_box()
        f=form.locator(".od-crm-footer").bounding_box()
        sc=form.locator(".od-crm-scroll").bounding_box()
        assert abs(d["y"]+d["height"]-(f["y"]+f["height"]))<=4,(width,d,f)
        assert sc["y"]+sc["height"]<=f["y"]+2,(width,sc,f)
        assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+2"),width
    check_footer()
    form.locator('[name=name]').fill("Pessoa de teste")
    form.locator('[name=phone]').fill("67999990012")
    form.locator('[name=crm_postal]').fill("79002000")
    form.locator('[data-crm-cep]').click()
    expect(form.locator('[name=crm_street]')).to_have_value("Rua de homologação")
    form.locator('[name=crm_number]').fill("42")
    form.locator('[name=notes]').fill("Portaria")
    check_footer()
    dialog.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}-form.png",animations="disabled")
    form.locator("button[type=submit]").click()
    expect(dialog).not_to_be_visible()
    assert page.evaluate("window.qa.some(x=>x.method==='POST'&&x.data.delivery_address.address.street==='Rua de homologação')")
    host.locator('[data-os-customer]').first.click()
    panel=dialog.locator("#osDeliveryCustomerProfile")
    expect(panel.locator(".od-crm-metrics .os-metric")).to_have_count(4)
    assert panel.locator(".od-crm-profile-tabs").bounding_box()["height"]>=42,width
    assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+2"),width
    dialog.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}-profile.png",animations="disabled")
    panel.locator('[data-crm-tab=addresses]').click()
    expect(panel.locator(".od-crm-address-card")).to_contain_text("Rua de homologação")
    panel.locator('[data-crm-tab=orders]').click()
    expect(panel.locator(".od-crm-order")).to_contain_text("Água mineral 20 L")
    assert not errors,errors
    page.close()

with sync_playwright() as p:
    for engine in (p.chromium,p.webkit):
        browser=engine.launch(headless=True)
        for width,theme in ((320,"light"),(390,"dark"),(430,"light"),(768,"light"),(1440,"dark")):
            run(browser,width,theme)
            print("PASS",engine.name,width,theme,flush=True)
        browser.close()
