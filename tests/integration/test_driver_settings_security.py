"""The actual password endpoint with Redis cookies, CSRF, PG and Argon2."""
import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from app import account_auth,panel_auth
from tests.integration.test_panel_session_pool_redis import session_case,onboarding_db

pytestmark=pytest.mark.integration

@pytest.mark.asyncio
async def test_driver_password_requires_csrf_and_revokes_two_real_sessions(session_case,onboarding_db,monkeypatch):
    store,_,put=session_case
    ctx=onboarding_db
    old="Senha#Sintética123"
    new="Nova#SenhaSintética456"
    monkeypatch.setattr(account_auth,"mail_ready",lambda:False)
    async with ctx.migration.begin() as db:
        version=(await db.execute(text("UPDATE panel_accounts SET password_hash=:h WHERE id=:a RETURNING auth_version"),{"h":account_auth._hasher.hash(old),"a":ctx.actor.account_id})).scalar_one()
    # Throttle uses its own short-lived Redis connections, isolated to database 15.
    app=FastAPI()
    app.state.panel_session_redis=store
    app.include_router(panel_auth.router)
    app.include_router(account_auth.router)
    claims={"role":"member","account_id":str(ctx.actor.account_id),"auth_version":version,"csrf":"synthetic-password-csrf"}
    headers,_=await put(claims)
    second,_=await put({**claims,"csrf":"second-synthetic-csrf"})
    body={"current_password":old,"new_password":new,"confirm_password":new}
    valid={**headers,"x-orion-csrf":claims["csrf"],"origin":"https://test"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="https://test") as c:
        assert (await c.post("/auth/account/password",json=body)).status_code==401
        assert (await c.post("/auth/account/password",json=body,headers=headers)).status_code==403
        assert (await c.post("/auth/account/password",json=body,headers={**valid,"origin":"https://untrusted.test"})).status_code==403
        assert (await c.post("/auth/account/password",json={**body,"current_password":"Incorrect123"},headers=valid)).status_code==403
        assert (await c.get("/auth/me",headers=headers)).status_code==200
        assert (await c.get("/auth/me",headers=second)).status_code==200
        changed=await c.post("/auth/account/password",json=body,headers=valid)
        assert changed.status_code==200,changed.text
        assert changed.json()["requires_login"] is True
        assert (await c.get("/auth/me",headers=headers)).status_code==401
        assert (await c.get("/auth/me",headers=second)).status_code==401
        assert (await c.post("/auth/account/password",json=body,headers=valid)).status_code==401
        assert await account_auth.authenticate_account(f"onboarding-{ctx.actor.account_id}@example.test",new)
        assert not await account_auth.authenticate_account(f"onboarding-{ctx.actor.account_id}@example.test",old)
