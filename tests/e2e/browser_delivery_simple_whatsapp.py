"""Exercise the shipped Delivery connection UI using a synthetic provider.

No real account, message, QR secret, or pairing request leaves this fixture.
"""
from pathlib import Path
import json
import re
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
STATIC=ROOT/"app/static"
ART=ROOT/"artifacts/delivery-whatsapp"
ART.mkdir(parents=True,exist_ok=True)
CONTRACT=json.loads((ROOT/"tests/fixtures/subscription_devices_contract.json").read_text())
# Valid lossless placeholder for the synthetic provider in both browser engines.
PNG="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAUAAAAFAQAAAAClFBtIAAAAEklEQVR4nGOYwKDApMHkwaAAAAfOAUUmJQOCAAAAAElFTkSuQmCC"

def run(browser,width,method,theme):
    page=browser.new_page(viewport={"width":width,"height":844},is_mobile=width<768,has_touch=width<768)
    html='<!doctype html><html lang="pt-BR" data-theme="'+theme+'"><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body class="os-delivery-workspace"><main class="os-main" id="page-suite" data-os-current-route="whatsapp-delivery"><div id="osPageBody"><section id="osSubscriptionDevices"></section></div></main></body></html>'
    page.route("https://orion.test/**",lambda route: route.fulfill(status=200,content_type="text/html",body=html) if route.request.is_navigation_request() else route.abort())
    page.goto("https://orion.test/painel?aba=whatsapp-delivery")
    assert page.evaluate("isSecureContext && typeof crypto.randomUUID === 'function'")
    errors=[]
    page.on("pageerror",lambda error: errors.append(str(error)))
    # Mirror the actual panel stylesheet order, including the shared channels
    # rules that previously positioned the icons in a left-hand column.
    panel=(STATIC/"panel.html").read_text(encoding="utf-8")
    for match in re.finditer(r'<style(?:\s[^>]*)?>(.*?)</style>|<link[^>]+href="/panel-assets/([^"]+\.css)"[^>]*>',panel,re.S):
        inline,asset=match.groups()
        if asset:
            page.add_style_tag(path=STATIC/asset)
        else:
            page.add_style_tag(content=inline)
    page.add_style_tag(content="body{margin:0;padding:12px;box-sizing:border-box} #page-suite{max-width:100%;padding:0}")
    for name in ("orion-fields.js","orion-connect.js","orion-subscription-devices.js"):
        page.add_script_tag(path=STATIC/name)
    page.evaluate("""({contract,png})=>{
      const item=structuredClone(contract.list_response.items[0]),id=item.id,base='/api/v1/tenants/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/subscription-whatsapp/devices';
      let created=false,reads=0,qrReads=0,linked=false,attempted=false,pairing=false;
      window.qa={writes:[],qrReads:0,connect:()=>{linked=true}};
      const ready=()=>({...item,status:'qr_ready',capabilities:{...item.capabilities,connect:false,qr:true,pair:true}});
      const state=()=>linked?{...ready(),status:'connected',phone_verified:true,phone:'5567999999901'}:pairing?{...ready(),status:'pairing'}:attempted?ready():item;
      window.OrionSubscriptionDevices.mount({host:document.querySelector('#osSubscriptionDevices'),connectionOnly:true,tenantId:'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
        async request(path,method='GET',payload){
          if(method==='POST')window.qa.writes.push({path,action:payload.action});
          if(path===base&&method==='GET')return {...contract.list_response,items:created?[state()]:[],usage:{used:Number(created),limit:1},can_create:!created};
          if(path===base&&method==='POST'){created=true;return {device:item};}
          if(path===base+'/'+id)return {device:state()};
          if(path.endsWith('/actions')&&payload.action==='connect'){attempted=true;return {...contract.operation_response,operation:{...contract.operation_response.operation,device_id:id,action:'connect',status:'succeeded'},device:ready()};}
          if(path.endsWith('/qr')){qrReads++;window.qa.qrReads=qrReads;return {device_id:id,revision:item.revision,image:qrReads===1?null:png,expires_in_ms:qrReads===1?0:45000};}
          if(path.endsWith('/pair')&&payload.phone==='5567999999901'){pairing=true;return contract.pair_response;}
          throw Error('Unexpected request');
        }});
    }""",{"contract":CONTRACT,"png":PNG})
    guide=page.locator(".os-sd-guide")
    confirm=page.locator('[data-sd-action="confirm-guide"]')
    expect(guide).to_be_visible()
    expect(guide.locator("li")).to_have_count(7)
    assert page.evaluate("innerWidth")==width,width
    assert page.evaluate("window.qa.writes.length===0&&window.qa.qrReads===0")
    if method=="code":page.locator('[data-sd-method="code"]').click()
    expect(guide).to_contain_text("Conectar com número de telefone" if method=="code" else "câmera do WhatsApp")
    assert page.evaluate("window.qa.writes.length===0&&window.qa.qrReads===0")
    methods=page.locator(".wizard-methods button")
    assert methods.count()==2
    left,right=(methods.nth(i).bounding_box() for i in range(2))
    assert abs(left["y"]-right["y"])<=1 and abs(left["width"]-right["width"])<=1,(width,left,right)
    assert abs(left["height"]-right["height"])<=1,(width,left,right)
    assert 90<=left["height"]<=124,(width,left)
    for method_card in (methods.nth(0),methods.nth(1)):
        card=method_card.bounding_box()
        parts=[method_card.locator(sel).bounding_box() for sel in (".wizard-method-icon","strong","span:last-child")]
        for part in parts:
            assert abs(part["x"]+part["width"]/2-(card["x"]+card["width"]/2))<=1.5,(width,card,part)
            assert part["x"]>=card["x"]-1 and part["x"]+part["width"]<=card["x"]+card["width"]+1,(width,card,part)
        for previous,next_part in zip(parts,parts[1:]):
            assert previous["y"]+previous["height"]<=next_part["y"]+1,(width,parts)
        assert method_card.evaluate("e=>e.scrollWidth<=e.clientWidth+1"),width
    active=page.locator('.wizard-method[aria-pressed=true]')
    assert active.evaluate("e=>parseFloat(getComputedStyle(e).borderTopWidth)===1 && getComputedStyle(e).boxShadow==='none'"),width
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    page.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{method}-{theme}-guide.png",full_page=True)
    confirm.click()
    expect(guide).to_have_count(0)
    expect(page.locator("dialog")).to_have_count(0)
    if method=="qr":
        expect(page.locator("[data-sd-qr] img")).to_be_visible(timeout=12000)
    else:
        page.get_by_label("Número do WhatsApp",exact=True).fill("(67) 99999-9901")
        page.get_by_role("button",name="Gerar código",exact=True).click()
        expect(page.locator("[data-sd-code]")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    assert page.evaluate("Array.from(document.querySelectorAll('.os-sd-simple-card button')).every(b=>b.scrollWidth<=b.clientWidth+1)")
    page.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{method}-{theme}.png")
    page.evaluate("window.qa.connect()")
    expect(page.get_by_role("heading",name="WhatsApp conectado",exact=True)).to_be_visible(timeout=12000)
    expect(page.locator("[data-sd-qr],[data-sd-code]")).to_have_count(0)
    assert page.evaluate("window.qa.writes.length")== (2 if method=="qr" else 3)
    assert page.evaluate("window.qa.writes.every(w=>!w.action||w.action==='connect')")
    assert not errors,errors
    page.close()


def run_assistant(browser,width,theme,incident=False,retained=False):
    page=browser.new_page(viewport={"width":width,"height":844},is_mobile=width<768,has_touch=width<768)
    if incident or retained: page.clock.install()
    html='<!doctype html><html lang="pt-BR" data-theme="'+theme+'"><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body><div id="appView" class="app"><aside class="sidebar"><div class="brand">Orion</div></aside><main class="content"><section id="page-original" class="page">Original</section></main></div></body></html>'
    page.route("https://orion.test/**",lambda route:route.fulfill(status=200,content_type="text/html",body=html) if route.request.is_navigation_request() else route.abort())
    for variant in ("light", "dark"):
        logo=STATIC/f"orion-brand-{variant}.svg"
        page.route(f"https://orion.test/brand/{logo.name}",lambda route:route.fulfill(path=STATIC/route.request.url.rsplit("/",1)[-1],content_type="image/svg+xml"))
    page.goto("https://orion.test/painel")
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    panel=(STATIC/"panel.html").read_text(encoding="utf-8")
    for match in re.finditer(r'<style(?:\s[^>]*)?>(.*?)</style>|<link[^>]+href="/panel-assets/([^"]+\.css)"[^>]*>',panel,re.S):
        inline,asset=match.groups()
        if asset:page.add_style_tag(path=STATIC/asset)
        else:page.add_style_tag(content=inline)
    page.add_style_tag(content="body{margin:0} #appView .content{min-width:0}")
    for name in ("orion-fields.js","orion-connect.js","orion-subscription-devices.js","orion-appointment-communications.js","orion-subscription-dashboard.js","orion-delivery-crm.js","orion-suite.js"):
        page.add_script_tag(path=STATIC/name)
    page.evaluate("""({contract,png,incident,retained})=>{
      window.OrionFields.bind(document);
      const tenant='10000000-0000-4000-8000-000000000001';
      const features=['plan.manage','account.manage','business.setup','clients.manage','finance.basic','devices.manage'];
      const effective_plan={code:'none',name:'Sem acesso ativo',source:'none',status:'inactive',active:false,valid_until:null,version:1,revision:'synthetic-none',features,permissions:Object.fromEntries(features.map(f=>[f,true])),limits:{max_professionals:0,active_professionals:0,excess_professionals:0},manual_assignment:null,commercial_subscription:null,trial:null,platform_workspace:false,delivery_catalog_preview:true};
      const item=structuredClone(contract.list_response.items[0]),id=item.id,base='/api/v1/tenants/'+tenant+'/subscription-whatsapp/devices';
      let linked=incident||retained,failed=incident,held=retained,assistant={device_id:id,enabled:true,revision:item.revision,eligible_products:1};
      const device=()=>({...item,revision:assistant.revision,status:held?'needs_attention':failed?'degraded':linked?'connected':'qr_ready',transport_connected:linked,metrics:{...item.metrics,timezone:'America/Campo_Grande'},connection_health:held?{state:'needs_attention',reason:'ingress_review_required',action:'review_incoming_messages',ingress_blocked:1,ingress_pending:0}:failed?{state:'degraded',reason:'outbound_preparation_failed',action:'inspect_outbound_preparation',outbound_preparation_stage:'recipient_proof',outbound_preparation_at:'2026-11-29T20:04:11Z'}:null,phone_verified:linked,phone:linked?'5567999999901':null,pending_operation:null,capabilities:{...item.capabilities,connect:false,qr:!linked,pair:!linked}});
      window.qa={writes:[],link:()=>{linked=true},recover:()=>{failed=false;held=false}};
      window.OrionSuite.mount({user:{role:'member',name:'Synthetic',email:'synthetic@example.invalid'},tenants:[{id:tenant,name:'Empresa A',slug:'empresa-a',timezone:'America/Campo_Grande',role:'owner'}],tenantId:tenant,initialRoute:'whatsapp-delivery',openLegacy(){},onRouteChange(){},
      async request(path,method='GET',data){
        if(path.endsWith('/management/permissions'))return {effective_plan};
        if(path===base+'/delivery-assistant'){
          if(method==='PUT'){window.qa.writes.push({path,method,data});assistant={...assistant,enabled:data.enabled,revision:assistant.revision+1};}
          return {...assistant};
        }
        if(path===base)return {...contract.list_response,items:[device()],usage:{used:1,limit:1},can_create:false};
        if(path===base+'/'+id)return {device:device()};
        if(path.endsWith('/qr'))return {device_id:id,revision:assistant.revision,image:png,expires_in_ms:45000};
        if(path==='/api/v1/admin/accounts/companies/unassigned')return {companies:[]};
        if(method!=='GET')throw Error('Unexpected mutation');
        return [];
      }});
    }""",{"contract":CONTRACT,"png":PNG,"incident":incident,"retained":retained})
    card=page.locator("#osDeliveryAssistant")
    if retained:
        connection=page.locator(".os-sd-link-summary")
        expect(connection.get_by_role("heading",name="WhatsApp conectado")).to_be_visible()
        expect(connection.locator(".os-device-health")).to_contain_text("Uma mensagem recebida precisa")
        expect(card.locator(".od-assistant-header .os-badge")).to_have_text("Precisa de atenção")
        expect(connection.locator("[data-sd-action=restart],[data-sd-action=switch-number]")).to_have_count(0)
        a,b=connection.bounding_box(),card.bounding_box()
        assert abs(a["x"]-b["x"])<=2 and abs(a["width"]-b["width"])<=2 and a["width"]<=882,(width,a,b)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
        assert page.evaluate("window.qa.writes.length===0")
        page.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}-retained.png")
        page.evaluate("window.qa.recover()")
        page.clock.fast_forward(16000)
        expect(card.locator(".od-assistant-header .os-badge")).to_have_text("Ativo")
        expect(connection.locator(".os-device-health")).to_have_count(0)
        assert page.evaluate("window.qa.writes.length===0")
        assert not errors,errors
        page.close()
        return
    if incident:
        connection=page.locator(".os-sd-link-summary")
        expect(connection.get_by_role("heading",name="WhatsApp conectado")).to_be_visible()
        expect(connection.get_by_role("status")).to_contain_text("destinatário")
        expect(connection.get_by_role("status")).to_contain_text("Última falha em")
        expect(connection.get_by_role("button",name="Atualizar estado")).to_have_count(0)
        expect(card.locator(".od-assistant-header .os-badge")).to_have_text("Falha nas respostas")
        expect(card.locator(".od-assistant-facts")).to_contain_text("Conectado")
        # Both independent panels must occupy the same column, also on desktop.
        connection_box, assistant_box = connection.bounding_box(), card.bounding_box()
        assert abs(connection_box["x"]-assistant_box["x"]) <= 2, (width, connection_box, assistant_box)
        assert abs(connection_box["width"]-assistant_box["width"]) <= 2, (width, connection_box, assistant_box)
        assert connection_box["width"] <= 882, (width, connection_box)
        head=connection.locator(".os-sd-link-heading").bounding_box()
        issue=connection.get_by_role("status").bounding_box()
        assert head["y"]+head["height"]<=issue["y"],(width,head,issue)
        assert connection.bounding_box()["height"]<245,(width,connection.bounding_box())
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
        assert connection.evaluate("e=>Array.from(e.querySelectorAll('*')).every(n=>n.scrollWidth<=n.clientWidth+1||n instanceof SVGElement)")
        if width<768:
            expect(page.locator(".os-mobile-brand img")).to_be_visible()
            assert page.locator(".os-mobile-brand img").evaluate("img=>img.complete&&img.naturalWidth>0")
        page.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}-reply-health.png")
        page.evaluate("window.qa.recover()")
        page.clock.fast_forward(16000)
        expect(card.locator(".od-assistant-header .os-badge")).to_have_text("Ativo")
        expect(connection.get_by_role("status")).to_have_count(0)
        assert page.evaluate("window.qa.writes.length===0")
        assert not errors,errors
        page.close()
        return
    expect(card.locator(".od-assistant-header .os-badge")).to_have_text("Aguardando conexão")
    expect(card.locator(".od-assistant-fact")).to_have_count(3)
    expect(card.locator(".od-assistant-facts")).to_contain_text("1 produto")
    actions=card.locator(".od-assistant-actions>.os-button")
    assert actions.count()==3
    rects=[actions.nth(i).bounding_box() for i in range(3)]
    assert max(r["y"] for r in rects)-min(r["y"] for r in rects)<=1,(width,rects)
    assert max(r["height"] for r in rects)-min(r["height"] for r in rects)<=1,(width,rects)
    assert max(r["width"] for r in rects)-min(r["width"] for r in rects)<=1,(width,rects)
    assert card.evaluate("e=>e.scrollWidth<=e.clientWidth+1"),width
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),width
    expect(card.locator(".od-assistant-help")).not_to_have_attribute("open","")
    card.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}-assistant.png",animations="disabled")
    page.locator('[data-sd-action=confirm-guide]').click()
    expect(page.locator('[data-sd-qr] img')).to_be_visible(timeout=12000)
    page.evaluate("window.qa.link()")
    expect(card.locator(".od-assistant-header .os-badge")).to_have_text("Ativo",timeout=12000)
    card.locator('[data-delivery-assistant-toggle]').click()
    expect(card.locator(".od-assistant-header .os-badge")).to_have_text("Pausado")
    assert page.evaluate("window.qa.writes.length===1&&window.qa.writes[0].data.enabled===false")
    assert not errors,errors
    page.close()

with sync_playwright() as p:
    for engine in (p.chromium,p.webkit):
        browser=engine.launch(headless=True)
        for width,method,theme in ((320,"qr","light"),(390,"code","dark"),(430,"qr","light"),(768,"code","light"),(1440,"qr","dark")):
            run(browser,width,method,theme)
            print("PASS",engine.name,width,method,theme,flush=True)
        for width,theme in ((320,"light"),(390,"dark"),(1440,"light")):
            run_assistant(browser,width,theme)
            print("PASS attendant",engine.name,width,theme,flush=True)
        for width in (320,360,390,430,768,1024,1440):
            for theme in ("dark","light"):
                run_assistant(browser,width,theme,incident=True)
                print("PASS reply readiness",engine.name,width,theme,flush=True)
        for width in (320,768,1440,1920):
            for theme in ("dark","light"):
                run_assistant(browser,width,theme,retained=True)
                print("PASS retained",engine.name,width,theme,flush=True)
        browser.close()
        print("PASS",engine.name,flush=True)
