"""Exercise the authenticated fleet and Financeiro over the real HTTPS server."""
from io import BytesIO
import json
import re
from uuid import uuid4

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright
from pypdf import PdfWriter

from conftest import Journey, redact_text


def open_route(page, route):
    expect(page.locator("#osNav")).to_be_attached()
    if page.locator("#osMenu").is_visible():
        menu = page.locator("#osMenu")
        if menu.get_attribute("aria-expanded") != "true":
            menu.click()
    page.locator(f"#osNav [data-os-route='{route}']").click()


@pytest.fixture
def browser_journey(request, qualification_server):
    with sync_playwright() as playwright:
        browser = getattr(playwright, request.param).launch()
        journey = Journey(browser, qualification_server, request.node.name)
        journey.engine = request.param
        try:
            yield journey
        finally:
            folder = qualification_server.artifacts / journey.engine
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "http.json").write_text(redact_text(json.dumps({
                "http": journey.events, "page_errors": journey.errors, "external_blocked": journey.external,
            }, indent=2)), encoding="utf-8")
            journey.context.tracing.stop()
            journey.context.close()
            browser.close()
            assert not journey.external
            assert not journey.errors


@pytest.fixture
def distributor(browser_journey):
    journey = browser_journey
    tenant = journey.server.fleet_tenants[journey.engine]
    owner = journey.account(verified=True)
    viewer = journey.account(verified=True)
    admin = journey.account(verified=True)
    journey.query("UPDATE panel_accounts SET role='admin' WHERE id=%s RETURNING id", (admin["id"],))
    journey.query(
        """INSERT INTO tenants(id,name,slug,timezone,status)
           VALUES(%s,'Distribuidora de homologação',%s,'America/Cuiaba','active') RETURNING id""",
        (tenant, "fleet-e2e-" + uuid4().hex),
    )
    for account, role in ((owner, "owner"), (viewer, "viewer")):
        journey.query(
            "INSERT INTO tenant_memberships(tenant_id,account_id,role) VALUES(%s,%s,%s) RETURNING id",
            (tenant, account["id"], role),
        )
    journey.query(
        """INSERT INTO business_onboarding(
               tenant_id,created_by,is_new,configuration,current_step,version,completed_at)
           VALUES(%s,%s,true,
                  '{"niche":"delivery_distribuicao","modality":"online","activity":"products",
                    "delivery_offering":"distribuidora","contact_phone":"67999999901"}',
                  'review',1,now()) RETURNING tenant_id""",
        (tenant, owner["id"]),
    )
    journey.query(
        """INSERT INTO tenant_plan_controls(tenant_id,manual_plan_code,manual_started_at,manual_actor_id)
           VALUES(%s,'essencial',now()-interval '1 day',%s) RETURNING tenant_id""",
        (tenant, admin["id"]),
    )
    return tenant, owner, viewer


@pytest.mark.parametrize("qualification_server", ["synthetic_delivery_fleet"], indirect=True)
@pytest.mark.parametrize("browser_journey", ["chromium", "webkit"], indirect=True)
def test_fleet_vehicle_maintenance_and_finance_over_https(browser_journey, distributor):
    journey = browser_journey
    tenant, owner, viewer = distributor
    page = journey.page
    mobile_width = 320 if journey.engine == "webkit" else 390
    page.set_viewport_size({"width": mobile_width, "height": 844})
    journey.login(owner)
    expect(page.get_by_role("heading", name="Distribuidora de homologação")).to_be_visible()
    open_route(page, "entregadores-delivery")
    page.get_by_role("button", name="Novo entregador", exact=True).click()
    dialog = page.locator("#osDialog")
    dialog.locator("[name=logistics_courier_name]").fill("Entregador de homologação")
    dialog.get_by_role("button", name="Salvar", exact=True).click()
    expect(dialog).not_to_be_visible()
    courier = journey.scalar("SELECT id FROM delivery_couriers WHERE tenant_id=%s", (tenant,))
    open_route(page, "frota-delivery")
    tabbar = page.get_by_role("tablist", name="Controle de Frota")
    expect(tabbar.get_by_role("tab")).to_have_count(4)
    for width in (320, 390, 768, 1440, mobile_width):
        page.set_viewport_size({"width": width, "height": 844})
        assert tabbar.evaluate("e => new Set([...e.children].map(tab => tab.offsetTop)).size === 1")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")

    page.get_by_role("tab", name="Manutenções").click()
    page.get_by_role("button", name="Registrar manutenção", exact=True).click()
    expect(dialog.get_by_role("heading", name="Veículo necessário")).to_be_visible()
    dialog.get_by_role("button", name="Novo veículo", exact=True).click()
    for name, value in (("name", "Moto de entregas 01"), ("make", "Honda"),
                        ("model", "CG 160"), ("plate", "abc-1d23")):
        dialog.locator(f"[name={name}]").fill(value)
    dialog.get_by_text("Mais dados do veículo", exact=True).click()
    dialog.locator("[name=courier_id]").select_option(str(courier))
    dialog.get_by_role("button", name="Salvar", exact=True).click()
    expect(dialog).not_to_be_visible()
    page.get_by_role("tab", name="Veículos").click()
    expect(page.get_by_role("cell", name="ABC1D23", exact=True)).to_be_visible()
    expect(page.get_by_role("cell", name="Entregador de homologação", exact=True)).to_be_visible()
    vehicle = journey.scalar("SELECT id FROM delivery_fleet_vehicles WHERE tenant_id=%s", (tenant,))

    page.get_by_role("tab", name="Manutenções").click()
    page.get_by_role("button", name="Registrar manutenção", exact=True).click()
    expect(dialog.locator("[name=fleet_vehicle_id]")).to_have_value(str(vehicle))
    dialog.locator("[name=fleet_expense_type]").select_option(label="Outros")
    dialog.locator("[name=fleet_custom_type]").fill("Ajuste do cavalete")
    dialog.locator("[name=amount]").fill("87,50")
    dialog.locator("[name=fleet_situation]").select_option("quote")
    dialog.get_by_text("Anexar documentos", exact=True).click()
    pdf = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=160, height=200)
    writer.write(pdf)
    dialog.locator("[name=fleet_doc_kind]").select_option("quote")
    dialog.locator("[data-fleet-upload]").set_input_files(
        {"name": "Orcamento.pdf", "mimeType": "application/pdf", "buffer": pdf.getvalue()}
    )
    dialog.get_by_role("button", name="Salvar", exact=True).click()
    row = page.get_by_role("row").filter(has_text="Ajuste do cavalete")
    expect(row).to_contain_text("Orçamento pendente")
    expect(row).to_contain_text("87,50")
    entry = journey.scalar("SELECT id FROM financial_entries WHERE tenant_id=%s", (tenant,))
    row.get_by_role("button", name="Anexos (1)", exact=True).click()
    with page.expect_download() as download:
        dialog.get_by_role("button", name="Baixar", exact=True).click()
    assert download.value.path().read_bytes() == pdf.getvalue()

    picture = BytesIO()
    Image.new("RGB", (12, 8), "#2979ff").save(picture, "PNG")
    dialog.locator("[name=fleet_doc_kind]").select_option("photo")
    dialog.locator("[data-fleet-upload]").set_input_files(
        {"name": "Servico.png", "mimeType": "image/png", "buffer": picture.getvalue()}
    )
    dialog.get_by_role("button", name="Enviar arquivos", exact=True).click()
    dialog.get_by_role("button", name="Visualizar", exact=True).click()
    expect(dialog.get_by_role("img", name="Servico.png")).to_be_visible()
    dialog.get_by_role("button", name="Fechar", exact=True).first.click()
    expect(row.get_by_role("button", name="Anexos (2)", exact=True)).to_be_visible()
    row.get_by_role("button", name="Anexos (2)", exact=True).click()
    picture_row = dialog.get_by_role("row").filter(has_text="Servico.png")
    picture_row.get_by_role("button", name="Remover", exact=True).click()
    picture_row.get_by_role("button", name="Confirmar remoção", exact=True).click()
    expect(picture_row).to_have_count(0)
    dialog.get_by_role("button", name="Fechar", exact=True).first.click()
    expect(row.get_by_role("button", name="Anexos (1)", exact=True)).to_be_visible()

    open_route(page, "financeiro")
    ledger = page.get_by_role("row").filter(has_text="Ajuste do cavalete")
    for status, label in (("approved", "Aprovado"), ("paid", "Pago")):
        ledger.locator("[data-os-finance]").click()
        dialog.locator("[name=fleet_situation]").select_option(status)
        dialog.get_by_role("button", name="Salvar", exact=True).click()
        expect(ledger).to_contain_text(label)

    open_route(page, "frota-delivery")
    page.get_by_role("tab", name="Visão geral").click()
    expect(page.locator("[data-fleet-metrics]")).to_contain_text("87,50")
    page.screenshot(path=journey.server.artifacts / f"frota-{journey.engine}-{mobile_width}.png",
                    style="#osToastRegion{visibility:hidden}")
    page.get_by_role("tab", name="Despesas").click()
    page.get_by_role("button", name="7 dias", exact=True).click()
    expect(page.get_by_role("button", name="7 dias", exact=True)).to_have_attribute("aria-pressed", "true")
    page.reload()
    expect(page.get_by_role("tab", name="Despesas")).to_have_attribute("aria-selected", "true")
    expect(page.get_by_role("button", name="7 dias", exact=True)).to_have_attribute("aria-pressed", "true")
    with page.expect_download() as export:
        page.get_by_role("button", name="Exportar CSV", exact=True).click()
    csv = export.value.path().read_text(encoding="utf-8-sig")
    assert str(entry) in csv and "Ajuste do cavalete" in csv
    row.get_by_role("button", name="Editar", exact=True).click()
    dialog.get_by_role("button", name="Cancelar lançamento").click()
    dialog.get_by_role("button", name="Confirmar", exact=True).click()
    expect(row).to_contain_text("Cancelado")
    assert journey.query(
        "SELECT id,amount_cents,status FROM financial_entries WHERE tenant_id=%s", (tenant,)
    ) == [{"id": entry, "amount_cents": 8750, "status": "cancelled"}]

    page.get_by_role("button", name="Registrar despesa", exact=True).click()
    dialog.locator("[name=fleet_category]").select_option("Abastecimento")
    dialog.locator("[name=fleet_expense_type]").select_option("Gasolina")
    dialog.locator("[name=amount]").fill("64,41")
    dialog.get_by_text("Detalhes opcionais", exact=True).click()
    dialog.locator("[name=fleet_liters]").fill("10,5")
    dialog.locator("[name=fleet_unit_price]").fill("6,134")
    dialog.get_by_role("button", name="Salvar", exact=True).click()
    expect(page.get_by_role("row").filter(has_text="Gasolina")).to_contain_text("64,41")
    assert journey.query(
        """SELECT fleet_vehicle_id,amount_cents,fleet_fuel_ml,fleet_unit_price_mills,status
           FROM financial_entries WHERE tenant_id=%s AND category='Abastecimento'""", (tenant,)
    ) == [{"fleet_vehicle_id": vehicle, "amount_cents": 6441, "fleet_fuel_ml": 10500,
           "fleet_unit_price_mills": 6134, "status": "paid"}]
    page.get_by_role("tab", name="Veículos").click()
    page.get_by_role("button", name="Ver veículo", exact=True).click()
    page.get_by_role("button", name="Desativar veículo", exact=True).click()
    dialog.get_by_role("button", name="Desativar veículo", exact=True).click()
    expect(page.get_by_role("button", name="Reativar veículo", exact=True)).to_be_visible()
    expect(page.get_by_role("row").filter(has_text="Gasolina")).to_contain_text("64,41")
    expect(row).to_contain_text("Cancelado")

    context = page.context.browser.new_context(ignore_https_errors=True, viewport={"width": 1280, "height": 900})
    context.route("**/*", journey._guard_network)
    context.on("page", journey._observe)
    try:
        readonly = journey.login(viewer, page=context.new_page())
        expect(readonly.get_by_role("heading", name="Distribuidora de homologação")).to_be_visible()
        open_route(readonly, "frota-delivery")
        expect(readonly.get_by_role("tab", name="Visão geral")).to_have_attribute("aria-selected", "true")
        expect(readonly.get_by_role("button", name="Registrar despesa", exact=True)).to_have_count(0)
        assert re.fullmatch(r"R\$\s*64,41", readonly.locator("[data-fleet-metrics] strong").first.inner_text())
    finally:
        context.close()
