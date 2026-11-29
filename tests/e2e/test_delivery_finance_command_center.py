"""Delivery cash center, real browsers and synthetic tenant; no production data."""
import pytest
from playwright.sync_api import sync_playwright
from scripts.plan_fixture import synthetic_plan_state
from pathlib import Path
from test_finance_responsive import HTML, CSS, JS, FIELDS_CSS, FIELDS_JS, MOCK
ROOT=Path(__file__).resolve().parents[2]
SHARED=(ROOT/'app/static/orion-delivery-dashboard.css').read_text(encoding='utf-8')
DASHBOARD=(ROOT/'app/static/orion-delivery-dashboard.js').read_text(encoding='utf-8')
ORDERS=(ROOT/'app/static/orion-delivery-orders.js').read_text(encoding='utf-8')
CRM=(ROOT/'app/static/orion-delivery-crm.js').read_text(encoding='utf-8')

@pytest.mark.parametrize("engine,width,theme", [
    ("webkit",320,"dark"),("webkit",390,"light"),("chromium",430,"dark"),
    ("chromium",768,"light"),("chromium",1440,"dark")])
def test_delivery_finance_layout(engine,width,theme):
    tenant="10000000-0000-4000-8000-000000000001"
    plan=synthetic_plan_state(tenant)
    plan["delivery_catalog_preview"]=True
    if isinstance(plan.get("feature_flags"),dict):
        plan["feature_flags"]["delivery_catalog_preview"]=True
    if isinstance(plan.get("flags"),dict):
        plan["flags"]["delivery_catalog_preview"]=True
    with sync_playwright() as pw:
        browser=getattr(pw,engine).launch(headless=True)
        page=browser.new_page(viewport={"width":width,"height":850})
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        try:
            page.route("https://orion.test/panel",lambda route:route.fulfill(
                status=200,content_type="text/html; charset=utf-8",body=HTML.replace('data-theme="dark"',f'data-theme="{theme}"')))
            page.goto("https://orion.test/panel")
            page.add_style_tag(content=CSS)
            page.add_style_tag(content=FIELDS_CSS)
            page.add_style_tag(content=SHARED)
            page.add_script_tag(content=FIELDS_JS)
            page.evaluate("() => { window.OrionFields.bind(document); }")
            page.add_script_tag(content=ORDERS)
            page.add_script_tag(content=DASHBOARD)
            page.add_script_tag(content=CRM)
            page.add_script_tag(content=JS)
            mock=MOCK.replace("summary:{income_cents:110000","summary:{pending_income_cents:5000,pending_expense_cents:2000,income_cents:110000",1)
            mock=mock.replace("date:'2026-10-26',income_cents:110000","date:new URL(path,location.href).searchParams.get('start_date'),income_cents:110000",1)
            mock=mock.replace("date:'2026-10-21',income_cents:0","date:new URL(path,location.href).searchParams.get('start_date'),income_cents:0",1)
            mock=mock.replace("    return [];","""    if(path.includes('/delivery/overview/performance?'))return {start:'2026-11-29',end:'2026-11-29',granularity:'day',current:{orders:1,sales_cents:110000,income_cents:110000,fulfilled:1},previous:null,series:[{date:'2026-11-29',orders:1,sales_cents:110000,income_cents:110000}],order_status:{fulfilled:1},hourly_orders:Array.from({length:24},(_,hour)=>({hour,orders:0})),top_products:[]};
    if(path.includes('/delivery/overview?'))return {date:'2026-11-29',today:'2026-11-29',metrics:{orders:1,fulfilled:1,open_deliveries:0,sales_cents:110000,paid_cents:110000,credit_cents:0},operations:{in_route:0,average_ticket_cents:110000},recent:[],deliveries:[],credit_customers:[],low_stock:[]};
    if(path.includes('/delivery/crm/customers')||path.includes('/management/customers'))return {items:[],total:0,offset:0,limit:50};
    return [];""")
            page.evaluate(mock,{"effectivePlan":plan})
            page.locator("[data-finance-metrics]").wait_for()
            assert page.locator('[aria-label="Período financeiro"] button').count()==4
            assert page.locator("#osFinanceMonth,.os-month-picker,[data-os-action=finance-prev],[data-os-action=finance-next]").count()==0
            assert page.locator("[data-finance-metrics]>.os-delivery-dashboard-metric").count()==6
            cards=page.locator("[data-finance-metrics]>.os-delivery-dashboard-metric")
            assert cards.locator("p,small").count()==0
            assert cards.locator(":scope>strong").count()==6
            assert cards.evaluate_all("nodes=>nodes.every(n=>getComputedStyle(n).minHeight==='0px'&&n.dataset.density==='compact'&&n.children.length===2)")
            assert cards.evaluate_all("""nodes=>nodes.every(n=>{
              const c=n.getBoundingClientRect(),v=n.querySelector(':scope>strong').getBoundingClientRect();
              return v.right<=c.right+1&&v.bottom<=c.bottom+1&&v.left>=c.left-1;
            })""")
            assert page.locator("[data-delivery-section=cash]").is_visible()
            plot=page.locator("[data-finance-plot]")
            plot.focus()
            plot.press("Home")
            assert "Entradas:" in page.locator("#osFinanceChartDetail").inner_text()
            assert plot.get_attribute("data-finance-index")=="0"
            plot.press("End")
            assert int(plot.get_attribute("data-finance-index"))>=0
            page.locator("[data-finance-group=month]").click()
            assert page.locator("[data-finance-group=month]").get_attribute("aria-pressed")=="true"
            assert page.locator("[data-delivery-section=credit]").is_visible()
            assert page.evaluate("document.documentElement.scrollWidth")<=width+2
            for box in page.locator(".os-delivery-title,[data-finance-metrics],[data-finance-layout]>.os-card").all():
                bounds=box.bounding_box()
                assert bounds["x"]>=-2 and bounds["x"]+bounds["width"]<=width+2, bounds
            assert page.locator('[aria-label="Período financeiro"]').evaluate("el=>new Set([...el.children].map(c=>Math.round(c.getBoundingClientRect().top))).size")==1
            metric_style="""node=>{const c=getComputedStyle(node),v=getComputedStyle(node.querySelector('strong')),i=getComputedStyle(node.querySelector('.os-square-icon'));return {padding:c.padding,border:c.borderRadius,shadow:c.boxShadow,background:c.backgroundImage,font:v.fontFamily,size:v.fontSize,weight:v.fontWeight,icon:i.width,iconRadius:i.borderRadius}}"""
            period_style="""node=>{const s=getComputedStyle(node),b=getComputedStyle(node.querySelector('button'));return {background:s.backgroundColor,radius:s.borderRadius,padding:s.padding,gap:s.gap,font:b.fontSize,minHeight:b.minHeight}}"""
            title_style="""node=>{const s=getComputedStyle(node),h=getComputedStyle(node.querySelector('h1'));return {background:s.backgroundColor,radius:s.borderRadius,padding:s.padding,left:s.borderLeftWidth,font:h.fontFamily,size:h.fontSize,weight:h.fontWeight}}"""
            finance_metric=page.locator("[data-finance-kpi=income_cents]").evaluate(metric_style)
            finance_period=page.locator('[aria-label="Período financeiro"]').evaluate(period_style)
            finance_title=page.locator(".os-delivery-title").evaluate(title_style)
            page.evaluate("() => window.OrionSuite.open('dashboard-delivery')")
            page.locator(".os-delivery-dashboard-metric[data-tone=revenue]").wait_for()
            assert page.locator(".os-delivery-dashboard-metric[data-tone=revenue]").evaluate(metric_style)==finance_metric
            page.locator(".odd-period-quick").wait_for()
            assert page.locator(".odd-period-quick").evaluate(period_style)==finance_period
            page.evaluate("() => window.OrionSuite.open('clientes')")
            page.locator(".os-delivery-title.od-crm-heading").wait_for()
            assert page.locator(".os-delivery-title.od-crm-heading").evaluate(title_style)==finance_title
            page.evaluate("() => window.OrionSuite.open('financeiro')")
            page.locator("[data-finance-metrics]").wait_for()
            page.locator("[data-finance-range=month]").click()
            page.locator("[data-finance-range=month][aria-pressed=true]").wait_for()
            assert page.locator("#osFinanceMonth,.os-month-picker").count()==0
            page.locator('[data-delivery-section=period] [data-os-action=custom-period]').click()
            dialog=page.locator("#osDialog.os-period-dialog[open]")
            assert dialog.is_visible()
            assert dialog.locator('[data-os-action=close-dialog]').count()==1
            assert dialog.locator("#osPeriodForm .os-form-actions button").count()==2
            geometry=dialog.evaluate("""node=>{
              const box=el=>{const r=el.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,bottom:r.bottom}};
              return {dialog:box(node),fields:[...node.querySelectorAll('.os-period-dates input')].map(box),
                labels:[...node.querySelectorAll('.os-period-dates label')].map(box),
                buttons:[...node.querySelectorAll('#osPeriodForm .os-form-actions button')].map(box),
                innerOverflow:node.scrollWidth-node.clientWidth}
            }""")
            d=geometry["dialog"];a,b=geometry["fields"];la,lb=geometry["labels"];c,e=geometry["buttons"]
            assert d["x"]>=10 and d["right"]<=width-10,geometry
            assert geometry["innerOverflow"]<=1,geometry
            assert abs(a["w"]-b["w"])<=1 and abs(a["h"]-b["h"])<=1,geometry
            assert a["h"]>=44 and b["h"]>=44,geometry
            assert abs(la["x"]-a["x"])<=1 and abs(lb["x"]-b["x"])<=1,geometry
            assert a["x"]>=d["x"] and b["right"]<=d["right"],geometry
            if width<=500:
                assert abs(a["x"]-b["x"])<=1 and b["y"]>a["bottom"]+10,geometry
            else:
                assert abs(a["y"]-b["y"])<=1 and b["x"]>=a["right"]+10,geometry
            assert abs(c["w"]-e["w"])<=1 and abs(c["h"]-e["h"])<=1,geometry
            assert abs(c["y"]-e["y"])<=1 and e["x"]>=c["right"]+7,geometry
            assert c["x"]>=d["x"] and e["right"]<=d["right"],geometry
            assert c["h"]>=44 and e["h"]>=44,geometry
            page.locator("#osPeriodStart").fill("2026-10-03")
            page.locator("#osPeriodEnd").fill("2026-10-18")
            page.locator("#osPeriodForm button[type=submit]").click()
            page.locator('[data-delivery-section=period] [data-os-action=custom-period][aria-pressed=true]').wait_for()
            assert "03/10" in page.locator('[data-delivery-section=period] header p').inner_text()
            assert "18/10" in page.locator('[data-delivery-section=period] header p').inner_text()
            assert page.locator("#osFinanceMonth,.os-month-picker").count()==0
            page.locator("[data-finance-range=today]").click()
            page.locator("[data-finance-range=today][aria-pressed=true]").wait_for()
            page.locator("[data-finance-filter=pending]").click()
            page.locator("[data-finance-filter=pending][aria-pressed=true]").wait_for()
            assert not errors,errors
        finally:
            browser.close()
