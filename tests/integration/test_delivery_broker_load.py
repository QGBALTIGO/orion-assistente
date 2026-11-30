"""Opt-in, loopback-only full broker benchmark, with independent SQL outcomes.

Run with ORION_DELIVERY_LOAD_REPORT=/tmp/delivery-broker.json and the three test
database URLs plus REDIS_URL. No socket to a customer or paid provider is used.
"""

import asyncio
from collections import Counter, defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import secrets
from time import perf_counter, process_time
from types import SimpleNamespace
from uuid import UUID, uuid4

if os.name == "posix":
    import resource
else:
    resource = None

import httpx
import pytest
from redis.asyncio import from_url
from sqlalchemy import text

from app import database
from app.catalog_api import support_session_factory
from app.panel_auth import COOKIE, _hash_cookie
from test_delivery_broker_resilience import prepare_shop
from test_subscription_devices_postgres import (
    device_case, disposable_environment, event, finish, internal, new_owner_http, onboarding_db, permit,
)
from test_onboarding_completion_plan_postgres import completion, path, ready

pytestmark = pytest.mark.integration


@asynccontextmanager
async def second_owner(first):
    """Create an independently authenticated operator on the *same* broker."""
    owner = first.ctx.other
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    cache = from_url(os.environ["REDIS_URL"], decode_responses=True)
    key = _hash_cookie(token)
    async with first.ctx.migration.begin() as db:
        version = await db.scalar(text("""UPDATE panel_accounts SET verified_at=now()
            WHERE id=:owner RETURNING auth_version"""), {"owner": owner})
    await cache.set(key, json.dumps({"role": "member", "auth_version": version,
        "account_id": str(owner), "csrf": csrf}), ex=1800)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=first.app),
                base_url="https://test", cookies={COOKIE: token},
                headers={"origin": "https://test", "x-orion-csrf": csrf}) as client:
            other = SimpleNamespace(ctx=first.ctx, client=client, app=first.app,
                                    private=first.private, bridge=first.bridge)
            state = await ready(other, offering="both")
            response = await client.post(path(state) + "/complete", json=completion(state))
            assert response.status_code == 200, response.text
            other.tenant = UUID(response.json()["tenant_id"])
            other.prefix = f"/api/v1/tenants/{other.tenant}/subscription-whatsapp/devices"
            try:
                yield other, owner
            finally:
                async with first.ctx.migration.begin() as db:
                    for table in ("subscription_device_cooldowns", "subscription_device_effects",
                                  "subscription_device_events", "subscription_device_operations",
                                  "subscription_devices", "subscription_device_audio_usage"):
                        await db.execute(text(f"DELETE FROM {table} WHERE tenant_id=:t"), {"t": other.tenant})
                    await db.execute(text("UPDATE tenants SET whatsapp_channel_id=NULL WHERE id=:t"), {"t": other.tenant})
                    await db.execute(text("DELETE FROM qr_channels WHERE tenant_id=:t"), {"t": other.tenant})
    finally:
        await cache.delete(key)
        await cache.aclose()


def percentiles(seconds):
    if not seconds:
        return {}
    ordered = sorted(value * 1000 for value in seconds)
    return {p: round(ordered[math.ceil(q * len(ordered)) - 1], 2)
            for p, q in (("p50", .50), ("p95", .95), ("p99", .99))}


async def renew_peer_leases(cases, done, renewal_seconds: list[float]):
    while not done.is_set():
        for case in cases:
            channel = case.row["id"]
            lease = case.bridge.connections[str(channel)]
            started = perf_counter()
            response = await case.private.post(f"/internal/qr/channels/{channel}/lease/renew",
                json={"owner": str(case.bridge.owner), "fence": lease["fence"]}, headers=case.bridge.headers(case.row))
            renewal_seconds.append(perf_counter() - started)
            assert response.status_code == 200, response.text
        try:
            await asyncio.wait_for(done.wait(), timeout=5)
        except TimeoutError:
            pass


def process_stat(pid):
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return int(fields[1]), sum(map(int, fields[11:13])), sum(map(int, fields[13:15]))


def local_postgres_usage(backend):
    if os.name != "posix":
        return None
    # An actual remote/container PostgreSQL instance may have no process in
    # this namespace. Never substitute API memory or CPU for missing DB data.
    try:
        leader = process_stat(backend)[0]
        paths = [Path(f"/proc/{pid}") for pid in (backend, leader)]
        if any(p.stat().st_uid != os.geteuid() or (p / "comm").read_text().strip() != "postgres" for p in paths):
            return None
        _, own_ticks, reaped_ticks = process_stat(leader)
        try:
            children = (paths[1] / "task" / str(leader) / "children").read_text().split()
        except FileNotFoundError:
            # Some Linux sandboxes omit CONFIG_PROC_CHILDREN. Inspect parent
            # IDs without reading command lines or unrelated memory contents.
            children = []
            for path in Path("/proc").iterdir():
                if path.name.isdecimal():
                    try:
                        if process_stat(path.name)[0] == leader:
                            children.append(path.name)
                    except (FileNotFoundError, PermissionError):
                        continue
        ticks, total_pss_kib = own_ticks + reaped_ticks, 0
        for pid in [leader, *children]:
            try:
                if pid != leader:
                    ticks += process_stat(pid)[1]
                for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
                    if line.startswith("Pss:"):
                        total_pss_kib += int(line.split()[1])
                        break
            except FileNotFoundError:
                continue
        return ticks / os.sysconf("SC_CLK_TCK"), total_pss_kib / 1024
    except (OSError, ValueError, IndexError):
        return None


async def sample_database(cases, done, peaks, resources):
    async with cases[0].ctx.migration.connect() as conn:
        conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        backend = await conn.scalar(text("SELECT pg_backend_pid()"))
        while True:
            usage = local_postgres_usage(backend)
            if usage is not None:
                cpu, pss = usage
                resources.setdefault("cpu_at_start", cpu)
                resources["cpu_at_end"] = cpu
                resources["peak_sampled_pss_mib"] = max(pss, resources.get("peak_sampled_pss_mib", 0))
            if done.is_set():
                break
            # An unprivileged observer can see granted locks in pg_locks but
            # pg_stat_activity hides wait_event_type for other database roles.
            row = (await conn.execute(text("""WITH peers AS (
                    SELECT pid FROM pg_stat_activity WHERE datname=current_database()
                    AND usename IN ('app_runtime','app_support')
                ) SELECT (SELECT count(*) FROM peers) AS connections,
                    (SELECT count(DISTINCT l.pid) FROM pg_locks l JOIN peers p ON l.pid=p.pid
                     WHERE NOT l.granted) AS lock_waiters,
                    (SELECT count(*) FROM subscription_device_effects
                     WHERE tenant_id IN (:a,:b) AND status IN ('pending','running')) AS queue"""),
                {"a": cases[0].tenant, "b": cases[1].tenant})).mappings().one()
            for key, value in row.items():
                peaks[key] = max(peaks[key], value)
            try:
                await asyncio.wait_for(done.wait(), timeout=.25)
            except TimeoutError:
                pass


def customer_profile(index):
    return (index // 2 + index % 2) % 9


async def client_conversation(case, index, clients, gate, timing, counters, outcomes, faults, deferred):
    # The same phone appears in two distinct businesses. Each run has new phones
    # and names, so neither identity nor a completed cart can leak across rounds.
    phone = f"55679{clients * 1000 + index // 2:08d}"
    profile = customer_profile(index)
    title = "Cliente " + "".join(chr(97 + int(ch)) for ch in str(clients * 1000 + index))
    water_quantity = 1 + index % 3
    sequence = 0
    await gate.wait()
    await asyncio.sleep((index % 7) * .001)
    start = perf_counter()

    async def step(phrase, *, admit_only=False, **extra):
        nonlocal sequence
        sequence += 1
        identity = f"m-{clients}-{index}-{sequence}"
        mark = perf_counter()
        payload = dict(phone=phone, message_id=identity, event_id=identity, text=phrase, **extra)
        result = await event(case, **payload)
        timing["admission"].append(perf_counter() - mark)
        counters["inbound_requests"] += 1
        assert not result["duplicate"], (profile, sequence, result)
        if admit_only:
            return result, payload
        assert len(result["effects"]) == 1, (profile, sequence, result)
        effect = result["effects"][0]
        approved = await permit(case, effect)
        assert approved["authorized"] and approved["payload"]["phone"] == phone
        timing["ready_to_send"].append(perf_counter() - mark)
        if sequence == 1:
            timing["first_reply"].append(perf_counter() - start)
        ack = await finish(case, effect, "accepted", provider_id=uuid4().hex)
        assert ack["state"] == "accepted"
        counters["simulated_peer_acks"] += 1
        timing["admission_through_ack"].append(perf_counter() - mark)
        return approved["payload"]["text"], payload

    async def duplicate(payload):
        answer = await event(case, **payload)
        counters["inbound_requests"] += 1
        assert answer["duplicate"] and not answer["effects"]
        faults["duplicate_event"] += 1

    if profile == 0:
        answer, frame = await step("Quanto custa a água mineral de 20 litros?")
        assert f"{case.price // 100},{case.price % 100:02d}" in answer
        await duplicate(frame)
    elif profile == 1:
        await step("Quero duas águas para retirar")
        answer, frame = await step("desistir")
        assert any(word in answer.casefold() for word in ("cancel", "descartei"))
        await duplicate(frame)
    elif profile in {2, 3, 4}:
        ice = profile == 4
        phrase = f"Quero {water_quantity} águas de 20 litros" + (" e um gelo" if ice else "") + " para retirar"
        await step(phrase)
        await step(title)
        method = "pix" if index % 2 else "dinheiro sem troco"
        summary, frame = await step(method)
        assert "Para confirmar," in summary, (profile, summary)
        await duplicate(frame)
        answer, confirmed = await step("confirmo")
        if "limite de pedidos em andamento" in answer and "rever resumo" in answer:
            deferred[case.tenant] += 1
        else:
            assert "registrado" in answer.lower(), answer
            outcomes[(case.tenant, "+" + phone)] = (
                title, case.price * water_quantity + (case.ice_price if ice else 0),
                water_quantity, int(ice))
        await duplicate(confirmed)
    elif profile == 5:
        await step("atendente")
        silent, frame = await step("oi", admit_only=True)
        assert not silent["effects"]
        await duplicate(frame)
        await step("retomar atendimento")
        faults["paused_contact_not_sent"] += 1
    elif profile == 6:
        at = datetime.now(timezone.utc).replace(microsecond=0)
        await step("Quero uma água para retirar", occurred_at=at.isoformat(), ingress_order=30)
        frame = dict(phone=phone, message_id=f"late-{clients}-{index}", text="cancelar",
                     occurred_at=at.isoformat(), ingress_order=29, event_id=f"old-{clients}-{index}")
        dropped = await event(case, **frame)
        counters["inbound_requests"] += 1
        assert dropped.get("ignored") == "out_of_order" and not dropped["effects"]
        await duplicate(frame)
        answer, _ = await step(title)
        assert "pagar" in answer.lower()
        faults["out_of_order"] += 1
    elif profile == 7:
        mark = perf_counter()
        result, frame = await step("catálogo", admit_only=True)
        effect, = result["effects"]
        granted = await permit(case, effect)
        assert granted["authorized"] and granted["payload"]["phone"] == phone
        timing["ready_to_send"].append(perf_counter() - mark)
        timing["first_reply"].append(perf_counter() - start)
        await finish(case, effect, "uncertain", error_code="synthetic_lost_ack")
        assert not (await permit(case, effect))["authorized"]
        assert (await finish(case, effect, "accepted", reconcile=True, provider_id=uuid4().hex))["state"] == "accepted"
        timing["admission_through_ack"].append(perf_counter() - mark)
        counters["simulated_peer_acks"] += 1
        await duplicate(frame)
        faults["lost_ack_reconciled"] += 1
    else:
        answer, frame = await step("Quero gás P13")
        assert "botij" in answer.lower()
        await duplicate(frame)
    timing["conversation"].append(perf_counter() - start)
    counters["completed_conversations"] += 1


async def verify_round_capacity(cases, expected, previous, attempts, deferred):
    committed = Counter(tenant for tenant, _ in expected)
    for case in cases:
        async with case.ctx.migration.connect() as conn:
            # A full shop may decline a purchase. Derive the required number
            # of admissions from its persisted limit and the scripted demand.
            limit = await conn.scalar(text("""SELECT (settings->>'max_open_orders')::integer
                FROM delivery_storefronts WHERE tenant_id=:t"""), {"t": case.tenant})
        admitted = min(attempts[case.tenant], max(0, limit - previous[case.tenant]))
        assert committed[case.tenant] == previous[case.tenant] + admitted
        assert deferred[case.tenant] == attempts[case.tenant] - admitted


async def verify_orders(cases, expected):
    for case in cases:
        want = {phone: values for (tenant, phone), values in expected.items() if tenant == case.tenant}
        async with case.ctx.migration.connect() as conn:
            rows = (await conn.execute(text("""SELECT q.contact_e164,q.customer_name,q.total_cents,
                    o.payment_status,o.status,d.intake_channel,cu.whatsapp_e164
                FROM commercial_orders o
                JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
                JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
                JOIN customers cu ON (cu.tenant_id,cu.id)=(d.tenant_id,d.customer_id)
                WHERE o.tenant_id=:t"""), {"t": case.tenant})).all()
            assert len(rows) == len(want)
            for phone, name, cents, payment, status, channel, crm_phone in rows:
                assert (name, cents) == want[phone][:2]
                assert (payment, status, channel, crm_phone) == ("not_verified", "confirmed", "whatsapp", phone)
            inventory = (await conn.execute(text("""SELECT v.sku,i.quantity_on_hand,i.reserved_quantity
                FROM commercial_inventory i JOIN commercial_variants v ON
                (v.tenant_id,v.id)=(i.tenant_id,i.variant_id) WHERE i.tenant_id=:t"""),
                {"t": case.tenant})).all()
            assert dict((sku, (stock, reserved)) for sku, stock, reserved in inventory) == {
                "agua20": (2000, sum(val[2] for val in want.values())),
                "gelo": (2000, sum(val[3] for val in want.values()))}


async def run_round(cases, clients, orders, cache):
    done, gate = asyncio.Event(), asyncio.Event()
    timing, counters, faults, peaks = defaultdict(list), Counter(), Counter(), Counter()
    baseline = len(orders)
    previous = Counter(tenant for tenant, _ in orders)
    attempts = Counter(cases[i % 2].tenant for i in range(clients) if customer_profile(i) in {2, 3, 4})
    deferred = Counter()
    postgres_resources = {}
    monitor = asyncio.create_task(sample_database(cases, done, peaks, postgres_resources))
    peers = asyncio.create_task(renew_peer_leases(cases, done, timing["lease_renewal"]))
    redis_before = await cache.info()
    cpu_start, clock = process_time(), perf_counter()
    tasks = [asyncio.create_task(client_conversation(cases[i % 2], i, clients,
                              gate, timing, counters, orders, faults, deferred)) for i in range(clients)]
    gate.set()
    try:
        results = await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        done.set()
        await asyncio.gather(monitor, peers)
    elapsed, cpu = perf_counter() - clock, process_time() - cpu_start
    cpu_count = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    error_types = Counter(type(item).__name__ for item in results if isinstance(item, BaseException))
    errors = [str(item)[:350] for item in results if isinstance(item, BaseException)][:3]
    db_ok = True
    try:
        await verify_round_capacity(cases, orders, previous, attempts, deferred)
        await verify_orders(cases, orders)
    except AssertionError as exc:
        db_ok = False
        errors.append("independent SQL verifier: " + str(exc)[:250])
    redis_after = await cache.info()
    pg_use = {"available": bool(postgres_resources)}
    if postgres_resources:
        pg_use.update(cpu_seconds=round(postgres_resources["cpu_at_end"] - postgres_resources["cpu_at_start"], 3),
                      peak_sampled_pss_mib=round(postgres_resources["peak_sampled_pss_mib"], 2))
    redis_cpu = sum(redis_after[k] - redis_before[k] for k in ("used_cpu_sys", "used_cpu_user"))
    return {"clients": clients, "orders_committed": len(orders)-baseline, "checkout_attempts": sum(attempts.values()),
            "capacity_deferred": sum(deferred.values()), "simulation": dict(counters),
            "fault_outcomes": dict(faults), "seconds": round(elapsed, 3),
            "attempted_inbound_per_s": round(counters["inbound_requests"] / elapsed, 2),
            "latency_ms": {k: percentiles(v) for k,v in timing.items()},
            "latency_observation_counts": {k:len(v) for k,v in timing.items()},
            "app_cpu_s": round(cpu, 3),
            "app_rss_high_water_mib": (round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024, 2)
                                       if resource is not None else None),
            "visible_cpu_count": cpu_count, "postgres_peak_sampled": dict(peaks),
            "postgres_processes": pg_use,
            "redis": {"cpu_seconds": round(redis_cpu, 4), "memory_after_mib": round(redis_after["used_memory"]/2**20, 2)},
            "redis_commands_during_round_including_probe": redis_after["total_commands_processed"]-redis_before["total_commands_processed"],
            "error_types": dict(error_types), "error_samples": errors, "independent_database_assertions": db_ok}


@pytest.mark.skipif(not os.getenv("ORION_DELIVERY_LOAD_REPORT"), reason="Set ORION_DELIVERY_LOAD_REPORT on disposable local services")
async def test_delivery_broker_load(device_case, monkeypatch):
    output = os.environ["ORION_DELIVERY_LOAD_REPORT"]
    report = {"suite":"delivery_http_broker", "outbound_provider":"in-process acknowledgement",
              "transport":"FastAPI ASGI", "commercial_data":"disposable PostgreSQL",
              "metric_window":"wall time from ingress request through optional simulated provider receipt",
              "redis":"local session/cache; Delivery state and effects use PostgreSQL", "rounds":[]}
    first = device_case
    monkeypatch.setenv("PUBLIC_SITE_SIGNING_KEY", uuid4().hex + uuid4().hex)
    sizes = [int(value) for value in os.getenv("ORION_DELIVERY_LOAD_CLIENTS","1,5,20,50,100").split(",")]
    assert all(1 <= n <= 1000 for n in sizes) and len(set(sizes)) == len(sizes)
    cache = from_url(os.environ["REDIS_URL"], decode_responses=True)
    # Pytest normally uses SQLAlchemy NullPool. The benchmark exercises the
    # bounded pools configured for an actual API process and releases them.
    with monkeypatch.context() as patch:
        patch.delenv("PYTEST_CURRENT_TEST", raising=False)
        database.get_engine.cache_clear()
        support_session_factory.cache_clear()
        runtime_engine = database.get_engine()
        support_engine = support_session_factory().kw["bind"]
    report["runtime_pool"] = {"size":runtime_engine.pool.size(), "max_overflow":int(os.getenv("ORION_DB_MAX_OVERFLOW",10))}
    try:
        async with second_owner(first) as (other, owner):
            monkeypatch.setenv("ORION_DELIVERY_PREVIEW_TENANTS", f"{first.tenant},{other.tenant}")
            await prepare_shop(first, first.ctx.actor.account_id)
            await prepare_shop(other, owner, index=1)
            first.ice_price, other.ice_price = 550, 650
            wants = {}
            for size in sizes:
                result = await run_round((first, other), size, wants, cache)
                report["rounds"].append(result)
                Path(output).write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
                assert not result["error_types"] and result["independent_database_assertions"], result
                assert result["simulation"]["completed_conversations"] == size
    finally:
        await cache.aclose()
        await runtime_engine.dispose()
        await support_engine.dispose()
        database.get_engine.cache_clear()
        support_session_factory.cache_clear()
