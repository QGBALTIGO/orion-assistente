"""Driver-specific operations for a verified Orion account, scoped to one courier."""
import re
import math
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL
from typing import Literal

from fastapi import HTTPException
from pydantic import AwareDatetime, Field, StrictBool, StrictInt, field_validator, model_validator
from sqlalchemy import text

from app import commercial_service as commerce, delivery_catalog as catalog, delivery_logistics as logistics
from app import delivery_route_batches as route_batches, delivery_fleet as fleet
from app import email_outbox, email_transport
from app.business_profile_schemas import ProfileModel
from app.commercial_schemas import IdempotencyKey
from app.delivery_payments import ReceivedMethod, Tender
from app.management_models import audit
from app.tenant_access import TenantAccess


class Grant(ProfileModel):
    email: str | None = Field(default=None,max_length=254)
    expected_revision: StrictInt = Field(ge=0)

    @field_validator("email")
    @classmethod
    def valid_email(cls,value):
        if value is None: return None
        try:
            return email_transport.normalize_recipient(value)
        except ValueError:
            raise ValueError("Informe um e-mail válido para o entregador") from None


class Enroll(logistics.CourierCreate):
    email: str = Field(min_length=5,max_length=254)

    @field_validator("email")
    @classmethod
    def enrollment_email(cls,value):
        value=Grant.valid_email(value)
        if not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+",value):
            raise ValueError("Informe um e-mail válido")
        return value


class Shift(ProfileModel):
    state: Literal["available","unavailable","off"]


class Position(ProfileModel):
    sharing_key: UUID
    latitude: float = Field(ge=-90,le=90,allow_inf_nan=False)
    longitude: float = Field(ge=-180,le=180,allow_inf_nan=False)
    observed_at: AwareDatetime


class StartPosition(ProfileModel):
    sharing_key: UUID


async def start_position(db,tenant,person,payload=None):
    if not person["shift_started_at"] or not person["available"]: raise HTTPException(409,"Fique disponível para compartilhar a posição.")
    key=payload.sharing_key if payload else uuid4()
    if payload:
        current=(await db.execute(text("""SELECT sharing_key,location_at FROM delivery_driver_access
            WHERE tenant_id=:t AND courier_id=:c"""),{"t":tenant,"c":person["courier_id"]})).mappings().one()
        if current["sharing_key"]==key:
            # Reloads and ambiguous network responses must not discard a valid fix.
            return {"sharing_key":key}
        if current["sharing_key"] and current["location_at"] and current["location_at"]>=commerce.now_utc()-timedelta(seconds=30):
            raise HTTPException(409,{"code":"gps_in_use","message":"GPS ativo em outro dispositivo."})
    await db.execute(text("""UPDATE delivery_driver_access SET sharing_key=:key,latitude=NULL,longitude=NULL,location_at=NULL
        WHERE tenant_id=:t AND courier_id=:c"""),{"t":tenant,"c":person["courier_id"],"key":key})
    return {"sharing_key":key}


async def set_position(db,tenant,person,payload):
    if not person["shift_started_at"] or not person["available"]: raise HTTPException(409,"Fique disponível para compartilhar a posição.")
    now=commerce.now_utc()
    if payload.observed_at < max(person["shift_started_at"],now-timedelta(seconds=30)) or payload.observed_at>now+timedelta(seconds=10):
        raise HTTPException(422,"A posição precisa ter sido observada recentemente, durante o expediente.")
    updated=await db.scalar(text("""UPDATE delivery_driver_access SET latitude=:lat,longitude=:lon,location_at=:stamp
        WHERE tenant_id=:t AND courier_id=:c AND available AND sharing_key=:key AND (location_at IS NULL OR location_at<:stamp) RETURNING true"""),
        {"t":tenant,"c":person["courier_id"],"lat":payload.latitude,"lon":payload.longitude,"stamp":payload.observed_at,"key":payload.sharing_key})
    if not updated:
        same=await db.scalar(text("""SELECT true FROM delivery_driver_access
            WHERE tenant_id=:t AND courier_id=:c AND available AND sharing_key=:key"""),
            {"t":tenant,"c":person["courier_id"],"key":payload.sharing_key})
        if same:
            # Idempotent replay / out-of-order fix: never overwrite the newest position.
            return {"ok":True,"accepted":False}
        raise HTTPException(409,{"code":"gps_session_changed","message":"A sessão de GPS mudou."})
    return {"ok":True,"accepted":True}


class StopPosition(ProfileModel):
    sharing_key: UUID


async def clear_position(db,tenant,person,payload=None):
    # The OS notification's Stop action and legacy clients now pause availability
    # too. A delayed stop with an obsolete key cannot pause a newer device.
    paused=await db.scalar(text("""UPDATE delivery_driver_access
        SET available=false,latitude=NULL,longitude=NULL,location_at=NULL,sharing_key=NULL
        WHERE tenant_id=:t AND courier_id=:c AND (CAST(:key AS uuid) IS NULL OR sharing_key=CAST(:key AS uuid))
        RETURNING true"""),{"t":tenant,"c":person["courier_id"],"key":payload.sharing_key if payload else None})
    if paused and person["available"]:
        await audit(db,tenant,"driver_shift_unavailable","delivery_courier",person["courier_id"])
    return {"ok":True,"paused":bool(paused)}


async def positions(db,tenant):
    # This is an operational snapshot, not a GPS provider or a distance estimate.
    # Include only orders and locations belonging to this company.
    queue = """
        SELECT o.id,o.status,d.courier_id,d.scheduled_at,
            CASE WHEN a.status='offered' AND a.expires_at>now() AND o.status='confirmed'
                THEN a.courier_id END AS offered_to,
            CASE WHEN a.status='reserved' AND o.status='confirmed' THEN a.courier_id END AS reserved_to
        FROM commercial_orders o
        JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
        LEFT JOIN delivery_driver_assignments a ON (a.tenant_id,a.order_id)=(o.tenant_id,o.id)
        WHERE o.tenant_id=:t AND o.origin='delivery' AND d.mode='delivery'
            AND o.status IN ('confirmed','dispatched')
    """
    counts=(await db.execute(text(f"""
        WITH queue AS ({queue})
        SELECT count(*) FILTER (WHERE status='confirmed' AND offered_to IS NULL AND reserved_to IS NULL
                    AND (scheduled_at IS NULL OR scheduled_at<=now())) AS waiting_dispatch,
            count(*) FILTER (WHERE offered_to IS NOT NULL) AS waiting_acceptance,
            count(*) FILTER (WHERE reserved_to IS NOT NULL) AS waiting_load,
            count(*) FILTER (WHERE status='dispatched') AS on_route,
            count(*) FILTER (WHERE status='confirmed' AND scheduled_at>now()) AS scheduled,
            count(*) FILTER (WHERE scheduled_at<now()) AS scheduled_past_due,
            count(*) FILTER (WHERE status='dispatched' AND courier_id IS NULL) AS unlinked_on_route,
            now() AS observed_at
        FROM queue
    """),{"t":tenant})).mappings().one()
    rows=(await db.execute(text(f"""
        WITH queue AS ({queue}), workloads AS (
            SELECT courier_id,count(*) AS on_route FROM queue
            WHERE status='dispatched' AND courier_id IS NOT NULL GROUP BY courier_id
        ), offers AS (
            SELECT offered_to AS courier_id,count(*) AS waiting_acceptance FROM queue
            WHERE offered_to IS NOT NULL GROUP BY offered_to
        ), loads AS (
            SELECT reserved_to AS courier_id,count(*) AS waiting_load FROM queue
            WHERE reserved_to IS NOT NULL GROUP BY reserved_to
        )
        SELECT c.name,a.courier_id,a.available,a.shift_started_at,
            CASE WHEN a.available AND a.sharing_key IS NOT NULL AND a.location_at>=now()-interval '30 seconds' THEN a.latitude END AS latitude,
            CASE WHEN a.available AND a.sharing_key IS NOT NULL AND a.location_at>=now()-interval '30 seconds' THEN a.longitude END AS longitude,
            CASE WHEN a.available AND a.sharing_key IS NOT NULL THEN a.location_at END AS location_at,
            a.location_at<now()-interval '30 seconds' AS stale,
            coalesce(w.on_route,0) AS on_route,coalesce(f.waiting_acceptance,0) AS waiting_acceptance,
            coalesce(l.waiting_load,0) AS waiting_load
        FROM delivery_driver_access a JOIN delivery_couriers c
            ON (c.tenant_id,c.id)=(a.tenant_id,a.courier_id)
        LEFT JOIN workloads w ON w.courier_id=a.courier_id
        LEFT JOIN offers f ON f.courier_id=a.courier_id
        LEFT JOIN loads l ON l.courier_id=a.courier_id
        WHERE a.tenant_id=:t AND c.active AND a.shift_started_at IS NOT NULL
        ORDER BY a.available DESC,coalesce(w.on_route,0)+coalesce(f.waiting_acceptance,0),lower(c.name),c.id
    """),{"t":tenant})).mappings().all()
    return {"items":[dict(r) for r in rows],"summary":{**dict(counts),
        "in_shift":len(rows),"available":sum(bool(r["available"]) for r in rows),
        "fresh_positions":sum(r["location_at"] is not None and r["stale"] is False for r in rows)}}


class Action(ProfileModel):
    action: Literal["accept","refuse","arrive","complete","absent"]
    expected_revision: StrictInt = Field(ge=1)
    payment_method: ReceivedMethod | None = None
    tenders: list[Tender] = Field(default_factory=list, max_length=3)
    received: StrictBool = False
    containers_confirmed: StrictBool = False
    returned_to_stock: StrictBool = False
    idempotency_key: IdempotencyKey

    @model_validator(mode='after')
    def validate_tenders(self):
        if self.tenders and (self.action!='complete' or not self.received or self.payment_method is not None or len(self.tenders)<2 or len({t.method for t in self.tenders})!=len(self.tenders)):
            raise ValueError('Confirme duas ou mais formas distintas de pagamento na conclusão.')
        if any(t.method=='pix' for t in self.tenders):
            raise ValueError('Pix exige conferência do proprietário; não registre Pix misto pelo entregador.')
        return self


async def grant_state(db,tenant,courier):
    await logistics.active_courier(db,tenant,courier)
    row=(await db.execute(text("""SELECT email,revision,shift_started_at,available FROM delivery_driver_access
        WHERE tenant_id=:t AND courier_id=:c"""),{"t":tenant,"c":courier})).mappings().first()
    result = dict(row) if row else {"email":None,"revision":0,"shift_started_at":None,"available":False}
    delivery = (await email_outbox.courier_invitation_delivery(db,tenant,courier,result["revision"])
                if result["email"] else email_outbox.delivery_result("manual"))
    return {**result,"portal_path":f"/entregador/{tenant}","email_delivery":delivery}


async def set_grant(db,tenant,access,courier,payload):
    await logistics.lock_policy(db,tenant,exclusive=True)
    person = await logistics.active_courier(db,tenant,courier,lock=True)
    prior = (await db.execute(text("SELECT email,revision FROM delivery_driver_access WHERE tenant_id=:t AND courier_id=:c"),
                              {"t":tenant,"c":courier})).mappings().first()
    if prior and prior["revision"] == payload.expected_revision and prior["email"] == payload.email:
        return await grant_state(db,tenant,courier)
    # Security revocation is never blocked by cargo; physical load stays recorded.
    await route_batches.release_reservations(db,tenant,courier)
    args={"t":tenant,"c":courier,"email":payload.email,"actor":access.account_id,"rev":payload.expected_revision}
    if payload.expected_revision==0:
        revision=await db.scalar(text("""INSERT INTO delivery_driver_access(tenant_id,courier_id,email,updated_by)
            VALUES (:t,:c,:email,:actor) ON CONFLICT(tenant_id,courier_id) DO NOTHING RETURNING revision"""),args)
    else:
        revision=await db.scalar(text("""UPDATE delivery_driver_access SET email=:email,account_id=NULL,updated_by=:actor,
            revision=revision+1,shift_started_at=NULL,available=false,latitude=NULL,longitude=NULL,location_at=NULL,sharing_key=NULL
            WHERE tenant_id=:t AND courier_id=:c AND revision=:rev RETURNING revision"""),args)
    if revision is None: raise HTTPException(409,"O vínculo mudou. Abra o cadastro novamente.")
    await audit(db,tenant,"driver_access_changed","delivery_courier",courier)
    result = await grant_state(db,tenant,courier)
    if payload.email:
        business = await db.scalar(text("SELECT name FROM tenants WHERE id=:t"),{"t":tenant})
        result["email_delivery"] = await email_outbox.enqueue_courier_invite(
            db,tenant_id=tenant,courier_id=courier,revision=revision,recipient=payload.email,
            business_name=business,courier_name=person["name"])
    return result


async def identity(db,tenant,claims):
    if claims.get("role")!="member" or claims.get("maintenance") or claims.get("email_verified") is not True:
        raise HTTPException(403,"Use a conta pessoal com e-mail verificado liberada para as entregas.")
    from app.workspace_policy import delivery_preview_enabled
    await commerce.tenant_exists(db,tenant,active=True)
    niche=await db.scalar(text("SELECT configuration->>'niche' FROM business_onboarding WHERE tenant_id=:t"),{"t":tenant})
    if not delivery_preview_enabled(tenant,niche): raise HTTPException(403,"Área do entregador indisponível.")
    account=UUID(str(claims["account_id"]))
    row=(await db.execute(text("""SELECT a.courier_id,a.account_id,a.shift_started_at,a.available,a.revision,c.name
        FROM delivery_driver_access a JOIN delivery_couriers c ON (c.tenant_id,c.id)=(a.tenant_id,a.courier_id)
        WHERE a.tenant_id=:t AND c.active AND a.email=:email AND (a.account_id IS NULL OR a.account_id=:account)
        FOR UPDATE OF a FOR SHARE OF c"""),{"t":tenant,"email":str(claims.get("email") or "").strip().lower(),"account":account})).mappings().first()
    if row is None: raise HTTPException(403,"Sua conta não tem acesso às entregas desta empresa.")
    return {**row,"account_id":account}


async def shift(db,tenant,person,payload):
    if payload.state=="unavailable" and not person["shift_started_at"]:
        # A delayed offline pause must not reopen an ended shift.
        return {"state":"off"}
    active=payload.state!="off"
    if active and payload.state=="available":
        vehicle=await fleet.status(db,tenant,person["courier_id"])
        if vehicle["managed"] and not vehicle["active_vehicle"]:
            raise HTTPException(409,vehicle["reason"])
    if not active:
        await fleet.end_shift(db,tenant,person["courier_id"])
    if not active and (route_batches.enabled(tenant) or await db.scalar(text("SELECT 1 FROM delivery_driver_assignments WHERE tenant_id=:t AND courier_id=:c AND status='reserved' LIMIT 1"),{"t":tenant,"c":person['courier_id']})):
        if await route_batches.active_count(db,tenant,person):
            raise HTTPException(409,"Conclua ou libere os pedidos antes de encerrar o expediente.")
    await db.execute(text("""UPDATE delivery_driver_access SET account_id=:account,
        shift_started_at=CASE WHEN :active THEN coalesce(shift_started_at,now()) ELSE NULL END,available=:available,
        latitude=CASE WHEN :available AND available THEN latitude END,longitude=CASE WHEN :available AND available THEN longitude END,
        location_at=CASE WHEN :available AND available THEN location_at END,sharing_key=CASE WHEN :available AND available THEN sharing_key END
        WHERE tenant_id=:t AND courier_id=:c"""),{"t":tenant,"c":person["courier_id"],"account":person["account_id"],"active":active,"available":payload.state=="available"})
    await audit(db,tenant,"driver_shift_"+payload.state,"delivery_courier",person["courier_id"])
    return {"state":payload.state}


async def offer(db,tenant,order,courier):
    ready=await db.scalar(text("""SELECT a.revision FROM delivery_driver_access a JOIN delivery_couriers c
        ON (c.tenant_id,c.id)=(a.tenant_id,a.courier_id) WHERE a.tenant_id=:t AND a.courier_id=:c
        AND c.active AND a.available AND a.shift_started_at IS NOT NULL AND a.account_id IS NOT NULL FOR SHARE OF a,c"""),
        {"t":tenant,"c":courier})
    if not ready: raise HTTPException(409,"O entregador precisa estar em expediente e disponível no aplicativo.")
    await fleet.ensure_order(db,tenant,courier,order)
    expires=await db.scalar(text("""INSERT INTO delivery_driver_assignments(tenant_id,order_id,courier_id,access_revision,status,expires_at)
        VALUES (:t,:o,:c,:rev,'offered',now()+interval '5 minutes')
        ON CONFLICT(tenant_id,order_id) DO UPDATE SET courier_id=excluded.courier_id,status='offered',
            access_revision=excluded.access_revision,offered_at=now(),updated_at=now(),expires_at=excluded.expires_at,
            route_batch_id=NULL,route_position=NULL
        WHERE delivery_driver_assignments.status IN ('refused','released') OR
            (delivery_driver_assignments.status='offered' AND delivery_driver_assignments.expires_at<=now())
        RETURNING expires_at"""),{"t":tenant,"o":order,"c":courier,"rev":ready})
    if expires is None: raise HTTPException(409,"Já existe uma atribuição ativa para este pedido.")
    return expires


async def release(db,tenant,order,*,require_offer=False):
    status=await db.scalar(text("""UPDATE delivery_driver_assignments SET status='released',updated_at=now()
        WHERE tenant_id=:t AND order_id=:o AND status IN ('offered','reserved','accepted','arrived') RETURNING status"""),{"t":tenant,"o":order})
    if require_offer and not status: raise HTTPException(409,"Não há solicitação de aceite para retirar.")


def route_point(value):
    if not isinstance(value,dict):return None
    try:
        lat,lon=float(value["latitude"]),float(value["longitude"])
        if math.isfinite(lat) and math.isfinite(lon) and abs(lat)<=90 and abs(lon)<=180:
            return {"latitude":lat,"longitude":lon}
    except (KeyError,TypeError,ValueError,OverflowError):
        pass
    return None


async def profile(db,tenant,person):
    """Minimal company contact and identity, after driver authorization."""
    row=(await db.execute(text("""SELECT t.name AS company_name,b.configuration->>'contact_phone' AS contact_phone
        FROM tenants t LEFT JOIN business_onboarding b ON b.tenant_id=t.id WHERE t.id=:t"""),
        {"t":tenant})).mappings().one()
    phone=row["contact_phone"]
    phone=phone if isinstance(phone,str) and re.fullmatch(r"\+?[0-9]{10,15}",phone) else None
    return {"name":person["name"],"company_name":row["company_name"],"company_phone":phone}


async def dashboard(db,tenant,person):
    rows=[]
    if person['shift_started_at']:
        rows=(await db.execute(text("""SELECT a.order_id AS id,a.status,a.expires_at,a.route_batch_id,a.route_position,o.revision,q.total_cents,CASE WHEN a.status!='offered' THEN d.operator_note END AS operator_note,d.scheduled_at,
            CASE WHEN a.status!='offered' THEN d.logistics_snapshot->'tracking_destination' END AS route_point,
            (SELECT CASE WHEN p.confirmed_at IS NULL THEN 'pending' ELSE 'confirmed' END
             FROM delivery_pix_orders p WHERE (p.tenant_id,p.order_id)=(a.tenant_id,a.order_id)) AS pix_state,
            CASE WHEN a.status!='offered' THEN q.customer_name END AS customer_name,
            CASE WHEN a.status='offered' THEN jsonb_build_object('neighborhood',d.address->>'neighborhood')
                ELSE d.address END AS address,
            CASE WHEN a.status!='offered' THEN coalesce(q.contact_e164,c.whatsapp_e164) END AS phone,
            coalesce(s.payment_preference,d.tender_preference) AS payment_preference,
            coalesce(s.change_for_cents,d.change_for_cents) AS change_for_cents,
            EXISTS(SELECT 1 FROM delivery_order_container_plans cp WHERE cp.tenant_id=a.tenant_id AND cp.order_id=a.order_id) AS containers,
            (SELECT jsonb_agg(jsonb_build_object('name',v.name,'exchange',cp.exchange_quantity,'loan',cp.loan_quantity)
                ORDER BY v.name,cp.variant_id) FROM delivery_order_container_plans cp JOIN delivery_containers v
                ON (v.tenant_id,v.id)=(cp.tenant_id,cp.container_id) WHERE cp.tenant_id=a.tenant_id AND cp.order_id=a.order_id) AS container_items,
            (SELECT jsonb_agg(jsonb_build_object('variant_id',i.variant_id,'name',i.snapshot->>'product_name','variant',i.snapshot->>'variant_name','quantity',i.quantity)
                ORDER BY i.item_order) FROM commercial_quote_items i WHERE i.tenant_id=o.tenant_id AND i.quote_id=o.quote_id) AS items
            FROM delivery_driver_assignments a JOIN commercial_orders o ON (o.tenant_id,o.id)=(a.tenant_id,a.order_id)
            JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
            JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
            LEFT JOIN delivery_storefront_orders s ON (s.tenant_id,s.order_id)=(o.tenant_id,o.id)
            LEFT JOIN customers c ON (c.tenant_id,c.id)=(d.tenant_id,d.customer_id) AND c.deleted_at IS NULL
            WHERE a.tenant_id=:t AND a.courier_id=:c AND a.access_revision=:rev AND ((a.status='offered' AND a.expires_at>now() AND o.status='confirmed')
                OR (a.status='reserved' AND o.status='confirmed')
                OR (a.status IN ('accepted','arrived') AND o.status='dispatched'))
            ORDER BY a.route_position NULLS LAST,a.offered_at,a.order_id"""),{"t":tenant,"c":person["courier_id"],"rev":person["revision"]})).mappings().all()
    # Only the current verified driver's live batches, with aggregate counts.
    # Never re-expose addresses of completed orders.
    batches=list({r["route_batch_id"] for r in rows if r["route_batch_id"] and r["status"] in ("accepted","arrived")})
    progress=[]
    if batches:
        progress=(await db.execute(text("""SELECT a.route_batch_id AS id,count(*) AS total,
            count(*) FILTER (WHERE a.status='fulfilled' AND o.status='fulfilled') AS completed,
            count(*) FILTER (WHERE a.status IN ('accepted','arrived') AND o.status='dispatched') AS remaining
            FROM delivery_driver_assignments a JOIN commercial_orders o
            ON (a.tenant_id,a.order_id)=(o.tenant_id,o.id)
            WHERE a.tenant_id=:t AND a.courier_id=:c AND a.access_revision=:rev
            AND a.route_batch_id=ANY(CAST(:b AS uuid[])) GROUP BY a.route_batch_id"""),
            {"t":tenant,"c":person["courier_id"],"rev":person["revision"],"b":batches})).mappings().all()
    origin=None
    if any(r["status"]=="reserved" for r in rows):
        position=(await db.execute(text("""SELECT latitude,longitude,location_at AS observed_at
            FROM delivery_driver_access WHERE tenant_id=:t AND courier_id=:c
            AND available AND sharing_key IS NOT NULL AND location_at>=now()-interval '30 seconds'
            AND location_at>=shift_started_at"""),{"t":tenant,"c":person["courier_id"]})).mappings().one_or_none()
        if position:
            point=route_point(dict(position))
            if point:origin={**point,"observed_at":position["observed_at"]}
    safe_rows=[]
    for row in rows:
        item=dict(row)
        item["route_point"]=route_point(item.get("route_point")) if item["status"]!="offered" else None
        safe_rows.append(item)
    capacity=await fleet.status(db,tenant,person["courier_id"])
    return {"route_progress":[dict(r) for r in progress],"route_origin":origin,"vehicle_capacity":capacity,"name":person["name"],"state":"off" if not person["shift_started_at"] else "available" if person["available"] else "unavailable",
            "shift_started_at":person["shift_started_at"],"orders":safe_rows,
            "route_v2":route_batches.enabled(tenant) or any(r['status']=='reserved' for r in rows),
            "available_orders":fleet.annotate_available(capacity,await route_batches.available(db,tenant,person)),"max_stops":route_batches.MAX_STOPS}


async def order_action(db,tenant,person,order,payload):
    from app import delivery_orders as orders
    access=TenantAccess("courier",person["account_id"])
    async def write():
        if not person["shift_started_at"]: raise HTTPException(409,"Inicie o expediente.")
        item=(await db.execute(text("""SELECT status,expires_at>now() AS fresh FROM delivery_driver_assignments
            WHERE tenant_id=:t AND order_id=:o AND courier_id=:c AND access_revision=:rev"""),{"t":tenant,"o":order,"c":person["courier_id"],"rev":person["revision"]})).mappings().first()
        if item is None: raise HTTPException(404,"Entrega não encontrada.")
        row=await orders.one_order(db,tenant,order,lock=True)
        if row["revision"]!=payload.expected_revision: raise HTTPException(409,"A entrega mudou. Confira a fila.")
        action=payload.action
        if action in {"accept","refuse"}:
            if item["status"]!="offered" or not item["fresh"] or row["status"]!="confirmed":
                raise HTTPException(409,"Esta solicitação de aceite já encerrou.")
            if action=="accept" and not person["available"]: raise HTTPException(409,"Marque-se como disponível para aceitar.")
            if action=="accept" and route_batches.enabled(tenant):
                result=await route_batches.reserve_locked(db,tenant,person,route_batches.OrderRef(order_id=order,expected_revision=payload.expected_revision),offered=True)
                return {"status":result["status"],"revision":result["revision"]}
            status="accepted" if action=="accept" else "refused"
        else:
            if item["status"] not in {"accepted","arrived"} or row["status"]!="dispatched" or row["courier_id"]!=person["courier_id"]:
                raise HTTPException(409,"Esta entrega não está em sua rota.")
            status={"arrive":"arrived","complete":"fulfilled","absent":"released"}[action]
            if action=="arrive" and item["status"]=="arrived": raise HTTPException(409,"A chegada já foi registrada.")
        if action in {"accept","complete","absent"}:
            fields={"expected_revision":row["revision"],"idempotency_key":str(uuid5(NAMESPACE_URL,f"orion:driver:{tenant}:{order}:{person['courier_id']}:{payload.idempotency_key}"))}
            if action=="accept":
                fields.update(action="dispatch",courier_id=person["courier_id"])
            elif action=="complete":
                if row["pix_state"] == "pending":
                    raise HTTPException(409, "Aguardando conferência do Pix pelo proprietário.")
                if row["total_cents"] and row["pix_state"] != "confirmed" and not (payload.received and (payload.payment_method or payload.tenders)):
                    raise HTTPException(422,"Confirme o recebimento e a forma de pagamento.")
                fields.update(action="fulfill",payment_method=payload.payment_method,tenders=payload.tenders,containers_confirmed=payload.containers_confirmed)
            else:
                fields.update(action="recipient_absent",returned_to_stock=payload.returned_to_stock)
            result=await orders.transition(db,tenant,access,order,orders.Transition(**fields))
            revision=result["revision"]
        else:
            revision=await db.scalar(text("""UPDATE commercial_orders SET revision=revision+1,updated_at=now()
                WHERE tenant_id=:t AND id=:o RETURNING revision"""),{"t":tenant,"o":order})
        await db.execute(text("""UPDATE delivery_driver_assignments SET status=:s,updated_at=now()
            WHERE tenant_id=:t AND order_id=:o"""),{"t":tenant,"o":order,"s":status})
        await commerce.audit(db,tenant,access,"order",order,"driver_"+action,{"courier_id":person["courier_id"]})
        return {"status":status,"revision":revision}
    return await catalog.run_once(db,tenant,payload,"driver_"+str(person["account_id"]),order,write,optional_defaults={"tenders":[]})


async def history(db,tenant,person):
    """Only the current verified courier's recent completions, not tenant-wide finance.

    Receipts are not a cash settlement; Pix preconfirmed by the owner is shown
    separately from cash and card registered at delivery.
    """
    rows=(await db.execute(text("""
        SELECT a.order_id AS id,a.updated_at AS completed_at,q.total_cents,
          coalesce((SELECT jsonb_agg(jsonb_build_object('method',e.payment_method,
              'amount_cents',e.amount_cents) ORDER BY e.id)
            FROM financial_entries e
            WHERE e.tenant_id=:t AND e.kind='income' AND e.status='paid'
              AND (e.id=d.financial_entry_id OR EXISTS (
                SELECT 1 FROM delivery_credit_collections cc WHERE cc.tenant_id=:t
                  AND cc.order_id=a.order_id AND cc.financial_entry_id=e.id))
          ),'[]'::jsonb) AS payments
        FROM delivery_driver_assignments a
        JOIN commercial_orders o ON (o.tenant_id,o.id)=(a.tenant_id,a.order_id)
        JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(a.tenant_id,a.order_id)
        JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
        WHERE a.tenant_id=:t AND a.courier_id=:c AND a.access_revision=:rev
          AND a.status='fulfilled' AND o.status='fulfilled'
          AND a.updated_at>=now()-interval '7 days'
        ORDER BY a.updated_at DESC,a.order_id LIMIT 101
    """),{"t":tenant,"c":person["courier_id"],"rev":person["revision"]})).mappings().all()
    items=[dict(r) for r in rows[:100]]
    totals={}
    for row in items:
        for pay in row["payments"]:
            method=pay["method"] or "other"
            totals[method]=totals.get(method,0)+pay["amount_cents"]
    return {"items":items,"totals":totals,"has_more":len(rows)>100,"window_days":7}


async def cash_summary(db,tenant,person,period="today",method="all",offset=0):
    """Read-only receipt report for this verified courier's fulfilled deliveries.
    Periods are calendar days in the company's timezone. Aggregate before paging.
    The report is not a physical cash balance, settlement or remuneration ledger.
    """
    tz=await db.scalar(text("SELECT timezone FROM tenants WHERE id=:t"),{"t":tenant})
    zone=ZoneInfo(tz)
    today=commerce.now_utc().astimezone(zone).date()
    days={"today":1,"7d":7,"30d":30}.get(period)
    start_day=today-timedelta(days=days-1) if days else None
    start=datetime.combine(start_day,time.min,zone).astimezone(timezone.utc) if start_day else None
    end=datetime.combine(today+timedelta(days=1),time.min,zone).astimezone(timezone.utc)
    params={"t":tenant,"c":person["courier_id"],"rev":person["revision"],"start":start,"end":end,"method":method,"offset":offset,"limit":25}
    result=(await db.execute(text("""
        WITH orders AS (
            SELECT a.order_id AS id,a.updated_at AS completed_at,q.total_cents,
                d.financial_entry_id,d.payment_due_date
            FROM delivery_driver_assignments a
            JOIN commercial_orders o ON (o.tenant_id,o.id)=(a.tenant_id,a.order_id)
            JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(a.tenant_id,a.order_id)
            JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
            WHERE a.tenant_id=:t AND a.courier_id=:c AND a.access_revision=:rev
              AND a.status='fulfilled' AND o.status='fulfilled'
              AND (CAST(:start AS timestamptz) IS NULL OR a.updated_at>=CAST(:start AS timestamptz))
              AND a.updated_at<:end
        ), receipt_links AS (
            SELECT id,financial_entry_id FROM orders WHERE financial_entry_id IS NOT NULL
            UNION
            SELECT o.id,c.financial_entry_id FROM orders o JOIN delivery_credit_collections c
                ON c.tenant_id=:t AND c.order_id=o.id
        ), receipts AS (
            SELECT l.id,coalesce(e.payment_method,'other') AS method,e.amount_cents
            FROM receipt_links l JOIN financial_entries e ON e.tenant_id=:t
                AND e.id=l.financial_entry_id AND e.kind='income' AND e.status='paid'
        ), details AS (
            SELECT o.id,o.completed_at,o.total_cents,
                coalesce(sum(r.amount_cents),0)::bigint AS received_cents,
                coalesce(jsonb_agg(jsonb_build_object('method',r.method,'amount_cents',r.amount_cents)
                    ORDER BY r.method,r.amount_cents) FILTER (WHERE r.id IS NOT NULL),'[]'::jsonb) AS payments
            FROM orders o LEFT JOIN receipts r ON r.id=o.id
            GROUP BY o.id,o.completed_at,o.total_cents
        ), filtered AS (
            SELECT d.* FROM details d
            WHERE :method='all' OR (:method='unreceived' AND d.received_cents=0)
              OR (:method='mixed' AND (SELECT count(DISTINCT r.method) FROM receipts r WHERE r.id=d.id)>1)
              OR EXISTS (SELECT 1 FROM receipts r WHERE r.id=d.id AND r.method=:method)
        ), page AS (
            SELECT * FROM filtered ORDER BY completed_at DESC,id LIMIT :limit OFFSET :offset
        ), methods AS (
            SELECT method,sum(amount_cents)::bigint AS amount FROM receipts GROUP BY method
        )
        SELECT (SELECT count(*) FROM details) AS order_count,
            (SELECT coalesce(sum(received_cents),0)::bigint FROM details) AS total_cents,
            (SELECT count(*) FROM filtered) AS filtered_count,
            (SELECT count(*) FROM details WHERE received_cents=0) AS unreceived_count,
            (SELECT coalesce(jsonb_object_agg(method,amount),'{}'::jsonb) FROM methods) AS totals,
            (SELECT coalesce(jsonb_agg(to_jsonb(page) ORDER BY completed_at DESC,id),'[]'::jsonb) FROM page) AS items
    """),params)).mappings().one()
    data=dict(result)
    data.update(period=period,method=method,offset=offset,limit=25,timezone=tz,
        start_date=start_day.isoformat() if start_day else None,end_date=today.isoformat(),
        has_more=offset+len(data["items"])<data["filtered_count"])
    return data


async def access_directory(db,tenant,*,search="",active_only=False,offset=0):
    """Owner-only directory: no passwords, tokens or personal account records."""
    limit=25
    params={"t":tenant,"search":search.strip(),"active":active_only,"limit":limit+1,"offset":offset}
    rows=(await db.execute(text("""
        SELECT c.id,c.name,c.phone,c.active,c.revision,a.email,
            coalesce(a.revision,0) AS access_revision,a.account_id IS NOT NULL AS linked,
            a.shift_started_at,coalesce(a.available,false) AS available,
            (SELECT count(*) FROM delivery_driver_assignments x JOIN commercial_orders o
              ON (o.tenant_id,o.id)=(x.tenant_id,x.order_id)
              WHERE x.tenant_id=:t AND x.courier_id=c.id AND
                ((x.status='reserved' AND o.status='confirmed') OR
                 (x.status IN ('accepted','arrived') AND o.status='dispatched'))) AS open_orders
        FROM delivery_couriers c LEFT JOIN delivery_driver_access a
          ON (a.tenant_id,a.courier_id)=(c.tenant_id,c.id)
        WHERE c.tenant_id=:t AND (NOT :active OR c.active)
          AND (:search='' OR position(lower(:search) IN lower(concat_ws(' ',c.name,c.phone,a.email)))>0)
        ORDER BY lower(c.name),c.id LIMIT :limit OFFSET :offset
    """),params)).mappings().all()
    summary=(await db.execute(text("""
        SELECT count(*) AS total,count(*) FILTER (WHERE c.active) AS active,
          count(*) FILTER (WHERE c.active AND a.email IS NOT NULL) AS authorized,
          count(*) FILTER (WHERE c.active AND a.shift_started_at IS NOT NULL) AS in_shift
        FROM delivery_couriers c LEFT JOIN delivery_driver_access a
          ON (a.tenant_id,a.courier_id)=(c.tenant_id,c.id) WHERE c.tenant_id=:t
    """),params)).mappings().one()
    return {"items":await fleet.attach(db,tenant,[dict(r) for r in rows[:limit]]),"limit":limit,"offset":offset,
            "has_more":len(rows)>limit,"summary":dict(summary),"portal_path":f"/entregador/{tenant}/"}


async def enroll(db,tenant,access,payload):
    """Create the roster record and its verified-email authorization atomically."""
    await logistics.lock_policy(db,tenant,exclusive=True)
    async def write():
        if not payload.active:
            raise HTTPException(422,"Ative o entregador antes de liberar seu acesso.")
        key=str(uuid5(NAMESPACE_URL,f"orion:courier-enroll:{tenant}:{payload.idempotency_key}"))
        courier=await logistics.create_courier(db,tenant,access,logistics.CourierCreate(
            name=payload.name,phone=payload.phone,active=True,idempotency_key=key,vehicles=payload.vehicles,active_vehicle_id=payload.active_vehicle_id))
        grant=await set_grant(db,tenant,access,courier["id"],Grant(email=payload.email,expected_revision=0))
        return {**courier,"email":grant["email"],"access_revision":grant["revision"],"portal_path":grant["portal_path"],
                "email_delivery":grant["email_delivery"]}
    return await catalog.run_once(db,tenant,payload,"courier_enroll",None,write,optional_defaults={"vehicles":None,"active_vehicle_id":None})


async def choose_vehicle(db,tenant,person,payload):
    result=await fleet.choose(db,tenant,person["courier_id"],payload.vehicle_id)
    await audit(db,tenant,"driver_vehicle_selected","delivery_courier",person["courier_id"])
    return result


async def unload_vehicle(db,tenant,person,payload):
    result=await fleet.unload(db,tenant,person["courier_id"],payload)
    await audit(db,tenant,"driver_vehicle_unloaded","delivery_courier",person["courier_id"])
    return result
