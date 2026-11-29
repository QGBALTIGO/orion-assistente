"""Open the real panel against PostgreSQL and Redis and save a synthetic establishment."""

import asyncio
import socket
import subprocess
from urllib.parse import urlsplit

import pytest
import uvicorn
from argon2 import PasswordHasher
from playwright.async_api import async_playwright, expect
from sqlalchemy import text
from test_fiscal_postgres import company, fiscal  # noqa: F401
from test_onboarding_postgres import onboarding_db  # noqa: F401

from app.main import app


@pytest.mark.parametrize("browser_name", ["chromium", "webkit"])
async def test_authentic_fiscal_panel(fiscal, monkeypatch, tmp_path, browser_name):
    ctx, tenant, http, root = fiscal
    monkeypatch.setenv("PANEL_ADMIN_USERNAME", "synthetic-disabled-admin")
    monkeypatch.setenv("PANEL_ADMIN_PASSWORD_HASH", "disabled-in-fixture")
    monkeypatch.setenv("SUPPORT_API_TOKEN", "synthetic-only-disabled-bearer-for-panel-tests")
    password = "Painel-local-ficticio"
    account = ctx.new_actor.account_id
    email = f"onboarding-{account}@example.test"
    async with ctx.migration.begin() as db:
        await db.execute(
            text("UPDATE panel_accounts SET verified_at=now(),password_hash=:hash WHERE id=:account"),
            {"hash": PasswordHasher().hash(password), "account": account},
        )
    key, certificate = tmp_path / "key.pem", tmp_path / "cert.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            str(key),
            "-out",
            str(certificate),
        ],
        check=True,
        capture_output=True,
    )
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"https://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                log_level="error",
                access_log=False,
                ssl_keyfile=str(key),
                ssl_certfile=str(certificate),
                timeout_graceful_shutdown=3,
            )
        )
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(15):
                while not server.started:
                    if task.done():
                        await task
                        pytest.fail("A API não iniciou.")
                    await asyncio.sleep(0.05)
            async with async_playwright() as driver:
                browser = await getattr(driver, browser_name).launch()
                try:
                    context = await browser.new_context(
                        ignore_https_errors=True,
                        service_workers="block",
                        locale="pt-BR",
                        viewport={"width": 390, "height": 844},
                    )

                    async def local(route):
                        if urlsplit(route.request.url).netloc == urlsplit(origin).netloc:
                            await route.continue_()
                        else:
                            await route.abort()

                    await context.route("**/*", local)
                    login = await context.request.post(
                        origin + "/auth/login", data={"username": email, "password": password}
                    )
                    assert login.status == 200
                    page = await context.new_page()
                    await page.goto(origin + "/painel?aba=fiscal-delivery")
                    await expect(page.get_by_role("heading", name="Fiscal", exact=True)).to_be_visible()
                    await page.get_by_role("button", name="Configurações", exact=True).click()
                    await page.get_by_role("button", name="Configurar estabelecimento").click()
                    form = page.locator("#osDialog form")
                    await form.get_by_label("CNPJ", exact=True).fill(company()["cnpj"])
                    await form.get_by_label("Razão social", exact=True).fill(
                        "Empresa de teste do navegador"
                    )
                    await form.get_by_label("UF", exact=True).select_option("MS")
                    async with page.expect_response(
                        lambda response: (
                            response.url.endswith("/delivery/fiscal/setup")
                            and response.request.method == "PUT"
                        )
                    ) as writing:
                        await form.get_by_role("button", name="Salvar", exact=True).click()
                    written = await writing.value
                    assert written.status == 200, await written.text()
                    await expect(page.get_by_role("button", name="Editar cadastro")).to_be_visible()
                    assert (await http.get(root + "/fiscal/setup")).json()["settings"][
                        "legal_name"
                    ] == "Empresa de teste do navegador"
                    await page.reload()
                    await page.get_by_role("button", name="Configurações", exact=True).click()
                    await expect(
                        page.get_by_text("Empresa de teste do navegador", exact=True)
                    ).to_be_visible()
                    classification=page.locator("form[data-fiscal-classification]")
                    await classification.get_by_label("cClassTrib",exact=True).fill("200003")
                    await classification.get_by_label("Data da operação").fill("2026-11-29")
                    await classification.get_by_role("button",name="Consultar classificação").click()
                    await expect(page.locator("[data-fiscal-classification-result]")).to_contain_text("CST 200")
                    await classification.get_by_label("Data da operação").fill("2025-11-29")
                    await classification.get_by_role("button",name="Consultar classificação").click()
                    await expect(page.locator("[data-fiscal-classification-result]")).to_contain_text("Sem classificação vigente")
                    assert await page.evaluate("document.documentElement.scrollWidth") <= 390

                    from uuid import uuid4

                    from fiscal_fixtures import ISSUER, incoming
                    from fiscal_fixtures import certificate as synthetic_certificate
                    from test_delivery_catalog_postgres import new_product
                    from test_delivery_orders_postgres import stock

                    product = (await http.post(root + "/catalog", json=new_product())).json()
                    profile = (
                        await http.post(
                            root + "/fiscal/profiles",
                            json={
                                "name": "Teste web",
                                "ncm": "00000000",
                                "origin": "0",
                                "unit": "UN",
                                "tax_unit": "UN",
                            },
                        )
                    ).json()
                    linked = await http.put(
                        root + "/fiscal/variants/" + product["variant_id"],
                        json={"profile_id": profile["id"]},
                    )
                    assert linked.status_code == 200
                    vendor = await http.post(
                        root + "/suppliers",
                        json={
                            "name": "Fornecedor sintético",
                            "cnpj": ISSUER,
                            "idempotency_key": uuid4().hex,
                        },
                    )
                    assert vendor.status_code == 201
                    await page.get_by_role("button", name="Recebidos", exact=True).click()
                    await page.get_by_role("button", name="Importar XML", exact=True).click()
                    test_key, test_cert, _, _ = synthetic_certificate()
                    await form.get_by_label("XML do fornecedor").set_input_files(
                        {
                            "name": "entrada-teste.xml",
                            "mimeType": "application/xml",
                            "buffer": incoming(test_key, test_cert, environment="1"),
                        }
                    )
                    await form.get_by_role("button", name="Importar", exact=True).click()
                    await page.get_by_role("button", name="Conferir entrada", exact=True).click()
                    await form.locator('select[name="item_0"]').select_option(product["variant_id"])
                    await form.get_by_role("checkbox").check()
                    await form.get_by_role("button", name="Registrar entrada", exact=True).click()
                    await expect(form).to_be_hidden()
                    assert (await stock(http, root))[0] == 6

                finally:
                    await browser.close()
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, 10)
