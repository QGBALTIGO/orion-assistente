"""Restart *only* PostgreSQL and Redis instances started by this test.

Run as a non-root user with PostgreSQL binaries and redis-server in PATH,
ORION_DELIVERY_OUTAGE_REPORT pointing to the requested JSON evidence.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time

from fastapi import FastAPI
import httpx
import psycopg
import pytest
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text

from app import database, qr_channels, subscription_devices
from app.catalog_api import support_session_factory
from app.plan_routing import include_plan_router
import test_onboarding_completion_plan_postgres as onboarding_checks
from test_delivery_broker_resilience import delivery_device, send, to_confirmation
from test_subscription_devices_postgres import device_case, new_owner_http, onboarding_db, scope

pytestmark = [pytest.mark.integration, pytest.mark.skipif(not os.getenv("ORION_DELIVERY_OUTAGE_REPORT"),
              reason="Opt-in fault injection on child processes of this test")]
ROOT = Path(__file__).resolve().parents[2]


def spare_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class OwnedProcess:
    def __init__(self, args, ready, log, stop_signal):
        self.args, self.ready, self.log, self.stop_signal = args, ready, log, stop_signal
        self.process = None

    def start(self):
        assert self.process is None
        self.process = subprocess.Popen(self.args, stdout=self.log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 20
        while self.process.poll() is None and time.monotonic() < deadline:
            try:
                if self.ready():
                    return
            except (OSError, psycopg.OperationalError, RedisError):
                pass
            time.sleep(.05)
        raise RuntimeError("Synthetic service did not start: " + Path(self.args[0]).name)

    def stop(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.send_signal(self.stop_signal)
                try:
                    self.process.wait(10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(10)
            self.process = None


@pytest.fixture
def owned_services(tmp_path, monkeypatch):
    bins = {name: shutil.which(name) for name in ("postgres", "initdb", "createdb", "psql", "redis-server")}
    assert all(bins.values()), "Required binaries unavailable: " + ", ".join(k for k,v in bins.items() if not v)
    pg_port, redis_port = spare_port(), spare_port()
    while redis_port == pg_port:
        redis_port = spare_port()
    db_dir = str(tmp_path / "pg")
    log = (tmp_path / "services.log").open("ab")
    password = secrets.token_hex(20)
    password_file = tmp_path / "db-superuser-password"
    password_file.write_text(password+"\n")
    password_file.chmod(0o600)
    bootstrap_env = {**os.environ, "PGPASSWORD":password}
    db_name = "orion_broker_outage_test"
    connection = ["-h", "127.0.0.1", "-p", str(pg_port), "-U", "postgres"]
    for var, role, driver in (("APP_DATABASE_URL", "app_runtime", "asyncpg"),
                              ("SUPPORT_DATABASE_URL", "app_support", "asyncpg"),
                              ("MIGRATION_DATABASE_URL", "app_migrator", "psycopg")):
        monkeypatch.setenv(var, f"postgresql+{driver}://{role}:{password}@127.0.0.1:{pg_port}/{db_name}")
    monkeypatch.setenv("REDIS_URL", f"redis://127.0.0.1:{redis_port}/15")
    monkeypatch.setenv("PANEL_EMAIL_ENABLED", "0")
    probe = Redis(host="127.0.0.1", port=redis_port, socket_connect_timeout=.5)

    def postgres_ready():
        with psycopg.connect(host="127.0.0.1", port=pg_port, user="postgres", dbname="postgres",
                             password=password, connect_timeout=1) as db:
            return db.execute("SELECT 1").fetchone() == (1,)

    pg = OwnedProcess([bins["postgres"], "-D", db_dir, "-h", "127.0.0.1", "-p", str(pg_port),
                       "-c", "unix_socket_directories="], postgres_ready, log, signal.SIGINT)
    cache = OwnedProcess([bins["redis-server"], "--bind", "127.0.0.1", "--port", str(redis_port),
                          "--save", "", "--appendonly", "no", "--dir", str(tmp_path)], probe.ping, log, signal.SIGTERM)
    try:
        subprocess.run([bins["initdb"], "-D", db_dir, "-U", "postgres", "--auth-local=trust",
                        "--auth-host=scram-sha-256", "--pwfile="+str(password_file), "--locale=C.UTF-8"],
                       stdout=log, stderr=log, check=True)
        pg.start()
        cache.start()
        subprocess.run([bins["createdb"], *connection, db_name], env=bootstrap_env, stdout=log, stderr=log, check=True)
        roles = (ROOT / "infra/postgres/init/001-roles.sql").read_text()
        inputs = "\n".join(r"\getenv " + role + "_password PGPASSWORD" for role in ("runtime","support","migrator"))
        subprocess.run([bins["psql"], *connection, "-d", db_name, "-v", "db_name="+db_name],
                       input=inputs+"\n"+roles, text=True, env=bootstrap_env, stdout=log, stderr=log, check=True)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT,
                       stdout=log, stderr=log, check=True)
        database.get_engine.cache_clear()
        support_session_factory.cache_clear()
        yield pg, cache
    finally:
        probe.close()
        cache.stop()
        pg.stop()
        database.get_engine.cache_clear()
        support_session_factory.cache_clear()
        log.close()


@pytest.fixture(autouse=True)
def disposable_environment(owned_services):
    onboarding_checks.disposable_environment.__wrapped__()


async def test_issued_order_survives_actual_pg_and_redis_restart(owned_services, delivery_device):
    c = delivery_device
    pg, cache = owned_services
    phone = "5567900000616"
    await to_confirmation(c, phone)
    cache.stop()
    try:
        assert "11,90" in await send(c, "5567900000617", "quanto custa a água?")
    finally:
        cache.start()
    api = "/internal/qr/channels/" + str(c.row["id"]) + "/device"
    frame = {**scope(c), "event_id":"database-loss-on-confirm", "message_id":"replayed-confirmation",
             "phone":phone, "kind":"text", "text":"confirmo", "occurred_at":datetime.now(timezone.utc).isoformat()}
    headers = c.bridge.headers(c.row, live=True)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=c.app, raise_app_exceptions=False),
                                 base_url="https://test") as client:
        pg.stop()
        try:
            status = (await client.post(api + "/event", json=frame, headers=headers)).status_code
            assert 500 <= status < 600
        finally:
            pg.start()
        replay = await client.post(api + "/event", json=frame, headers=headers)
        assert replay.status_code == 200 and not replay.json()["duplicate"]
        receipt, = replay.json()["effects"]
    # The first API received the confirmation but the peer has no receipt yet.
    # Rebuild all involved API routers and connection factories from scratch.
    pg.stop()
    try:
        await database.get_engine().dispose()
        await support_session_factory().kw["bind"].dispose()
        database.get_engine.cache_clear()
        support_session_factory.cache_clear()
        after_restart = FastAPI()
        include_plan_router(after_restart, qr_channels.router)
        include_plan_router(after_restart, subscription_devices.router)
    finally:
        pg.start()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=after_restart), base_url="https://test") as client:
        queue = await client.get(api + "/effects/pending", headers=headers)
        assert queue.status_code == 200
        identity = receipt["operation_id"]
        assert [e["operation_id"] for e in queue.json()["effects"]].count(identity) == 1
        duplicate = await client.post(api + "/event", json=frame, headers=headers)
        assert duplicate.status_code == 200 and duplicate.json()["duplicate"] and not duplicate.json()["effects"]
        op = {**scope(c), "operation_id":identity}
        grant = (await client.post(api + "/effects/authorize", json=op, headers=headers)).json()
        assert grant["authorized"] and "registrado" in grant["payload"]["text"].lower()
        sent = (await client.post(api + "/effects/finish", json={**op, "state":"accepted",
                                  "provider_id":"simulated-peer-accepted"}, headers=headers)).json()
        assert sent["state"] == "accepted"
    async with c.ctx.migration.connect() as db:
        orders = await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t":c.tenant})
        reservation = await db.scalar(text("""SELECT reserved_quantity FROM commercial_inventory
            WHERE tenant_id=:t AND variant_id=:v"""), {"t":c.tenant, "v":c.water})
        attempts = await db.scalar(text("""SELECT attempts FROM subscription_device_effects
            WHERE tenant_id=:t AND id=:i"""), {"t":c.tenant, "i":identity})
    assert (orders, reservation, attempts) == (1, 1, 1)
    Path(os.environ["ORION_DELIVERY_OUTAGE_REPORT"]).write_text(json.dumps({
        "services":"new child processes on loopback", "redis_stopped_during_catalog_lookup":True,
        "postgres_unavailable_http_status":status, "postgres_restarts":2, "api_routers_recreated":True,
        "duplicate_event_ignored":True, "persisted_orders":orders, "stock_reserved":reservation,
        "confirmed_effect_attempts":attempts, "whatsapp_provider":"simulated"}, indent=2)+"\n")
