"""Drive the Orion panel in real browsers with the fleet API and synthetic PostgreSQL."""

from datetime import datetime, timezone
from io import BytesIO
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from PIL import Image
import pytest

from app.plan_permissions import resolve_plan
from test_fleet_expenses_postgres import PDF, PERIOD, client, paths, successful, workspace  # noqa: F401
from test_onboarding_postgres import onboarding_db  # noqa: F401


pytest.importorskip("playwright")
from playwright.async_api import async_playwright, expect

pytestmark = pytest.mark.integration
STATIC = Path(__file__).resolve().parents[2] / "app/static"
SHELL = """<!doctype html><html lang="pt-BR"><head>
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<style>*{box-sizing:border-box}html,body{margin:0;padding:0}.hidden{display:none!important}</style>
</head><body><div id="appView" class="app"><aside class="sidebar"><div class="brand">
<img data-orion-logo src="/brand/orion-brand-dark.svg" alt="Orion" width="160" height="54"></div></aside>
<main class="content"><section id="page-original" class="page">Original</section></main></div></body></html>"""
STYLES = ("orion-suite.css", "orion-fields.css", "orion-delivery-dashboard.css", "orion-delivery-editor.css")
SCRIPTS = ("orion-fields.js", "orion-fleet-expenses.js", "orion-suite.js")


async def open_route(page, route):
    if await page.locator("#osMenu").is_visible():
        await page.locator("#osMenu").click()
    await page.locator(f"#osNav [data-os-route={route}]").click()


@pytest.mark.parametrize("engine,width,theme", [
    ("webkit", 320, "dark"), ("chromium", 390, "light"),
    ("webkit", 768, "light"), ("chromium", 1440, "dark"),
])
async def test_register_approve_and_cancel_with_the_same_finance_form(workspace, engine, width, theme):
    _, tenant, owner, _, _ = workspace
    finance, fleet = paths(tenant)
    plan = await resolve_plan(tenant)
    errors = []
    async with client(owner) as http, async_playwright() as pw:
        browser = await getattr(pw, engine).launch()
        try:
            page = await browser.new_page(viewport={"width": width, "height": 900}, accept_downloads=True)
            page.on("pageerror", lambda error: errors.append(str(error)))
            await page.clock.set_fixed_time(datetime(2026, 12, 1, 17, tzinfo=timezone.utc))

            async def serve(route):
                address = urlsplit(route.request.url)
                if address.path == "/panel":
                    return await route.fulfill(content_type="text/html; charset=utf-8", body=SHELL)
                if address.path in ("/brand/orion-brand-dark.svg", "/brand/orion-brand-light.svg"):
                    return await route.fulfill(content_type="image/svg+xml", path=STATIC / address.path.rsplit("/", 1)[1])
                if address.path.startswith("/api/"):
                    if address.path.endswith("/management/permissions"):
                        return await route.fulfill(json={"effective_plan": plan})
                    if address.path.startswith(finance):
                        response = await http.request(route.request.method, address.path + ("?" + address.query if address.query else ""),
                                                      headers={"content-type": "application/json"}, content=route.request.post_data_buffer)
                        return await route.fulfill(status=response.status_code, headers=dict(response.headers), body=response.content)
                    return await route.fulfill(json={})
                await route.fulfill(status=204)

            await page.route("https://orion.test/**", serve)
            await page.goto("https://orion.test/panel")
            await page.evaluate("(theme) => document.documentElement.dataset.theme=theme", theme)
            for name in STYLES:
                await page.add_style_tag(path=STATIC / name)
            for name in SCRIPTS:
                await page.add_script_tag(path=STATIC / name)
            await page.evaluate("""tenant => {
              window.OrionFields.bind(document);
              window.OrionSuite.mount({
                user:{role:'member',name:'Proprietário sintético',email:'fleet@example.test'},
                tenants:[{id:tenant,name:'Distribuidora de avaliação',slug:'fleet-e2e',timezone:'America/Cuiaba',role:'owner'}],
                tenantId:tenant,initialRoute:'financeiro',openLegacy(){},onRouteChange(){},
                async request(path,method='GET',data){
                  const response=await fetch(path,{method,headers:{'Content-Type':'application/json'},
                    ...(data===undefined?{}:{body:JSON.stringify(data)})});
                  const result=await response.json();
                  if(!response.ok)throw Object.assign(Error(typeof result.detail==='string'?result.detail:
                    result.detail?.[0]?.msg||'Falha ao salvar'),{status:response.status});
                  return result;
                }
              });
            }""", str(tenant))
            await open_route(page, "frota-delivery")
            await expect(page.locator("[data-fleet-metrics]")).to_contain_text("Total pago")
            await expect(page.locator("[data-fleet-metrics] article")).to_have_count(4)
            tabs = page.get_by_role("tablist", name="Controle de Frota").get_by_role("tab")
            await expect(tabs).to_have_count(4)
            assert await tabs.evaluate_all("""tabs => tabs.every(tab =>
                tab.offsetTop === tabs[0].offsetTop && tab.scrollWidth <= tab.clientWidth + 1
            )"""), "As quatro abas da frota devem caber na mesma linha"
            await page.get_by_text("Resumo completo da frota").click()
            await expect(page.get_by_text("Veículos cadastrados")).to_be_visible()
            await page.get_by_role("tab", name="Visão geral").press("ArrowRight")
            await expect(page.get_by_text("Nenhum veículo encontrado")).to_be_visible()
            await page.get_by_role("button", name="Novo veículo").click()
            dialog = page.locator("#osDialog")
            for name, value in {"name": "Moto de avaliação", "make": "Honda", "model": "CG Start", "plate": "X"}.items():
                await dialog.locator(f"[name={name}]").fill(value)
            await dialog.get_by_role("button", name="Salvar", exact=True).click()
            await expect(dialog.locator(".os-form-message")).to_contain_text("placa", ignore_case=True)
            await dialog.locator("[name=plate]").fill("abc-1d23")
            await dialog.get_by_role("button", name="Salvar", exact=True).click()
            await expect(page.locator("#osPageBody table")).to_contain_text("ABC1D23")
            await page.get_by_role("button", name="Ver veículo").click()
            await expect(page.get_by_role("heading", name="Histórico de despesas")).to_be_visible()
            await page.locator("[data-fleet-action=vehicle-expense]").click()
            selected = await dialog.locator("[name=fleet_vehicle_id]").input_value()
            assert selected and selected == successful(await http.get(fleet + "/vehicles"))["items"][0]["id"]
            await dialog.locator("[name=fleet_category]").select_option("Manutenção")
            await dialog.locator("[name=fleet_expense_type]").select_option("Troca de óleo")
            await dialog.get_by_text("Detalhes opcionais", exact=True).click()
            await dialog.locator("[name=description]").fill("Troca de óleo de avaliação")
            await dialog.locator("[name=amount]").fill("65,00")
            await dialog.locator("[name=fleet_situation]").select_option("quote")
            await dialog.get_by_text("Anexar documentos", exact=True).click()
            await dialog.locator("[name=fleet_doc_kind]").select_option("quote")
            await dialog.locator("[data-fleet-upload]").set_input_files({
                "name": "Orcamento.pdf", "mimeType": "application/pdf", "buffer": PDF,
            })
            assert await dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+2")
            await dialog.get_by_role("button", name="Salvar", exact=True).click()
            await expect(page.locator("#osPageBody table")).to_contain_text("Orçamento pendente")
            entry = successful(await http.get(fleet + "/expenses", params=PERIOD))["items"][0]
            assert entry["amount_cents"] == 6500 and entry["file_count"] == 1
            await page.locator("[data-fleet-action=back]").click()
            await page.get_by_role("tab", name="Manutenções").click()
            await page.get_by_role("button", name="Filtros", exact=True).click()
            await expect(page.locator("[data-fleet-dates]")).not_to_be_visible()
            await page.locator("[data-fleet-filter] [name=period]").select_option("custom")
            await expect(page.locator("[data-fleet-dates]")).to_be_visible()
            await page.locator("[name=start_date]").fill("2026-12-03")
            await page.get_by_role("button", name="Aplicar filtros").click()
            await expect(page.locator("[data-fleet-filter-message]")).to_contain_text("início anterior")
            await page.locator("[data-fleet-filter] [name=period]").select_option("month")
            await page.locator("[data-fleet-filter] [name=expense_type]").select_option("Pneu")
            await page.get_by_role("button", name="Aplicar filtros").click()
            await expect(page.get_by_text("Nenhuma manutenção encontrada")).to_be_visible()
            await page.get_by_role("button", name="Limpar filtros").click()
            await expect(page.locator("#osPageBody table")).to_contain_text("Troca de óleo de avaliação")
            successful(await http.post(finance, json={
                "kind": "expense", "description": "Despesa de teste sem veículo", "amount_cents": 200,
                "occurred_at": "2026-12-01T12:00:00-04:00", "idempotency_key": uuid4().hex,
            }), 201)
            await open_route(page, "financeiro")
            row = page.locator(".os-finance-ledger-table tbody tr")
            await expect(row).to_have_count(2)
            await page.locator('[data-os-action="finance-filters"]').click()
            await page.locator("#osFinanceFleetOnly").check()
            await expect(row).to_have_count(1)
            await expect(row).to_contain_text("ABC1D23")
            await row.get_by_role("button", name="Anexos", exact=True).click()
            await expect(dialog.get_by_text("Orcamento.pdf", exact=True)).to_be_visible()
            async with page.expect_download() as event:
                await dialog.get_by_role("button", name="Baixar").click()
            assert (await event.value).suggested_filename == "Orcamento.pdf"
            picture = BytesIO()
            Image.new("RGB", (8, 8), "#2878ff").save(picture, "PNG")
            await dialog.locator("[name=fleet_doc_kind]").select_option("photo")
            await dialog.locator("[data-fleet-upload]").set_input_files({
                "name": "Servico.png", "mimeType": "image/png", "buffer": picture.getvalue(),
            })
            await dialog.get_by_role("button", name="Enviar arquivos").click()
            await expect(dialog.get_by_text("Servico.png", exact=True)).to_be_visible()
            await dialog.get_by_role("button", name="Visualizar").click()
            await expect(dialog.get_by_role("img", name="Servico.png")).to_be_visible()
            await dialog.get_by_role("button", name="Fechar", exact=True).first.click()
            await row.locator("[data-os-finance]").click()
            await dialog.locator("[name=fleet_situation]").select_option("approved")
            await dialog.get_by_role("button", name="Salvar", exact=True).click()
            await expect(row).to_contain_text("Aprovado")
            await row.locator("[data-os-finance]").click()
            await dialog.locator("[name=fleet_situation]").select_option("paid")
            await dialog.get_by_role("button", name="Salvar", exact=True).click()
            await expect(row).to_contain_text("Pago")
            await open_route(page, "frota-delivery")
            await page.get_by_role("tab", name="Visão geral").click()
            await page.get_by_role("button", name="Filtros", exact=True).click()
            await expect(page.locator("[data-fleet-metrics]")).to_contain_text("65,00")
            assert await page.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
            await expect(page.locator(".os-series-bar").first).to_be_visible()
            evidence = os.getenv("ORION_FLEET_SCREENSHOTS")
            if evidence:
                folder = Path(evidence)
                folder.mkdir(parents=True, exist_ok=True)
                await page.screenshot(path=folder / f"frota-{engine}-{width}-{theme}.png", full_page=True,
                                      style="#osToastRegion{visibility:hidden}")
            await page.get_by_role("tab", name="Despesas").click()
            async with page.expect_download() as event:
                await page.get_by_role("button", name="Exportar CSV").click()
            assert (await event.value).suggested_filename == "orion-despesas-frota.csv"
            await page.locator("[data-fleet-action=edit-expense]").click()
            await dialog.get_by_role("button", name="Cancelar lançamento").click()
            await dialog.get_by_role("button", name="Confirmar").click()
            await expect(page.locator("#osPageBody table")).to_contain_text("Cancelado")
            cancelled = successful(await http.get(fleet + "/expenses", params=PERIOD))["items"]
            assert len(cancelled) == 1 and cancelled[0]["id"] == entry["id"] and cancelled[0]["status"] == "cancelled"
            await page.get_by_role("tab", name="Manutenções").click()
            await page.get_by_role("button", name="Registrar manutenção").click()
            await expect(dialog.get_by_role("heading", name="Registrar manutenção")).to_be_visible()
            await expect(dialog.locator("[name=fleet_vehicle_id]")).to_have_value(selected)
            await expect(dialog.locator("select[name=kind], input[name=category]")).to_have_count(0)
            await expect(dialog.get_by_label("Serviço realizado")).to_be_visible()
            await dialog.get_by_label("Serviço realizado").select_option(label="Outros")
            await dialog.locator("[name=fleet_custom_type]").fill("Ajuste do cavalete")
            await dialog.locator("[name=amount]").fill("38,02")
            assert await dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+2")
            assert await dialog.locator(".of-expense-amount").evaluate(
                "e=>getComputedStyle(e).gridTemplateColumns.split(' ').length===2"
            )
            if evidence:
                await dialog.screenshot(path=folder / f"manutencao-{engine}-{width}-{theme}.png")
            await dialog.get_by_role("button", name="Salvar", exact=True).click()
            await expect(page.locator("#osPageBody table")).to_contain_text("Ajuste do cavalete")
            filtered = successful(await http.get(fleet + "/expenses", params={**PERIOD, "expense_type": "ajuste do cavalete"}))
            assert filtered["total"] == 1 and filtered["items"][0]["amount_cents"] == 3802
            assert not errors, errors
        finally:
            await browser.close()
