"""Delivery report UI parity in real browsers; synthetic tenant and data only."""
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright
from scripts.plan_fixture import synthetic_plan_state
from test_finance_responsive import HTML, CSS, JS, FIELDS_CSS, FIELDS_JS, MOCK

ROOT=Path(__file__).resolve().parents[2]
def static(name):
    return (ROOT/'app/static'/name).read_text(encoding='utf-8')
SHARED=static('orion-delivery-dashboard.css')
ORDERS=static('orion-delivery-orders.js')
REPORTS=static('orion-delivery-reports.js')
DASHBOARD=static('orion-delivery-dashboard.js')

@pytest.mark.parametrize("engine,width,theme",[
    ("webkit",320,"dark"),("webkit",390,"light"),("chromium",430,"dark"),
    ("chromium",768,"light"),("chromium",1440,"dark")])
def test_reports_layout_all_views(engine,width,theme):
    plan=synthetic_plan_state("10000000-0000-4000-8000-000000000001")
    plan["delivery_catalog_preview"]=True
    with sync_playwright() as pw:
        browser=getattr(pw,engine).launch(headless=True)
        page=browser.new_page(viewport={"width":width,"height":850},has_touch=width<768)
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        try:
            page.route("https://orion.test/panel",lambda route:route.fulfill(status=200,content_type="text/html; charset=utf-8",body=HTML.replace('data-theme="dark"',f'data-theme="{theme}"')))
            page.goto("https://orion.test/panel")
            for style in [CSS,SHARED,FIELDS_CSS]:page.add_style_tag(content=style)
            for script in [FIELDS_JS,ORDERS,REPORTS,DASHBOARD,JS]:page.add_script_tag(content=script)
            page.evaluate("() => { window.OrionFields.bind(document); }")
            mock=MOCK.replace("initialRoute:'financeiro'","initialRoute:'relatorio-delivery'").replace("    return [];","""    if(path.includes('/delivery/reports/')){
      const q=new URL(path,location.href).searchParams, period={start_date:q.get('start')||'2026-11-01',end_date:q.get('end')||'2026-11-29',timezone:'America/Campo_Grande'};
      if(path.includes('/reports/sales?'))return {period,items:[{id:'a0000000-0000-4000-8000-000000000001',created_at:'2026-11-29T14:00:00Z',customer_name:'Cliente com nome muito longo para teste',mode:'delivery',sales_channel:'whatsapp',status:'fulfilled',receipt_status:'paid',total_cents:1750}],offset:0,limit:25,has_more:false,summary:{orders:1,cancelled:0,paid_cents:1750,pending_cents:0}};
      return {period:/\\/(reorder|inventory|containers)\\?/.test(path)?null:period,columns:[{key:'product',label:'Produto',style:'text'},{key:'sku',label:'SKU',style:'text'},{key:'value',label:'Valor',style:'money'},{key:'status',label:'Situação',style:'text'}],items:[{product:'Produto com nome longo para validar layout',sku:'CODIGO-COMPRIDO-123456789',value:1750,status:'Disponível'}],summary:[{label:'Variações vendidas',style:'number',value:1,icon:'box'},{label:'Unidades vendidas',style:'number',value:1,icon:'list'},{label:'Subtotal dos itens',style:'money',value:1750,icon:'wallet'}],offset:0,limit:25,has_more:false};
    }
    if(path.includes('/delivery/overview/performance?'))return {start:'2026-11-29',end:'2026-11-29',granularity:'day',current:{orders:1,sales_cents:1750,income_cents:1750,fulfilled:1},previous:null,series:[{date:'2026-11-29',orders:1,sales_cents:1750,income_cents:1750}],order_status:{fulfilled:1},hourly_orders:Array.from({length:24},(_,hour)=>({hour,orders:0})),top_products:[]};
    if(path.includes('/delivery/overview?'))return {date:'2026-11-29',today:'2026-11-29',metrics:{orders:1,fulfilled:1,open_deliveries:0,sales_cents:1750,paid_cents:1750,credit_cents:0},operations:{in_route:0,average_ticket_cents:1750},recent:[],deliveries:[],credit_customers:[],low_stock:[]};
    return [];""")
            page.evaluate(mock,{"effectivePlan":plan})
            page.locator("[data-report-metrics]").wait_for()
            assert page.locator("#osDeliveryReportSelect option").count()==10
            assert page.locator("#osDeliveryReportSelect").is_visible()==(width<900)
            assert page.locator(".od-report-tabs").is_visible()==(width>=900)
            assert page.locator(".od-report-filters .od-advanced").evaluate("n=>!n.open")
            shared_style="""n=>{const c=getComputedStyle(n),v=getComputedStyle(n.querySelector('strong')),i=getComputedStyle(n.querySelector('.os-square-icon'));return {padding:c.padding,radius:c.borderRadius,shadow:c.boxShadow,background:c.backgroundImage,font:v.fontFamily,size:v.fontSize,weight:v.fontWeight,icon:i.width}}"""
            report_metric=page.locator("[data-report-metrics] [data-tone=revenue]").evaluate(shared_style)
            def check():
                assert page.evaluate("document.documentElement.scrollWidth")<=width+2
                assert page.locator("[data-report-metrics] p,[data-report-metrics] small").count()==0
                for box in page.locator(".os-delivery-title,.od-report-filters,[data-report-metrics]>.os-card,[data-report-results]").all():
                    r=box.bounding_box()
                    assert r["x"]>=-2 and r["x"]+r["width"]<=width+2,r
                row=page.locator(".od-report-table tbody tr").first
                available=page.locator(".od-report-table-scroll").evaluate("n=>n.clientWidth")
                if available<=630:
                    assert row.evaluate("n=>getComputedStyle(n).display")=="grid"
                    assert row.evaluate("n=>n.scrollWidth<=n.clientWidth+2")
                assert page.locator("[data-report-results] a[download]").is_visible()
            for name in ["sales","products","customers","payments","reorder","inventory","movements","credit","containers","activity"]:
                if width<900:page.locator("#osDeliveryReportSelect").select_option(name)
                else:page.locator(f"[data-delivery-report-tab={name}]").click()
                page.locator("[data-report-metrics]").wait_for()
                assert page.locator(f"[data-delivery-report-tab={name}]").get_attribute("aria-selected")=="true"
                check()
                if name in ["reorder","inventory","containers"]:assert page.locator("[data-report-range]").count()==0
                else:
                    assert page.locator("[data-report-range]").count()==4
                    assert page.locator(".odd-period-quick").evaluate("n=>new Set([...n.children].map(b=>Math.round(b.getBoundingClientRect().top))).size")==1
            if width<900:page.locator("#osDeliveryReportSelect").select_option("sales")
            else:page.locator("[data-delivery-report-tab=sales]").click()
            page.locator("[data-report-metrics]").wait_for()
            page.locator(".od-report-filters .od-advanced summary").click()
            dates=page.locator(".od-report-date-pair input")
            a,b=[n.bounding_box() for n in dates.all()]
            assert abs(a["width"]-b["width"])<=1 and abs(a["height"]-b["height"])<=1
            if width<=500:assert b["y"]>=a["y"]+a["height"]+10
            else:assert b["x"]>=a["x"]+a["width"]+8
            assert page.locator(".od-report-filters").evaluate("n=>n.scrollWidth<=n.clientWidth+2")
            page.locator("[name=start]").fill("2026-10-03")
            page.locator("[name=end]").fill("2026-10-18")
            page.locator("[name=channel]").select_option("whatsapp")
            page.locator(".od-report-filters button[type=submit]").click()
            page.locator("[data-report-metrics]").wait_for()
            href=page.locator("[data-report-results] a[download]").get_attribute("href")
            assert "start=2026-10-03" in href and "end=2026-10-18" in href and "channel=whatsapp" in href
            page.locator("[data-report-clear]").click()
            page.locator("[data-report-metrics]").wait_for()
            assert page.locator(".od-report-filters .od-advanced").evaluate("n=>!n.open")
            page.evaluate("() => window.OrionSuite.open('dashboard-delivery')")
            page.locator(".os-delivery-dashboard-metric[data-tone=revenue]").wait_for()
            assert page.locator(".os-delivery-dashboard-metric[data-tone=revenue]").evaluate(shared_style)==report_metric
            assert not errors,errors
        finally:
            browser.close()
