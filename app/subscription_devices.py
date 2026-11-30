"""Owner-only subscription devices, fenced controls and a durable effect broker.

The browser receives no channel credential. Every effect is derived from an
authenticated event and current settings, and is reauthorized immediately before
transport. This module does not enable the legacy assistant or its inbox.
"""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import hashlib
import json
import logging
import math
import os
import re
from uuid import UUID, uuid4
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.encoders import jsonable_encoder
from sqlalchemy import text

from app.catalog_api import Actor, authenticate, support_session_factory
from app.database import engine_pool_options
from app import qr_channels as channels
from app.plan_permissions import plan_state
from app.qr_legacy import is_alias
from app.subscription_device_schemas import (CreateDevice, DeviceAction, DeviceEvent,
    DevicePair, DeviceSettings, UpdateSettings, EffectRequest, EffectFinish,
    ControlRequest, ControlFinish)
from app.subscription_device_rules import business_state, effects_for_event, transcription_parts
from app.workspace_policy import AFFILIATE_WORKSPACE, SUBSCRIPTION_WORKSPACE
from app import delivery_whatsapp, delivery_inbound_media


BASE = "/api/v1/tenants/{tenant_id}/subscription-whatsapp/devices"
INTERNAL = "/internal/qr/channels/{channel_id}/device"
router = APIRouter(tags=["Dispositivos de assinaturas"], dependencies=[Depends(channels.enabled)])
DELIVERY_CONNECTION_PROFILE = "delivery_connection"
CONNECTION_ONLY_PROFILES = frozenset({AFFILIATE_WORKSPACE, DELIVERY_CONNECTION_PROFILE})
TERMINAL = {"succeeded", "failed"}
LIVE_CONTROL = {"pending", "running", "uncertain"}
logger = logging.getLogger(__name__)
# Only the initial, idempotent connection can be reconciled from live status.
# No logout, relink, send, remove or settings command is ever replayed here.
DELIVERY_CONNECT_LIVE = {"connecting", "starting", "reconnecting", "qr_ready", "qr_delayed", "qr_expired", "pair_expired", "pairing", "connected"}
DELIVERY_CONNECT_SETTLED = {"stopped", "disconnected", "disabled", "logged_out", "needs_attention", "error"}
# Keep the combined proof read below the browser read deadline.
DELIVERY_EVIDENCE_TIMEOUT = 10.0
ERROR_MESSAGES = {
    "DEVICE_CONFLICT": "O dispositivo mudou. Atualize antes de continuar.",
    "DEVICE_NOT_FOUND": "Dispositivo não encontrado.",
    "DEVICE_LIMIT_REACHED": "Esta conta permite um dispositivo ativo.",
    "DEVICE_CAPABILITY_UNAVAILABLE": "Este recurso está indisponível no momento.",
    "DEVICE_BRIDGE_UNAVAILABLE": "Não foi possível consultar a conexão agora.",
    "WORKSPACE_FEATURE_UNAVAILABLE": "Este tipo de negócio não pode gerenciar a conexão.",
}


def fail(code, status=409):
    return HTTPException(status, {"code": code, "message": ERROR_MESSAGES.get(code, "Operação indisponível."),
                                  **({"refresh": True} if code == "DEVICE_CONFLICT" else {})})


def _json(value):
    return json.dumps(jsonable_encoder(value), ensure_ascii=False, separators=(",", ":"))


def _budget(name):
    try:
        return max(0, min(1000000000, int(os.getenv(name, "0"))))
    except (ValueError, TypeError):
        return 0


def audio_capable():
    from app.subscription_device_audio import audio_available
    return (audio_available() and _budget("SUBSCRIPTION_DEVICE_ASR_DAILY_SECONDS") > 0
            and _budget("SUBSCRIPTION_DEVICE_ASR_GLOBAL_DAILY_SECONDS") > 0)


def settings_capabilities():
    return {"manage": True, "transcription": audio_capable(), "transcription_max_minutes": 30,
            "proxy": True, "webhook": True}


async def _workspace(db, tenant_id, *, subscription_only=False):
    state = await plan_state(db, tenant_id, lock="shared")
    # No admin/support bypass: the module is scoped to this tenant's persisted
    # niche even when called by an administrator in a maintenance session.
    profile = state.get("workspace_profile")
    delivery = state.get("delivery_catalog_preview") is True
    allowed = profile == SUBSCRIPTION_WORKSPACE or not subscription_only and (profile == AFFILIATE_WORKSPACE or delivery)
    if not allowed or not state.get("permissions", {}).get("devices.manage"):
        raise fail("WORKSPACE_FEATURE_UNAVAILABLE", 403)
    db.info["orion_device_profile"] = DELIVERY_CONNECTION_PROFILE if delivery else profile
    return state


@asynccontextmanager
async def _owner_transaction(tenant_id, actor, *, subscription_only=False):
    async with support_session_factory()() as db:
        async with db.begin():
            await _workspace(db, tenant_id, subscription_only=subscription_only)
            if db.info["orion_device_profile"] == DELIVERY_CONNECTION_PROFILE and (actor.role != "member" or actor.maintenance):
                raise fail("WORKSPACE_FEATURE_UNAVAILABLE", 403)
            await channels._owner(db, tenant_id, actor)
            tenant = (await db.execute(text("SELECT status FROM tenants WHERE id=:t FOR UPDATE"),
                                       {"t": tenant_id})).scalar_one_or_none()
            if tenant != "active":
                raise fail("WORKSPACE_FEATURE_UNAVAILABLE", 403)
            yield db


async def _device(db, tenant_id, device_id, *, actor=None, revision=None, removed=False):
    row = (await db.execute(text("""SELECT * FROM subscription_devices
        WHERE tenant_id=:t AND id=:d AND (:removed OR removed_at IS NULL) FOR UPDATE"""),
        {"t": tenant_id, "d": device_id, "removed": removed})).mappings().one_or_none()
    if not row or actor is not None and row["owner_account_id"] != actor.account_id:
        raise fail("DEVICE_NOT_FOUND", 404)
    if revision is not None and row["revision"] != revision:
        raise fail("DEVICE_CONFLICT")
    transport = await channels._require_canonical(db, tenant_id, row["channel_id"])
    if (transport["owner_account_id"] != row["owner_account_id"]
            or is_alias(tenant_id, transport["id"]) or transport["assistant_enabled"]):
        raise fail("DEVICE_CONFLICT")
    return dict(row), dict(transport)


def public_settings(row):
    settings = json.loads(_json(row["settings"]))
    settings.pop("delivery_assistant_enabled", None)
    settings["proxy"]["password_configured"] = bool(row["proxy_secret_encrypted"])
    return settings


def settings_response(row):
    return {"revision": row["revision"], "settings": public_settings(row),
            "capabilities": settings_capabilities(), "applied_revision": row["applied_revision"],
            "restart_required": row["restart_required"]}


async def _metrics(db, row):
    zone = ZoneInfo(row["settings"]["timezone"])
    today = datetime.now(timezone.utc).astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    stats = (await db.execute(text("""SELECT count(*) AS total,
        count(*) FILTER(WHERE occurred_at>=:today) AS today,
        count(*) FILTER(WHERE occurred_at>=:week) AS last_7_days,
        count(*) FILTER(WHERE occurred_at>=:month) AS last_30_days
        FROM subscription_device_events WHERE tenant_id=:t AND device_id=:d
          AND kind IN ('text','audio','outbound')"""),
        {"t": row["tenant_id"], "d": row["id"], "today": today,
         "week": today-timedelta(days=6), "month": today-timedelta(days=29)})).mappings().one()
    return {"available": True, "scope": "orion_events", "tracking_since": row["created_at"],
            "timezone": row["settings"]["timezone"], **dict(stats)}


def _safe_connection_health(value):
    """Keep diagnostic identifiers and arbitrary provider errors off the panel."""
    if not isinstance(value, dict):
        return None
    states = {"starting", "connecting", "connected", "degraded", "reconnecting", "needs_attention", "stopped"}
    actions = {"reauthenticate", "inspect_provider_restriction", "inspect_client_compatibility",
               "inspect_session_ownership", "inspect_session_state", "retry_connection",
               "inspect_ingress_storage", "review_incoming_messages", "wait_ingress_recovery",
               "inspect_outbound_preparation"}
    reasons = {"logged_out", "forbidden", "multidevice_mismatch", "connection_replaced", "bad_session",
               "reconnect_exhausted", "restart_required", "network_timeout", "connection_closed",
               "provider_unavailable", "transport_interrupted", "socket_not_open", "event_loop_delayed",
               "transport_unresponsive", "session_recovery", "session_recovery_exhausted", "sync_stalled",
               "ingress_storage_unavailable", "ingress_review_required", "ingress_pending", "auth_state_unavailable",
               "outbound_preparation_failed"}
    if not isinstance(value.get("state"), str) or value["state"] not in states:
        return None
    action, reason = value.get("action"), value.get("reason")
    result = {"state": value["state"], "transport_observed": value.get("transport_observed") is True,
              "reason": reason if isinstance(reason, str) and reason in reasons else None,
              "action": action if isinstance(action, str) and action in actions else None}
    for key in ("last_activity_at", "connected_at", "interrupted_at", "recovered_at", "reconnect_at", "ingress_oldest_at",
                "outbound_preparation_at"):
        result[key] = None
        raw = value.get(key)
        try:
            if type(raw) in {int, float} and 0 < raw <= 253402300799000:
                result[key] = datetime.fromtimestamp(raw / 1000, timezone.utc).isoformat()
            elif isinstance(raw, str) and len(raw) <= 40:
                parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                if parsed.tzinfo and parsed.year >= 1970:
                    result[key] = parsed.astimezone(timezone.utc).isoformat()
        except (ValueError, TypeError, OverflowError, OSError):
            pass
    code, attempts = value.get("disconnect_code"), value.get("reconnect_attempts")
    result["disconnect_code"] = code if type(code) is int and 100 <= code <= 999 else None
    result["reconnect_attempts"] = attempts if type(attempts) is int and 0 <= attempts <= 1000 else 0
    for key in ("ingress_pending", "ingress_blocked", "ingress_scope_superseded"):
        raw = value.get(key)
        result[key] = raw if type(raw) is int and 0 <= raw <= 20000 else 0
    result["ingress_storage_unavailable"] = value.get("ingress_storage_unavailable") is True
    stage = value.get("outbound_preparation_stage")
    if isinstance(stage, str) and stage in {"recipient_lookup", "recipient_proof", "presence", "pacing", "message_generation"}:
        result["outbound_preparation_stage"] = stage
    raw = value.get("outbound_preparation_failures")
    result["outbound_preparation_failures"] = raw if type(raw) is int and 0 <= raw <= 2 else 0
    result["outbound_preparation_degraded"] = value.get("outbound_preparation_degraded") is True
    return result


def _safe_runtime(data):
    data = data if isinstance(data, dict) else {}
    status = data.get("status")
    valid = {"disabled", "stopped", "starting", "connecting", "reconnecting", "qr_ready", "qr_delayed", "qr_expired",
             "pairing", "pair_expired", "pair_failed", "connected", "disconnected", "logged_out", "error", "unavailable",
             "degraded", "needs_attention"}
    result = {"status": "qr_ready" if status == "qr" else status if isinstance(status, str) and status in valid else "disconnected"}
    # Preserve provider socket state separately from business readiness.
    # A verified socket may be open while the admission queue needs review.
    result["transport_connected"] = data.get("transport_connected") is True or (
        "transport_connected" not in data and status == "connected")
    health = _safe_connection_health(data.get("connection_health"))
    if health:
        result["connection_health"] = health
        # A socket's last 'open' event cannot override a newer loss of readiness.
        if result["status"] == "connected" and health["state"] in {"degraded", "reconnecting", "needs_attention", "stopped"}:
            result["status"] = "disconnected" if health["state"] == "stopped" else health["state"]
    phone = data.get("phone")
    result["phone"] = phone if isinstance(phone, str) and re.fullmatch(r"[1-9][0-9]{7,14}", phone) else None
    result["phone_verified"] = bool(result["phone"] and data.get("phone_verified") is True)
    if not result["phone_verified"]:
        result["phone"] = None
        result["transport_connected"] = False
    profile = data.get("profile") if isinstance(data.get("profile"), dict) else {}
    name = profile.get("name")
    avatar = profile.get("avatar_url")
    try:
        url = urlsplit(avatar) if isinstance(avatar, str) and len(avatar) <= 2048 else None
        hostname = (url.hostname or "").lower() if url else ""
        safe_avatar = bool(url and url.scheme == "https" and not url.username and not url.password
            and not url.port and not url.fragment and any(hostname == suffix or hostname.endswith("." + suffix)
                for suffix in ("whatsapp.net", "whatsapp.com", "fbcdn.net")))
    except ValueError:
        safe_avatar = False
    result["profile"] = {"name": name[:100] if isinstance(name, str) else None,
        "avatar_url": avatar if safe_avatar else None,
        "updated_at": None}
    for key in ("connected_at", "last_seen_at"):
        try:
            value = datetime.fromisoformat(str(data.get(key)).replace("Z", "+00:00"))
            result[key] = value.isoformat() if value.tzinfo else None
        except (ValueError, TypeError):
            result[key] = None
    revision = data.get("applied_revision", data.get("settings_revision"))
    if type(revision) is int and revision > 0:
        result["applied_revision"] = revision
    return result


def _stale_delivery_removal(row, operation, now):
    # A user may explicitly abandon an old, uncertain removal to reconnect.
    # Age alone is never sufficient: the write path also requires the exact
    # durable bridge receipt and an expired lease under the owner lock.
    return bool(operation and row["removed_at"] is None and row["status"] == "removing"
                and operation["action"] == "remove" and operation["status"] == "uncertain"
                and operation["generation"] == row["generation"]
                and operation["settings_revision"] == row["revision"]
                and operation["started_at"] is not None
                and operation["started_at"] < now-timedelta(minutes=5))


async def device_dto(db, row):
    affiliate = db.info.get("orion_device_profile") in CONNECTION_ONLY_PROFILES
    delivery = db.info.get("orion_device_profile") == DELIVERY_CONNECTION_PROFILE
    runtime = _safe_runtime(row["runtime"])
    status = row["status"]
    recent = row["runtime_at"] and row["runtime_at"] > datetime.now(timezone.utc)-timedelta(seconds=90)
    if status not in {"disabled", "removing", "removed"}:
        status = runtime["status"] if recent else "unavailable"
        if (delivery and row["status"] == "connecting"
                and (not row["runtime_at"] or row["updated_at"] > row["runtime_at"])
                and status not in DELIVERY_CONNECT_LIVE):
            # The command can be newer than the last passive status read.
            status = "connecting"
    health = runtime.get("connection_health")
    if status == "unavailable":
        # Saved transport timestamps remain historical; never advertise a
        # successful recovery from a process that has stopped reporting.
        health = {**(health or {}), "state": "degraded", "action": "retry_connection", "stale": True}
    outbound_degraded = (status == "degraded" and health and
                         health.get("reason") == "outbound_preparation_failed")
    linked = bool(delivery and recent and runtime.get("transport_connected") and runtime["phone_verified"]
                  and status in {"connected", "degraded", "needs_attention"}
                  and not (health and health.get("action") in {"reauthenticate","inspect_session_ownership","inspect_provider_restriction","inspect_client_compatibility","inspect_session_state"}))
    current = status == "connected" or linked or bool(outbound_degraded and runtime["phone_verified"])
    idle = status not in {"removing", "removed"}
    pending = (await db.execute(text("""SELECT * FROM subscription_device_operations
        WHERE tenant_id=:t AND device_id=:d AND status IN ('pending','running','uncertain')"""),
        {"t": row["tenant_id"], "d": row["id"]})).mappings().one_or_none()
    recover_connect = False
    if pending:
        idle = False
        status = "removing" if pending["action"] == "remove" else "pairing" if pending["action"] == "pair" else "connecting"
        if delivery and _stale_delivery_removal(row, pending, datetime.now(timezone.utc)):
            recover_connect = bool(await db.scalar(text("""SELECT NOT (
                lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL
                AND lease_expires_at>clock_timestamp()) FROM qr_channels
                WHERE tenant_id=:t AND id=:c"""), {"t":row["tenant_id"],"c":row["channel_id"]}))
    return {"id": row["id"], "name": row["name"], "revision": row["revision"], "status": status,
        "phone": runtime["phone"], "phone_verified": runtime["phone_verified"], "profile": runtime["profile"],
        "connected_at": runtime["connected_at"], "last_seen_at": runtime["last_seen_at"],
        "connection_health": health,
        **({"transport_connected":linked and not pending} if delivery else {}),
        "metrics": {"available": False} if affiliate else await _metrics(db, row),
        "features": {"transcription": not affiliate and row["settings"]["transcription"]["enabled"],
                     "call_blocking": not affiliate and row["settings"]["calls"]["reject_enabled"]},
        "capabilities": {"connect": idle and not current, **({"recover_connect": recover_connect} if delivery else {}), "qr": idle and (status in {"starting", "connecting", "qr_ready", "qr_delayed", "qr_expired", "pairing"} or delivery and status == "pair_expired"),
            "pair": idle and (status == "qr_ready" or delivery and status == "pair_expired"), "restart": idle and status != "disabled" and not outbound_degraded,
            "relink": idle and status != "disabled" and not outbound_degraded, "remove": idle, "settings": idle and not affiliate, "diagnostics": True},
        "pending_operation": operation_dto(pending) if pending else None,
        "last_error": None}


async def _refresh(tenant_id, device_id, actor):
    async with _owner_transaction(tenant_id, actor) as db:
        row, transport = await _device(db, tenant_id, device_id, actor=actor)
        if row["status"] in {"disabled", "removing"}:
            return
        revision, generation = row["revision"], row["generation"]
    try:
        data = await channels._bridge_control(transport, "device/status", "GET")
    except HTTPException:
        return  # A status GET is never an instruction to reconnect.
    pending_connect = None
    async with _owner_transaction(tenant_id, actor) as db:
        row, _ = await _device(db, tenant_id, device_id, actor=actor)
        if row["revision"] != revision or row["generation"] != generation:
            return
        if (str(data.get("device_id")) != str(device_id)
                or str(data.get("generation")) != str(generation)):
            return
        if db.info.get("orion_device_profile") == DELIVERY_CONNECTION_PROFILE:
            if data.get("settings_revision") != revision:
                return
            pending_connect = await db.scalar(text("""SELECT id FROM subscription_device_operations
                WHERE tenant_id=:t AND device_id=:d AND action='connect'
                  AND status IN ('pending','running','uncertain')"""), {"t":tenant_id,"d":device_id})
        await _store_runtime(db, row, data)
    # A fresh, fenced status can unblock QR even if the receipt endpoint fails.
    if pending_connect is not None:
        await _reconcile_delivery_connect(tenant_id, device_id, pending_connect, actor, data, None)


async def _store_runtime(db, row, data):
    safe = _safe_runtime(data)
    applied = safe.get("applied_revision") == row["revision"]
    stored_status = ("error" if safe["status"] == "needs_attention" else "disconnected" if safe["status"] == "degraded"
        else "qr" if safe["status"].startswith("qr_") else "connecting"
        if safe["status"] in {"starting", "reconnecting", "connecting"} else safe["status"]
        if safe["status"] in {"disabled", "pairing", "connected", "error"} else "disconnected")
    await db.execute(text("""UPDATE subscription_devices SET runtime=CAST(:runtime AS jsonb),
        runtime_at=clock_timestamp(),status=CASE WHEN status IN ('disabled','removing','removed') THEN status ELSE :status END,
        applied_revision=CASE WHEN :applied THEN revision ELSE applied_revision END,
        restart_required=CASE WHEN :applied THEN false ELSE restart_required END
        WHERE tenant_id=:t AND id=:d AND removed_at IS NULL"""),
        {"t": row["tenant_id"], "d": row["id"], "runtime": _json(safe),
         "status": stored_status, "applied": applied})


@router.get(BASE)
async def list_devices(tenant_id: UUID, response: Response, actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    async with _owner_transaction(tenant_id, actor) as db:
        ids = (await db.execute(text("SELECT id FROM subscription_devices WHERE tenant_id=:t AND removed_at IS NULL"),
                                {"t": tenant_id})).scalars().all()
    for device_id in ids:
        await _refresh(tenant_id, device_id, actor)
    async with _owner_transaction(tenant_id, actor) as db:
        rows = (await db.execute(text("SELECT * FROM subscription_devices WHERE tenant_id=:t AND removed_at IS NULL ORDER BY created_at"),
                                 {"t": tenant_id})).mappings().all()
        items = [await device_dto(db, row) for row in rows]
        return jsonable_encoder({"items": items, "usage": {"used": len(items), "limit": 1},
                                 "can_create": not items, "capabilities": settings_capabilities()})


@router.post(BASE, status_code=201)
async def create_device(tenant_id: UUID, payload: CreateDevice, response: Response, actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    fingerprint = hashlib.sha256(_json({"name": payload.name}).encode()).hexdigest()
    async with _owner_transaction(tenant_id, actor) as db:
        existing = (await db.execute(text("SELECT * FROM subscription_devices WHERE tenant_id=:t AND idempotency_key=:key"),
                                    {"t": tenant_id, "key": payload.idempotency_key})).mappings().one_or_none()
        if existing:
            if (existing["request_fingerprint"] != fingerprint or existing["owner_account_id"] != actor.account_id
                    or existing["removed_at"] is not None):
                raise fail("DEVICE_CONFLICT")
            response.status_code = 200
            return jsonable_encoder({"device": await device_dto(db, existing)})
        active = (await db.execute(text("SELECT id FROM subscription_devices WHERE tenant_id=:t AND removed_at IS NULL"),
                                  {"t": tenant_id})).scalar_one_or_none()
        if active:
            raise fail("DEVICE_LIMIT_REACHED")
        transport = await channels.provision_owned_connection(db, tenant_id, payload.idempotency_key, actor)
        if (transport["enabled"] or transport["assistant_enabled"] or transport["allowed_senders"]
                or is_alias(tenant_id, transport["id"])):
            raise fail("DEVICE_CONFLICT")
        settings = DeviceSettings(name=payload.name).model_dump(mode="json")
        row = (await db.execute(text("""INSERT INTO subscription_devices
            (tenant_id,channel_id,owner_account_id,name,settings,idempotency_key,request_fingerprint)
            VALUES(:t,:c,:a,:name,CAST(:settings AS jsonb),:key,:fingerprint) RETURNING *"""),
            {"t": tenant_id, "c": transport["id"], "a": actor.account_id, "name": payload.name,
             "settings": _json(settings), "key": payload.idempotency_key, "fingerprint": fingerprint})).mappings().one()
        return jsonable_encoder({"device": await device_dto(db, row)})



async def delivery_assistant_state(db, tenant_id):
    if db.info.get("orion_device_profile") != DELIVERY_CONNECTION_PROFILE:
        raise fail("WORKSPACE_FEATURE_UNAVAILABLE", 403)
    row = (await db.execute(text("""SELECT * FROM subscription_devices
        WHERE tenant_id=:t AND removed_at IS NULL FOR UPDATE"""),{"t":tenant_id})).mappings().one_or_none()
    count = await delivery_whatsapp.catalogue_ready(tenant_id)
    return row, {"device_id": str(row["id"]) if row else None, "revision":row["revision"] if row else None,
                 "enabled":bool(row and delivery_whatsapp.enabled(row)), "eligible_products":count,
                 "audio_enabled":bool(row and row["settings"].get("delivery_audio_enabled") is True),
                 "audio_available":audio_capable()}


@router.get(BASE + "/delivery-assistant")
async def get_delivery_assistant(tenant_id: UUID, response: Response, actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    async with _owner_transaction(tenant_id,actor) as db:
        _, result = await delivery_assistant_state(db,tenant_id)
        return result


@router.put(BASE + "/delivery-assistant")
async def set_delivery_assistant(tenant_id: UUID, payload: delivery_whatsapp.Settings, response: Response,
                                 actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    async with _owner_transaction(tenant_id,actor) as db:
        row, result = await delivery_assistant_state(db,tenant_id)
        if not row or row["revision"]!=payload.expected_revision or row["owner_account_id"]!=actor.account_id:
            raise fail("DEVICE_CONFLICT")
        if payload.enabled:
            if not result["eligible_products"]:
                raise HTTPException(409,"Configure o recebimento na Loja rápida e marque uma variação elegível como disponível em Produtos.")
            if row["status"] in {"disabled","removing","removed"}:
                raise fail("DEVICE_CAPABILITY_UNAVAILABLE")
        pending=await db.scalar(text("""SELECT id FROM subscription_device_operations
            WHERE tenant_id=:t AND device_id=:d AND status IN ('pending','running','uncertain') LIMIT 1"""),
            {"t":tenant_id,"d":row["id"]})
        if pending:
            raise fail("DEVICE_CONFLICT")
        audio_flag=result["audio_enabled"] if payload.audio_enabled is None else payload.audio_enabled
        if payload.audio_enabled is True and not result["audio_available"]:
            raise fail("DEVICE_CAPABILITY_UNAVAILABLE")
        if delivery_whatsapp.enabled(row)==payload.enabled and audio_flag==result["audio_enabled"]:
            return result
        revision=await db.scalar(text("""UPDATE subscription_devices SET
            settings=jsonb_set(jsonb_set(settings,'{delivery_assistant_enabled}',to_jsonb(CAST(:enabled AS boolean))),
                '{delivery_audio_enabled}',to_jsonb(CAST(:audio AS boolean))),
            revision=revision+1,updated_at=clock_timestamp()
            WHERE tenant_id=:t AND id=:d RETURNING revision"""),
            {"t":tenant_id,"d":row["id"],"enabled":payload.enabled,"audio":audio_flag})
        await db.execute(text("""UPDATE subscription_device_effects SET status='not_sent',
            finished_at=clock_timestamp(),error_code='delivery_assistant_changed'
            WHERE tenant_id=:t AND device_id=:d AND purpose=:purpose AND status='pending'"""),
            {"t":tenant_id,"d":row["id"],"purpose":delivery_whatsapp.PURPOSE})
        return {**result,"revision":revision,"enabled":payload.enabled,"audio_enabled":audio_flag}


@router.get(BASE + "/{device_id}")
async def get_device(tenant_id: UUID, device_id: UUID, response: Response, actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    await _refresh(tenant_id, device_id, actor)
    async with _owner_transaction(tenant_id, actor) as db:
        row, _ = await _device(db, tenant_id, device_id, actor=actor)
        return jsonable_encoder({"device": await device_dto(db, row)})


@router.get(BASE + "/{device_id}/settings")
async def get_settings(tenant_id: UUID, device_id: UUID, response: Response, actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    async with _owner_transaction(tenant_id, actor, subscription_only=True) as db:
        row, _ = await _device(db, tenant_id, device_id, actor=actor)
        return jsonable_encoder(settings_response(row))


@router.put(BASE + "/{device_id}/settings")
async def update_settings(tenant_id: UUID, device_id: UUID, payload: UpdateSettings, response: Response,
                          actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    async with _owner_transaction(tenant_id, actor, subscription_only=True) as db:
        row, _ = await _device(db, tenant_id, device_id, actor=actor, revision=payload.expected_revision)
        pending = (await db.execute(text("SELECT id FROM subscription_device_operations WHERE device_id=:d AND status IN ('pending','running','uncertain')"),
                                   {"d": device_id})).scalar_one_or_none()
        if pending:
            raise fail("DEVICE_CONFLICT")
        settings = payload.settings.model_dump(mode="json")
        if settings["transcription"]["enabled"] and not audio_capable():
            raise fail("DEVICE_CAPABILITY_UNAVAILABLE")
        secret = row["proxy_secret_encrypted"]
        if payload.settings.proxy.clear_password:
            secret = None
        elif payload.settings.proxy.password is not None:
            secret = channels._cipher().encrypt(payload.settings.proxy.password.encode()).decode()
        proxy_changed = settings["proxy"] != row["settings"]["proxy"] or secret != row["proxy_secret_encrypted"]
        updated = (await db.execute(text("""UPDATE subscription_devices SET name=:name,settings=CAST(:settings AS jsonb),
            proxy_secret_encrypted=:secret,revision=revision+1,updated_at=clock_timestamp(),
            restart_required=restart_required OR :restart,webhook_failures=0
            WHERE tenant_id=:t AND id=:d RETURNING *"""),
            {"t": tenant_id, "d": device_id, "name": settings["name"], "settings": _json(settings),
             "secret": secret, "restart": proxy_changed and row["status"] != "disabled"})).mappings().one()
        # Existing permits become stale. A pending effect is never silently
        # rewritten with newly edited destinations, templates or credentials.
        await db.execute(text("""UPDATE subscription_device_effects SET status='not_sent',finished_at=clock_timestamp(),
            error_code='settings_changed' WHERE device_id=:d AND status IN ('pending','failed')"""), {"d": device_id})
        return jsonable_encoder(settings_response(updated))


def operation_dto(row):
    return {"id": row["id"], "device_id": row["device_id"], "action": row["action"],
            "status": row["status"], "error": ({"code": row["error_code"], "message": "Confira o estado da conexão antes de tentar novamente."}
                                             if row["error_code"] else None)}


async def _reserve_control(db, row, action, key, request_payload=None):
    previous = (await db.execute(text("SELECT * FROM subscription_device_operations WHERE device_id=:d AND idempotency_key=:key"),
                                 {"d": row["id"], "key": key})).mappings().one_or_none()
    if previous:
        if previous["action"] != action:
            raise fail("DEVICE_CONFLICT")
        return dict(previous), False
    pending = (await db.execute(text("SELECT id FROM subscription_device_operations WHERE device_id=:d AND status IN ('pending','running','uncertain')"),
                               {"d": row["id"]})).scalar_one_or_none()
    if pending:
        raise fail("DEVICE_CONFLICT")
    if action in {"restart", "relink", "pair"} and row["status"] == "disabled":
        raise fail("DEVICE_CAPABILITY_UNAVAILABLE")
    if action == "relink":
        # Explicit replacement of the physical account invalidates frozen
        # dispatch authority, including jobs admitted in the future. Keep the
        # logical device/history and uncertain receipts, but never carry an
        # old account's consent snapshot into the replacement connection.
        # The idempotency/pending checks above run before this single bump.
        updated = (await db.execute(text("""UPDATE subscription_devices
            SET revision=revision+1,runtime='{}'::jsonb,runtime_at=NULL,
                status='disconnected',updated_at=clock_timestamp()
            WHERE tenant_id=:t AND id=:d RETURNING *"""),
            {"t": row["tenant_id"], "d": row["id"]})).mappings().one()
        row.update(dict(updated))
        await db.execute(text("""UPDATE subscription_device_effects
            SET status='not_sent',finished_at=clock_timestamp(),error_code='device_relinked'
            WHERE tenant_id=:t AND device_id=:d AND status='pending'"""),
            {"t": row["tenant_id"], "d": row["id"]})
    operation = (await db.execute(text("""INSERT INTO subscription_device_operations
        (tenant_id,device_id,generation,settings_revision,idempotency_key,action,request_payload)
        VALUES(:t,:d,:g,:r,:key,:action,CAST(:payload AS jsonb)) RETURNING *"""),
        {"t": row["tenant_id"], "d": row["id"], "g": row["generation"], "r": row["revision"],
         "key": key, "action": action, "payload": _json(request_payload or {})})).mappings().one()
    return dict(operation), True


async def _operation_response(tenant_id, device_id, operation_id, actor):
    async with _owner_transaction(tenant_id, actor) as db:
        row, _ = await _device(db, tenant_id, device_id, actor=actor, removed=True)
        operation = (await db.execute(text("SELECT * FROM subscription_device_operations WHERE tenant_id=:t AND device_id=:d AND id=:o"),
                                     {"t": tenant_id, "d": device_id, "o": operation_id})).mappings().one_or_none()
        if not operation:
            raise fail("DEVICE_NOT_FOUND", 404)
        return jsonable_encoder({"operation": operation_dto(operation),
                                 "device": None if row["removed_at"] else await device_dto(db, row)})


async def _reconcile_control_result(tenant_id, device_id, operation_id, actor, data):
    if not isinstance(data, dict):
        return
    async with _owner_transaction(tenant_id, actor) as db:
        row, transport = await _device(db, tenant_id, device_id, actor=actor, removed=True)
        operation = (await db.execute(text("SELECT * FROM subscription_device_operations WHERE tenant_id=:t AND device_id=:d AND id=:o FOR UPDATE"),
                                     {"t": tenant_id, "d": device_id, "o": operation_id})).mappings().one_or_none()
        if not operation or operation["status"] in TERMINAL:
            return
        if (data.get("recorded") is False and str(data.get("operation_id")) == str(operation_id)
                and operation["started_at"] is None):
            # No broker permit was ever granted and the transport ledger has
            # no attempt. This is the only safe "definitely not started" case.
            await db.execute(text("""UPDATE subscription_device_operations SET status='failed',
                error_code='operation_not_started',finished_at=clock_timestamp() WHERE id=:o"""), {"o": operation_id})
            return
        if (str(data.get("operation_id")) != str(operation_id) or str(data.get("device_id")) != str(device_id)
                or str(data.get("generation")) != str(operation["generation"])
                or data.get("settings_revision") != operation["settings_revision"]
                or data.get("action") != operation["action"] or operation["status"] not in {"running", "uncertain"}):
            return
        status = data.get("status")
        if operation["action"] == "pair" and status == "pairing" and re.fullmatch(r"[A-Z0-9-]{4,32}", str(data.get("code", ""))):
            status = "succeeded"
        if status not in {"succeeded", "failed", "uncertain"}:
            return
        error = data.get("error_code")
        error = error if isinstance(error, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", error) else None
        await _finish_control(db, row, transport, operation, status, error)


async def _reconcile_delivery_connect(tenant_id, device_id, operation_id, actor, live, receipt):
    """Recover a lost connect acknowledgement using a fenced, current status.

    The provider's socket has already been prepared if the exact device is
    live with its current lease. A stopped session with no live lease can
    safely be retried after the original bridge request has settled.
    A missing/malformed status is never evidence of either outcome.
    """
    if not isinstance(live, dict):
        return
    async with _owner_transaction(tenant_id, actor) as db:
        if db.info.get("orion_device_profile") != DELIVERY_CONNECTION_PROFILE:
            return
        row, transport = await _device(db, tenant_id, device_id, actor=actor, removed=True)
        operation = (await db.execute(text("""SELECT * FROM subscription_device_operations
            WHERE tenant_id=:t AND device_id=:d AND id=:o FOR UPDATE"""),
            {"t":tenant_id,"d":device_id,"o":operation_id})).mappings().one_or_none()
        if (not operation or operation["action"] != "connect" or operation["status"] not in LIVE_CONTROL
                or row["removed_at"] is not None or row["generation"] != operation["generation"]
                or row["revision"] != operation["settings_revision"]):
            return
        if (str(live.get("device_id")) != str(device_id)
                or str(live.get("generation")) != str(row["generation"])
                or live.get("settings_revision") != row["revision"]):
            return
        phase = live.get("status")
        now = datetime.now(timezone.utc)
        lease_live = bool(transport["lease_owner"] and transport["lease_expires_at"]
                          and transport["lease_expires_at"] > now)
        # A live status belongs to the same active connection and its lease,
        # even if the original control acknowledgement was lost.
        if (phase in DELIVERY_CONNECT_LIVE and lease_live
                and live.get("fence") == transport["fence"]
                and operation["started_at"] is not None):
            await _finish_control(db, row, transport, operation, "succeeded", None)
            await _store_runtime(db, row, live)
            logger.info("delivery_whatsapp_connect_reconciled result=live status=%s", phase)
            return
        # The bridge receipt is the durable evidence. Never resolve a stale
        # operation merely because a network call failed or a timer elapsed.
        receipt_matches = isinstance(receipt, dict) and str(receipt.get("operation_id")) == str(operation_id)
        no_attempt = receipt_matches and receipt.get("recorded") is False
        uncertain_attempt = (receipt_matches and receipt.get("status") == "uncertain"
            and str(receipt.get("device_id")) == str(device_id)
            and str(receipt.get("generation")) == str(row["generation"])
            and receipt.get("settings_revision") == row["revision"] and receipt.get("action") == "connect")
        if (phase in DELIVERY_CONNECT_SETTLED and not lease_live
                and operation["status"] in LIVE_CONTROL
                and (operation["started_at"] or operation["created_at"]) < now-timedelta(seconds=60)
                and (no_attempt or uncertain_attempt)):
            await _finish_control(db, row, transport, operation, "failed", "connection_not_active")
            await _store_runtime(db, row, live)
            logger.warning("delivery_whatsapp_connect_reconciled result=retryable status=%s", phase)


async def _dispatch_control(transport, row, operation, actor):
    payload = {"operation_id": str(operation["id"]), "device_id": str(row["id"]),
               "generation": str(row["generation"]), "settings_revision": row["revision"],
               **operation["request_payload"]}
    try:
        data = await channels._bridge_control(transport, "device/" + operation["action"], "POST", payload)
    except HTTPException as exc:
        logger.warning("subscription_device_control_unconfirmed action=%s status=%s", operation["action"], exc.status_code)
        # A timeout does not prove that the provider did nothing. The ledger
        # remains reviewable, and repeating the user's key never repeats I/O.
        async with support_session_factory()() as db:
            async with db.begin():
                await db.execute(text("""UPDATE subscription_device_operations SET status='uncertain',error_code='transport_uncertain'
                    WHERE id=:o AND status IN ('pending','running')"""), {"o": operation["id"]})
        return None
    await _reconcile_control_result(row["tenant_id"], row["id"], operation["id"], actor, data)
    return data


async def _resume_delivery_removal(tenant_id, device_id, actor, payload, old_id, receipt):
    """User-authorized reconnect after a settled-but-uncertain removal.

    Preserve the device, catalog, settings, and history. Never reissue remove,
    infer its provider outcome, or grant an expired fence another lease.
    """
    async with _owner_transaction(tenant_id, actor) as db:
        if db.info.get("orion_device_profile") != DELIVERY_CONNECTION_PROFILE:
            raise fail("DEVICE_CONFLICT")
        row, transport = await _device(db, tenant_id, device_id, actor=actor)
        existing = (await db.execute(text("""SELECT * FROM subscription_device_operations
            WHERE tenant_id=:t AND device_id=:d AND idempotency_key=:key"""),
            {"t":tenant_id,"d":device_id,"key":payload.idempotency_key})).mappings().one_or_none()
        if existing:
            if existing["action"] != "connect":
                raise fail("DEVICE_CONFLICT")
            return row, transport, dict(existing), False
        operation = (await db.execute(text("""SELECT * FROM subscription_device_operations
            WHERE tenant_id=:t AND device_id=:d AND id=:o FOR UPDATE"""),
            {"t":tenant_id,"d":device_id,"o":old_id})).mappings().one_or_none()
        now = datetime.now(timezone.utc)
        transport = dict(await channels._require_canonical(db, tenant_id, row["channel_id"], lock=True))
        if (payload.expected_revision != row["revision"] or not _stale_delivery_removal(row,operation,now)
                or (transport["lease_owner"] and transport["lease_expires_at"] and transport["lease_expires_at"]>now)
                or not isinstance(receipt,dict) or receipt.get("status")!="uncertain"
                or receipt.get("recorded") is False or receipt.get("action")!="remove"
                or str(receipt.get("operation_id"))!=str(old_id)
                or str(receipt.get("device_id"))!=str(device_id)
                or str(receipt.get("generation"))!=str(row["generation"])
                or receipt.get("settings_revision")!=row["revision"]):
            raise fail("DEVICE_CONFLICT")
        # The terminal uncertain bridge receipt proves this command returned,
        # not whether the remote logout completed. Retire its authority instead
        # of replaying it. Bump both fences before the explicit new connect.
        await db.execute(text("""UPDATE subscription_device_operations
            SET status='failed',error_code='remove_superseded_by_connect',finished_at=clock_timestamp()
            WHERE tenant_id=:t AND device_id=:d AND id=:o"""),
            {"t":tenant_id,"d":device_id,"o":old_id})
        transport = dict((await db.execute(text("""UPDATE qr_channels SET enabled=false,
            revision=revision+1,fence=fence+1,lease_owner=NULL,lease_expires_at=NULL,
            updated_at=clock_timestamp() WHERE tenant_id=:t AND id=:c RETURNING *"""),
            {"t":tenant_id,"c":row["channel_id"]})).mappings().one())
        row = dict((await db.execute(text("""UPDATE subscription_devices SET
            revision=revision+1,status='disconnected',runtime='{}'::jsonb,runtime_at=NULL,
            updated_at=clock_timestamp() WHERE tenant_id=:t AND id=:d RETURNING *"""),
            {"t":tenant_id,"d":device_id})).mappings().one())
        operation, dispatch = await _reserve_control(db,row,"connect",payload.idempotency_key)
        logger.info("delivery_whatsapp_removal_superseded_by_owner_connect")
        return row, transport, operation, dispatch


@router.post(BASE + "/{device_id}/actions", status_code=202)
async def device_action(tenant_id: UUID, device_id: UUID, payload: DeviceAction, response: Response,
                         actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    recovery_id = None
    async with _owner_transaction(tenant_id, actor) as db:
        row, transport = await _device(db, tenant_id, device_id, actor=actor, removed=True)
        existing = (await db.execute(text("SELECT * FROM subscription_device_operations WHERE device_id=:d AND idempotency_key=:key"),
                                    {"d": device_id, "key": payload.idempotency_key})).mappings().one_or_none()
        if existing:
            if existing["action"] != payload.action:
                raise fail("DEVICE_CONFLICT")
            operation, dispatch = dict(existing), False
        else:
            if row["removed_at"] or row["revision"] != payload.expected_revision:
                raise fail("DEVICE_CONFLICT")
            if (payload.action=="connect" and row["status"]=="removing"
                    and db.info.get("orion_device_profile")==DELIVERY_CONNECTION_PROFILE):
                pending = (await db.execute(text("""SELECT * FROM subscription_device_operations
                    WHERE tenant_id=:t AND device_id=:d AND status IN ('pending','running','uncertain')"""),
                    {"t":tenant_id,"d":device_id})).mappings().one_or_none()
                if _stale_delivery_removal(row,pending,datetime.now(timezone.utc)):
                    recovery_id = pending["id"]
            if recovery_id is None:
                operation, dispatch = await _reserve_control(db, row, payload.action, payload.idempotency_key)
    if recovery_id is not None:
        try:
            receipt = await asyncio.wait_for(channels._bridge_control(
                transport,"device/operations/"+str(recovery_id),"GET"),timeout=DELIVERY_EVIDENCE_TIMEOUT)
        except (HTTPException,asyncio.TimeoutError):
            raise fail("DEVICE_BRIDGE_UNAVAILABLE",503) from None
        # Respect a definitive provider receipt before considering cancellation.
        if isinstance(receipt,dict) and receipt.get("status") in TERMINAL:
            await _reconcile_control_result(tenant_id,device_id,recovery_id,actor,receipt)
            raise fail("DEVICE_CONFLICT")
        row,transport,operation,dispatch = await _resume_delivery_removal(
            tenant_id,device_id,actor,payload,recovery_id,receipt)
    if dispatch:
        await _dispatch_control(transport, row, operation, actor)
    return await _operation_response(tenant_id, device_id, operation["id"], actor)


@router.get(BASE + "/{device_id}/operations/{operation_id}")
async def get_operation(tenant_id: UUID, device_id: UUID, operation_id: UUID, response: Response,
                        actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    # The bridge also persists its control ledger. Reconciliation is a read,
    # never a retry of connect/logout/remove after an uncertain network result.
    result = await _operation_response(tenant_id, device_id, operation_id, actor)
    if result["operation"]["status"] in LIVE_CONTROL:
        async with _owner_transaction(tenant_id, actor) as db:
            row, transport = await _device(db, tenant_id, device_id, actor=actor, removed=True)
            delivery_connect = (db.info.get("orion_device_profile") == DELIVERY_CONNECTION_PROFILE
                                and result["operation"]["action"] == "connect")
        if delivery_connect:
            async def read_evidence(command):
                try:
                    return await asyncio.wait_for(
                        channels._bridge_control(transport, command, "GET"),
                        timeout=DELIVERY_EVIDENCE_TIMEOUT)
                except (HTTPException, asyncio.TimeoutError):
                    return None

            # Read both proofs concurrently; never redispatch a command.
            receipt, live = await asyncio.gather(
                read_evidence("device/operations/" + str(operation_id)),
                read_evidence("device/status"))
            await _reconcile_control_result(tenant_id, device_id, operation_id, actor, receipt)
            await _reconcile_delivery_connect(tenant_id, device_id, operation_id, actor, live, receipt)
            result = await _operation_response(tenant_id, device_id, operation_id, actor)
        else:
            try:
                data = await channels._bridge_control(transport, "device/operations/" + str(operation_id), "GET")
                await _reconcile_control_result(tenant_id, device_id, operation_id, actor, data)
            except HTTPException:
                pass
            result = await _operation_response(tenant_id, device_id, operation_id, actor)
    return result


@router.get(BASE + "/{device_id}/qr")
async def get_qr(tenant_id: UUID, device_id: UUID, response: Response, actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    async with _owner_transaction(tenant_id, actor) as db:
        row, transport = await _device(db, tenant_id, device_id, actor=actor)
        if row["status"] in {"disabled", "removing"}:
            raise fail("DEVICE_CAPABILITY_UNAVAILABLE")
    try:
        data = await channels._bridge_control(transport, "device/qr", "GET")
    except HTTPException:
        raise fail("DEVICE_BRIDGE_UNAVAILABLE", 503) from None
    async with _owner_transaction(tenant_id, actor) as db:
        current, _ = await _device(db, tenant_id, device_id, actor=actor, revision=row["revision"])
        if current["generation"] != row["generation"]:
            raise fail("DEVICE_CONFLICT")
        if db.info.get("orion_device_profile") == DELIVERY_CONNECTION_PROFILE and (
                str(data.get("device_id")) != str(device_id)
                or str(data.get("generation")) != str(row["generation"])
                or data.get("settings_revision") != row["revision"]):
            raise fail("DEVICE_CONFLICT")
    image = data.get("image")
    if image is not None and (not isinstance(image, str) or len(image) > 240000
            or not re.fullmatch(r"data:image/png;base64,[A-Za-z0-9+/=]+", image)):
        raise fail("DEVICE_BRIDGE_UNAVAILABLE", 503)
    expiry = data.get("expires_in_ms", 0)
    expiry = max(0, min(45000, expiry)) if type(expiry) is int else 0
    if not image or not expiry:
        image, expiry = None, 0
    return {"device_id": str(device_id), "revision": row["revision"], "image": image,
            "expires_in_ms": expiry}


@router.post(BASE + "/{device_id}/pair")
async def pair_device(tenant_id: UUID, device_id: UUID, payload: DevicePair, response: Response,
                      actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    async with _owner_transaction(tenant_id, actor) as db:
        row, transport = await _device(db, tenant_id, device_id, actor=actor, revision=payload.expected_revision)
        operation, _ = await _reserve_control(db, row, "pair", uuid4(), {"phone": payload.phone})
    data = await _dispatch_control(transport, row, operation, actor)
    async with _owner_transaction(tenant_id, actor) as db:
        await _device(db, tenant_id, device_id, actor=actor, revision=row["revision"])
    code = data.get("code") if isinstance(data, dict) else None
    if not isinstance(code, str) or not re.fullmatch(r"[A-Z0-9-]{4,32}", code):
        raise fail("DEVICE_BRIDGE_UNAVAILABLE", 503)
    expiry = data.get("expires_in_ms", 0)
    return {"device_id": str(device_id), "revision": row["revision"], "status": "pairing", "code": code,
            "expires_in_ms": max(0, min(90000, expiry)) if type(expiry) is int else 0}


@router.get(BASE + "/{device_id}/diagnostics")
async def device_diagnostics(tenant_id: UUID, device_id: UUID, response: Response,
                             actor: Actor = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    async with _owner_transaction(tenant_id, actor) as db:
        row, _ = await _device(db, tenant_id, device_id, actor=actor)
        return jsonable_encoder({"device_id": device_id, "revision": row["revision"],
            "applied_revision": row["applied_revision"], "restart_required": row["restart_required"],
            "status": row["status"], "last_seen_at": row["runtime_at"],
            "capabilities": settings_capabilities()})


async def prepare_device_lease(db, channel_id, operation):
    if operation == "receipt":
        return False
    tenant = (await db.execute(text("SELECT tenant_id FROM subscription_devices WHERE channel_id=:c AND removed_at IS NULL"),
                              {"c": channel_id})).scalar_one_or_none()
    if tenant is None:
        return False
    await _workspace(db, tenant)
    # Niche changes acquire the exclusive plan lock. Take its shared counterpart
    # before membership/channel/device rows, exactly as public controls do.
    await channels._lock_membership(db, channel_id)
    await db.execute(text("SELECT id FROM tenants WHERE id=:t FOR UPDATE"), {"t": tenant})
    return True


async def device_lease_snapshot(db, transport):
    from app import subscription_chatbot_engine as chatbot
    row = (await db.execute(text("SELECT * FROM subscription_devices WHERE channel_id=:c AND removed_at IS NULL FOR UPDATE"),
                           {"c": transport["id"]})).mappings().one_or_none()
    if (not row or transport["assistant_enabled"] or transport["allowed_senders"]
            or is_alias(transport["tenant_id"], transport["id"]) or row["status"] == "removing"):
        raise fail("DEVICE_CONFLICT")
    secret = None
    if row["proxy_secret_encrypted"]:
        try:
            secret = {"password": channels._cipher().decrypt(row["proxy_secret_encrypted"].encode()).decode()}
        except (InvalidToken, UnicodeError):
            raise fail("DEVICE_CAPABILITY_UNAVAILABLE") from None
    delivery = db.info.get("orion_device_profile") == DELIVERY_CONNECTION_PROFILE
    # A tenant changing niche must not bring previously saved automation,
    # proxy credentials, or webhooks into the Delivery connection.
    settings = DeviceSettings(name=row["name"]).model_dump(mode="json") if delivery else {
        key:value for key,value in row["settings"].items() if key not in {"delivery_assistant_enabled","delivery_audio_enabled"}}
    asr=audio_capable() and (not delivery or delivery_inbound_media.audio_enabled(row))
    if delivery:
        settings["transcription"].update(enabled=asr,max_minutes=delivery_inbound_media.MAX_AUDIO_SECONDS//60)
    return jsonable_encoder({"id": row["id"], "generation": row["generation"], "settings_revision": row["revision"],
        "settings": settings, "proxy_secret": None if delivery else secret, "restart_required": row["restart_required"],
        "chatbot": None if db.info.get("orion_device_profile") in CONNECTION_ONLY_PROFILES else await chatbot.snapshot(db, row["tenant_id"]),
        "capabilities": {"transcription_available": asr, "transcription_max_bytes": 25000000,
            **({"delivery_connection_only": True} if delivery else {}),
            **({"delivery_reply_buttons": 1,"delivery_inbound_media": 1} if delivery and delivery_whatsapp.enabled(row) else {}),
            "transcription_max_seconds": delivery_inbound_media.MAX_AUDIO_SECONDS if delivery else 1800, "transcription_max_text_chars": 120000,
            "proxy": True, "webhook": True}})


@lru_cache(maxsize=4)
def _private_transaction_slots(loop: asyncio.AbstractEventLoop) -> tuple[tuple[asyncio.Lock, ...], asyncio.Semaphore]:
    options = engine_pool_options()
    connections = options.get("pool_size", 5) + options.get("max_overflow", 10)
    channels = tuple(asyncio.Lock() for _ in range(128))
    return channels, asyncio.Semaphore(max(1, connections - 1))


@asynccontextmanager
async def _private_transaction(request, *, live=True, device_id=None, allow_removed=False):
    try:
        channel_id = UUID(str(request.path_params["channel_id"]))
        owner = UUID(request.headers["x-orion-channel-owner"]) if live else None
        fence = int(request.headers["x-orion-channel-fence"]) if live else None
        if live and not 1 <= fence <= 2**63-1:
            raise ValueError()
    except (ValueError, TypeError, KeyError):
        raise HTTPException(401, "Canal não autorizado") from None
    # Device work already takes an exclusive per-channel database lock. Queue
    # before checkout and leave capacity for renewals, which bypass this gate.
    # Database locking still coordinates the work across processes.
    channel_slots, database_slots = _private_transaction_slots(asyncio.get_running_loop())
    slot = channel_slots[channel_id.int % len(channel_slots)]
    async with slot, database_slots, support_session_factory()() as db:
        async with db.begin():
            tenant = (await db.execute(text("SELECT tenant_id FROM qr_channels WHERE id=:c"), {"c": channel_id})).scalar_one_or_none()
            if tenant is None:
                raise HTTPException(401, "Canal não autorizado")
            await _workspace(db, tenant)
            await channels._lock_membership(db, channel_id)
            # Delivery uses a second, RLS-bound runtime transaction for the
            # canonical checkout. KEY SHARE FK locks must remain compatible.
            tenant_lock = " FOR NO KEY UPDATE" if db.info["orion_device_profile"] == DELIVERY_CONNECTION_PROFILE else " FOR UPDATE"
            await db.execute(text("SELECT id FROM tenants WHERE id=:t"+tenant_lock), {"t": tenant})
            transport = await channels._channel(db, channel_id, request.headers.get("x-orion-channel-key"), receipt_only=not live,
                                               allow_reference=db.info["orion_device_profile"] == DELIVERY_CONNECTION_PROFILE)
            if live:
                channels._current(transport, owner, fence)
            await channels._require_canonical(db, tenant, channel_id)
            row = (await db.execute(text("""SELECT * FROM subscription_devices WHERE tenant_id=:t AND channel_id=:c
                AND (CAST(:d AS uuid) IS NULL OR id=CAST(:d AS uuid)) AND (:removed OR removed_at IS NULL) FOR UPDATE"""),
                {"t": tenant, "c": channel_id, "d": device_id,
                 "removed": allow_removed})).mappings().one_or_none()
            if (not row or transport["assistant_enabled"] or transport["allowed_senders"]
                    or is_alias(tenant, channel_id) or row["owner_account_id"] != transport["owner_account_id"]):
                raise fail("DEVICE_CONFLICT")
            if live and row["status"] in {"disabled", "removing", "removed"}:
                raise fail("DEVICE_CONFLICT")
            yield db, dict(row), dict(transport), owner, fence


def _same_snapshot(row, device_id, generation, revision):
    if row["id"] != device_id or row["generation"] != generation or row["revision"] != revision or row["removed_at"]:
        raise fail("DEVICE_CONFLICT")


@router.post(INTERNAL + "/control/authorize")
async def authorize_control(channel_id: UUID, payload: ControlRequest, request: Request):
    async with _private_transaction(request, live=False, device_id=payload.device_id) as (db, row, transport, _, _):
        _same_snapshot(row, payload.device_id, payload.generation, payload.settings_revision)
        operation = (await db.execute(text("SELECT * FROM subscription_device_operations WHERE tenant_id=:t AND device_id=:d AND id=:o FOR UPDATE"),
                                     {"t": row["tenant_id"], "d": row["id"], "o": payload.operation_id})).mappings().one_or_none()
        if not operation or operation["generation"] != row["generation"] or operation["settings_revision"] != row["revision"]:
            raise fail("DEVICE_CONFLICT")
        if operation["status"] not in {"pending", "running"}:
            return {"authorized": False, "operation_id": str(operation["id"]), "status": operation["status"]}
        first = operation["status"] == "pending"
        if first:
            await db.execute(text("UPDATE subscription_device_operations SET status='running',started_at=clock_timestamp() WHERE id=:o"),
                             {"o": operation["id"]})
        if first and operation["action"] == "remove":
            await db.execute(text("UPDATE subscription_devices SET status='removing' WHERE id=:d"), {"d": row["id"]})
            await db.execute(text("UPDATE subscription_device_effects SET status='not_sent',finished_at=clock_timestamp(),error_code='device_removing' WHERE device_id=:d AND status IN ('pending','failed')"), {"d": row["id"]})
        elif first and operation["action"] == "connect":
            await db.execute(text("UPDATE qr_channels SET enabled=true,revision=revision+1,updated_at=clock_timestamp() WHERE id=:c"),
                             {"c": transport["id"]})
            await db.execute(text("UPDATE subscription_devices SET status='connecting' WHERE id=:d"), {"d": row["id"]})
        return jsonable_encoder({"authorized": True, "operation_id": operation["id"], "action": operation["action"],
            "tenant_id": row["tenant_id"], "channel_id": transport["id"], "device_id": row["id"],
            "generation": row["generation"], "settings_revision": row["revision"],
            "payload": operation["request_payload"], "device": await device_lease_snapshot(db, transport)
                if operation["action"] != "remove" else None})


@router.post(INTERNAL + "/control/finish")
async def finish_control(channel_id: UUID, payload: ControlFinish, request: Request):
    async with _private_transaction(request, live=False, device_id=payload.device_id, allow_removed=True) as (db, row, transport, _, _):
        operation = (await db.execute(text("SELECT * FROM subscription_device_operations WHERE tenant_id=:t AND device_id=:d AND id=:o FOR UPDATE"),
                                     {"t": row["tenant_id"], "d": row["id"], "o": payload.operation_id})).mappings().one_or_none()
        if (not operation or operation["generation"] != payload.generation
                or operation["settings_revision"] != payload.settings_revision):
            raise fail("DEVICE_CONFLICT")
        if operation["status"] in TERMINAL:
            return {"status": operation["status"], "operation_id": str(operation["id"])}
        if operation["status"] not in {"running", "uncertain"}:
            raise fail("DEVICE_CONFLICT")
        await _finish_control(db, row, transport, operation, payload.status, payload.error_code)
        return {"status": payload.status, "operation_id": str(operation["id"])}


async def _finish_control(db, row, transport, operation, status, error):
    await db.execute(text("""UPDATE subscription_device_operations SET status=CAST(:status AS varchar),error_code=:error,
        finished_at=CASE WHEN CAST(:status AS varchar)='uncertain' THEN NULL ELSE clock_timestamp() END WHERE id=:o"""),
        {"o": operation["id"], "status": status, "error": error})
    if status == "succeeded" and operation["action"] == "remove":
        await db.execute(text("""UPDATE qr_channels SET enabled=false,assistant_enabled=false,revision=revision+1,
            fence=fence+1,lease_owner=NULL,lease_expires_at=NULL,updated_at=clock_timestamp() WHERE id=:c"""), {"c": transport["id"]})
        # Preserve a tombstone and delivery evidence, never transfer historical
        # generation references to the next logical device or auth namespace.
        await db.execute(text("""UPDATE subscription_devices SET status='removed',removed_at=clock_timestamp(),
            settings=CAST(:settings AS jsonb),proxy_secret_encrypted=NULL,runtime='{}'::jsonb,
            revision=revision+1,updated_at=clock_timestamp(),restart_required=false WHERE id=:d"""),
            {"d": row["id"], "settings": _json(DeviceSettings().model_dump(mode="json"))})
    elif status == "succeeded" and operation["action"] in {"connect", "restart", "relink"}:
        await db.execute(text("""UPDATE subscription_devices SET status='connecting',restart_required=false,
            applied_revision=revision,updated_at=clock_timestamp() WHERE id=:d AND removed_at IS NULL"""), {"d": row["id"]})
    elif status == "failed":
        await db.execute(text("UPDATE subscription_devices SET status='disconnected' WHERE id=:d AND removed_at IS NULL"), {"d": row["id"]})


async def _insert_effect(db, row, event_id, key, effect, *, previous=None):
    effect_id = (await db.execute(text("""INSERT INTO subscription_device_effects
        (tenant_id,device_id,generation,settings_revision,event_id,effect_key,type,purpose,payload,previous_effect)
        VALUES(:t,:d,:g,:r,:event,:key,:type,:purpose,CAST(:payload AS jsonb),:previous)
        ON CONFLICT(device_id,event_id,effect_key) DO NOTHING RETURNING id"""),
        {"t": row["tenant_id"], "d": row["id"], "g": row["generation"], "r": row["revision"],
         "event": event_id, "key": key, "type": effect["type"], "purpose": effect["purpose"],
         "payload": _json(effect["payload"]), "previous": previous})).scalar_one_or_none()
    if effect_id is None:
        effect_id = (await db.execute(text("SELECT id FROM subscription_device_effects WHERE device_id=:d AND event_id=:event AND effect_key=:key"),
                                     {"d": row["id"], "event": event_id, "key": key})).scalar_one()
    return effect_id


async def _event_effects(db, device_id, event_id):
    from app.subscription_chatbot_engine import available_effects
    return await available_effects(db, device_id, event_id)


def _contact_effect_allowed(effect, preferences):
    """Contact switches are independent; call rejection and webhooks keep theirs."""
    if effect["purpose"] in {"absence", "call_reply"}:
        return preferences["chatbot_enabled"]
    if effect["type"] == "transcribe" or effect["purpose"] == "transcription_reply":
        return preferences["audio_transcription_enabled"]
    return True


def _event_runtime(payload):
    return payload.state if isinstance(payload.state, dict) else {
        "status": payload.state, "phone": payload.phone, "phone_verified": bool(payload.phone),
        "profile": {"name": payload.name, "avatar_url": payload.avatar_url},
        "settings_revision": payload.settings_revision,
        "last_seen_at": payload.occurred_at.isoformat(),
        **({"connected_at": payload.occurred_at.isoformat()} if payload.state == "connected" else {})}


@router.post(INTERNAL + "/event")
async def device_event(channel_id: UUID, payload: DeviceEvent, request: Request):
    async with _private_transaction(request) as (db, row, transport, _, fence):
        _same_snapshot(row, payload.device_id, payload.generation, payload.settings_revision)
        now = datetime.now(timezone.utc)
        if not now-timedelta(minutes=5) <= payload.occurred_at <= now+timedelta(seconds=30):
            return {"effects": [], "duplicate": False, "ignored": "stale_event"}
        if db.info.get("orion_device_profile") in CONNECTION_ONLY_PROFILES:
            if payload.kind == "status":
                status_data = _event_runtime(payload)
                await _store_runtime(db, row, status_data)
            elif db.info.get("orion_device_profile") == DELIVERY_CONNECTION_PROFILE:
                return await delivery_whatsapp.record_event(db,row,payload)
            return {"effects": [], "duplicate": False}
        if payload.delivery_media is not None or payload.delivery_text_overflow:
            raise fail("WORKSPACE_FEATURE_UNAVAILABLE",403)
        data = payload.model_dump(mode="json",exclude={"delivery_media","delivery_text_overflow"})
        event_id = (await db.execute(text("""INSERT INTO subscription_device_events
            (tenant_id,device_id,generation,provider_event_id,kind,occurred_at,payload)
            VALUES(:t,:d,:g,:provider,:kind,:at,CAST(:payload AS jsonb))
            ON CONFLICT DO NOTHING RETURNING id"""),
            {"t": row["tenant_id"], "d": row["id"], "g": row["generation"], "provider": payload.event_id,
             "kind": payload.kind, "at": payload.occurred_at, "payload": _json(data)})).scalar_one_or_none()
        if event_id is None:
            return {"effects": [], "duplicate": True}
        if payload.kind == "text" and payload.origin == "contact":
            from app.subscription_campaigns import record_campaign_optout
            await record_campaign_optout(db, row, data, event_id)
        if payload.kind == "status":
            status_data = _event_runtime(payload)
            await _store_runtime(db, row, status_data)
        rejected_call = None
        device_effects = effects_for_event(row["settings"], data, now=now, audio_available=audio_capable()) if payload.origin == "contact" else []
        if device_effects:
            from app.subscription_audience_store import preferences
            contact = await preferences(db, row["tenant_id"], data.get("phone"))
            device_effects = [effect for effect in device_effects if _contact_effect_allowed(effect, contact)]
        for index, effect in enumerate(device_effects):
            effect_id = await _insert_effect(db, row, event_id, str(index), effect,
                previous=rejected_call if effect["purpose"] == "call_reply" else None)
            if effect["type"] == "reject_call":
                rejected_call = effect_id
        if row["settings"]["webhook"]["enabled"] and payload.origin == "contact" and payload.kind in {"text", "audio", "call", "status"}:
            body = {"id": str(event_id), "device_id": str(row["id"]), "type": payload.kind,
                    "occurred_at": payload.occurred_at.isoformat(),
                    "data": {key: data[key] for key in ("phone", "name", "text", "message_id", "audio", "call_id", "call_from") if data.get(key) is not None}}
            if payload.kind == "status":
                body["data"] = _safe_runtime(status_data)
            await _insert_effect(db, row, event_id, "webhook", {"type": "webhook", "purpose": "webhook",
                "payload": {"url": row["settings"]["webhook"]["url"], "event_id": str(event_id), "body": body}})
        from app.subscription_chatbot_engine import record_event
        await record_event(db, row, transport, event_id, data, fence)
        return jsonable_encoder({"effects": await _event_effects(db, row["id"], event_id), "duplicate": False})


async def admit_outbound_work(db, row, *, bulk_supported=False):
    """Fair turns across modules; no caller chooses an audience or a send."""
    from app.subscription_campaigns import admit_due_campaigns
    from app.subscription_schedule_runtime import admit_due_schedules
    from app.subscription_bulk_runtime import admit_bulk_messages, invalidate_bulk_contacts, reap_outbound_work
    # Reconcile all modules first, including recipients of removed devices.
    # A revoked module cannot leave a stale running row blocking another one.
    await reap_outbound_work(db, row["tenant_id"])
    if not bulk_supported:
        # An older transport may still poll after newer work was admitted.
        # Revocations and terminal receipts remain effective without admitting
        # a bulk sequence that this caller cannot execute.
        await invalidate_bulk_contacts(db, row["tenant_id"])
    turns = (await db.execute(text("""SELECT module FROM (
        SELECT 'campaign' AS module, max(admitted_at) AS last_admitted
          FROM subscription_campaign_recipients WHERE tenant_id=:t
        UNION ALL SELECT 'scheduled',max(admitted_at)
          FROM subscription_schedule_recipients WHERE tenant_id=:t
        UNION ALL SELECT 'bulk',max(admitted_at)
          FROM subscription_bulk_recipients WHERE tenant_id=:t
      ) AS admissions ORDER BY last_admitted ASC NULLS FIRST,module"""),
      {"t": row["tenant_id"]})).scalars().all()
    admit = {"campaign": admit_due_campaigns, "scheduled": admit_due_schedules,
             "bulk": admit_bulk_messages}
    for module in turns:
        if module != "bulk" or bulk_supported:
            await admit[module](db, row)


@router.get(INTERNAL + "/effects/pending")
async def pending_effects(channel_id: UUID, request: Request):
    from app import subscription_chatbot_engine as chatbot
    from app.subscription_campaigns import after_campaign_effect_finish
    from app.subscription_schedule_runtime import after_schedule_effect_finish
    from app.subscription_bulk_runtime import after_bulk_effect_finish
    async with _private_transaction(request) as (db, row, _, _, _):
        if db.info.get("orion_device_profile") == DELIVERY_CONNECTION_PROFILE:
            return await delivery_whatsapp.pending(db,row)
        if db.info.get("orion_device_profile") in CONNECTION_ONLY_PROFILES:
            return {"effects": [], "reconcile": []}
        # This negotiates transport support after the existing authentication;
        # it never grants authority to send. Missing, unknown or repeated
        # versions keep old bridges on the published campaign/schedule path.
        bulk_supported = request.headers.getlist("x-orion-bulk-protocol") == ["1"]
        # An interrupted non-idempotent send is never retried automatically.
        # Webhooks carry a stable event id and may be retried up to three times.
        interrupted = (await db.execute(text("""UPDATE subscription_device_effects SET
            status=CASE WHEN type='webhook' AND attempts<3 THEN 'failed' ELSE 'uncertain' END,
            due_at=clock_timestamp(),error_code='interrupted_attempt'
            WHERE device_id=:d AND status='running' AND authorized_at<clock_timestamp()-interval '180 seconds'
            RETURNING *"""), {"d": row["id"]})).mappings().all()
        for effect in interrupted:
            if effect["type"] == "bulk_action":
                await after_bulk_effect_finish(db, row, effect, effect["status"])
            elif effect["type"] == "scheduled_action":
                await after_schedule_effect_finish(db, row, effect, effect["status"])
            elif effect["type"] == "campaign_action":
                await after_campaign_effect_finish(db, row, effect, effect["status"])
            else:
                await chatbot.after_effect_finish(db, row, effect, effect["status"])
        await chatbot.reap_unreachable(db, row)
        await admit_outbound_work(db, row, bulk_supported=bulk_supported)
        effects = (await db.execute(text("""SELECT e.* FROM subscription_device_effects e
            LEFT JOIN subscription_device_effects p ON p.tenant_id=e.tenant_id AND p.id=e.previous_effect
            LEFT JOIN subscription_chatbot_runs r ON r.tenant_id=e.tenant_id AND r.id=e.chatbot_run_id
            LEFT JOIN subscription_device_effects a ON a.tenant_id=e.tenant_id
                AND a.id=CAST(r.input_context->>'transcription_predecessor' AS uuid)
            WHERE e.device_id=:d AND e.generation=:g AND e.settings_revision=:r AND e.due_at<=clock_timestamp()
              AND e.type<>'transcribe' AND e.expires_at>clock_timestamp()
              AND (e.type<>'bulk_action' OR :bulk_supported)
              AND (e.status='pending' OR e.type='webhook' AND e.status='failed' AND e.attempts<3)
              AND (e.type NOT IN ('chatbot_action','campaign_action','scheduled_action','bulk_action') OR e.previous_effect IS NULL OR p.status='accepted')
              AND (e.type<>'chatbot_action' OR r.input_context->>'transcription_predecessor' IS NULL OR a.status='accepted')
            ORDER BY e.created_at,e.id LIMIT 25"""),
            {"d": row["id"], "g": row["generation"], "r": row["revision"],
             "bulk_supported": bulk_supported})).mappings().all()
        reconcile = (await db.execute(text("""SELECT id AS operation_id,type,device_id,generation,settings_revision,chatbot_revision
            FROM subscription_device_effects WHERE device_id=:d AND generation=:g
              AND type<>'webhook' AND status='uncertain'
              AND (type<>'bulk_action' OR :bulk_supported)
            ORDER BY created_at,id LIMIT 25"""), {"d": row["id"], "g": row["generation"],
                                                 "bulk_supported": bulk_supported})).mappings().all()
        return jsonable_encoder({"effects": [bulk_effect_descriptor(effect) if effect["type"] == "bulk_action"
                                             else scheduled_effect_descriptor(effect) if effect["type"] == "scheduled_action"
                                             else campaign_effect_descriptor(effect) if effect["type"] == "campaign_action"
                                             else chatbot.descriptor(effect) for effect in effects],
                                 "reconcile": [{key: value for key, value in effect.items()
                                                if key != "chatbot_revision" or value is not None} for effect in reconcile]})


def campaign_effect_descriptor(effect):
    return {"operation_id": effect["id"], "type": "campaign_action", "action_type": effect["payload"]["action"]["type"],
            "device_id": effect["device_id"], "generation": effect["generation"],
            "settings_revision": effect["settings_revision"], "due_at": effect["due_at"]}


def scheduled_effect_descriptor(effect):
    # Polling advertises only the operation. Recipient/content are released
    # by the authenticated, current-generation authorization step.
    return {"operation_id": effect["id"], "type": "scheduled_action", "action_type": effect["payload"]["action"]["type"],
            "device_id": effect["device_id"], "generation": effect["generation"],
            "settings_revision": effect["settings_revision"], "due_at": effect["due_at"]}


def bulk_effect_descriptor(effect):
    # Polling advertises only the operation. Recipient/content are released
    # by the authenticated, current-generation authorization step.
    return {"operation_id": effect["id"], "type": "bulk_action", "action_type": effect["payload"]["action"]["type"],
            "device_id": effect["device_id"], "generation": effect["generation"],
            "settings_revision": effect["settings_revision"], "due_at": effect["due_at"]}


async def _effect(db, row, operation_id):
    effect = (await db.execute(text("SELECT * FROM subscription_device_effects WHERE tenant_id=:t AND device_id=:d AND id=:o FOR UPDATE"),
                              {"t": row["tenant_id"], "d": row["id"], "o": operation_id})).mappings().one_or_none()
    if not effect:
        raise fail("DEVICE_NOT_FOUND", 404)
    return dict(effect)


def _current_effect(row, effect):
    return (row["generation"] == effect["generation"] and row["revision"] == effect["settings_revision"]
            and row["removed_at"] is None and effect["expires_at"] > datetime.now(timezone.utc))


async def _policy_still_allows(db, row, effect):
    if effect["purpose"] == delivery_whatsapp.PURPOSE:
        if effect["type"]=="transcribe":
            return (db.info.get("orion_device_profile")==DELIVERY_CONNECTION_PROFILE
                    and await delivery_inbound_media.audio_authorized(db,row,effect))
        return (db.info.get("orion_device_profile") == DELIVERY_CONNECTION_PROFILE
                and await delivery_whatsapp.permits(db,row,effect))
    if effect["type"] == "chatbot_action":
        from app.subscription_chatbot_engine import policy_allows
        return await policy_allows(db, row, effect)
    event = (await db.execute(text("SELECT payload FROM subscription_device_events WHERE tenant_id=:t AND id=:e"),
                             {"t": row["tenant_id"], "e": effect["event_id"]})).scalar_one()
    if effect["type"] == "webhook":
        return row["settings"]["webhook"]["enabled"] and row["settings"]["webhook"]["url"] == effect["payload"]["url"]
    if effect["purpose"] in {"absence", "call_reply", "transcription_reply"} or effect["type"] == "transcribe":
        from app.subscription_audience_store import preferences
        contact = await preferences(db, row["tenant_id"], effect["payload"].get("phone"))
        if not _contact_effect_allowed(effect, contact):
            return False
    if effect["purpose"] == "transcription_reply":
        return row["settings"]["transcription"]["enabled"]
    candidates = effects_for_event(row["settings"], event, audio_available=audio_capable())
    return any(item["purpose"] == effect["purpose"] and item["payload"] == effect["payload"] for item in candidates)


async def _reserve_cooldown(db, row, effect):
    if effect["purpose"] not in {"absence", "call_reply"}:
        return True
    phone = effect["payload"]["phone"]
    if phone == (row["settings"].get("test_phone_e164") or "").lstrip("+"):
        return True  # Only the 24h notice suppression is bypassed for testing.
    from app.subscription_sent_messages import transfer_retry_cooldown
    if await transfer_retry_cooldown(db, row, effect):
        return True
    reserved = (await db.execute(text("""INSERT INTO subscription_device_cooldowns(tenant_id,device_id,phone,effect_id)
        VALUES(:t,:d,:phone,:effect) ON CONFLICT(tenant_id,device_id,phone) DO UPDATE
          SET reserved_at=clock_timestamp(),effect_id=EXCLUDED.effect_id
          WHERE subscription_device_cooldowns.reserved_at<=clock_timestamp()-interval '24 hours'
        RETURNING effect_id"""),
        {"t": row["tenant_id"], "d": row["id"], "phone": phone, "effect": effect["id"]})).scalar_one_or_none()
    return reserved is not None


@router.post(INTERNAL + "/effects/authorize")
async def authorize_effect(channel_id: UUID, payload: EffectRequest, request: Request):
    async with _private_transaction(request) as (db, row, _, owner, fence):
        profile=db.info.get("orion_device_profile")
        if profile == AFFILIATE_WORKSPACE:
            raise fail("WORKSPACE_FEATURE_UNAVAILABLE", 403)
        if payload.device_id is not None:
            _same_snapshot(row, payload.device_id, payload.generation, payload.settings_revision)
        effect = await _effect(db, row, payload.operation_id)
        if (profile == DELIVERY_CONNECTION_PROFILE) != (effect["purpose"] == delivery_whatsapp.PURPOSE):
            raise fail("WORKSPACE_FEATURE_UNAVAILABLE", 403)
        if profile == DELIVERY_CONNECTION_PROFILE and effect["type"] not in {"send_text","transcribe"}:
            raise fail("WORKSPACE_FEATURE_UNAVAILABLE", 403)
        if effect["type"] == "bulk_action":
            from app.subscription_bulk_runtime import authorize_bulk_effect
            return await authorize_bulk_effect(db, row, effect, owner, fence, payload)
        if effect["type"] == "scheduled_action":
            from app.subscription_schedule_runtime import authorize_schedule_effect
            return await authorize_schedule_effect(db, row, effect, owner, fence, payload)
        if effect["type"] == "campaign_action":
            from app.subscription_campaigns import authorize_campaign_effect
            return await authorize_campaign_effect(db, row, effect, owner, fence, payload)
        if effect["type"] == "chatbot_action":
            from app.subscription_chatbot_engine import authorize_effect as authorize_chatbot
            return await authorize_chatbot(db, row, effect, owner, fence, payload)
        if effect["purpose"] == "diagnostic_test":
            from app.subscription_diagnostics import authorize_diagnostic_effect
            return await authorize_diagnostic_effect(db, row, effect, owner, fence, payload)
        denied = {"authorized": False, "operation_id": str(effect["id"])}
        recheck = payload.recheck
        if recheck:
            # Only the original still-running text attempt can renew its final
            # read-only proof. Rechecking never claims, retries or reserves a
            # cooldown, including when policy is withdrawn during preparation.
            eligible = (effect["type"] == "send_text" and effect["status"] == "running"
                and effect["claimed_owner"] == owner and effect["claimed_fence"] == fence)
        else:
            eligible = effect["status"] == "pending" or (effect["type"] == "webhook" and effect["status"] == "failed" and effect["attempts"] < 3)
        if not eligible or effect["due_at"] > datetime.now(timezone.utc):
            return denied
        from app.subscription_sent_messages import message_authority
        if not await message_authority(db, row, effect):
            return denied
        if not _current_effect(row, effect) or not await _policy_still_allows(db, row, effect):
            if not recheck:
                await db.execute(text("UPDATE subscription_device_effects SET status='not_sent',finished_at=clock_timestamp(),error_code='policy_changed' WHERE id=:o"), {"o": effect["id"]})
            return denied
        if effect["previous_effect"]:
            previous = (await db.execute(text("SELECT status FROM subscription_device_effects WHERE id=:o AND tenant_id=:t"),
                                        {"o": effect["previous_effect"], "t": row["tenant_id"]})).scalar_one_or_none()
            if previous != "accepted":
                return denied
        if recheck:
            revoked = (await db.execute(text("""SELECT COALESCE((SELECT revoked FROM subscription_campaign_permissions
                WHERE tenant_id=:t AND phone=:phone),false)"""),
                {"t": row["tenant_id"], "phone": effect["payload"].get("phone")})).scalar_one()
            if revoked:
                return denied
            if effect["purpose"] == delivery_whatsapp.PURPOSE and not await delivery_whatsapp.delivery_handoff.send_slot(row, effect, recheck=True):
                return denied
            return jsonable_encoder({"authorized": True, "operation_id": effect["id"], "type": effect["type"],
                "device_id": row["id"], "generation": row["generation"], "settings_revision": row["revision"],
                "payload": (delivery_whatsapp.authorized_payload(row, effect) if effect["purpose"] == delivery_whatsapp.PURPOSE else effect["payload"]),
                **({"purpose": delivery_whatsapp.PURPOSE} if effect["purpose"] == delivery_whatsapp.PURPOSE else {})})
        if effect["purpose"] == delivery_whatsapp.PURPOSE and effect["type"] == "send_text":
            if not await delivery_whatsapp.delivery_handoff.send_slot(row, effect, recheck=False):
                return denied
        if not await _reserve_cooldown(db, row, effect):
            await db.execute(text("UPDATE subscription_device_effects SET status='not_sent',finished_at=clock_timestamp(),error_code='notice_cooldown' WHERE id=:o"), {"o": effect["id"]})
            return denied
        await db.execute(text("""UPDATE subscription_device_effects SET status='running',attempts=attempts+1,
            authorized_at=clock_timestamp(),claimed_owner=:owner,claimed_fence=:fence WHERE id=:o"""),
            {"o": effect["id"], "owner": owner, "fence": fence})
        return jsonable_encoder({"authorized": True, "operation_id": effect["id"], "type": effect["type"],
            "device_id": row["id"], "generation": row["generation"], "settings_revision": row["revision"],
            "payload": (delivery_whatsapp.authorized_payload(row, effect) if effect["purpose"] == delivery_whatsapp.PURPOSE else effect["payload"]),
            **({"purpose": delivery_whatsapp.PURPOSE} if effect["purpose"] == delivery_whatsapp.PURPOSE else {})})


@router.post(INTERNAL + "/effects/finish")
async def finish_effect(channel_id: UUID, payload: EffectFinish, request: Request):
    from app.subscription_chatbot_engine import after_effect_finish
    async with _private_transaction(request) as (db, row, _, owner, fence):
        profile=db.info.get("orion_device_profile")
        effect = await _effect(db, row, payload.operation_id)
        if (profile == DELIVERY_CONNECTION_PROFILE) != (effect["purpose"] == delivery_whatsapp.PURPOSE):
            raise fail("WORKSPACE_FEATURE_UNAVAILABLE", 403)
        if payload.device_id is not None and (payload.device_id != row["id"]
                or payload.generation != effect["generation"] or payload.settings_revision != effect["settings_revision"]):
            raise fail("DEVICE_CONFLICT")
        if effect["type"] == "chatbot_action" and payload.chatbot_revision != effect["chatbot_revision"]:
            raise fail("DEVICE_CONFLICT")
        if effect["status"] in {"accepted", "not_sent"}:
            return {"operation_id": str(effect["id"]), "state": effect["status"]}
        receipt = (payload.reconcile and effect["type"] != "webhook" and effect["status"] in {"running", "uncertain"}
                   and effect["attempts"] > 0 and effect["generation"] == row["generation"]
                   and payload.state in {"accepted", "not_sent", "uncertain"})
        if not receipt and (effect["status"] != "running" or effect["claimed_owner"] != owner or effect["claimed_fence"] != fence):
            raise fail("DEVICE_CONFLICT")
        if effect["type"] == "transcribe" and payload.state == "accepted":
            raise fail("DEVICE_CONFLICT")  # Only the authenticated audio handler can complete ASR.
        if effect["type"] == "chatbot_action" and effect["payload"]["action"]["type"] == "http" and payload.state == "accepted":
            raise fail("DEVICE_CONFLICT")  # Its result must pass the canonical result/child-effect handler.
        retry = effect["type"] == "webhook" and payload.state in {"failed", "uncertain"} and effect["attempts"] < 3
        state = "failed" if retry else payload.state
        await db.execute(text("""UPDATE subscription_device_effects SET status=:status,provider_id=:provider,error_code=:error,
            due_at=CASE WHEN :retry THEN clock_timestamp()+(:delay * interval '1 second') ELSE due_at END,
            finished_at=CASE WHEN :retry THEN NULL ELSE clock_timestamp() END WHERE id=:o"""),
            {"o": effect["id"], "status": state, "provider": payload.provider_id, "error": payload.error_code,
             "retry": retry, "delay": 5 * effect["attempts"]})
        if effect["type"] == "webhook":
            if payload.state == "accepted":
                await db.execute(text("UPDATE subscription_devices SET webhook_failures=0 WHERE id=:d"), {"d": row["id"]})
            elif not retry:
                await db.execute(text("UPDATE subscription_devices SET webhook_failures=webhook_failures+1 WHERE id=:d"), {"d": row["id"]})
                if row["settings"]["webhook"]["disable_on_failure"] and _current_effect(row, effect):
                    await db.execute(text("""UPDATE subscription_devices SET
                        settings=jsonb_set(settings,'{webhook,enabled}','false'::jsonb),revision=revision+1,
                        updated_at=clock_timestamp() WHERE id=:d"""), {"d": row["id"]})
        if effect["purpose"] == delivery_whatsapp.PURPOSE:
            children = []
            if effect["type"] == "send_text":
                await delivery_whatsapp.delivery_handoff.finish_slot(row, effect, state, payload.provider_id)
            if effect["type"]=="transcribe" and state in {"not_sent","uncertain","failed"}:
                children=await delivery_inbound_media.audio_result(db,row,effect,None)
        elif effect["type"] == "bulk_action":
            from app.subscription_bulk_runtime import after_bulk_effect_finish
            children = await after_bulk_effect_finish(db, row, effect, state)
        elif effect["type"] == "scheduled_action":
            from app.subscription_schedule_runtime import after_schedule_effect_finish
            children = await after_schedule_effect_finish(db, row, effect, state)
        elif effect["type"] == "campaign_action":
            from app.subscription_campaigns import after_campaign_effect_finish
            children = await after_campaign_effect_finish(db, row, effect, state)
        else:
            children = await after_effect_finish(db, row, effect, state)
        return jsonable_encoder({"operation_id": effect["id"], "state": state, **({"effects": children} if children else {})})


async def _audio_authorize(request, device_id, generation, revision, operation_id, seconds, *, phase):
    async with _private_transaction(request, device_id=device_id) as (db, row, _, owner, fence):
        profile=db.info.get("orion_device_profile")
        if profile==AFFILIATE_WORKSPACE:
            raise fail("WORKSPACE_FEATURE_UNAVAILABLE",403)
        _same_snapshot(row, device_id, generation, revision)
        effect = await _effect(db, row, operation_id)
        if (effect["type"] != "transcribe" or effect["status"] != "running" or not _current_effect(row, effect)
                or effect["claimed_owner"] != owner or effect["claimed_fence"] != fence
                or not await _policy_still_allows(db, row, effect)):
            raise fail("DEVICE_CONFLICT")
        if (profile==DELIVERY_CONNECTION_PROFILE)!=(effect["purpose"]==delivery_whatsapp.PURPOSE):
            raise fail("WORKSPACE_FEATURE_UNAVAILABLE",403)
        if phase == "after_provider":
            if effect["audio_reserved_seconds"] <= 0:
                raise fail("DEVICE_CONFLICT")
            return
        if phase != "before_provider" or effect["audio_reserved_seconds"] or not audio_capable():
            raise fail("DEVICE_CAPABILITY_UNAVAILABLE")
        if not math.isfinite(seconds) or not 0 < seconds <= (delivery_inbound_media.MAX_AUDIO_SECONDS if profile==DELIVERY_CONNECTION_PROFILE else row["settings"]["transcription"]["max_minutes"]*60):
            raise fail("DEVICE_CAPABILITY_UNAVAILABLE")
        # Provider minimum is ten seconds per request. This is a technical
        # reservation, never a customer invoice, credit or subscription grant.
        amount = max(10, math.ceil(seconds))
        busy = (await db.execute(text("""SELECT id FROM subscription_device_effects
            WHERE tenant_id=:t AND type='transcribe' AND status='running'
              AND audio_reserved_seconds>0 AND authorized_at>clock_timestamp()-interval '180 seconds'
            LIMIT 1"""), {"t": row["tenant_id"]})).scalar_one_or_none()
        if busy:
            raise HTTPException(429, {"code": "DEVICE_AUDIO_BUSY", "message": "Há uma transcrição em andamento. Aguarde a conclusão."})
        # One global advisory lock makes the sum and tenant reservation atomic.
        # Only this module uses it, and no provider I/O occurs while held.
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('subscription-device-asr-quota-v1',0))"))
        day = datetime.now(timezone.utc).date()
        used = (await db.execute(text("""SELECT COALESCE(sum(reserved_seconds),0) AS total,
            COALESCE(sum(reserved_seconds) FILTER(WHERE tenant_id=:t),0) AS tenant
            FROM subscription_device_audio_usage WHERE usage_day=:day"""), {"t": row["tenant_id"], "day": day})).mappings().one()
        if (used["tenant"] + amount > _budget("SUBSCRIPTION_DEVICE_ASR_DAILY_SECONDS")
                or used["total"] + amount > _budget("SUBSCRIPTION_DEVICE_ASR_GLOBAL_DAILY_SECONDS")):
            raise HTTPException(429, {"code": "DEVICE_AUDIO_QUOTA", "message": "O limite diário de transcrição foi atingido."})
        await db.execute(text("""INSERT INTO subscription_device_audio_usage(tenant_id,usage_day,reserved_seconds,attempts)
            VALUES(:t,:day,:amount,1) ON CONFLICT(tenant_id,usage_day) DO UPDATE SET
              reserved_seconds=subscription_device_audio_usage.reserved_seconds+EXCLUDED.reserved_seconds,
              attempts=subscription_device_audio_usage.attempts+1"""), {"t": row["tenant_id"], "day": day, "amount": amount})
        await db.execute(text("UPDATE subscription_device_effects SET audio_reserved_seconds=:amount WHERE id=:o"),
                         {"amount": amount, "o": operation_id})


@router.post(INTERNAL + "/delivery-attachment")
async def inspect_delivery_attachment(channel_id: UUID, request: Request):
    try:
        d=UUID(request.headers["x-orion-device-id"])
        g=UUID(request.headers["x-orion-device-generation"])
        rev=int(request.headers["x-orion-device-revision"])
        phone=request.headers["x-orion-phone"]
        if not re.fullmatch(r"[1-9][0-9]{7,14}",phone):
            raise ValueError()
    except (KeyError,ValueError,TypeError):
        raise HTTPException(401,"Mídia não autorizada") from None
    async def authorized():
        async with _private_transaction(request,device_id=d) as (db,row,_,_,_):
            _same_snapshot(row,d,g,rev)
            if db.info.get("orion_device_profile")!=DELIVERY_CONNECTION_PROFILE or not delivery_whatsapp.enabled(row):
                raise fail("WORKSPACE_FEATURE_UNAVAILABLE",403)
            revoked=await db.scalar(text("SELECT revoked FROM subscription_campaign_permissions WHERE tenant_id=:t AND phone=:p"),
                                    {"t":row["tenant_id"],"p":phone})
            if revoked:
                raise fail("WORKSPACE_FEATURE_UNAVAILABLE",403)
    await authorized()
    result=await delivery_inbound_media.read_attachment(request)
    await authorized()
    return result


@router.post(INTERNAL + "/audio")
async def device_audio(channel_id: UUID, request: Request):
    try:
        device_id = UUID(request.headers["x-orion-device-id"])
        generation = UUID(request.headers["x-orion-device-generation"])
        revision = int(request.headers["x-orion-device-revision"])
        operation_id = UUID(request.headers["x-orion-device-effect"])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(401, "Áudio não autorizado") from None
    async with _private_transaction(request, device_id=device_id) as (db, row, _, owner, fence):
        _same_snapshot(row, device_id, generation, revision)
        effect = await _effect(db, row, operation_id)
        if (effect["type"] != "transcribe" or effect["status"] != "running" or effect["audio_reserved_seconds"]
                or effect["claimed_owner"] != owner or effect["claimed_fence"] != fence
                or not _current_effect(row, effect) or not await _policy_still_allows(db, row, effect)):
            raise fail("DEVICE_CONFLICT")
        minutes = (delivery_inbound_media.MAX_AUDIO_SECONDS//60 if effect["purpose"]==delivery_whatsapp.PURPOSE
                   else row["settings"]["transcription"]["max_minutes"])
    from app.subscription_device_audio import transcribe_audio
    async def authorize(seconds, *, phase):
        await _audio_authorize(request, device_id, generation, revision, operation_id, seconds, phase=phase)
    result = await transcribe_audio(request, max_minutes=minutes, authorize=authorize)
    async with _private_transaction(request, device_id=device_id) as (db, row, _, owner, fence):
        _same_snapshot(row, device_id, generation, revision)
        effect = await _effect(db, row, operation_id)
        if (effect["status"] != "running" or not _current_effect(row, effect)
                or effect["claimed_owner"] != owner or effect["claimed_fence"] != fence
                or not await _policy_still_allows(db, row, effect)):
            raise fail("DEVICE_CONFLICT")
        event = (await db.execute(text("SELECT payload FROM subscription_device_events WHERE tenant_id=:t AND id=:e"),
                                 {"t": row["tenant_id"], "e": effect["event_id"]})).scalar_one()
        duration = result.get("duration_seconds")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or not 0 < duration <= minutes * 60:
            raise fail("DEVICE_CAPABILITY_UNAVAILABLE")
        await db.execute(text("""UPDATE subscription_device_effects SET status='accepted',finished_at=clock_timestamp(),
            audio_duration_seconds=:duration,audio_completed_at=clock_timestamp() WHERE id=:o"""),
            {"o": operation_id, "duration": duration})
        if effect["purpose"]==delivery_whatsapp.PURPOSE:
            children=await delivery_inbound_media.audio_result(db,row,effect,result["text"])
            # The bridge only needs the classified effect. Do not echo customers' transcripts across the broker.
            return jsonable_encoder({"text":"processado","truncated":False,"effects":children})
        if event.get("origin") == "contact":
            from app.subscription_campaigns import record_campaign_optout
            await record_campaign_optout(db, row, {**event, "kind": "text", "text": result["text"]}, effect["event_id"])
        previous = None
        for index, part in enumerate(transcription_parts(row["settings"], event, result["text"])):
            previous = await _insert_effect(db, row, effect["event_id"], f"transcript:{index}",
                {"type": "send_text", "purpose": "transcription_reply", "payload": {"phone": event["phone"], "text": part}},
                previous=previous)
        # Matching uses only the authenticated ASR result. The formatted
        # transcription keeps its own independent enable switch and ledger.
        from app.subscription_chatbot_engine import complete_transcript
        await complete_transcript(db, row, effect["event_id"], result["text"], predecessor=previous)
        return jsonable_encoder({**result, "truncated": False, "effects": await _event_effects(db, row["id"], effect["event_id"])})
