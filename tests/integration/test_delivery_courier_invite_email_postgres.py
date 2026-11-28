"""Real PostgreSQL with synthetic recipients and mocked provider: never send real mail."""
import json
from uuid import uuid4, UUID

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import email_outbox as outbox, email_transport as transport
from app.catalog_api import Actor, support_session_factory
from app.database import tenant_transaction
from test_delivery_catalog_postgres import business, client, complete_delivery_setup
from test_onboarding_postgres import onboarding_db  # noqa: F401

pytestmark=pytest.mark.integration


async def test_courier_invite_is_atomic_deduped_scoped_and_revocation_safe(onboarding_db,monkeypatch):
    for key,value in {
        "PANEL_PUBLIC_URL":"https://orion.example.test",
        "PANEL_EMAIL_ENABLED":"1","PANEL_EMAIL_LIVE_SEND":"1","PANEL_EMAIL_TRANSPORT":"resend_https",
        "PANEL_SMTP_FROM":"Orion <acesso@orion.example.test>","PANEL_SMTP_PASSWORD":"synthetic-only-key",
        "PANEL_OTP_SECRET":"synthetic-invitation-secret-at-least-32-characters",
        "PANEL_EMAIL_FERNET_KEY":Fernet.generate_key().decode(),"PANEL_TEST_MODE":"0"
    }.items():
        monkeypatch.setenv(key,value)
    sent=[]
    async def provider(payload,key):
        sent.append((payload,key))
        return "synthetic-accepted"
    async def quota(*args):
        return True
    monkeypatch.setattr(transport,"send_message",provider)
    monkeypatch.setattr(outbox,"_send_quota",quota)
    ctx=onboarding_db
    tenant,owner=await business(ctx,monkeypatch,name="Distribuidora de teste")
    await complete_delivery_setup(ctx,tenant)
    root=f"/api/v1/tenants/{tenant}/delivery/logistics/couriers"
    async def messages():
        async with ctx.migration.connect() as db:
            return [dict(r) for r in (await db.execute(text("SELECT * FROM panel_email_outbox WHERE tenant_id=:t AND kind='courier_invite' ORDER BY courier_revision"),{"t":tenant})).mappings().all()]
    try:
        async with client(owner) as admin, client(Actor("member",account_id=ctx.other)) as foreign:
            # No email: plain registration creates no notification.
            manual=await admin.post(root,json={"name":"Sem e-mail","active":True,"idempotency_key":uuid4().hex})
            assert manual.status_code==201,manual.text
            assert not await messages()
            payload={"name":"Pessoa de teste","phone":"67999990001","active":True,
                     "email":"courier-"+uuid4().hex+"@example.test","idempotency_key":uuid4().hex}
            assert (await foreign.post(root+"/enroll",json=payload)).status_code==403
            created=await admin.post(root+"/enroll",json=payload)
            assert created.status_code==201,created.text
            record=created.json()
            assert record["email_delivery"]["status"]=="queued"
            assert (await admin.post(root+"/enroll",json=payload)).json()==record
            rows=await messages()
            assert len(rows)==1
            row=rows[0]
            assert row["status"]=="pending" and row["courier_id"]==UUID(record["id"])
            assert payload["email"] not in row["payload_enc"] and row["courier_revision"]==1
            frozen=json.loads(transport.cipher().decrypt(row["payload_enc"].encode()))
            assert frozen["to"]==[payload["email"]]
            assert f"/entregador/{tenant}/?primeiro-acesso=1" in frozen["text"]
            assert "Distribuidora de teste" in frozen["html"]
            grant=root+"/"+record["id"]+"/portal"
            assert (await admin.get(grant)).json()["email_delivery"]["status"]=="queued"
            assert not sent
            assert await outbox.process_email_outbox({"redis":None},str(row["id"]))=="accepted"
            assert len(sent)==1 and sent[0][0]==frozen
            assert (await admin.get(grant)).json()["email_delivery"]["status"]=="accepted"
            assert await outbox.process_email_outbox({"redis":None},str(row["id"]))=="not_pending"
            same=await admin.put(grant,json={"email":payload["email"],"expected_revision":1})
            assert same.status_code==200 and same.json()["revision"]==1
            assert len(await messages())==1
            new_email="new-"+uuid4().hex+"@example.test"
            changed=await admin.put(grant,json={"email":new_email,"expected_revision":1})
            assert changed.status_code==200 and changed.json()["email_delivery"]["status"]=="queued"
            rows=await messages()
            assert len(rows)==2 and rows[1]["courier_revision"]==2
            assert (await admin.put(grant,json={"email":None,"expected_revision":2})).status_code==200
            assert await outbox.process_email_outbox({"redis":None},str(rows[1]["id"]))=="suppressed"
            assert len(sent)==1
            assert (await messages())[1]["payload_enc"] is None
            # Runtime cannot read the private outbox or call the support-only source function.
            for sql,args in [("SELECT * FROM panel_email_outbox",{}),
                ("SELECT public.current_delivery_courier_invite(:id)",{"id":row["id"]}),
                ("SELECT public.delivery_courier_invite_status(:t,:c,1)",{"t":ctx.a,"c":UUID(record["id"])})]:
                with pytest.raises(DBAPIError):
                    async with ctx.runtime() as db:
                        async with tenant_transaction(db,tenant):
                            await db.execute(text(sql),args)
            async with support_session_factory()() as db:
                with pytest.raises(DBAPIError):
                    async with db.begin():
                        await db.execute(text("SELECT public.delivery_courier_invite_status(:t,:c,1)"),{"t":tenant,"c":UUID(record["id"])})
    finally:
        async with ctx.migration.begin() as db:
            await db.execute(text("DELETE FROM panel_email_outbox WHERE tenant_id=:t AND kind='courier_invite'"),{"t":tenant})
