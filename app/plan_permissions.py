"""One local entitlement resolver shared by HTTP, domain transactions and jobs.

Commercial records remain independent of manual grants. No provider HTTP or
account/session mutation belongs in this module.
"""
from contextlib import asynccontextmanager
from contextvars import ContextVar
import base64
import binascii
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from app.plan_catalog import ALL_FEATURES, CODES, PLAN_FEATURES, RECOVERY_FEATURES
from app.workspace_policy import (AFFILIATE_WORKSPACE, AFFILIATE_WORKSPACE_FEATURES, SUBSCRIPTION_WORKSPACE, SUBSCRIPTION_WORKSPACE_FEATURES,
                                  delivery_preview_enabled, require_standard_workspace, workspace_profile,
                                  workspace_unavailable)

LOCK_PREFIX = "orion-plan-v1:"


def _date(value):
    if value is None:
        return None
    try:
        result = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return result.astimezone(timezone.utc) if result.tzinfo is not None else None
    except (ValueError, TypeError):
        return None


def _future(value, now):
    parsed = _date(value)
    return parsed is not None and parsed > now


def derive_plan(snapshot, now=None):
    """Pure authority decision. Unknown/unverified commercial codes grant nothing."""
    now = now or datetime.now(timezone.utc)
    manual, commercial, trial = (snapshot.get(key) for key in ("manual", "commercial", "trial"))
    scheduled = snapshot.get("manual_schedule")
    scheduled_from = _date(scheduled.get("started_at")) if isinstance(scheduled, dict) else None
    if scheduled_from is not None and scheduled_from <= now:
        manual, scheduled = scheduled, None
    used = max(0, int(snapshot.get("active_professionals") or 0))
    manual_code = manual.get("plan_code") if isinstance(manual, dict) else None
    manual_valid = bool(manual_code in CODES and _date(manual.get("started_at")) is not None
        and _date(manual["started_at"]) <= now
        and (manual.get("expires_at") is None or _future(manual["expires_at"], now)))
    manual_view = ({"plan_code": manual_code, "started_at": manual.get("started_at"),
                    "expires_at": manual.get("expires_at"), "active": manual_valid} if manual_code else None)
    code, source, status, until = None, "none", "no_access", None
    platform = snapshot.get("platform_workspace") is True
    billing = snapshot.get("confirmed_billing") or {}
    financial_hold = bool(billing.get("hold")) or (
        snapshot.get("niche") == "barbearia" and os.getenv("ORION_BARBER_PLAN_CYCLE", "0") == "1"
        and isinstance(commercial, dict) and commercial.get("cakto_bound") is True
        and commercial.get("status") == "suspended")
    if platform:
        source, status = "platform_admin", "active"
    elif financial_hold:
        status = "suspended"
    elif manual_valid:
        code, source, status, until = manual_code, "manual", "active", manual.get("expires_at")
    elif isinstance(commercial, dict):
        mapped = next((key for key, value in CODES.items() if value["db_code"] == commercial.get("code")), None)
        last_paid = _date(commercial.get("last_verified_payment_at"))
        paid_until = _date(commercial.get("grace_until"))
        active_paid_until = (last_paid + timedelta(days=30)
                             if last_paid is not None and last_paid <= now else None)
        if active_paid_until and billing.get("channel") == "cakto" and _date(billing.get("paid_at")) == last_paid:
            active_paid_until = _date(billing.get("period_ends_at")) or active_paid_until
        # Cancellation stops renewal, not an already paid, bank-verified
        # 30-day period. The lifecycle writer supplies its exact end; neither
        # a missing date nor an arbitrary future grace can extend this access.
        canceled_paid = bool(commercial.get("status") == "canceled" and last_paid and last_paid <= now and paid_until
                             and now < paid_until <= active_paid_until)
        paid_valid = (mapped is not None and commercial.get("cakto_bound") is True
            and last_paid is not None and last_paid <= now
            and (commercial.get("status") == "active" and active_paid_until > now or
                 commercial.get("status") == "past_due" and bool(paid_until and now < paid_until <= active_paid_until)
                 or canceled_paid))
        if paid_valid:
            code, source, status = mapped, "cakto", "active"
            until = commercial.get("grace_until") if commercial.get("status") in {"past_due", "canceled"} else active_paid_until
        else:
            status = commercial.get("status") if commercial.get("status") in {"past_due", "suspended", "canceled"} else "no_access"
            if (mapped and commercial.get("cakto_bound") is True and last_paid is not None and last_paid <= now
                    and commercial.get("status") == "active" and active_paid_until <= now):
                status = "expired"
    # Prepaid Pix is a separate verified commercial grant, never a provider
    # subscription. Manual admin grants and active recurring contracts win.
    prepaid = snapshot.get("prepaid")
    if (source == "none" and not financial_hold and isinstance(prepaid, dict)
            and prepaid.get("plan_code") in CODES
            and _date(prepaid.get("last_verified_payment_at")) is not None
            and _date(prepaid["last_verified_payment_at"]) <= now
            and _future(prepaid.get("paid_until"), now)):
        code, source, status, until = prepaid["plan_code"], "pix_prepaid", "active", prepaid["paid_until"]
    if source == "none" and not financial_hold and isinstance(trial, dict) and trial.get("status") == "active" and _future(trial.get("ends_at"), now):
        if _date(trial.get("started_at")) is not None and _date(trial["started_at"]) <= now:
            code, source, status, until = "essencial", "trial", "active", trial["ends_at"]
    if (source == "none" and status == "no_access"
            and isinstance(prepaid,dict) and prepaid.get("plan_code") in CODES
            and _date(prepaid.get("paid_until")) is not None
            and not _future(prepaid["paid_until"],now)):
        status = "expired"
    if source == "none" and status == "no_access" and ((manual_view and not manual_valid) or
            isinstance(trial, dict) and trial.get("status") in {"expired", "active"}):
        status = "expired"
    active = source != "none" and snapshot.get("tenant_status") == "active"
    if source != "none" and not active:
        status = "tenant_inactive"
    features = sorted(ALL_FEATURES if platform and active else
                      (PLAN_FEATURES.get(code, frozenset()) if active else frozenset()) | RECOVERY_FEATURES)
    profile = workspace_profile(snapshot.get("niche"), platform=platform)
    if profile == AFFILIATE_WORKSPACE:
        features = sorted(AFFILIATE_WORKSPACE_FEATURES)
        if snapshot.get("tenant_status") == "active":
            features.append("devices.manage")
            features.sort()
    elif profile == SUBSCRIPTION_WORKSPACE:
        # Keep commercial history intact. A grant never enables another
        # niche's operations while its own workspace is being prepared.
        features = sorted(SUBSCRIPTION_WORKSPACE_FEATURES)
        if snapshot.get("tenant_status") != "active":
            # New subscription modules must also close when the company stops
            # being active; only account recovery and setup remain available.
            features = [feature for feature in features if feature in {"account.manage", "business.setup"}]
    delivery_preview = not platform and delivery_preview_enabled(snapshot.get("tenant_id"), snapshot.get("niche"))
    if delivery_preview and snapshot.get("tenant_status") == "active" and not financial_hold:
        features = sorted(set(features) | {"clients.manage", "finance.basic", "devices.manage"})
    maximum = CODES[code]["max_professionals"] if code else None
    result = {"code": code, "name": "Administração Orion" if platform else CODES[code]["name"] if code else "Sem plano ativo",
        "source": source, "status": status, "active": active, "valid_until": until,
        "version": int(snapshot.get("version") or 0), "platform_workspace": platform,
        "workspace_profile": profile,
        # Server-verified UI context only. It grants no clinical or billing permissions.
        "business_niche": "odontologia" if snapshot.get("niche") == "odontologia" and not platform else None,
        "layout_modes": ["classic", "app"] if not platform and (
            snapshot.get("niche") == "barbearia" or profile in {AFFILIATE_WORKSPACE, SUBSCRIPTION_WORKSPACE}
        ) else ["classic"],
        "features": features, "permissions": {key: key in features for key in sorted(ALL_FEATURES)},
        "limits": {"max_professionals": maximum, "active_professionals": used,
                   "excess_professionals": max(0, used - maximum) if maximum is not None else 0},
        "manual_assignment": manual_view, "commercial_subscription": commercial, "trial": trial}
    if delivery_preview:
        result["delivery_catalog_preview"] = True
        from app.workspace_policy import fiscal_workspace_enabled
        if fiscal_workspace_enabled() and snapshot.get("tenant_status") == "active" and not financial_hold:
            result["fiscal_workspace"] = True
    if scheduled is not None:
        result["scheduled_manual_assignment"] = scheduled
    if billing:
        result["billing"] = billing
    revision_input = {**result, "tenant_id": str(snapshot.get("tenant_id"))}
    result["revision"] = hashlib.sha256(json.dumps(revision_input, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    return result


async def lock_plan(db, tenant_id, exclusive=False):
    if not isinstance(tenant_id, UUID):
        raise ValueError("Verified tenant UUID required")
    function = "pg_advisory_xact_lock" if exclusive else "pg_advisory_xact_lock_shared"
    await db.execute(text(f"SELECT {function}(hashtextextended(:key,0))"), {"key": LOCK_PREFIX + str(tenant_id)})


async def try_lock_plan(db, tenant_id):
    """Acquire the same shared plan lock without joining PostgreSQL's wait queue."""
    if not isinstance(tenant_id, UUID):
        raise ValueError("Verified tenant UUID required")
    return (await db.execute(text("SELECT pg_try_advisory_xact_lock_shared(hashtextextended(:key,0))"),
                             {"key": LOCK_PREFIX + str(tenant_id)})).scalar_one()


def dental_environment_ready():
    """Infrastructure readiness is not an entitlement or clinical credential."""
    if (os.getenv("ORION_DENTAL_CLINIC_ENABLED", "0") != "1"
            or os.getenv("ORION_DENTAL_0076_RELEASE_ENABLED", "0") != "1"):
        return False
    try:
        key = base64.b64decode(os.getenv("DENTAL_DATA_KEY_B64", ""), validate=True)
    except (ValueError, binascii.Error):
        return False
    return len(key) == 32


async def plan_state(db, tenant_id, lock="shared"):
    if lock not in {"shared", "exclusive", None}:
        raise ValueError("Invalid plan lock")
    if lock:
        await lock_plan(db, tenant_id, exclusive=lock == "exclusive")
    snapshot = (await db.execute(text("""SELECT public.orion_plan_snapshot(:tenant)
        || jsonb_build_object('niche', (SELECT configuration->>'niche'
            FROM public.business_onboarding WHERE tenant_id=:tenant),
            'manual_schedule', public.orion_manual_schedule(:tenant),
            'confirmed_billing', public.orion_confirmed_billing_snapshot(:tenant))"""),
        {"tenant": tenant_id})).scalar_one()
    if snapshot is None:
        raise HTTPException(404, "Empresa não encontrada")
    # Provider-neutral prepaid access is SECURITY DEFINER + tenant scoped;
    # app_runtime never receives direct SELECT on billing tables.
    prepaid = (await db.execute(
        text("SELECT public.orion_prepaid_plan_snapshot(:tenant)"),
        {"tenant":tenant_id}
    )).scalar_one_or_none()
    state = derive_plan({**snapshot, "prepaid": prepaid})
    state["dental_clinical_enabled"] = (
        state.get("business_niche") == "odontologia"
        and state.get("active") is True
        and dental_environment_ready()
    )
    if state["dental_clinical_enabled"]:
        # Cause the open panel to reconcile when the rollout turns on.
        state["revision"] = hashlib.sha256(
            (state["revision"] + "|dental-clinical-enabled-v1").encode()
        ).hexdigest()
    return state


@dataclass(frozen=True)
class PlanScope:
    tenant_id: UUID
    features: frozenset[str]
    exclusive: bool = False
    bypass: bool = False
    workspace_allowed: bool = True


_scope = ContextVar("orion_plan_scope", default=None)


def bind_feature(tenant_id, feature, exclusive=False, bypass=False, workspace_allowed=True):
    if not isinstance(tenant_id, UUID) or feature not in ALL_FEATURES:
        raise ValueError("Verified plan context required")
    current = _scope.get()
    if current and current.tenant_id != tenant_id:
        raise HTTPException(403, "Contexto de empresa inválido")
    features = (current.features if current else frozenset()) | {feature}
    return _scope.set(PlanScope(tenant_id, frozenset(features), exclusive or bool(current and current.exclusive),
                               bypass or bool(current and current.bypass),
                               workspace_allowed and (current is None or current.workspace_allowed)))


def reset_feature(token):
    _scope.reset(token)


def _bypass(tenant_id):
    scope = _scope.get()
    return bool(scope and scope.tenant_id == tenant_id and scope.bypass)


async def require_feature(db, tenant_id, feature, lock="shared"):
    if feature not in ALL_FEATURES:
        raise HTTPException(403, "Funcionalidade não disponível")
    state = await plan_state(db, tenant_id, lock=lock)
    if not _bypass(tenant_id) and not state["permissions"].get(feature, False):
        if state.get("workspace_profile") == SUBSCRIPTION_WORKSPACE:
            raise workspace_unavailable(feature)
        if state["status"] == "tenant_inactive":
            raise HTTPException(409, {"code": "TENANT_INACTIVE", "message":
                "Esta empresa ainda não está ativa para operar. Confira a configuração ou fale com a administração."})
        raise HTTPException(403, {"code": "PLAN_FEATURE_UNAVAILABLE", "feature": feature,
            "message": "Este recurso não está disponível no plano da sua empresa.",
            "plan_code": state["code"], "source": state["source"]})
    return state


async def has_feature(db, tenant_id, feature, lock="shared"):
    state = await plan_state(db, tenant_id, lock=lock)
    return feature in ALL_FEATURES and (_bypass(tenant_id) or state["permissions"].get(feature, False))


async def resolve_plan(tenant_id):
    from app.catalog_api import support_session_factory
    async with support_session_factory()() as db:
        async with db.begin():
            return await plan_state(db, tenant_id)


async def require_tenant_feature(tenant_id, feature):
    from app.catalog_api import support_session_factory
    async with support_session_factory()() as db:
        async with db.begin():
            return await require_feature(db, tenant_id, feature)


async def tenant_has_feature(tenant_id, feature):
    from app.catalog_api import support_session_factory
    async with support_session_factory()() as db:
        async with db.begin():
            return await has_feature(db, tenant_id, feature)


@asynccontextmanager
async def plan_transaction_guard(db, tenant_id):
    scope = _scope.get()
    if scope is None:
        yield
        return
    if scope.tenant_id != tenant_id:
        raise HTTPException(403, "Contexto de empresa inválido")
    if not scope.bypass:
        await lock_plan(db, tenant_id, exclusive=scope.exclusive)
        for feature in sorted(scope.features):
            state = await require_feature(db, tenant_id, feature, lock=None)
            if not scope.workspace_allowed:
                require_standard_workspace(state, feature)
    yield
    if not scope.bypass:
        for feature in sorted(scope.features):
            state = await require_feature(db, tenant_id, feature, lock=None)
            if not scope.workspace_allowed:
                require_standard_workspace(state, feature)
