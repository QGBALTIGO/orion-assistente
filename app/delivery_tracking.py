"""Privacy-minimized live position and a signed capability for each delivery."""
import base64,hashlib,hmac,math,os,re,time
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import text

def key():
    secret=os.getenv("PUBLIC_SITE_SIGNING_KEY","")
    if len(secret)<32:raise HTTPException(503,"Acompanhamento indisponível")
    return hmac.digest(secret.encode(),b"orion-delivery-tracking-link:v1","sha256")

def issue(tenant,order,now=None):
    expires=int(time.time() if now is None else now)+172800
    body=f"{order.hex}.{expires}"
    mac=base64.urlsafe_b64encode(hmac.digest(key(),f"{tenant}:{body}".encode(),"sha256")).decode().rstrip("=")
    return f"{body}.{mac}",expires

def verify(tenant,token,now=None):
    if not re.fullmatch(r"[0-9a-f]{32}\.[0-9]{10}\.[a-zA-Z0-9_-]{43}",token):
        raise HTTPException(404,"Pedido indisponível")
    order,expiry,mac=token.split(".")
    stamp=int(time.time() if now is None else now)
    expected=base64.urlsafe_b64encode(hmac.digest(key(),f"{tenant}:{order}.{expiry}".encode(),"sha256")).decode().rstrip("=")
    if not hmac.compare_digest(expected,mac) or not stamp<int(expiry)<=stamp+172800:
        raise HTTPException(404,"Pedido indisponível")
    return UUID(hex=order)

def estimate(point,destination):
    # Conservative interval, not road routing or traffic information.
    if not isinstance(destination,dict) or not point:return None
    try:
        lat1,lon1,lat2,lon2=map(float,(point["latitude"],point["longitude"],destination["latitude"],destination["longitude"]))
        if not all(math.isfinite(v) for v in (lat1,lon1,lat2,lon2)) or max(abs(lat1),abs(lat2))>90 or max(abs(lon1),abs(lon2))>180:return None
        a=math.sin(math.radians(lat2-lat1)/2)**2+math.cos(math.radians(lat1))*math.cos(math.radians(lat2))*math.sin(math.radians(lon2-lon1)/2)**2
        km=6371*2*math.asin(math.sqrt(min(1,max(0,a))))
        if km>100:return None
        return {"min_minutes":max(2,math.ceil(km*1.2/35*60)+2),"max_minutes":max(5,math.ceil(km*1.7/15*60)+5),"method":"approximate_distance"}
    except (KeyError,ValueError,TypeError,OverflowError):
        return None

async def current_position(db,tenant,order_id):
    # Only the current stop, only while the verified courier is actively sharing.
    # No identities, other stops, exact location, or stale coordinates leave this boundary.
    row = (await db.execute(text("""
        SELECT round(g.latitude::numeric,3)::double precision AS latitude,
               round(g.longitude::numeric,3)::double precision AS longitude,g.location_at AS observed_at
        FROM delivery_driver_assignments a
        JOIN delivery_driver_access g ON (g.tenant_id,g.courier_id,g.revision)=(a.tenant_id,a.courier_id,a.access_revision)
        JOIN delivery_couriers c ON (c.tenant_id,c.id)=(g.tenant_id,g.courier_id)
        JOIN delivery_order_details d ON (d.tenant_id,d.order_id,d.courier_id)=(a.tenant_id,a.order_id,a.courier_id)
        JOIN commercial_orders o ON (o.tenant_id,o.id)=(a.tenant_id,a.order_id)
        WHERE a.tenant_id=:tenant AND a.order_id=:order AND a.status='accepted'
          AND o.status='dispatched' AND d.mode='delivery' AND c.active AND g.account_id IS NOT NULL
          AND g.available AND g.shift_started_at IS NOT NULL AND g.sharing_key IS NOT NULL
          AND g.location_at>=now()-interval '30 seconds'
          AND g.location_at>=g.shift_started_at
          AND NOT EXISTS (
            SELECT 1 FROM delivery_driver_assignments b
            JOIN commercial_orders bo ON (bo.tenant_id,bo.id)=(b.tenant_id,b.order_id)
            WHERE b.tenant_id=a.tenant_id AND b.courier_id=a.courier_id AND b.order_id<>a.order_id
              AND b.access_revision=a.access_revision AND b.status IN ('accepted','arrived') AND bo.status='dispatched'
              AND (b.status='arrived' OR a.route_position IS NULL OR b.route_position IS NULL OR b.route_position<=a.route_position)
          )
    """), {"tenant": tenant, "order": order_id})).mappings().one_or_none()
    if not row:return None
    data=dict(row)
    destination=await db.scalar(text("SELECT logistics_snapshot->'tracking_destination' FROM delivery_order_details WHERE tenant_id=:t AND order_id=:o"),{"t":tenant,"o":order_id})
    eta=estimate(data,destination)
    if eta:data["eta"]=eta
    return data
