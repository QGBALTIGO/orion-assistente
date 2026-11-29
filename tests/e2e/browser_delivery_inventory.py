"""Responsive inventory workflow using the actual Orion panel modules and synthetic records."""
from pathlib import Path
import re
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
STATIC=ROOT/"app/static"
ART=ROOT/"artifacts/delivery-inventory-polish"
ART.mkdir(parents=True,exist_ok=True)
legacy_css="\n".join(re.findall(r"<style(?:\s[^>]*)?>(.*?)</style>",(STATIC/"panel.html").read_text(encoding="utf-8"),re.S))
V="54000000-0000-4000-8000-000000000001"
P="54000000-0000-4000-8000-000000000002"
S="54000000-0000-4000-8000-000000000003"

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
    for name in ("orion-delivery-editor.js","orion-delivery-catalog.js","orion-fields.js","orion-appointment-communications.js","orion-subscription-dashboard.js","orion-suite.js"):
        page.add_script_tag(path=STATIC/name)
    page.evaluate("""([V,P,S])=>{
      window.OrionFields.bind(document);
      const tenant='10000000-0000-4000-8000-000000000001';
      const features=['plan.manage','account.manage','business.setup'];
      const effective_plan={code:'none',name:'Sem acesso ativo',source:'none',status:'inactive',active:false,valid_until:null,version:1,revision:'synthetic-none',features,permissions:Object.fromEntries(features.map(f=>[f,true])),limits:{max_professionals:0,active_professionals:0,excess_professionals:0},manual_assignment:null,commercial_subscription:null,trial:null,platform_workspace:false,delivery_catalog_preview:true};
      const rows=[{variant_id:V,product_id:P,name:'Água mineral 20 L',variant_name:'Unidade',category:'Água',brand:'Fonte',price_kind:'fixed',unit_price_cents:1000,product_active:true,variant_active:true,product_revision:1,variant_revision:1,inventory_revision:1,mode:'tracked',quantity_on_hand:10,reserved_quantity:1,stock_managed:true,observed_at:'2020-01-01T00:00:00Z',valid_until:'2020-01-02T00:00:00Z',minimum_quantity:1,whatsapp_catalogue_status:'ready',unit:'un',allow_delivery:true,allow_pickup:true,sell_internally:true},
        {variant_id:'54000000-0000-4000-8000-000000000004',product_id:'54000000-0000-4000-8000-000000000005',name:'Produto com nome longo para verificar o alinhamento',variant_name:'Unidade',category:'Outros',price_kind:'fixed',unit_price_cents:55500,product_active:true,variant_active:true,product_revision:1,variant_revision:1,inventory_revision:1,mode:'tracked',quantity_on_hand:100,reserved_quantity:0,valid_until:'2020-01-01T00:00:00Z',minimum_quantity:1,whatsapp_catalogue_status:'restricted'}];
      window.qa=[];
      const result=items=>({items,offset:0,limit:25,has_more:false,categories:['Água','Outros']});
      window.OrionSuite.mount({user:{role:'member',name:'Synthetic',email:'synthetic@example.invalid'},tenants:[{id:tenant,name:'Empresa A',slug:'empresa-a',timezone:'America/Sao_Paulo',role:'owner'}],tenantId:tenant,initialRoute:'produtos-delivery',openLegacy(){},onRouteChange(){},
      async request(path,method='GET',data){
        if(path.endsWith('/management/permissions'))return {effective_plan};
        if(path.includes('/delivery/'))window.qa.push({path,method,data});
        if(path.includes('/availability')&&method==='PATCH'){
          const row=rows.find(r=>path.includes(r.product_id));row.product_active=data.active;row.product_revision++;
          return {product_id:row.product_id,active:row.product_active,revision:row.product_revision};
        }
        if(path.includes('/catalog/history?'))return result([{created_at:new Date().toISOString(),name:rows[0].name,variant_name:'Unidade',action:'observed',details:{movement:'initial',quantity:10,after:10,note:'Contagem inicial'}}]);
        if(path.includes('/catalog?')){
          const p=new URL(path,location.href).searchParams;
          return result(rows.filter(r=>(p.get('state')==='all'||!p.get('state')||(p.get('state')==='active')===r.product_active)&&r.name.toLowerCase().includes((p.get('search')||'').toLowerCase())));
        }
        if(path.includes('/suppliers?'))return result([{id:S,name:'Fonte de água',active:true,revision:1,phone:'67999999999'}]);
        if(path.includes('/purchases'))return method==='POST'?{id:P}:result([]);
        if(path==='/api/v1/admin/accounts/companies/unassigned')return {companies:[]};
        return [];
      }});
    }""",[V,P,S])
    host=page.locator("#osPageBody")
    cards=host.locator(".os-delivery-product-card")
    expect(cards).to_have_count(2)
    expect(cards.nth(1).get_by_text("Restrito no WhatsApp",exact=True)).to_be_visible()
    def no_overflow():
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),width
    no_overflow()
    tabs=host.locator("[role=tab]")
    tab_y=[tabs.nth(i).bounding_box()["y"] for i in range(tabs.count())]
    assert max(tab_y)-min(tab_y)<=2,(width,tab_y)
    search=host.locator('[name=search]')
    search.fill("Água");expect(cards).to_have_count(1)
    search.fill("");expect(cards).to_have_count(2)
    first=cards.first
    expect(first.locator(".od-available-stock strong")).to_have_text("9")
    expect(first.get_by_text("Contagem vencida",exact=True)).to_have_count(0)
    controls=first.locator(".od-product-actions").locator(":scope > button, :scope > details > summary")
    assert controls.count()==3
    bounds=[controls.nth(i).bounding_box() for i in range(3)]
    assert max(b["y"] for b in bounds)-min(b["y"] for b in bounds)<=2,(width,bounds)
    assert max(b["height"] for b in bounds)-min(b["height"] for b in bounds)<=2,(width,bounds)
    page.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}-catalog.png",full_page=True,animations="disabled")
    first.locator(".od-product-more summary").click()
    first.locator('[data-os-action=delivery-archive]').click()
    dialog=page.locator("#osDialog")
    expect(dialog.get_by_text("Arquivar produto",exact=True).first).to_be_visible()
    dialog.locator("button[type=submit]").click()
    expect(dialog).not_to_be_visible()
    expect(cards).to_have_count(1)
    host.locator("#osDeliveryFilters details summary").click()
    host.locator('[name=state]').select_option("inactive")
    host.locator("#osDeliveryFilters button[type=submit]").click()
    expect(cards).to_have_count(1)
    expect(cards.first.locator("h3")).to_have_text("Água mineral 20 L")
    cards.first.locator(".od-product-more summary").click()
    cards.first.locator('[data-os-action=delivery-archive]').click()
    dialog.locator("button[type=submit]").click()
    expect(dialog).not_to_be_visible()
    expect(cards).to_have_count(0)
    host.locator('[data-os-action=delivery-clear-filters]').click()
    expect(cards).to_have_count(2)
    host.locator('[data-os-action=delivery-create]').click()
    form=host.locator("#osDeliveryProductForm")
    expect(form).to_be_visible()
    expect(form.get_by_text("Habilita no WhatsApp os produtos permitidos.",exact=True)).to_be_visible()
    form.locator('[name=product_model]').select_option("agua-20l")
    expect(form.locator('[name=name]')).to_have_value("Água mineral 20 L")
    a,b=[form.locator(f'[name={n}]').bounding_box() for n in ("price","cost")]
    assert abs(a["y"]-b["y"])<=2,(width,a,b)
    no_overflow()
    assert form.locator(".od-product-availability .os-check").evaluate_all("es=>es.every(e=>e.getBoundingClientRect().height<=82)")
    page.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}-editor.png",full_page=True,animations="disabled")
    host.locator('[data-os-action=delivery-editor-back]').first.click()
    expect(cards).to_have_count(2)
    host.locator('[data-delivery-tab=history]').click()
    expect(host.locator(".od-inventory-movements")).to_be_visible()
    no_overflow()
    host.locator('[data-delivery-tab=purchases]').click()
    host.locator('[data-os-action=delivery-purchase]').click()
    expect(dialog).to_be_visible()
    expect(dialog.locator('[name=selected_supplier] option').last).to_have_text("Fonte de água")
    dialog.locator('[name=selected_supplier]').select_option(S)
    dialog.locator('[name=purchase_reference]').fill("NF 157")
    dialog.locator('[name=selected_product]').select_option(V)
    dialog.locator('[name=line_quantity]').fill("3")
    dialog.locator('[name=line_cost]').fill("4,25")
    dialog.locator('[data-purchase-add]').click()
    expect(dialog.locator(".od-purchase-total strong")).to_have_text("R$ 12,75")
    assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+2")
    footer=dialog.locator("button[type=submit]").bounding_box()
    assert footer["y"]+footer["height"]<=820+1,(width,footer)
    page.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}-purchase.png",animations="disabled")
    dialog.locator('[name=purchase_payment]').select_option("cash")
    dialog.locator("button[type=submit]").click()
    expect(dialog).not_to_be_visible()
    assert page.evaluate("window.qa.some(r=>r.method==='POST'&&r.path.includes('/purchases')&&r.data.items[0].quantity===3&&r.data.items[0].unit_cost_cents===425)")
    assert not errors,errors
    page.close()

with sync_playwright() as p:
    for engine in (p.chromium,p.webkit):
        browser=engine.launch(headless=True)
        for width in (320,360,390,430,768,1024,1440):
            for theme in ("light","dark"):
                run(browser,width,theme)
                print("PASS",engine.name,width,theme,flush=True)
        browser.close()
