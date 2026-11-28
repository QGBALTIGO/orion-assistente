"""Visual regression: native markers replaced by SVG, preserving summary semantics.

Uses production styles copied into the checkout and representative HTML from
each disclosure family. No real accounts or network writes.
"""
from pathlib import Path
import re
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
STATIC=ROOT/"app/static"
ART=ROOT/"artifacts/disclosure-svg"
ART.mkdir(parents=True,exist_ok=True)
SVG='<svg class="os-icon" aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor"><path d="m6 9 6 6 6-6"/></svg>'
PLUS='<svg class="os-icon" aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor"><path d="M12 5v14M5 12h14"/></svg>'
FIXTURES=[
  ("ordinary","", "Vasilhames", "chevron"),
  ("order-actions","os-delivery-extra-actions","Mais ações","more"),
  ("affiliate","af-disclosure","Filtros avançados","chevron"),
  ("dentist-stock","os-stock-create","Cadastrar material","plus"),
  ("dentist-record","os-dental-entry","<strong>28/11/2026</strong><small>Profissional de avaliação</small>","chevron"),
  ("customer-data","os-audience-details","Dados da assinatura","chevron"),
  ("plan-privacy","op-privacy","Como usamos seus dados","chevron"),
  ("driver","detail","Cliente ausente ou devolução","chevron"),
  ("whatsapp","os-sd-simple-options","Opções da conexão","chevron"),
  ("campaign","os-card","Partes da mensagem","chevron"),
  ("bare-long","","Informações adicionais para pedidos e entregas da empresa com nome muito comprido","chevron"),
  ("legacy","workspace-details","Verificação do destinatário e da entrega","chevron"),
  ("more","os-more-fields",SVG+'<span class="os-disclosure-label">Pagamento e observações</span>',"chevron"),
  ("sources","os-ai-sources",SVG+'<span class="os-disclosure-label">Dados usados nesta resposta</span>',"chevron"),
  ("dental-period","os-dental-sales-period",SVG+"<span>Período de criação</span>","chevron"),
  ("delivery-filter","od-advanced",SVG+"<span>Filtros e visualização</span>"+SVG,"existing"),
  ("delivery-values","os-delivery-dashboard-values","<span>Detalhamento do período</span>"+SVG,"existing"),
  ("delivery-hours","odd-hour-values","<span>Pedidos por horário</span>"+SVG,"existing"),
  ("delivery-comparison","os-delivery-period-comparison","<span>Comparar indicadores</span>"+SVG,"existing"),
  ("automations","os-automation-rule","<span>Confirmar presença</span>"+SVG,"existing"),
  ("site-request","os-site-request",'<span class="os-site-request-person"><strong>Cliente teste</strong><small>Empresa</small></span><span class="os-site-request-intent">Interesse</span><span class="os-site-request-state"><span class="os-badge os-success">Ativo</span><time datetime="2026-11-28">28/11/2026</time></span>'+SVG,"existing"),
  ("device-menu","os-device-menu",SVG+"<span>Opções</span>","existing"),
  ("legacy-menu","device-menu",SVG+" Opções","existing"),
  ("device-setting","os-device-setting-section","<span>Horários</span>"+SVG,"existing"),
  ("chatbot-filter","os-chatbot-filter-advanced",SVG+"Pesquisa avançada","existing"),
  ("chatbot-details","os-chatbot-card-details","<span>Detalhes e prévia</span>"+SVG,"existing"),
  ("client-more","os-client-more",'<span class="os-client-more-icon">'+PLUS+'</span><span>Mais dados</span>',"existing"),
  ("compact","os-compact-disclosure",'<span class="os-detail-toggle-icon">'+PLUS+SVG+'</span><span>Detalhes</span>',"existing"),
  ("history","os-client-history",'<span class="os-client-history-title">Histórico</span><span class="os-client-history-chevron">'+SVG+'</span>',"existing"),
  ("inbox-menu","os-inbox-more",SVG+" Mais","existing"),
  ("appointments","os-inbox-appointments","<span>Agendamentos</span>"+SVG,"existing"),
  ("central-filters","os-central-filters","<span>Filtros</span>","before"),
  ("central-reply","os-central-quick-reply","Usar resposta rápida","before"),
  ("landing-faq","","Pergunta frequente "+PLUS,"existing"),
]
def row(id,cls,label,kind):
    attributes=' name="orion-faq"' if id=="landing-faq" else ""
    return f'<details id="{id}" class="{cls}"{attributes}><summary>{label}</summary><div class="fixture-body"><label>Observação <input value="Preservar"></label></div></details>'
for page,route in (("orion-delivery-driver.html","panel-assets"),("orion-professional.html","panel-assets"),("orion-delivery-store.html","public-assets"),("panel.html","panel-assets"),("orion-public.html","public-assets"),("orion-appointment.html","appointment-assets")):
    assert f'/{route}/orion-focus.css' in (STATIC/page).read_text(),page
panel=(STATIC/"panel.html").read_text()
# Preserve the shipped legacy panel's inline disclosure styling, but do not
# execute any application JS or fetch real data.
legacy_css="\n".join(re.findall(r"<style(?:\s[^>]*)?>(.*?)</style>",panel,re.S))
def run(browser,width,theme):
    page=browser.new_page(viewport={"width":width,"height":900},has_touch=width<768,reduced_motion="reduce")
    page.set_content('<!doctype html><html lang="pt-BR" data-theme="'+theme+'"><body><div id="appView"><div class="orion-workspace os-delivery-dashboard os-inbox">'+
      ''.join(row(*f) for f in FIXTURES)+'</div></div></body></html>')
    page.add_style_tag(content=legacy_css)
    for name in ("orion-suite.css","orion-delivery-dashboard.css","orion-delivery-editor.css","orion-dental-clinic.css","orion-plans.css","orion-inbox.css","orion-subscription-audience.css","orion-subscription-devices.css","orion-subscription-chatbot.css","orion-affiliate-workspace.css"):
        page.add_style_tag(path=STATIC/name)
    page.add_style_tag(path=STATIC/"orion-focus.css")
    page.add_style_tag(content="body{margin:0;padding:12px;box-sizing:border-box;background:var(--os-bg,#f4f7fa);color:var(--os-text,#132035)} #appView{display:block!important;width:100%;min-height:0} #appView>.orion-workspace{display:grid!important;position:static!important;grid-template-columns:minmax(0,1fr);gap:8px;padding:0;width:100%;max-width:740px;margin:auto} #appView>.orion-workspace>details{position:relative;min-width:0;padding:9px 12px;border:1px solid var(--os-border,#ced7e4);border-radius:10px;background:var(--os-card,white);max-width:100%} .fixture-body{padding:8px 0} .fixture-body input{width:min(150px,100%)}")
    assert page.locator("details").count()==len(FIXTURES)
    for id,cls,label,kind in FIXTURES:
        item=page.locator("#"+id)
        summary=item.locator(":scope>summary")
        def inspect():
            return summary.evaluate("""s=>{
                const cs=getComputedStyle(s),marker=getComputedStyle(s,'::marker'),after=getComputedStyle(s,'::after'),before=getComputedStyle(s,'::before');
                const mask=x=>x.maskImage||x.webkitMaskImage||'';
                return {list:cs.listStyleType,marker:marker.content,mask:mask(after),beforeMask:mask(before),transform:after.transform,
                        afterContent:after.content,afterWidth:parseFloat(after.width),border:after.borderRightWidth,
                        scroll:s.scrollWidth,client:s.clientWidth,transition:after.transitionDuration};
            }""")
        closed=inspect()
        assert closed["list"]=="none", (id,width,closed)
        if kind in ("chevron","plus","more"):
            assert "svg+xml" in closed["mask"] and closed["afterWidth"]==18 and closed["border"]=="0px", (id,width,closed)
            assert closed["transition"]=="0s", (id,closed)
        elif kind=="before":
            assert "svg+xml" in closed["beforeMask"] and "svg+xml" not in closed["mask"], (id,closed)
        else:
            assert "svg+xml" not in closed["mask"], (id,closed)
        # Clicking the native summary is sufficient. Keyboard toggles without
        # a custom button or losing the form value on collapse.
        if width<768:summary.tap()
        else:summary.click()
        expect(item).to_have_attribute("open","")
        opened=inspect()
        if kind=="chevron":
            assert opened["transform"]!=closed["transform"], (id,width,closed,opened)
        if kind in ("plus","more"):
            assert opened["mask"]!=closed["mask"], (id,width,closed,opened)
        if kind=="before":
            assert opened["beforeMask"]!=closed["beforeMask"], (id,width,closed,opened)
        summary.focus()
        summary.press("Enter")
        expect(item).not_to_have_attribute("open","")
        assert item.locator("input").input_value()=="Preservar"
        assert closed["scroll"]<=closed["client"]+2,(id,width,closed)
    page.locator("#ordinary").scroll_into_view_if_needed()
    page.screenshot(path=ART/f"{browser.browser_type.name}-{width}-{theme}.png",animations="disabled")
    page.close()
with sync_playwright() as p:
    for engine in (p.chromium,p.webkit):
        browser=engine.launch()
        for width,theme in ((320,"light"),(390,"dark"),(768,"light"),(1440,"dark")):
            run(browser,width,theme)
        browser.close()
        print("PASS",engine.name, len(FIXTURES)*4,"disclosures",flush=True)
