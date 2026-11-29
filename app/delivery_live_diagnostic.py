"""Bounded private Delivery diagnostic: only database and bridge reads."""
import asyncio
import json
import logging
import os
from urllib.parse import urlsplit
from sqlalchemy import text
from app.catalog_api import support_session_factory
from app import qr_channels as channels

LOG = logging.getLogger("orion.delivery_connection")
STATES = {"starting","connecting","reconnecting","qr_ready","qr_delayed","qr_expired",
          "pairing","pair_expired","connected","stopped","disconnected","disabled",
          "logged_out","needs_attention","error","degraded","unavailable",
          "pending","running","uncertain","succeeded","failed","removed","removing"}
REASONS = {"auth_state_unavailable","inspect_session_state","lease_lost","qr_delayed",
           "connection_not_active","transport_uncertain","operation_not_started",
           "DEVICE_OPERATION_UNAVAILABLE","inspect_provider_restriction","inspect_client_compatibility",
           "inspect_session_ownership","retry_connection","provider_rejected","logged_out",
           "channel_stopped","outbound_preparation_failed","ingress_storage_unavailable",
           "reconnecting","connected","stopped","conflict","forbidden"}
def enum(value, allowed):
    return value if isinstance(value,str) and value in allowed else None if value is None else "other"
async def bridge_read(row, command):
    try:
        value = await asyncio.wait_for(channels._bridge_control(dict(row), command, "GET"), 8)
        health=value.get("connection_health")
        health=health if isinstance(health,dict) else {}
        return {"ok":True,"status":enum(value.get("status"),STATES),
                "recorded":value.get("recorded") if isinstance(value.get("recorded"),bool) else None,
                "scope_matches":str(value.get("device_id"))==str(row["device_id"]) and str(value.get("generation"))==str(row["device_generation"]) and value.get("settings_revision")==row["device_revision"],
                "fence_matches":value.get("fence")==row["fence"],
                "error":enum(value.get("error_code"),REASONS),
                "health":enum(health.get("state"),STATES),
                "reason":enum(health.get("reason"),REASONS),
                "action":enum(health.get("action"),REASONS),
                "disconnect_code":health.get("disconnect_code") if type(health.get("disconnect_code")) is int else None,
                "qr_available":bool(value.get("image")) if command=="device/qr" else None}
    except Exception as exc:
        return {"ok":False,"category":type(exc).__name__,"http":getattr(exc,"status_code",None),
                "known_error":getattr(exc,"detail",None) if isinstance(getattr(exc,"detail",None),str) and exc.detail in (
                "Integração WhatsApp ainda não configurada","Credencial indisponível","Operação do canal indisponível; atualize o estado","Serviço WhatsApp temporariamente inacessível") else None}
async def snapshot():
    try:
        async with support_session_factory()() as db:
            async with db.begin():
                await db.execute(text("SET TRANSACTION READ ONLY"))
                rows=(await db.execute(text("""
                  SELECT c.*, d.id AS device_id,d.generation AS device_generation,d.revision AS device_revision,
                    d.status AS device_status,d.runtime->>'status' AS runtime_status,
                    o.id AS op_id,o.action AS op_action,o.status AS op_status,o.error_code AS op_error,
                    o.started_at IS NOT NULL AS op_started,
                    EXTRACT(epoch FROM clock_timestamp()-o.created_at)::int AS op_age,
                    c.lease_expires_at>clock_timestamp() AS lease_live
                  FROM subscription_devices d JOIN qr_channels c ON c.id=d.channel_id
                  JOIN business_onboarding b ON b.tenant_id=d.tenant_id
                  LEFT JOIN LATERAL (SELECT * FROM subscription_device_operations x
                    WHERE x.device_id=d.id AND x.tenant_id=d.tenant_id
                    ORDER BY (x.status IN ('pending','running','uncertain')) DESC,x.created_at DESC LIMIT 1) o ON true
                  WHERE d.removed_at IS NULL AND b.configuration->>'niche'='delivery_distribuicao'
                  ORDER BY (o.status IN ('pending','running','uncertain')) DESC NULLS LAST,d.updated_at DESC LIMIT 5
                """))).mappings().all()
        async def inspect(row):
            result=await asyncio.gather(bridge_read(row,"device/status"),
                bridge_read(row,"device/operations/"+str(row["op_id"])) if row["op_id"] else asyncio.sleep(0,result=None))
            data={"device_status":enum(row["device_status"],STATES),"runtime_status":enum(row["runtime_status"],STATES),
                  "revision":row["device_revision"],"enabled":row["enabled"],"lease_live":row["lease_live"],
                  "op_action":enum(row["op_action"],{"connect","restart","relink","pair","remove"}),
                  "op_status":enum(row["op_status"],STATES),"op_error":enum(row["op_error"],REASONS),
                  "op_started":row["op_started"],"op_age":row["op_age"],"bridge_status":result[0],"bridge_receipt":result[1]}
            if result[0].get("status") in ("qr_ready","qr_delayed","pair_expired"):
                data["bridge_qr"]=await bridge_read(row,"device/qr")
            return data
        records=await asyncio.gather(*(inspect(row) for row in rows))
        bridge=urlsplit(os.getenv("QR_BRIDGE_URL",""))
        LOG.warning("orion_delivery_live_diag %s",json.dumps({"channels_enabled":os.getenv("QR_CHANNELS_ENABLED")=="1",
          "bridge_host":bridge.hostname if bridge.hostname and bridge.hostname.endswith(".railway.internal") else "invalid",
          "bridge_port":bridge.port,"count":len(rows),"devices":records},ensure_ascii=False))
    except Exception as exc:
        LOG.warning("orion_delivery_live_diag_error category=%s",type(exc).__name__)
