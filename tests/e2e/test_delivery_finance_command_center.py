"""Delivery cash center, real browsers and synthetic tenant; no production data."""
import pytest
from playwright.sync_api import sync_playwright
from scripts.plan_fixture import synthetic_plan_state
from test_finance_responsive import HTML, CSS, JS, FIELDS_CSS, FIELDS_JS, MOCK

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
            page.add_script_tag(content=FIELDS_JS)
            page.evaluate("() => { window.OrionFields.bind(document); }")
            page.add_script_tag(content=JS)
            mock=MOCK.replace("summary:{income_cents:110000","summary:{pending_income_cents:5000,pending_expense_cents:2000,income_cents:110000",1)
            mock=mock.replace("date:'2026-10-26',income_cents:110000","date:new URL(path,location.href).searchParams.get('start_date'),income_cents:110000",1)
            mock=mock.replace("date:'2026-10-21',income_cents:0","date:new URL(path,location.href).searchParams.get('start_date'),income_cents:0",1)
            page.evaluate(mock,{"effectivePlan":plan})
            page.locator(".os-fin-delivery-metrics").wait_for()
            assert page.locator(".os-fin-period-choices button").count()==4
            assert page.locator(".os-fin-delivery-metrics .os-fin-result").count()==1
            assert page.locator(".os-fin-cash-card").is_visible()
            page.locator(".os-fin-cash-point").first.click()
            assert "Entradas:" in page.locator("#osFinanceChartDetail").inner_text()
            assert page.locator(".os-fin-cash-point").first.get_attribute("aria-pressed")=="true"
            page.locator("[data-finance-group=month]").click()
            assert page.locator("[data-finance-group=month]").get_attribute("aria-pressed")=="true"
            assert page.locator(".os-fin-credit-shortcut").is_visible()
            assert page.evaluate("document.documentElement.scrollWidth")<=width+2
            for box in page.locator(".os-fin-delivery-heading,.os-fin-delivery-metrics,.os-fin-delivery-layout>.os-card").all():
                bounds=box.bounding_box()
                assert bounds["x"]>=-2 and bounds["x"]+bounds["width"]<=width+2, bounds
            assert page.locator(".os-fin-period-choices").evaluate("el=>new Set([...el.children].map(c=>Math.round(c.getBoundingClientRect().top))).size")==1
            page.locator("[data-finance-range=today]").click()
            page.locator("[data-finance-range=today][aria-pressed=true]").wait_for()
            page.locator("[data-finance-filter=pending]").click()
            page.locator("[data-finance-filter=pending][aria-pressed=true]").wait_for()
            assert not errors,errors
        finally:
            browser.close()
