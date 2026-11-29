"""Resolve the workspace from the persisted business niche."""
import os

from fastapi import HTTPException


SUBSCRIPTION_NICHE = "servico_assinaturas"
AFFILIATE_NICHE = "afiliados"
DELIVERY_NICHE = "delivery_distribuicao"
STANDARD_WORKSPACE = "standard"
SUBSCRIPTION_WORKSPACE = "subscription_services"
AFFILIATE_WORKSPACE = "affiliate"
AFFILIATE_WORKSPACE_FEATURES = frozenset({"account.manage", "business.setup"})
SUBSCRIPTION_WORKSPACE_FEATURES = frozenset({"account.manage", "business.setup", "devices.manage", "chatbot.manage", "templates.manage", "sent_messages.manage", "diagnostics.manage", "campaigns.manage", "scheduled_messages.manage", "bulk_messages.manage", "direct_messages.manage", "group_contacts.manage", "group_add.manage", "number_check.manage", "whatsapp_link.manage", "audience.manage", "whatsapp_guidance.view"})


def fiscal_workspace_enabled():
    return os.getenv("ORION_FISCAL_WORKSPACE_ENABLED", "0") == "1"


def delivery_preview_enabled(tenant_id, niche):
    allowed = os.getenv("ORION_DELIVERY_PREVIEW_TENANTS", "").split(",")
    return niche == DELIVERY_NICHE and str(tenant_id) in {value.strip() for value in allowed if value.strip()}


def workspace_profile(niche, *, platform=False):
    if niche == AFFILIATE_NICHE and not platform:
        return AFFILIATE_WORKSPACE
    return (SUBSCRIPTION_WORKSPACE if niche == SUBSCRIPTION_NICHE and not platform
            else STANDARD_WORKSPACE)


def workspace_unavailable(feature=None):
    detail = {"code": "WORKSPACE_FEATURE_UNAVAILABLE",
              "message": "Este recurso ainda não está disponível para Serviço de assinaturas."}
    if feature is not None:
        detail["feature"] = feature
    return HTTPException(403, detail)


def require_standard_workspace(state, feature=None):
    if state and state.get("workspace_profile") == AFFILIATE_WORKSPACE:
        raise HTTPException(403, {"code": "WORKSPACE_FEATURE_UNAVAILABLE",
            "message": "Este recurso pertence aos outros nichos do Orion.", "feature": feature})
    if state and state.get("workspace_profile") == SUBSCRIPTION_WORKSPACE:
        raise workspace_unavailable(feature)
