"""Exercise Fiscal through the normal panel route, with a synthetic business and API."""

import os
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright
from scripts.plan_fixture import synthetic_plan_state
from test_finance_responsive import HTML, CSS, JS, FIELDS_CSS, FIELDS_JS, MOCK

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "app/static"
PAYLOAD = """    if(path.includes('/delivery/fiscal')){
      window.fiscalRequests??=[];
      window.fiscalRequests.push({path,method,data});
      window.fiscalStore??={revision:0,legal_name:'Distribuidora de homologação com nome empresarial extenso Orion',cnpj:'',models:[],uf:'MS'};
      if(path.endsWith('/setup')){
        if(method==='PUT'){ if(!data.cnpj)throw Error('CNPJ obrigatório');window.fiscalStore={...data,revision:1};}
        return {settings:window.fiscalStore,configured:!!window.fiscalStore.revision,profiles:[],series:[],vault_ready:false};
      }
      const id='20000000-0000-4000-8000-000000000002';
      if(path.endsWith('/orders/'+id+'/readiness'))return {order_id:id,order_revision:1,order_status:'confirmed',
        sales_channel:'counter',mode:'counter',items:1,missing_profiles:[],existing_draft:null,
        production_enabled:false,tax_review_required:true,models:[
          {model:'65',can_prepare:false,blockers:[{code:'model_disabled',message:'Modelo não habilitado no estabelecimento.'}]},
          {model:'55',can_prepare:true,blockers:[],homologation_series:{series:1,next_number:10}}]};
      const check={requested_at:'2026-11-29T10:00:00-04:00',recorded_at:'2026-11-29T10:00:01-04:00',quantity:1,code:'111'};
      if(path.endsWith('/open-manifests'))return {...check,documents:[{access_key:'7'.repeat(44),protocol:'143000000000001'}]};
      const sale={id,model:'55',order_id:id,total_cents:100,homologation_state:'authorized',cancelled_homologation:true};
      if(path.endsWith('/drafts/'+id))return {...sale,snapshot:{sales_channel:'counter',items:[]},
        homologation:{state:'authorized',access_key:'5'.repeat(44),events:[
          {kind:'cancel',state:'registered',sequence:1,code:'135',reason:'Evento de teste registrado'}]}};
      if(path.includes('period=7&'))return {draft_count:2,received_count:0,drafts:[sale],received:[],
        homologation_metrics:[{state:'authorized',quantity:1,total_cents:9876543210},{state:'cancelled',quantity:1,total_cents:100}],configured:true};
      return {draft_count:0,received_count:0,drafts:[],received:[],configured:!!window.fiscalStore.revision,
        open_manifests:window.fiscalStore.models.includes('58')?check:null};
    }
    return [];"""


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
@pytest.mark.parametrize("width", [320, 360, 390, 430, 768, 1024, 1440])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_fiscal_workspace(engine, width, theme):
    plan = synthetic_plan_state("10000000-0000-4000-8000-000000000001")
    plan.update(delivery_catalog_preview=True, fiscal_workspace=True)
    with sync_playwright() as pw:
        options = {}
        if engine == "chromium" and os.getenv("ORION_TEST_CHROMIUM_BINARY"):
            options = {
                "executable_path": os.environ["ORION_TEST_CHROMIUM_BINARY"],
                "args": ["--no-sandbox", "--disable-gpu", "--single-process"],
            }
        browser = getattr(pw, engine).launch(headless=True, **options)
        try:
            page = browser.new_page(viewport={"width": width, "height": 850}, has_touch=width < 768)
            issues = []
            page.on("pageerror", lambda e: issues.append(str(e)))
            page.route(
                "https://orion.test/panel",
                lambda r: r.fulfill(
                    content_type="text/html",
                    body=HTML.replace('data-theme="dark"', f'data-theme="{theme}"'),
                ),
            )
            page.goto("https://orion.test/panel")
            for css in [
                CSS,
                FIELDS_CSS,
                (STATIC / "orion-delivery-dashboard.css").read_text(),
                (STATIC / "orion-delivery-editor.css").read_text(),
            ]:
                page.add_style_tag(content=css)
            for js in [FIELDS_JS, (STATIC / "orion-fiscal.js").read_text(), JS]:
                page.add_script_tag(content=js)
            mock = MOCK.replace("initialRoute:'financeiro'", "initialRoute:'fiscal-delivery'").replace(
                "    return [];", PAYLOAD
            )
            page.evaluate(mock, {"effectivePlan": plan})
            ws = page.locator("[data-fiscal-workspace]")
            ws.wait_for(timeout=8000)
            assert page.locator("#osPageBody h1").inner_text() == "Fiscal"
            for key in ("today", "7", "30", "all"):
                b = ws.locator('[data-fiscal="period"][data-id="' + key + '"]')
                b.click()
                if key == "7":
                    label = ws.get_by_text("Valor autorizado · Homologação", exact=True)
                    label.wait_for()
                    card = label.locator("xpath=ancestor::article")
                    assert card.evaluate("el=>el.scrollWidth<=el.clientWidth+2")
                    ws.get_by_role("button", name="Ver detalhes").click()
                    dialog = page.locator("#osDialog")
                    dialog.get_by_role("heading", name="NF-e de homologação").wait_for()
                    dialog.get_by_text("5" * 44, exact=True).wait_for()
                    assert dialog.get_by_role("link", name="XML original").get_attribute("href").endswith("/homologation/xml")
                    assert dialog.get_by_role("link", name="Baixar evento").get_attribute("href").endswith("/events/cancel/1.xml")
                    assert dialog.get_by_role("link", name="Abrir DANFE").count() == 0
                    assert dialog.evaluate("el=>el.scrollWidth<=el.clientWidth+2")
                    dialog.get_by_role("button", name="Fechar", exact=True).click()
                    ws.get_by_role("button", name="Exportar homologação").click()
                    dialog.get_by_role("heading", name="Exportar documentos e eventos de homologação").wait_for()
                    assert dialog.get_by_label("De", exact=True).is_visible()
                    assert dialog.get_by_label("Até", exact=True).is_visible()
                    assert dialog.evaluate("el=>el.scrollWidth<=el.clientWidth+2")
                    dialog.get_by_role("button", name="Fechar", exact=True).click()
                page.wait_for_function(
                    "(k)=>document.querySelector('[data-fiscal=period][data-id=\"'+k+'\"]').getAttribute('aria-pressed')==='true'",
                    arg=key,
                )
            bar = ws.locator(".odd-period-quick")
            assert bar.evaluate("n=>new Set([...n.children].map(x=>x.offsetTop)).size") == 1
            assert page.evaluate("document.documentElement.scrollWidth") <= width + 2
            style = ws.locator(".os-delivery-dashboard-metric").first.evaluate(
                "n=>[getComputedStyle(n).borderRadius,getComputedStyle(n.querySelector('strong')).fontFamily]"
            )
            assert (
                ws.locator(".od-tab-strip").evaluate("n=>new Set([...n.children].map(x=>x.offsetTop)).size")
                == 1
            )
            assert style[0] not in ("0px", "") and style[1]
            if os.getenv("ORION_FISCAL_SCREENSHOTS") and width in (320, 390, 768, 1440):
                dest = Path(os.environ["ORION_FISCAL_SCREENSHOTS"])
                dest.mkdir(exist_ok=True, parents=True)
                page.screenshot(path=str(dest / f"fiscal-{engine}-{width}-{theme}.png"))
            ws.get_by_role("button", name="Recebidos", exact=True).click()
            ws.get_by_text("Nenhum XML recebido").wait_for()
            ws.get_by_role("button", name="Configurações", exact=True).click()
            ws.get_by_role("button", name="Configurar estabelecimento").click()
            form = page.locator("#osDialog form")
            form.get_by_label("CNPJ", exact=True).fill("12.ABC.345/01DE-35")
            assert form.get_by_label("CNPJ", exact=True).input_value() == "12.ABC.345/01DE-35"
            form.get_by_role("button", name="Salvar", exact=True).click()
            ws.get_by_role("button", name="Editar cadastro").wait_for(timeout=5000)
            ws.get_by_role("button", name="Selecionar modelos").click()
            form.get_by_label("NF-e", exact=True).check()
            form.get_by_label("MDF-e", exact=True).check()
            form.get_by_role("button", name="Salvar", exact=True).click()
            ws.get_by_role("button", name="Cadastrar série").wait_for(timeout=5000)
            ws.get_by_role("button", name="Ver consulta da SVRS").click()
            manifest_detail = page.locator("#osDialog")
            manifest_detail.get_by_text("7" * 44, exact=True).wait_for()
            assert manifest_detail.get_by_text("143000000000001", exact=True).is_visible()
            assert manifest_detail.evaluate("el=>el.scrollWidth<=el.clientWidth+2")
            manifest_detail.get_by_role("button", name="Fechar", exact=True).click()
            page.evaluate("""id=>{const button=document.createElement('button');button.type='button';
              button.dataset.osAction='delivery-fiscal-order';button.dataset.order=id;
              button.textContent='Abrir fiscal do pedido';document.querySelector('#osPageBody').append(button);}""", "20000000-0000-4000-8000-000000000002")
            page.get_by_role("button", name="Abrir fiscal do pedido").click()
            review = page.locator("#osDialog")
            review.get_by_role("heading", name="Preparar documento fiscal").wait_for()
            assert review.locator('select[name="model"] option').all_text_contents() == ["NF-e"]
            review.get_by_text("A tributação da operação continua sujeita à revisão responsável", exact=False).wait_for()
            assert review.evaluate("el=>el.scrollWidth<=el.clientWidth+2")
            review.get_by_role("button", name="Fechar", exact=True).click()
            assert page.evaluate("document.documentElement.scrollWidth") <= width + 2
            assert not issues, issues
        finally:
            browser.close()
