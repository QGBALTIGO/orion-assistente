"""Actual member auth, PostgreSQL/RLS, broker fencing and durable device effects.

Only the external WhatsApp transport and paid ASR are replaced. The fake bridge
uses the real private HTTP broker, channel credentials, lease and SQL ledgers.
No real channel is connected and no provider request or message is sent.
"""
import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from types import SimpleNamespace
from uuid import UUID, uuid4

from cryptography.fernet import Fernet
from fastapi import HTTPException
import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import catalog_api, qr_channels as channels, subscription_devices as devices
from app import subscription_device_audio
from app.database import tenant_transaction
from app.plan_routing import include_plan_router
from test_onboarding_completion_plan_postgres import (
    completion, disposable_environment, new_owner_http, onboarding_db, path, ready,
)  # noqa: F401 - real PostgreSQL + Redis/session fixtures

pytestmark = pytest.mark.integration


class Bridge:
    def __init__(self, case, private):
        self.case, self.private = case, private
        self.calls, self.results, self.connections = [], {}, {}
        self.owner = uuid4()
        self.lose_finish = False
        self.timeout_after_result = False

    def headers(self, row, *, live=False):
        result = {"X-Orion-Channel-Key": channels._cipher().decrypt(row["credential_encrypted"].encode()).decode()}
        if live:
            result.update({"X-Orion-Channel-Owner": str(self.owner),
                           "X-Orion-Channel-Fence": str(self.connections[str(row["id"])]["fence"])})
        return result

    async def transport(self, row, action, method, payload=None):
        self.calls.append((str(row["id"]), action, method))
        prefix = f"/internal/qr/channels/{row['id']}"
        if action.startswith("device/operations/"):
            key = action.rsplit("/", 1)[-1]
            return self.results.get(key, {"operation_id": key, "status": "uncertain", "recorded": False})
        if method == "GET":
            connection = self.connections.get(str(row["id"]))
            if not connection:
                raise HTTPException(503, "Synthetic unavailable transport")
            check = await self.private.post(prefix + "/lease/check", headers=self.headers(row),
                json={"owner": str(self.owner), "fence": connection["fence"]})
            assert check.status_code == 200, check.text
            snapshot = check.json()["device"]
            scope = {"device_id": snapshot["id"], "generation": snapshot["generation"],
                     "settings_revision": snapshot["settings_revision"]}
            if action == "device/qr":
                return {**scope, "image": "data:image/png;base64,iVBORw0KGgo=", "expires_in_ms": 30000}
            return {**scope, "status": "qr_ready", "phone": None, "phone_verified": False,
                    "applied_revision": snapshot["settings_revision"]}
        command = action.removeprefix("device/")
        request = {key: payload[key] for key in ("operation_id", "device_id", "generation", "settings_revision")}
        for _ in range(2):  # Actual broker permits may be rechecked before I/O.
            permit = await self.private.post(prefix + "/device/control/authorize", json=request, headers=self.headers(row))
            assert permit.status_code == 200 and permit.json()["authorized"], permit.text
            assert permit.json()["action"] == command and permit.json()["channel_id"] == str(row["id"])
        if command in {"connect", "restart", "relink"}:
            old = self.connections.get(str(row["id"]))
            if old and command != "connect":
                released = await self.private.post(prefix + "/lease/release", headers=self.headers(row),
                    json={"owner": str(self.owner), "fence": old["fence"]})
                assert released.status_code == 200, released.text
            lease = await self.private.post(prefix + "/lease/claim", headers=self.headers(row), json={"owner": str(self.owner)})
            assert lease.status_code == 200, lease.text
            self.connections[str(row["id"])] = lease.json()
            assert lease.json()["allowed_senders"] == [] and lease.json()["assistant_enabled"] is False
            assert lease.json()["device"]["capabilities"]["webhook"] is True
            assert lease.json()["device"]["capabilities"]["proxy"] is True
        if command == "remove":
            connection = self.connections.get(str(row["id"]))
            if connection:
                denied = await self.private.post(prefix + "/lease/check", headers=self.headers(row),
                    json={"owner": str(self.owner), "fence": connection["fence"]})
                assert denied.status_code == 409
            self.connections.pop(str(row["id"]), None)
        result = {**request, "action": command, "status": "succeeded"}
        self.results[request["operation_id"]] = result
        if not self.lose_finish:
            finished = await self.private.post(prefix + "/device/control/finish", headers=self.headers(row),
                                               json={**request, "status": "succeeded"})
            assert finished.status_code == 200, finished.text
        if self.timeout_after_result:
            raise HTTPException(503, "Synthetic lost reply")
        return {**result, **({"status": "pairing", "code": "ABCD-EFGH", "expires_in_ms": 90000} if command == "pair" else {})}


@pytest_asyncio.fixture
async def device_case(new_owner_http, monkeypatch):
    case = new_owner_http
    monkeypatch.setenv("QR_CHANNELS_ENABLED", "1")
    monkeypatch.setenv("INTEGRATION_FERNET_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("SUBSCRIPTION_DEVICE_ASR_DAILY_SECONDS", "21600")
    monkeypatch.setenv("SUBSCRIPTION_DEVICE_ASR_GLOBAL_DAILY_SECONDS", "86400")
    monkeypatch.setattr(subscription_device_audio, "audio_available", lambda: True)
    # The production app puts explicitly classified modules before the generic
    # catalog routes. Keep the same ordering in this real-auth fixture.
    generic = [route for route in case.app.router.routes
               if getattr(route, "original_router", None) is catalog_api.router
               or "{resource}" in getattr(route, "path", "")]
    case.app.router.routes[:] = [route for route in case.app.router.routes if route not in generic]
    include_plan_router(case.app, channels.router)
    include_plan_router(case.app, devices.router)
    case.app.router.routes.extend(generic)
    state = await ready(case, offering="both")
    done = await case.client.post(path(state) + "/complete", json=completion(state))
    assert done.status_code == 200, done.text
    case.tenant = UUID(done.json()["tenant_id"])
    case.prefix = f"/api/v1/tenants/{case.tenant}/subscription-whatsapp/devices"
    case.state = done.json()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=case.app), base_url="https://test") as private:
        case.private = private
        case.bridge = Bridge(case, private)
        monkeypatch.setattr(channels, "_bridge_control", case.bridge.transport)
        try:
            yield case
        finally:
            async with case.ctx.migration.begin() as db:
                for tenant in (case.tenant, case.ctx.a, case.ctx.b):
                    for table in ("subscription_device_cooldowns", "subscription_device_effects", "subscription_device_events",
                                  "subscription_device_operations", "subscription_devices", "subscription_device_audio_usage"):
                        await db.execute(text(f"DELETE FROM {table} WHERE tenant_id=:t"), {"t": tenant})
                    await db.execute(text("UPDATE tenants SET whatsapp_channel_id=NULL WHERE id=:t"), {"t": tenant})
                    await db.execute(text("DELETE FROM qr_channels WHERE tenant_id=:t"), {"t": tenant})


async def create(case, *, key=None, name="WhatsApp sintético"):
    response = await case.client.post(case.prefix, json={"name": name, "idempotency_key": str(key or uuid4())})
    assert response.status_code == 201, response.text
    case.device = response.json()["device"]
    async with case.ctx.migration.connect() as db:
        case.row = dict((await db.execute(text("SELECT * FROM qr_channels WHERE tenant_id=:t"), {"t": case.tenant})).mappings().one())
        case.saved = dict((await db.execute(text("SELECT * FROM subscription_devices WHERE tenant_id=:t AND removed_at IS NULL"),
                                         {"t": case.tenant})).mappings().one())
    return case.device


async def settings(case, edit):
    response = await case.client.get(case.prefix + f"/{case.device['id']}/settings")
    assert response.status_code == 200, response.text
    current = response.json()
    value = current["settings"]
    value["proxy"].pop("password_configured")
    edit(value)
    updated = await case.client.put(case.prefix + f"/{case.device['id']}/settings", json={
        "expected_revision": current["revision"], "settings": value})
    assert updated.status_code == 200, updated.text
    case.device["revision"] = updated.json()["revision"]
    return updated.json()


async def action(case, name, *, key=None, expected=None):
    response = await case.client.post(case.prefix + f"/{case.device['id']}/actions", json={
        "action": name, "expected_revision": expected or case.device["revision"], "idempotency_key": str(key or uuid4())})
    assert response.status_code == 202, response.text
    value = response.json()
    if value.get("device"):
        case.device["revision"] = value["device"]["revision"]
    return value


def scope(case, revision=None):
    return {"device_id": case.device["id"], "generation": str(case.saved["generation"]),
            "settings_revision": revision or case.device["revision"]}


async def internal(case, suffix, payload=None, *, method="POST", headers=None):
    return await case.private.request(method, f"/internal/qr/channels/{case.row['id']}/device" + suffix,
        headers=headers or case.bridge.headers(case.row, live=True), json=payload)


async def event(case, *, kind="text", event_id=None, phone="5567999999901", revision=None, **extra):
    payload = {**scope(case, revision), "event_id": event_id or str(uuid4()), "kind": kind,
               "occurred_at": datetime.now(timezone.utc).isoformat(), **({"phone": phone} if phone else {}), **extra}
    response = await internal(case, "/event", payload)
    assert response.status_code == 200, response.text
    return response.json()


async def permit(case, effect, *, revision=None):
    response = await internal(case, "/effects/authorize", {**scope(case, revision), "operation_id": effect["operation_id"]})
    assert response.status_code == 200, response.text
    return response.json()


async def finish(case, effect, state, *, revision=None, **extra):
    response = await internal(case, "/effects/finish", {**scope(case, revision), "operation_id": effect["operation_id"],
                                                        "state": state, **extra})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_real_owner_limit_and_idempotency_create_no_socket_plan_or_ai(device_case):
    c = device_case
    key = uuid4()
    requests = await asyncio.gather(*(c.client.post(c.prefix, json={"name": "Único", "idempotency_key": str(key)}) for _ in range(2)))
    assert sorted(r.status_code for r in requests) == [200, 201], [r.text for r in requests]
    assert requests[0].json()["device"]["id"] == requests[1].json()["device"]["id"]
    assert c.bridge.calls == []
    listed = await c.client.get(c.prefix)
    assert listed.status_code == 200 and listed.json()["usage"] == {"used": 1, "limit": 1}
    assert listed.json()["capabilities"]["manage"] and not listed.json()["can_create"]
    assert listed.json()["items"][0]["status"] == "disabled"
    assert not listed.json()["items"][0]["phone_verified"]
    denied = await c.client.post(c.prefix, json={"name": "Segundo", "idempotency_key": str(uuid4())})
    assert denied.status_code == 409 and denied.json()["detail"]["code"] == "DEVICE_LIMIT_REACHED"
    assert "credential" not in json.dumps(listed.json())
    async with c.ctx.migration.connect() as db:
        channel = (await db.execute(text("SELECT enabled,assistant_enabled,allowed_senders FROM qr_channels WHERE tenant_id=:t"), {"t": c.tenant})).mappings().one()
        assert channel == {"enabled": False, "assistant_enabled": False, "allowed_senders": []}
        assert (await db.execute(text("SELECT count(*) FROM tenant_plan_controls WHERE tenant_id=:t"), {"t": c.tenant})).scalar_one() == 0


@pytest.mark.asyncio
async def test_real_auth_csrf_membership_niche_and_rls_are_not_bypassed(device_case):
    c = device_case
    await create(c)
    no_csrf = await c.client.post(c.prefix, json={"name": "Blocked", "idempotency_key": str(uuid4())}, headers={"x-orion-csrf": ""})
    assert no_csrf.status_code == 403
    anonymous = await c.private.get(c.prefix)
    assert anonymous.status_code == 401
    foreign = await c.client.get(c.prefix.replace(str(c.tenant), str(c.ctx.a)))
    assert foreign.status_code == 403
    legacy = await c.client.get(f"/api/v1/tenants/{c.tenant}/qr-channels")
    assert legacy.status_code == 403
    async with c.ctx.runtime() as db:
        async with tenant_transaction(db, c.tenant):
            assert (await db.execute(text("SELECT id FROM subscription_devices"))).scalars().all() == [UUID(c.device["id"])]
    async with c.ctx.runtime() as db:
        async with tenant_transaction(db, c.ctx.a):
            assert (await db.execute(text("SELECT id FROM subscription_devices"))).scalars().all() == []
    async with c.ctx.runtime() as db:
        with pytest.raises(DBAPIError):
            async with tenant_transaction(db, c.tenant):
                await db.execute(text("SELECT proxy_secret_encrypted,settings FROM subscription_devices"))
    async with c.ctx.migration.begin() as db:
        await db.execute(text("UPDATE tenant_memberships SET active=false WHERE tenant_id=:t AND account_id=:a"),
                         {"t": c.tenant, "a": c.ctx.actor.account_id})
    revoked = await c.client.get(c.prefix)
    assert revoked.status_code == 403
    async with c.ctx.migration.begin() as db:
        await db.execute(text("UPDATE tenant_memberships SET active=true WHERE tenant_id=:t AND account_id=:a"),
                         {"t": c.tenant, "a": c.ctx.actor.account_id})
        await db.execute(text("UPDATE business_onboarding SET configuration=jsonb_set(configuration,'{niche}','\"barbearia\"'::jsonb) WHERE tenant_id=:t"), {"t": c.tenant})
    standard = await c.client.get(c.prefix)
    assert standard.status_code == 403


@pytest.mark.asyncio
async def test_settings_revision_proxy_secret_preservation_and_stale_permit(device_case):
    c = device_case
    await create(c)
    updated = await settings(c, lambda value: value["proxy"].update(enabled=True, url="https://proxy.example.test:8080",
        username="fixture", password="never-public-fixture"))
    assert updated["settings"]["proxy"]["password_configured"] and "never-public-fixture" not in json.dumps(updated)
    async with c.ctx.migration.connect() as db:
        encrypted = (await db.execute(text("SELECT proxy_secret_encrypted FROM subscription_devices WHERE id=:d"), {"d": UUID(c.device["id"])})).scalar_one()
        assert encrypted != "never-public-fixture"
    await settings(c, lambda value: value.update(name="Nome atualizado"))
    async with c.ctx.migration.connect() as db:
        assert (await db.execute(text("SELECT proxy_secret_encrypted FROM subscription_devices WHERE id=:d"), {"d": UUID(c.device["id"])})).scalar_one() == encrypted
    stale = await c.client.put(c.prefix + f"/{c.device['id']}/settings", json={"expected_revision": 1,
        "settings": devices.DeviceSettings().model_dump(mode="json")})
    assert stale.status_code == 409
    await settings(c, lambda value: value["proxy"].update(clear_password=True, enabled=False))
    assert not (await c.client.get(c.prefix + f"/{c.device['id']}/settings")).json()["settings"]["proxy"]["password_configured"]
    await action(c, "connect")
    old_revision = c.device["revision"]
    await settings(c, lambda value: value["calls"].update(reject_enabled=True))
    old = await internal(c, "/event", {**scope(c, old_revision), "event_id": "stale", "kind": "text",
        "occurred_at": datetime.now(timezone.utc).isoformat(), "phone": "5567999999901"})
    assert old.status_code == 409


@pytest.mark.asyncio
async def test_affiliate_whatsapp_pairing_uses_isolated_device_without_inbound_effects(device_case):
    c = device_case
    async with c.ctx.migration.begin() as db:
        await db.execute(text("""UPDATE business_onboarding
            SET configuration=jsonb_set(configuration,'{niche}',to_jsonb(CAST(:niche AS text))) WHERE tenant_id=:t"""),
            {"niche": "afiliados", "t": c.tenant})
    await create(c)
    assert not c.device["capabilities"]["settings"]
    assert c.device["metrics"] == {"available": False}
    assert (await c.client.get(c.prefix + f"/{c.device['id']}/settings")).status_code == 403
    connected = await action(c, "connect")
    assert connected["operation"]["status"] == "succeeded"
    qr = await c.client.get(c.prefix + f"/{c.device['id']}/qr")
    assert qr.status_code == 200 and qr.json()["image"].startswith("data:image/png;base64,")
    paired = await c.client.post(c.prefix + f"/{c.device['id']}/pair",
        json={"expected_revision": c.device["revision"], "phone": "5567999999901"})
    assert paired.status_code == 200 and paired.json()["code"] == "ABCD-EFGH"
    incoming = await event(c, text="Mensagem sintética", message_id="synthetic-affiliate-input")
    assert incoming["effects"] == []
    pending = await internal(c, "/effects/pending", method="GET")
    assert pending.json() == {"effects": [], "reconcile": []}
    async with c.ctx.migration.connect() as db:
        assert (await db.execute(text("SELECT count(*) FROM subscription_device_events WHERE tenant_id=:t"),
            {"t": c.tenant})).scalar_one() == 0


@pytest.mark.asyncio
async def test_delivery_whatsapp_connection_is_preview_owner_only_and_has_no_automation(device_case, monkeypatch):
    c = device_case
    async with c.ctx.migration.begin() as db:
        await db.execute(text("""UPDATE business_onboarding
            SET configuration=jsonb_set(configuration,'{niche}',to_jsonb(CAST(:niche AS text))) WHERE tenant_id=:t"""),
            {"niche": "delivery_distribuicao", "t": c.tenant})
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS", "")
    assert (await c.client.get(c.prefix)).status_code == 403
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS", str(c.tenant))
    await create(c)
    assert c.device["capabilities"]["settings"] is False
    assert c.device["metrics"] == {"available": False}
    assert (await c.client.get(c.prefix + f"/{c.device['id']}/settings")).status_code == 403
    assert (await c.client.get(c.prefix.replace(str(c.tenant), str(c.ctx.a)))).status_code == 403
    assert (await action(c, "connect"))["operation"]["status"] == "succeeded"
    qr = await c.client.get(c.prefix + f"/{c.device['id']}/qr")
    assert qr.status_code == 200 and qr.json()["image"].startswith("data:image/png;base64,")
    paired = await c.client.post(c.prefix + f"/{c.device['id']}/pair",
        json={"expected_revision": c.device["revision"], "phone": "5567999999901"})
    assert paired.status_code == 200 and paired.json()["code"] == "ABCD-EFGH"
    lease = c.bridge.connections[str(c.row["id"])]["device"]
    assert lease["chatbot"] is None and not lease["settings"]["webhook"]["enabled"]
    assert not lease["capabilities"]["transcription_available"]
    result = await event(c, text="Mensagem sintética de teste", message_id="synthetic-delivery-input")
    assert result["effects"] == []
    pending = await internal(c, "/effects/pending", method="GET")
    assert pending.status_code == 200 and pending.json() == {"effects": [], "reconcile": []}
    async with c.ctx.migration.connect() as db:
        assert (await db.execute(text("SELECT count(*) FROM subscription_device_events WHERE tenant_id=:t"),
            {"t": c.tenant})).scalar_one() == 0
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS", "")
    assert (await c.client.get(c.prefix)).status_code == 403
    assert (await internal(c, "/effects/pending", method="GET")).status_code == 403


@pytest.mark.asyncio
async def test_delivery_whatsapp_connection_checkout_with_same_device_and_explicit_confirmation(device_case, monkeypatch):
    """The real broker, checkout, and database are used. No WhatsApp I/O."""
    from app import delivery_catalog as catalog, delivery_storefront as store, delivery_orders as order_service
    from app.tenant_access import TenantAccess
    from test_delivery_catalog_postgres import new_product, complete_delivery_setup
    c=device_case
    async with c.ctx.migration.begin() as db:
        await db.execute(text("""UPDATE business_onboarding SET configuration=configuration ||
          '{"niche":"delivery_distribuicao","delivery_offering":"gas_agua","activity":"products","modality":"online"}'::jsonb
          WHERE tenant_id=:t"""),{"t":c.tenant})
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS",str(c.tenant))
    monkeypatch.setenv("PUBLIC_SITE_SIGNING_KEY",uuid4().hex+uuid4().hex)
    await complete_delivery_setup(c.ctx,c.tenant)
    await create(c)
    assert (await action(c,"connect"))["operation"]["status"]=="succeeded"
    config=c.prefix+"/delivery-assistant"
    status=(await c.client.get(config)).json()
    assert status["enabled"] is False and status["eligible_products"]==0
    assert (await c.client.put(config,json={"enabled":True,"expected_revision":status["revision"]})).status_code==409
    access=TenantAccess("owner",c.ctx.actor.account_id)
    async with c.ctx.runtime() as db:
        async with tenant_transaction(db,c.tenant):
            created=await catalog.create_item(db,c.tenant,access,catalog.ProductCreate.model_validate(new_product("Água mineral 20 L")))
            draft_catalogue=await catalog.list_items(db,c.tenant,search="",category="",status_filter="all",
                low_stock=False,offset=0,include_channels=True)
            assert draft_catalogue["items"][0]["whatsapp_catalogue_status"]=="configure_store"
            for name, category, key, enabled in (
                ("Gelo em cubos", "Gelo", "gelo", True),
                ("Regulador de gás", "Acessórios", "regulador", True),
                ("Botijão P13", "GLP", "botijao", True),
                ("Suco de uva", "Bebidas", "suco", False),
            ):
                data = new_product(name)
                data["product"]["synonyms"] = []
                data["variant"]["sku"] = key
                data["details"].update(category=category, allow_storefront=enabled, barcode=None)
                await catalog.create_item(db,c.tenant,access,catalog.ProductCreate.model_validate(data))
            await store.save_store(db,c.tenant,access,store.Storefront(
                revision=0,slug="wa-"+uuid4().hex[:12],title="Distribuidora teste",enabled=False,
                allow_pickup=True,pickup_details="Depósito",payment_methods=["cash","pix"],items=[]))
    status=(await c.client.get(config)).json()
    assert status["eligible_products"]==4
    async with c.ctx.runtime() as db:
        async with tenant_transaction(db,c.tenant):
            catalogue=await catalog.list_items(db,c.tenant,search="",category="",status_filter="all",
                low_stock=False,offset=0,include_channels=True)
            statuses={r["name"]:r["whatsapp_catalogue_status"] for r in catalogue["items"]}
            assert statuses == {"Água mineral 20 L":"ready", "Gelo em cubos":"ready", "Regulador de gás":"ready",
                                "Botijão P13":"ready", "Suco de uva":"disabled"}
            assert (await store.store_state(db,c.tenant))["items"] == []
    activated=await c.client.put(config,json={"enabled":True,"expected_revision":status["revision"]})
    assert activated.status_code==200,activated.text
    c.device["revision"]=activated.json()["revision"]
    assert activated.json()["enabled"] is True
    phone="5567999999902"

    async def talk(body=None, *, contact=phone, message=None, accepted=True, selection=None, quoted=None, full=False):
        data={"text":body} if selection is None else {"selection_id":selection,"quoted_message_id":quoted}
        result=await event(c,phone=contact,message_id=message or uuid4().hex,**data)
        assert len(result["effects"])==1,result
        effect=result["effects"][0]
        grant=await permit(c,effect)
        assert grant["authorized"] and grant["payload"]["phone"]==contact,grant
        provider_id=uuid4().hex
        if accepted:
            await finish(c,effect,"accepted",provider_id=provider_id)
        return (grant["payload"],provider_id) if full else grant["payload"]["text"]

    async def orders():
        async with c.ctx.migration.connect() as db:
            return (await db.execute(text("""SELECT d.intake_channel,q.total_cents,o.status
                FROM delivery_order_details d JOIN commercial_orders o ON (o.tenant_id,o.id)=(d.tenant_id,d.order_id)
                JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id) WHERE d.tenant_id=:t"""),
                {"t":c.tenant})).all()

    assert "R$ 12,50" in await talk("Quanto custa o gás P13?")
    listing = await talk("Catálogo")
    assert all(name in listing for name in ("Água mineral 20 L","Gelo em cubos","Regulador de gás"))
    assert "Botijão P13" in listing and "Suco de uva" not in listing
    other_contact = "5567999999904"
    mixed = await talk("Queria pedir um gás e um água",contact=other_contact)
    assert "nome" in mixed.lower(), mixed
    await talk("Cliente de homologação", contact=other_contact)
    await talk("retirada", contact=other_contact)
    mixed_summary = await talk("dinheiro, sem troco", contact=other_contact)
    assert all(value in mixed_summary for value in ("Botijão P13", "Água mineral 20 L", "R$ 25,00")), mixed_summary
    assert await orders() == []
    assert "Cancelei" in await talk("desistir",contact=other_contact)
    assert "desconto" in (await talk("Tem desconto? Posso retirar?")).lower()
    assert "retirar" in (await talk("Posso retirar?")).lower()
    assert "não estamos fazendo entregas" in (await talk("Quanto tempo leva a entrega?")).lower()
    assert "R$ 12,50" in await talk("Quanto custa a água?")
    assert "nome" in (await talk("Quero duas águas")).lower()
    assert "retirada" in await talk("Cliente de teste")
    assert "pagar" in await talk("retirada")
    summary, first_provider=await talk("dinheiro, troco pra 50 reais",full=True)
    assert "R$ 25,00" in summary["text"] and "Para confirmar, pode dizer *sim*" in summary["text"],summary
    assert "Troco previsto: R$ 25,00" in summary["text"]
    first_buttons=summary["delivery_presentation"]["action"]["buttons"]
    assert [b["title"] for b in first_buttons]==["Confirmar pedido","Cancelar"]
    assert await orders()==[]
    questions, _ = await talk("Aceita Pix?",full=True)
    assert "Formas de pagamento" in questions["text"] and "Para confirmar, pode dizer *sim*" not in questions["text"]
    assert "delivery_presentation" not in questions
    assert await orders()==[]
    assert "não corresponde" in await talk(selection=first_buttons[0]["id"],quoted=first_provider,contact="5567999999903")
    assert await orders()==[]
    reviewed, _ = await talk("rever resumo",full=True)
    assert reviewed["delivery_presentation"]["id"] != summary["delivery_presentation"]["id"]
    stale, current_provider=await talk(selection=first_buttons[0]["id"],quoted=first_provider,full=True)
    assert "não corresponde" in stale["text"] and "Para confirmar, pode dizer *sim*" in stale["text"]
    assert await orders()==[]
    current_buttons=stale["delivery_presentation"]["action"]["buttons"]
    assert current_buttons[0]["id"]!=reviewed["delivery_presentation"]["action"]["buttons"][0]["id"]
    identity=uuid4().hex
    assert "registrado" in await talk(selection=current_buttons[0]["id"],quoted=current_provider,message=identity)
    assert "não corresponde" in await talk(selection=current_buttons[0]["id"],quoted=current_provider)
    assert await orders()==[("whatsapp",2500,"confirmed")]
    repeated=await event(c,phone=phone,text="confirmo",message_id=identity)
    assert repeated["duplicate"] and repeated["effects"]==[]
    assert await orders()==[("whatsapp",2500,"confirmed")]
    async with c.ctx.migration.connect() as db:
        # CRM identity and open history must exist before fulfillment.
        customer=(await db.execute(text("""SELECT id,name FROM customers
            WHERE tenant_id=:t AND whatsapp_e164=:phone AND active AND deleted_at IS NULL"""),
            {"t":c.tenant,"phone":"+"+phone})).mappings().one()
        assert customer["name"]=="Cliente de teste"
        linked=await db.scalar(text("""SELECT customer_id FROM delivery_order_details
            WHERE tenant_id=:t AND intake_channel='whatsapp'"""),{"t":c.tenant})
        assert linked==customer["id"]
        inventory=(await db.execute(text("""SELECT quantity_on_hand,reserved_quantity FROM commercial_inventory
            WHERE tenant_id=:t AND variant_id=:v"""),{"t":c.tenant,"v":created["variant_id"]})).one()
        assert inventory==(5,2)
    async with c.ctx.runtime() as db:
        async with tenant_transaction(db,c.tenant):
            from app import delivery_crm
            profile=await delivery_crm.profile(db,c.tenant,customer["id"])
            assert profile["summary"]["orders"]==1 and profile["summary"]["open_orders"]==1
            assert profile["summary"]["whatsapp_orders"]==1
            args=dict(search="",state="all",mode="all",start=None,end=None,offset=0,include_summary=True)
            whatsapp=await order_service.list_orders(db,c.tenant,channel="whatsapp",**args)
            assert whatsapp["summary"]=={"orders":1,"whatsapp":1,"confirmed":1,"dispatched":0,"fulfilled":0,"cancelled":0}
            assert whatsapp["items"][0]["sales_channel"]=="whatsapp"
            manual=await order_service.list_orders(db,c.tenant,channel="manual",**args)
            assert manual["items"]==[] and manual["summary"]["orders"]==0
    assert "aguardando atendimento" in await talk("meu pedido")
    assert "retirada" in await talk("Quero uma água")
    assert "pagar" in await talk("retirada")
    draft, provider=await talk("dinheiro, sem troco",full=True)
    cancel=draft["delivery_presentation"]["action"]["buttons"][1]["id"]
    assert "Cancelei o resumo" in await talk(selection=cancel,quoted=provider)
    assert await orders()==[("whatsapp",2500,"confirmed")]
    async with c.ctx.migration.connect() as db:
        assert await db.scalar(text("""SELECT count(*) FROM customers WHERE tenant_id=:t
            AND whatsapp_e164=:phone"""),{"t":c.tenant,"phone":"+"+phone})==1
    danger=await talk("Meu gás está vazando")
    assert "193" in danger and "local seguro" in danger
    assert await orders()==[("whatsapp",2500,"confirmed")]
    assert (await event(c,phone=phone,text="oi",message_id=uuid4().hex))["effects"]==[]
    await talk("retomar atendimento")
    assert "Pausei" in await talk("atendente")
    silent=await event(c,phone=phone,text="oi",message_id=uuid4().hex)
    assert silent["effects"]==[]
    # The flag takes effect immediately, including on a previously signed summary.
    from test_delivery_catalog_postgres import client as catalog_client
    root=f"/api/v1/tenants/{c.tenant}/delivery/catalog"
    async with catalog_client(c.ctx.actor) as merchant:
        listing=(await merchant.get(root)).json()["items"]
        ice=next(r for r in listing if r["name"]=="Gelo em cubos")
        data=new_product(ice["name"])
        data["product"]["synonyms"]=[]
        data["variant"]["sku"]="gelo"
        data["details"].update(category="Gelo",barcode=None)
        update={k:data[k] for k in ("product","variant","details")}
        another="5567999999905"
        assert "nome" in await talk("Quero dois gelos e um regulador de gás",contact=another)
        await talk("Cliente Catálogo",contact=another)
        await talk("retirada",contact=another)
        both=await talk("pix",contact=another)
        assert "Gelo em cubos" in both and "Regulador de gás" in both and "R$ 37,50" in both
        update.update(product_revision=ice["product_revision"],variant_revision=ice["variant_revision"])
        update["details"]["allow_storefront"]=False
        changed=await merchant.put(root+"/variants/"+str(ice["variant_id"]),json=update)
        assert changed.status_code==200,changed.text
        assert "expirou" in await talk("confirmo",contact=another)
        assert "Gelo em cubos" not in await talk("catálogo",contact=another)
        assert await orders()==[("whatsapp",2500,"confirmed")]
        ice=next(r for r in (await merchant.get(root)).json()["items"] if r["name"]=="Gelo em cubos")
        update.update(product_revision=ice["product_revision"],variant_revision=ice["variant_revision"])
        update["details"]["allow_storefront"]=True
        changed=await merchant.put(root+"/variants/"+str(ice["variant_id"]),json=update)
        assert changed.status_code==200,changed.text
        assert "Gelo em cubos" in await talk("catálogo",contact=another)
        await talk("Quero dois gelos e um regulador",contact=another)
        await talk("Cliente Catálogo",contact=another)
        await talk("retirada",contact=another)
        assert "R$ 37,50" in await talk("pix",contact=another)
        assert "registrado" in await talk("CONFIRMO",contact=another)
        assert sorted(await orders())==[("whatsapp",2500,"confirmed"),("whatsapp",3750,"confirmed")]
    gas_contact = "5567900000130"
    assert "nome" in (await talk("Manda um P13", contact=gas_contact)).lower()
    assert "nome" in (await talk("Na verdade, quero 2 botijões P13", contact=gas_contact)).lower()
    await talk("Cliente do gás", contact=gas_contact)
    await talk("retirada", contact=gas_contact)
    gas_summary = await talk("dinheiro, troco pra 100 reais", contact=gas_contact)
    assert all(term in gas_summary for term in ("2 × Botijão P13", "R$ 25,00", "R$ 75,00")), gas_summary
    confirmation = uuid4().hex
    assert "registrado" in await talk("CONFIRMO", contact=gas_contact, message=confirmation)
    replay = await event(c, phone=gas_contact, text="CONFIRMO", message_id=confirmation)
    assert replay["duplicate"] and not replay["effects"]
    async with c.ctx.migration.connect() as db:
        gas_orders = (await db.execute(text("""SELECT o.status,o.payment_status,q.total_cents,i.reserved_quantity
            FROM commercial_orders o JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
            JOIN commercial_quote_items qi ON (qi.tenant_id,qi.quote_id)=(q.tenant_id,q.id)
            JOIN commercial_variants v ON (v.tenant_id,v.id)=(qi.tenant_id,qi.variant_id)
            JOIN commercial_inventory i ON (i.tenant_id,i.variant_id)=(v.tenant_id,v.id)
            WHERE o.tenant_id=:t AND q.contact_e164=:phone AND v.sku='botijao'"""),
            {"t": c.tenant, "phone": "+" + gas_contact})).all()
    assert gas_orders == [("confirmed", "not_verified", 2500, 2)]
    paused=await c.client.put(config,json={"enabled":False,"expected_revision":c.device["revision"]})
    assert paused.status_code==200,paused.text
    c.device["revision"]=paused.json()["revision"]
    assert (await event(c,phone=phone,text="Quero água",message_id=uuid4().hex))["effects"]==[]


@pytest.mark.asyncio
async def test_control_replay_pair_and_lost_finish_remove_reconcile_keep_history(device_case):
    c = device_case
    await create(c)
    original = (c.row["id"], c.saved["generation"], c.device["id"])
    key = uuid4()
    first = await action(c, "connect", key=key)
    assert first["operation"]["status"] == "succeeded"
    count = len(c.bridge.calls)
    again = await action(c, "connect", key=key)
    assert again["operation"] == first["operation"] and len(c.bridge.calls) == count
    qr = await c.client.get(c.prefix + f"/{c.device['id']}/qr")
    assert qr.status_code == 200 and qr.json()["image"].startswith("data:image/png;base64,")
    paired = await c.client.post(c.prefix + f"/{c.device['id']}/pair", json={"expected_revision": c.device["revision"], "phone": "5567999999901"})
    assert paired.status_code == 200 and paired.json()["code"] == "ABCD-EFGH", paired.text
    pair_record = next(value for value in c.bridge.results.values() if value["action"] == "pair")
    pair_read = await c.client.get(c.prefix + f"/{c.device['id']}/operations/{pair_record['operation_id']}")
    assert pair_read.status_code == 200 and "ABCD-EFGH" not in pair_read.text and "code" not in pair_read.json()["operation"]
    await action(c, "relink")
    async with c.ctx.migration.connect() as db:
        assert (await db.execute(text("SELECT generation FROM subscription_devices WHERE id=:d"), {"d": UUID(c.device["id"])})).scalar_one() == original[1]
    c.bridge.lose_finish = c.bridge.timeout_after_result = True
    removed = await action(c, "remove")
    assert removed["operation"]["status"] == "uncertain" and removed["device"] is not None
    assert removed["device"]["status"] == "removing" and not removed["device"]["capabilities"]["remove"]
    result = await c.client.get(c.prefix + f"/{c.device['id']}/operations/{removed['operation']['id']}")
    assert result.status_code == 200 and result.json()["operation"]["status"] == "succeeded" and result.json()["device"] is None
    assert (await c.client.get(c.prefix)).json()["usage"] == {"used": 0, "limit": 1}
    c.bridge.lose_finish = c.bridge.timeout_after_result = False
    await create(c, name="Nova identidade")
    assert c.row["id"] == original[0] and c.saved["generation"] != original[1] and c.device["id"] != original[2]
    assert c.device["status"] == "disabled" and not c.device["phone_verified"]


@pytest.mark.asyncio
async def test_daily_notice_reservation_is_atomic_and_test_phone_bypasses_only_cooldown(device_case):
    c = device_case
    await create(c)
    await settings(c, lambda value: value["business_hours"].update(enabled=True, outside_message="Fora do horário"))
    await action(c, "connect")
    first = await event(c, event_id="message-1", message_id="M1")
    assert len(first["effects"]) == 1
    duplicate = await event(c, event_id="message-1", message_id="M1")
    assert duplicate == {"effects": [], "duplicate": True}
    second = await event(c, message_id="M2")
    answers = await asyncio.gather(permit(c, first["effects"][0]), permit(c, second["effects"][0]))
    assert sum(answer["authorized"] for answer in answers) == 1
    await settings(c, lambda value: value.update(test_phone_e164="+5567999999901"))
    for message in ("M3", "M4"):
        current = await event(c, message_id=message)
        assert (await permit(c, current["effects"][0]))["authorized"]
    wrong = await internal(c, "/effects/authorize", {**scope(c), "operation_id": str(uuid4())})
    assert wrong.status_code == 404


@pytest.mark.asyncio
async def test_hidden_calls_and_unique_message_metrics_never_count_receipts_twice(device_case):
    c = device_case
    await create(c)
    await settings(c, lambda value: value["calls"].update(reject_enabled=True, reply_enabled=True))
    await action(c, "connect")
    result = await event(c, kind="call", phone=None, call_id="CALL-1", call_from="123456789012345@lid")
    assert [item["type"] for item in result["effects"]] == ["reject_call"]
    allowed = await permit(c, result["effects"][0])
    assert allowed["authorized"] and allowed["payload"]["phone"] is None
    known = await event(c, kind="call", call_id="CALL-2", call_from="5567999999901@s.whatsapp.net")
    reject, reply = known["effects"]
    assert not (await permit(c, reply))["authorized"]
    assert (await permit(c, reject))["authorized"]
    await finish(c, reject, "accepted")
    assert (await permit(c, reply))["authorized"]
    for kind, message, state in (("text", "IN1", None), ("outbound", "OUT1", "delivered"), ("outbound", "OUT1", "read")):
        await event(c, kind=kind, message_id=message, **({"state": state} if state else {}))
    listed = await c.client.get(c.prefix)
    assert listed.status_code == 200
    stats = listed.json()["items"][0]["metrics"]
    assert stats["total"] == stats["today"] == 2 and stats["scope"] == "orion_events"


@pytest.mark.asyncio
async def test_webhook_retry_is_durable_and_disables_only_after_third_failed_attempt(device_case):
    c = device_case
    await create(c)
    await settings(c, lambda value: value["webhook"].update(enabled=True, url="https://webhook.example.test/receive", disable_on_failure=True))
    await action(c, "connect")
    result = await event(c, message_id="WEB1", text="Evento sintético")
    effect = result["effects"][0]
    assert effect["type"] == "webhook"
    for attempt in range(1, 4):
        permission = await permit(c, effect)
        assert permission["authorized"] and permission["payload"]["body"]["data"]["text"] == "Evento sintético"
        await finish(c, effect, "failed", error_code="DEVICE_WEBHOOK_FAILED")
        async with c.ctx.migration.begin() as db:
            saved = (await db.execute(text("SELECT settings,revision FROM subscription_devices WHERE id=:d"), {"d": UUID(c.device["id"])})).mappings().one()
            assert saved["settings"]["webhook"]["enabled"] is (attempt < 3)
            if attempt < 3:
                await db.execute(text("UPDATE subscription_device_effects SET due_at=clock_timestamp()-interval '1 second' WHERE id=:id"), {"id": UUID(effect["operation_id"])})
    current = await c.client.get(c.prefix + f"/{c.device['id']}/settings")
    assert current.json()["revision"] == c.device["revision"] + 1
    assert not current.json()["settings"]["webhook"]["enabled"]


@pytest.mark.asyncio
async def test_stale_leases_and_niche_changes_block_real_broker_before_effects(device_case):
    c = device_case
    await create(c)
    await settings(c, lambda value: value["calls"].update(reject_enabled=True))
    await action(c, "connect")
    result = await event(c, kind="call", call_id="C1", call_from="5567999999901@s.whatsapp.net")
    old = c.bridge.headers(c.row, live=True)
    async with c.ctx.migration.begin() as db:
        await db.execute(text("UPDATE qr_channels SET lease_expires_at=clock_timestamp()-interval '1 second' WHERE id=:c"), {"c": c.row["id"]})
    denied = await internal(c, "/effects/authorize", {**scope(c), "operation_id": result["effects"][0]["operation_id"]}, headers=old)
    assert denied.status_code == 409
    async with c.ctx.migration.begin() as db:
        await db.execute(text("UPDATE business_onboarding SET configuration=jsonb_set(configuration,'{niche}','\"outro\"'::jsonb) WHERE tenant_id=:t"), {"t": c.tenant})
    claim = await c.private.post(f"/internal/qr/channels/{c.row['id']}/lease/claim", headers=c.bridge.headers(c.row), json={"owner": str(uuid4())})
    assert claim.status_code == 403
    async with c.ctx.migration.connect() as db:
        assert (await db.execute(text("SELECT attempts FROM subscription_device_effects WHERE id=:o"), {"o": UUID(result["effects"][0]["operation_id"])})).scalar_one() == 0


@pytest.mark.asyncio
async def test_audio_quota_single_attempt_and_complete_ordered_parts_reconcile_without_resend(device_case, monkeypatch):
    c = device_case
    await create(c)
    await settings(c, lambda value: value["transcription"].update(enabled=True, max_minutes=30, reply_enabled=False, template="{transcript}"))
    await action(c, "connect")
    result = await event(c, kind="audio", message_id="AUDIO1", audio={"seconds": 1, "size": 10, "media_type": "audio/ogg"})
    effect = result["effects"][0]
    assert (await permit(c, effect))["authorized"]
    # An ASR request may spend 30s downloading plus 120s decoding/provider and
    # transport overhead. The outbox must not abandon its live attempt at150s.
    async with c.ctx.migration.begin() as db:
        await db.execute(text("UPDATE subscription_device_effects SET authorized_at=clock_timestamp()-interval '160 seconds' WHERE id=:o"), {"o": UUID(effect["operation_id"])})
    assert (await internal(c, "/effects/pending", method="GET")).status_code == 200
    async with c.ctx.migration.connect() as db:
        assert (await db.execute(text("SELECT status FROM subscription_device_effects WHERE id=:o"), {"o": UUID(effect["operation_id"])})).scalar_one() == "running"
    source = ("áudio completo " * 7000).strip()
    provider_calls = []
    async def synthetic_audio(request, *, max_minutes, authorize):
        assert max_minutes == 30
        await authorize(1799.1, phase="before_provider")
        provider_calls.append("single-attempt")
        await authorize(1799.1, phase="after_provider")
        return {"text": source, "duration_seconds": 1799.1}
    monkeypatch.setattr(subscription_device_audio, "transcribe_audio", synthetic_audio)
    headers = {**c.bridge.headers(c.row, live=True), "Content-Type": "audio/ogg",
        "X-Orion-Device-Id": c.device["id"], "X-Orion-Device-Generation": str(c.saved["generation"]),
        "X-Orion-Device-Revision": str(c.device["revision"]), "X-Orion-Device-Effect": effect["operation_id"]}
    endpoint = f"/internal/qr/channels/{c.row['id']}/device/audio"
    transcript = await c.private.post(endpoint, headers=headers, content=b"synthetic-decoder-isolated")
    assert transcript.status_code == 200 and transcript.json()["text"] == source and transcript.json()["truncated"] is False, transcript.text
    assert provider_calls == ["single-attempt"]
    duplicate = await c.private.post(endpoint, headers=headers, content=b"must-not-charge-again")
    assert duplicate.status_code == 409 and provider_calls == ["single-attempt"]
    async with c.ctx.migration.connect() as db:
        usage = (await db.execute(text("SELECT reserved_seconds,attempts FROM subscription_device_audio_usage WHERE tenant_id=:t"), {"t": c.tenant})).one()
        assert tuple(usage) == (1800, 1)
        rows = (await db.execute(text("SELECT id,previous_effect,payload FROM subscription_device_effects WHERE device_id=:d AND purpose='transcription_reply' ORDER BY effect_key"),
                                 {"d": UUID(c.device["id"])})).mappings().all()
    assert "".join(row["payload"]["text"] for row in rows) == source and len(rows) == 4
    first, second = ({"operation_id": str(row["id"]), "type": "send_text"} for row in rows[:2])
    assert not (await permit(c, second))["authorized"]
    assert (await permit(c, first))["authorized"]
    async with c.ctx.migration.begin() as db:
        await db.execute(text("UPDATE subscription_device_effects SET authorized_at=clock_timestamp()-interval '181 seconds' WHERE id=:o"), {"o": UUID(first["operation_id"])})
    pending = await internal(c, "/effects/pending", method="GET")
    assert pending.status_code == 200 and any(row["operation_id"] == first["operation_id"] for row in pending.json()["reconcile"])
    await finish(c, first, "accepted", reconcile=True, provider_id="SENT-ONCE")
    assert not (await permit(c, first))["authorized"]
    assert (await permit(c, second))["authorized"]


@pytest.mark.asyncio
async def test_audio_budget_exhaustion_never_calls_provider_or_releases_ambiguous_reservation(device_case, monkeypatch):
    c = device_case
    await create(c)
    await settings(c, lambda value: value["transcription"].update(enabled=True, max_minutes=30))
    await action(c, "connect")
    monkeypatch.setenv("SUBSCRIPTION_DEVICE_ASR_DAILY_SECONDS", "10")
    effect = (await event(c, kind="audio", message_id="A2", audio={"seconds": 1, "size": 8, "media_type": "audio/ogg"}))["effects"][0]
    assert (await permit(c, effect))["authorized"]
    called = []
    async def too_long(request, *, max_minutes, authorize):
        await authorize(10.1, phase="before_provider")
        called.append(True)
        pytest.fail("Quota must reject before paid provider")
    monkeypatch.setattr(subscription_device_audio, "transcribe_audio", too_long)
    headers = {**c.bridge.headers(c.row, live=True), "Content-Type": "audio/ogg", "X-Orion-Device-Id": c.device["id"],
        "X-Orion-Device-Generation": str(c.saved["generation"]), "X-Orion-Device-Revision": str(c.device["revision"]),
        "X-Orion-Device-Effect": effect["operation_id"]}
    response = await c.private.post(f"/internal/qr/channels/{c.row['id']}/device/audio", headers=headers, content=b"synthetic")
    assert response.status_code == 429 and called == []
    async with c.ctx.migration.connect() as db:
        assert (await db.execute(text("SELECT count(*) FROM subscription_device_audio_usage WHERE tenant_id=:t"), {"t": c.tenant})).scalar_one() == 0


@pytest.mark.asyncio
async def test_platform_operator_device_binding_is_readonly_and_current_with_real_postgres(device_case):
    """The server chooses the active tenant/channel and actual encrypted key."""
    from app import qr_ingress_review as review
    c = device_case
    await create(c)
    device_id = UUID(c.device["id"])
    # No leased device may be reviewed by guessing its identifier.
    with pytest.raises(HTTPException) as missing:
        await review._device_binding(device_id)
    assert missing.value.status_code == 409
    await action(c, "connect")
    before = {}
    async with c.ctx.migration.connect() as db:
        for table in ("qr_channels", "subscription_devices"):
            before[table] = (await db.execute(text(f"""
                SELECT to_jsonb(x) FROM {table} x WHERE tenant_id=:t
                ORDER BY to_jsonb(x)::text"""), {"t": c.tenant})).scalars().all()
    binding, channel_key = await review._device_binding(device_id)
    assert binding["tenant_id"] == str(c.tenant)
    assert binding["channel_id"] == str(c.row["id"])
    assert binding["device_id"] == c.device["id"]
    assert binding["generation"] == str(c.saved["generation"])
    assert binding["settings_revision"] == c.device["revision"]
    assert binding["owner"] == str(c.bridge.owner)
    assert channel_key == channels._cipher().decrypt(c.row["credential_encrypted"].encode()).decode()
    assert "channel_key" not in binding and "credential" not in binding
    async with c.ctx.migration.connect() as db:
        for table in ("qr_channels", "subscription_devices"):
            after = (await db.execute(text(f"""
                SELECT to_jsonb(x) FROM {table} x WHERE tenant_id=:t
                ORDER BY to_jsonb(x)::text"""), {"t": c.tenant})).scalars().all()
            assert after == before[table], f"Read-only binding changed {table}"
    async with c.ctx.migration.begin() as db:
        await db.execute(text("""UPDATE qr_channels
            SET lease_expires_at=clock_timestamp()-interval '1 second'
            WHERE id=:id"""), {"id": c.row["id"]})
    with pytest.raises(HTTPException) as expired:
        await review._device_binding(device_id)
    assert expired.value.status_code == 409


@pytest.mark.asyncio
async def test_operator_admission_evidence_scopes_exact_events_and_keeps_sql_read_only(device_case, monkeypatch):
    from app import qr_ingress_review as review

    c = device_case
    await create(c)
    await settings(c, lambda value: value["business_hours"].update(enabled=True, outside_message="Consulta sintética"))
    await action(c, "connect")
    binding, key = await review._device_binding(UUID(c.device["id"]))
    instant = datetime.now(timezone.utc).replace(microsecond=0)
    entries = []

    def retained(message, index, *, blocked_reason="expired"):
        trace = hmac.new(key.encode(), ("orion-trace-v1:message:" + message).encode(), hashlib.sha256).hexdigest()[:20]
        entries.append(dict(trace=trace, fingerprint="e" * 64, at=int(instant.timestamp() * 1000), sequence=index,
            state="blocked", blocked_reason=blocked_reason, phase=None, eligible_as=["operator_attested_no_replay"]))
        return trace

    ids = {}
    for index, message in enumerate(("Evidence-Accepted", "Evidence-Delivered", "Evidence-Pending",
                                     "Evidence-Uncertain", "Evidence-Corrupt"), 1):
        ids[message] = retained(message, index)
        provider_id = "msg:" + hashlib.sha256(message.encode()).hexdigest()[:40]
        if message.endswith("Corrupt"):
            provider_id = "msg:" + "0" * 40
        response = await event(c, event_id=provider_id, message_id=message, occurred_at=instant.isoformat(),
                               phone=f"55679990000{index:02d}", text="Masked fixture")
        effect, = response["effects"]
        if message.endswith(("Accepted", "Delivered", "Uncertain")):
            assert (await permit(c, effect))["authorized"]
            if message.endswith("Uncertain"):
                await finish(c, effect, "uncertain")
            else:
                await finish(c, effect, "accepted", provider_id="OUT-" + message)
        if message.endswith("Delivered"):
            await event(c, kind="outbound", message_id="OUT-" + message, state="delivered")

    absent = retained("Evidence-Absent", 6)
    ineligible = retained("Evidence-Business-Started", 7, blocked_reason="business_started")
    result = review.DeviceDryResult.model_validate(dict(version=1, mode="dry_run",
        scope={**binding, "auth_epoch": "a" * 64}, snapshot_sha256="b" * 64, entries=entries,
        total_entries=len(entries), truncated=False, mutation=False))

    async def persisted():
        async with c.ctx.migration.connect() as db:
            records = []
            for table in ("subscription_devices", "subscription_device_events", "subscription_device_effects"):
                records.append((await db.execute(text(f"SELECT to_jsonb(r) FROM {table} r WHERE tenant_id=:t "
                    "ORDER BY id"), {"t": c.tenant})).scalars().all())
            return records

    before = await persisted()
    evidence = await review._device_admission_evidence(result, binding, key)
    assert {trace: item.model_dump(exclude_none=True) for trace, item in evidence.items()} == {
        ids["Evidence-Accepted"]: {"admission": "found", "delivery": "provider_accepted"},
        ids["Evidence-Delivered"]: {"admission": "found", "delivery": "delivered"},
        ids["Evidence-Pending"]: {"admission": "found", "delivery": "pending"},
        ids["Evidence-Uncertain"]: {"admission": "found", "delivery": "uncertain"},
        ids["Evidence-Corrupt"]: {"admission": "inconsistent"},
        absent: {"admission": "absent_at_snapshot"},
    }
    assert ineligible not in evidence and await persisted() == before
    assert all(item.admission == "unavailable" for item in
        (await review._device_admission_evidence(result, {**binding, "fence": binding["fence"] + 1}, key)).values())
    monkeypatch.setattr(review, "_EVIDENCE_EVENT_LIMIT", 1)
    assert all(item.admission == "unavailable" for item in
        (await review._device_admission_evidence(result, binding, key)).values())
    assert await persisted() == before


@pytest.mark.asyncio
async def test_delivery_whatsapp_connection_recovers_lost_ack_and_idle_attempt(device_case, monkeypatch):
    c=device_case
    async with c.ctx.migration.begin() as db:
        await db.execute(text("""UPDATE business_onboarding
            SET configuration=jsonb_set(configuration,'{niche}',to_jsonb(CAST(:niche AS text))) WHERE tenant_id=:t"""),
            {"niche":"delivery_distribuicao","t":c.tenant})
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS",str(c.tenant))
    await create(c)
    # The real broker grants a permit and a lease, but the final reply and
    # finish callback are lost. Only an exact live fenced status settles it.
    c.bridge.lose_finish=True
    c.bridge.timeout_after_result=True
    started=await action(c,"connect")
    assert started["operation"]["status"]=="uncertain"
    oid=started["operation"]["id"]
    c.bridge.results[oid]={**scope(c),"operation_id":oid,"action":"connect","status":"uncertain"}
    original=c.bridge.transport
    async def live_transport(row,command,method,payload=None):
        result=await original(row,command,method,payload)
        if command=="device/status":
            return {**result,"fence":c.bridge.connections[str(row["id"])]["fence"]}
        return result
    monkeypatch.setattr(channels,"_bridge_control",live_transport)
    endpoint=c.prefix+f"/{c.device['id']}/operations/{oid}"
    settled=await c.client.get(endpoint)
    assert settled.status_code==200,settled.text
    assert settled.json()["operation"]["status"]=="succeeded"
    assert settled.json()["device"]["status"]=="qr_ready"
    assert (await c.client.get(c.prefix+f"/{c.device['id']}/qr")).json()["image"]
    assert len([v for v in c.bridge.calls if v[1]=="device/connect"])==1

    # Simulate a prior connect that returned an uncertain durable receipt,
    # retired its socket and relinquished its lease. No auth reset or repeat.
    async with c.ctx.migration.begin() as db:
        await db.execute(text("""UPDATE subscription_device_operations
            SET status='uncertain',finished_at=NULL,created_at=clock_timestamp()-interval '2 minutes',
                started_at=clock_timestamp()-interval '2 minutes' WHERE id=:o"""),{"o":UUID(oid)})
        await db.execute(text("UPDATE qr_channels SET lease_owner=NULL,lease_expires_at=NULL WHERE id=:c"),{"c":c.row["id"]})
    async def stopped_transport(row,command,method,payload=None):
        if command=="device/status":
            return {**scope(c),"status":"stopped","phone":None,"phone_verified":False}
        return await original(row,command,method,payload)
    monkeypatch.setattr(channels,"_bridge_control",stopped_transport)
    settled=await c.client.get(endpoint)
    assert settled.status_code==200,settled.text
    assert settled.json()["operation"]["status"]=="failed"
    assert settled.json()["device"]["capabilities"]["connect"] is True
    assert len([v for v in c.bridge.calls if v[1]=="device/connect"])==1


@pytest.mark.asyncio
async def test_delivery_whatsapp_connection_slow_receipt_cannot_block_live_qr(device_case, monkeypatch):
    """A lost acknowledgment must not keep a prepared, fenced QR hidden."""
    c=device_case
    async with c.ctx.migration.begin() as db:
        await db.execute(text("""UPDATE business_onboarding SET
            configuration=jsonb_set(configuration,'{niche}',to_jsonb(CAST(:niche AS text)))
            WHERE tenant_id=:t"""),{"niche":"delivery_distribuicao","t":c.tenant})
    monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS",str(c.tenant))
    await create(c)
    c.bridge.lose_finish=True
    c.bridge.timeout_after_result=True
    started=await action(c,"connect")
    assert started["operation"]["status"]=="uncertain"
    oid=started["operation"]["id"]
    endpoint=c.prefix+f"/{c.device['id']}/operations/{oid}"
    exact={**scope(c),"status":"qr_ready","phone":None,"phone_verified":False,
           "fence":c.bridge.connections[str(c.row["id"])]["fence"]}
    receipt_started, live_started=asyncio.Event(),asyncio.Event()
    seen=[]
    monkeypatch.setattr(devices,"DELIVERY_EVIDENCE_TIMEOUT",0.5)
    original=c.bridge.transport
    async def slow_receipt(row,command,method,payload=None):
        if command.startswith("device/operations/"):
            receipt_started.set()
            await live_started.wait()
            seen.append("parallel")
            await asyncio.Event().wait()
        if command=="device/status":
            await receipt_started.wait()
            live_started.set()
            return exact
        return await original(row,command,method,payload)
    monkeypatch.setattr(channels,"_bridge_control",slow_receipt)
    answer=await asyncio.wait_for(c.client.get(endpoint),timeout=5)
    assert answer.status_code==200,answer.text
    assert seen==["parallel"]
    assert answer.json()["operation"]["status"]=="succeeded"
    assert answer.json()["device"]["status"]=="qr_ready"
    qr_path=c.prefix+f"/{c.device['id']}/qr"
    qr=(await c.client.get(qr_path)).json()
    assert qr["image"] and qr["expires_in_ms"]>0
    assert len([v for v in c.bridge.calls if v[1]=="device/connect"])==1

    # A passive detail read also reconciles a lost acknowledgment, without
    # reading the ledger again. A stale fence must not unblock credentials.
    async with c.ctx.migration.begin() as db:
        await db.execute(text("UPDATE subscription_device_operations SET status='uncertain',finished_at=NULL WHERE id=:o"),{"o":UUID(oid)})
    async def stale_status(row,command,method,payload=None):
        if command=="device/status":
            return {**exact,"fence":exact["fence"]+1}
        return await original(row,command,method,payload)
    monkeypatch.setattr(channels,"_bridge_control",stale_status)
    detail=c.prefix+f"/{c.device['id']}"
    stale=(await c.client.get(detail)).json()["device"]
    assert stale["pending_operation"]["id"]==oid and not stale["capabilities"]["qr"]
    async def current_status(row,command,method,payload=None):
        if command=="device/status":
            return exact
        return await original(row,command,method,payload)
    monkeypatch.setattr(channels,"_bridge_control",current_status)
    recovered=(await c.client.get(detail)).json()["device"]
    assert recovered["pending_operation"] is None and recovered["capabilities"]["qr"]
    assert recovered["status"]=="qr_ready"

    async def expired_qr(row,command,method,payload=None):
        result=await original(row,command,method,payload)
        return {**result,"expires_in_ms":0} if command=="device/qr" else result
    monkeypatch.setattr(channels,"_bridge_control",expired_qr)
    expired=(await c.client.get(qr_path)).json()
    assert expired["image"] is None and expired["expires_in_ms"]==0
    async def foreign_qr(row,command,method,payload=None):
        result=await original(row,command,method,payload)
        return {**result,"generation":str(uuid4())} if command=="device/qr" else result
    monkeypatch.setattr(channels,"_bridge_control",foreign_qr)
    assert (await c.client.get(qr_path)).status_code==409

    # A crashed dispatcher may have left RUNNING instead of UNCERTAIN.
    # Require an aged operation, a matching durable receipt and no live lease.
    async with c.ctx.migration.begin() as db:
        await db.execute(text("""UPDATE subscription_device_operations
          SET status='running',finished_at=NULL,created_at=clock_timestamp()-interval '2 minutes',
          started_at=clock_timestamp()-interval '2 minutes' WHERE id=:o"""),{"o":UUID(oid)})
        await db.execute(text("UPDATE qr_channels SET lease_owner=NULL,lease_expires_at=NULL WHERE id=:c"),{"c":c.row["id"]})
    c.bridge.results[oid]={**scope(c),"operation_id":oid,"action":"connect","status":"uncertain"}
    async def stopped(row,command,method,payload=None):
        if command=="device/status":return {**scope(c),"status":"stopped","phone":None,"phone_verified":False}
        return await original(row,command,method,payload)
    monkeypatch.setattr(channels,"_bridge_control",stopped)
    result=(await c.client.get(endpoint)).json()
    assert result["operation"]["status"]=="failed" and result["device"]["capabilities"]["connect"]
    assert len([v for v in c.bridge.calls if v[1]=="device/connect"])==1
