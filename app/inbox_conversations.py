"""Human central: bounded history, personal assignment and durable enqueue."""
from uuid import UUID
import math

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from pydantic import Field, StrictInt, field_validator
from sqlalchemy import text

from app.catalog_api import Actor, authenticate, audit
from app.catalog_schemas import StrictModel
from app.management_api import management_session
from app import inbox_control as control, inbox_runtime as runtime
from app.qr_legacy import is_alias, configured_tenant

router = APIRouter(tags=["Central de atendimento"])
P = "/api/v1/tenants/{tenant_id}/management/inbox"


async def can_read_preserved(db, tenant, channel, actor):
    if not is_alias(tenant, channel):
        return False
    if actor.role in {'admin','support'}:
        return True
    owner=(await db.execute(text('SELECT owner_account_id FROM qr_channels WHERE tenant_id=:t AND id=:c'),
        {'t':tenant,'c':channel})).scalar_one_or_none()
    return db.info.get('management_actor_role')=='owner' and owner==actor.account_id


class Message(StrictModel):
    contact_e164: str = Field(pattern=r"^\+55[1-9][0-9]{9,10}$")
    expected_revision: StrictInt = Field(ge=1)
    operation_id: UUID
    text: str = Field(min_length=1,max_length=1200)

    @field_validator("text")
    @classmethod
    def bounded_text(cls,value):
        if not value.strip() or any(ord(c)<32 and c not in "\n\t" or 0xD800<=ord(c)<=0xDFFF for c in value):
            raise ValueError("Texto inválido")
        if len(value.encode("utf-16-le"))//2>1200:
            raise ValueError("Limite de 1200 caracteres excedido")
        return value


class OpenConversation(StrictModel):
    contact_e164: str = Field(pattern=r"^\+55[1-9][0-9]{9,10}$")


@router.post(P+'/channels/{channel_id}/conversations')
async def open_conversation(tenant_id: UUID, channel_id: UUID, payload: OpenConversation, actor: Actor=Depends(authenticate)):
    """Open an authorized QR contact without sending or manufacturing inbound events."""
    control.require_enabled()
    if not isinstance(actor.account_id, UUID):
        raise HTTPException(403, 'Entre novamente com uma conta de atendimento')
    async with management_session(tenant_id, actor, write=True) as db:
        await control.check_channel(db, tenant_id, channel_id, payload.contact_e164)
        await control.register_channel(db, tenant_id, channel_id)
        provider=(await db.execute(text('SELECT provider FROM inbox_channel_links WHERE tenant_id=:t AND channel_id=:c'),
            {'t':tenant_id,'c':channel_id})).scalar_one()
        if provider!='qr':raise HTTPException(409,'Este canal permite responder somente a conversas existentes')
        row=await control.lock_control(db,tenant_id,channel_id,payload.contact_e164)
        await audit(db,tenant_id,'inbox_conversation_opened','inbox_controls',row['id'])
    return {'channel_id':channel_id,'contact_e164':payload.contact_e164,'sent':False}


async def enqueue_preserved_manual(tenant, channel, phone, body, operation, actor):
    """Compatibility adapter: same journal, operator guard and worker as the Central."""
    control.require_enabled()
    if not runtime.send_enabled():raise HTTPException(423,'O envio pela central está desativado')
    if not isinstance(actor.account_id,UUID):raise HTTPException(403,'Entre novamente com a conta de admin')
    # Reuse strict message validation, including UTF-16 length.
    payload=Message(contact_e164=phone,expected_revision=1,operation_id=operation,text=body)
    digest=runtime.fingerprint(phone,body)
    async with management_session(tenant,actor,write=True) as db:
        await control.check_channel(db,tenant,channel,phone)
        row=await control.lock_control(db,tenant,channel,phone)
        existing=(await db.execute(text('SELECT control_id,source,actor_account_id,fingerprint,status FROM inbox_messages WHERE tenant_id=:t AND id=:id'),
            {'t':tenant,'id':operation})).mappings().first()
        if existing:
            if (existing['control_id'],existing['source'],existing['actor_account_id'],existing['fingerprint'])!=(row['id'],'manual',actor.account_id,digest):
                raise HTTPException(409,'Identificação já utilizada para outra mensagem')
            return {'managed':True,'operation_id':operation,'status':existing['status'],'accepted':existing['status'] in {'accepted','delivered','read'}}
        if row['pending_operation'] is not None:raise HTTPException(409,'Há um envio em verificação. Consulte a Central antes de reenviar')
        if row['mode']=='paused' or row['assigned_account_id'] not in {None,actor.account_id}:
            raise HTTPException(409,'Atendimento pausado ou com outro operador. Confira a Central')
        version=await runtime.operator_version(db,tenant,actor.account_id)
        if version is None:raise HTTPException(403,'Permissão de atendimento revogada')
        if row['mode'] not in {'human','waiting'} or row['assigned_account_id']!=actor.account_id:
            await control.control_event(db,tenant,row,'human','operator',actor.account_id)
            await db.execute(text("UPDATE inbox_controls SET mode='human',assigned_account_id=:a,revision=revision+1,updated_at=clock_timestamp() WHERE tenant_id=:t AND id=:id"),
                {'a':actor.account_id,'t':tenant,'id':row['id']})
            row={**row,'mode':'human','assigned_account_id':actor.account_id,'revision':row['revision']+1}
        await runtime.record_outbound(db,tenant,row,operation,'manual',payload.text,digest,actor=actor.account_id,auth_version=version)
        await audit(db,tenant,'inbox_message_queued','inbox_messages',operation)
    return {'managed':True,'operation_id':operation,'status':'queued','accepted':False}


@router.get(P+"/channels")
async def channels(tenant_id: UUID, actor: Actor=Depends(authenticate)):
    control.require_enabled()
    async with management_session(tenant_id,actor) as db:
        rows=(await db.execute(text("""SELECT id,'qr' AS provider,label,enabled,assistant_enabled FROM qr_channels WHERE tenant_id=:t
          UNION ALL SELECT id,'meta',business_number,status IN ('testing','connected'),bot_enabled FROM whatsapp_channels WHERE tenant_id=:t
          ORDER BY provider,label,id"""),{"t":tenant_id})).mappings().all()
        return jsonable_encoder({"items":rows,"send_enabled":runtime.send_enabled(),"account_id":actor.account_id})


@router.get(P+"/conversations")
async def conversations(tenant_id: UUID, channel_id: UUID|None=None, mode: str=Query(default="",pattern=r"^(|ai|human|waiting|paused|closed)$"),
                        q: str=Query(default="",max_length=100), offset: int=Query(default=0,ge=0,le=20000), actor: Actor=Depends(authenticate), unread:bool=False):
    control.require_enabled()
    async with management_session(tenant_id,actor) as db:
        rows=(await db.execute(text("""SELECT c.channel_id,c.contact_e164,c.mode,c.assigned_account_id,c.revision,
          c.pending_operation,c.updated_at,l.provider,p.id AS customer_id,p.name,stats.message_count,stats.unread_count,
          (SELECT body FROM inbox_messages m WHERE m.tenant_id=c.tenant_id AND m.control_id=c.id ORDER BY m.created_at DESC,m.id DESC LIMIT 1) AS preview
          FROM inbox_controls c JOIN inbox_channel_links l ON l.tenant_id=c.tenant_id AND l.channel_id=c.channel_id
          LEFT JOIN customers p ON p.tenant_id=c.tenant_id AND p.whatsapp_e164=c.contact_e164 AND p.active AND p.deleted_at IS NULL
          LEFT JOIN inbox_reads r ON r.tenant_id=c.tenant_id AND r.control_id=c.id AND r.account_id=CAST(:account AS uuid)
          CROSS JOIN LATERAL(SELECT count(*) AS message_count,count(*) FILTER(WHERE direction='in' AND
            (r.message_id IS NULL OR (created_at,id)>(r.read_at,r.message_id))) AS unread_count
            FROM inbox_messages WHERE tenant_id=c.tenant_id AND control_id=c.id) stats
          WHERE c.tenant_id=:t AND (CAST(:channel AS uuid) IS NULL OR c.channel_id=:channel)
          AND (:mode='' OR c.mode=:mode) AND (NOT :unread OR stats.unread_count>0)
          AND (:q='' OR position(lower(:q) in lower(COALESCE(p.name,'')||' '||c.contact_e164))>0 OR EXISTS(
            SELECT 1 FROM (SELECT body FROM inbox_messages WHERE tenant_id=c.tenant_id AND control_id=c.id
              ORDER BY created_at DESC,id DESC LIMIT 100) recent WHERE position(lower(:q) in lower(recent.body))>0))
          ORDER BY c.updated_at DESC,c.channel_id,c.contact_e164 LIMIT 51 OFFSET :offset"""),
          {"t":tenant_id,"channel":channel_id,"mode":mode,"q":q.strip(),"offset":offset,"account":actor.account_id,"unread":unread})).mappings().all()
        return jsonable_encoder({"items":rows[:50],"has_more":len(rows)>50,"limit":50})


@router.get(P+"/channels/{channel_id}/messages")
async def messages(tenant_id: UUID, channel_id: UUID, phone: str=Query(pattern=r"^\+55[1-9][0-9]{9,10}$"),
                   before: UUID|None=None, actor: Actor=Depends(authenticate)):
    control.require_enabled()
    async with management_session(tenant_id,actor) as db:
        row=(await db.execute(text("""SELECT ic.*,EXISTS(SELECT 1 FROM inbox_messages m
          WHERE m.tenant_id=ic.tenant_id AND m.control_id=ic.id AND m.direction='in'
            AND m.source='customer' AND m.envelope ? 'delivery_device_id') AS native_reply
          FROM inbox_controls ic WHERE ic.tenant_id=:t AND ic.channel_id=:c AND ic.contact_e164=:phone"""),
                              {"t":tenant_id,"c":channel_id,"phone":phone})).mappings().one_or_none()
        if not row:
            raise HTTPException(404,"Conversa não encontrada")
        items=(await db.execute(text("""SELECT id,direction,source,kind,body,status,created_at,actor_account_id,external_id,
          CASE WHEN direction='in' AND source='customer' THEN envelope->>'delivery_late_ref' END AS late_ref,
          CASE WHEN direction='in' AND source='customer' THEN envelope->>'delivery_late_text' END AS late_text,
          CASE WHEN direction='in' AND source='customer' AND envelope ? 'delivery_device_id'
            THEN envelope->>'delivery_handoff' END AS delivery_handoff
          FROM inbox_messages WHERE tenant_id=:t AND control_id=:c AND (CAST(:before AS uuid) IS NULL OR (created_at,id)<
            (SELECT created_at,id FROM inbox_messages WHERE tenant_id=:t AND control_id=:c AND id=:before))
          ORDER BY created_at DESC,id DESC LIMIT 101"""), {"t":tenant_id,"c":row["id"],"before":before})).mappings().all()
        customer=(await db.execute(text("SELECT id FROM customers WHERE tenant_id=:t AND whatsapp_e164=:phone AND active AND deleted_at IS NULL"),
                                   {"t":tenant_id,"phone":phone})).scalar_one_or_none()
        from app.delivery_late_messages import read as read_late_message
        displayed = []
        for item in reversed(items[:100]):
            message = dict(item)
            reference, encrypted = message.pop('late_ref'), message.pop('late_text')
            if reference and encrypted:
                message['body'] = read_late_message(tenant_id, f'channel:{channel_id}:{phone}', reference, encrypted) or message['body']
            displayed.append(message)
        return jsonable_encoder({"control":{k:row[k] for k in ("mode","assigned_account_id","revision","pending_operation","pending_since")},
                                 "customer_id":customer,"native_reply":row["native_reply"],
                                 "items":displayed,"has_more":len(items)>100,
                                 "preserved_history_available":await can_read_preserved(db,tenant_id,channel_id,actor),
                                 "next_before":items[99]["id"] if len(items)>100 else None})


@router.get(P+'/channels/{channel_id}/preserved-history')
async def preserved_history(tenant_id:UUID,channel_id:UUID,phone:str=Query(pattern=r'^\+55[1-9][0-9]{9,10}$'),
                            actor:Actor=Depends(authenticate)):
    """Tenant-authorized read of the retained local inbox; never imports or sends."""
    control.require_enabled()
    if not is_alias(tenant_id,channel_id) or configured_tenant()!=tenant_id:
        raise HTTPException(404,'Histórico preservado indisponível neste canal')
    async def authorize():
        async with management_session(tenant_id,actor) as db:
            if not await can_read_preserved(db,tenant_id,channel_id,actor):
                raise HTTPException(403,'O histórico preservado exige o proprietário da sessão')
            await control.check_channel(db,tenant_id,channel_id,phone)
    await authorize()
    from app.qr_api import _bridge
    result=await _bridge('/internal/messages',query={'phone':phone.removeprefix('+')})
    items=result.get('items')
    if not isinstance(items,list) or len(items)>100:
        raise HTTPException(503,'Histórico temporariamente indisponível')
    safe=[]
    for row in items:
        if (not isinstance(row,dict) or row.get('phone')!=phone.removeprefix('+') or row.get('direction') not in {'in','out'}
                or not isinstance(row.get('body'),str) or len(row['body'])>2000 or type(row.get('at')) not in {int,float}
                or not math.isfinite(row['at']) or not 0<row['at']<10**14):
            raise HTTPException(503,'Histórico temporariamente indisponível')
        safe.append({'direction':row['direction'],'body':row['body'],'at':row['at'],
            'delivery':row.get('delivery') if row.get('delivery') in {'delivered','read','played'} else None})
    await authorize()  # A revocation during the private read must discard it.
    return {'items':safe,'origin':'preserved_device','read_receipts_sent':False}


class ReadThrough(StrictModel):
    contact_e164: str=Field(pattern=r"^\+55[1-9][0-9]{9,10}$")
    message_id: UUID


@router.post(P+'/channels/{channel_id}/read')
async def mark_read(tenant_id:UUID,channel_id:UUID,payload:ReadThrough,actor:Actor=Depends(authenticate)):
    control.require_enabled()
    if not isinstance(actor.account_id,UUID):
        raise HTTPException(403,'Entre novamente com uma conta habilitada na central para marcar leitura')
    async with management_session(tenant_id,actor) as db:
        saved=(await db.execute(text('''INSERT INTO inbox_reads(tenant_id,control_id,account_id,message_id,read_at)
          SELECT m.tenant_id,m.control_id,:account,m.id,m.created_at FROM inbox_messages m JOIN inbox_controls c
          ON c.tenant_id=m.tenant_id AND c.id=m.control_id WHERE m.tenant_id=:t AND m.id=:id
            AND c.channel_id=:channel AND c.contact_e164=:phone
          ON CONFLICT(tenant_id,control_id,account_id) DO UPDATE SET message_id=EXCLUDED.message_id,read_at=EXCLUDED.read_at
          WHERE (inbox_reads.read_at,inbox_reads.message_id)<(EXCLUDED.read_at,EXCLUDED.message_id)
          RETURNING control_id'''),{'t':tenant_id,'channel':channel_id,'phone':payload.contact_e164,'id':payload.message_id,'account':actor.account_id})).scalar_one_or_none()
        if saved is None:
            valid=(await db.execute(text('''SELECT 1 FROM inbox_messages m JOIN inbox_controls c ON c.tenant_id=m.tenant_id AND c.id=m.control_id
              WHERE m.tenant_id=:t AND m.id=:id AND c.channel_id=:channel AND c.contact_e164=:phone'''),
              {'t':tenant_id,'channel':channel_id,'phone':payload.contact_e164,'id':payload.message_id})).first()
            if not valid:raise HTTPException(404,'Mensagem não encontrada nesta conversa')
    return {'read':True,'provider_read_receipt':False}


@router.post(P+"/channels/{channel_id}/messages",status_code=202)
async def enqueue(tenant_id: UUID, channel_id: UUID, payload: Message, actor: Actor=Depends(authenticate)):
    control.require_enabled()
    if not runtime.send_enabled():
        raise HTTPException(423,"O envio pela central ainda não foi habilitado nesta instalação")
    if not isinstance(actor.account_id,UUID):
        raise HTTPException(403,"Entre novamente com uma conta habilitada na central para enviar")
    digest=runtime.fingerprint(payload.contact_e164,payload.text)
    async with management_session(tenant_id,actor,write=True) as db:
        await control.check_channel(db,tenant_id,channel_id,payload.contact_e164)
        row=await control.lock_control(db,tenant_id,channel_id,payload.contact_e164)
        existing=(await db.execute(text("SELECT * FROM inbox_messages WHERE tenant_id=:t AND id=:id"),{"t":tenant_id,"id":payload.operation_id})).mappings().one_or_none()
        if existing:
            if existing["control_id"]!=row["id"] or existing["source"]!="manual" or existing["actor_account_id"]!=actor.account_id or existing["fingerprint"]!=digest:
                raise HTTPException(409,"Identificação de envio já usada por outra mensagem")
            return {"operation_id":payload.operation_id,"status":existing["status"],"sent":existing["status"] in {"accepted","delivered","read"}}
        if row["revision"]!=payload.expected_revision or row["mode"] not in {"human","waiting"} or row["assigned_account_id"]!=actor.account_id:
            raise HTTPException(409,"Assuma a conversa e atualize o controle antes de enviar")
        if row["pending_operation"] is not None:
            raise HTTPException(409,"Há um envio em verificação. Aguarde o recibo")
        version=await runtime.operator_version(db,tenant_id,actor.account_id)
        if version is None:
            raise HTTPException(403,"Permissão de atendimento revogada")
        await runtime.record_outbound(db,tenant_id,row,payload.operation_id,"manual",payload.text,digest,actor=actor.account_id,auth_version=version)
        await audit(db,tenant_id,"inbox_message_queued","inbox_messages",payload.operation_id)
        return {"operation_id":payload.operation_id,"status":"queued","sent":False}


from app.communication_events import EventMetadata


class Journal(StrictModel):
    phone: str=Field(pattern=r"^55[1-9][0-9]{9,10}$")
    message_id: str=Field(pattern=r"^[a-zA-Z0-9._:-]{1,160}$")
    text: str=Field(default="",max_length=1500)
    kind: str=Field(default="text",pattern=r"^(text|audio|unsupported)$")
    envelope: EventMetadata | None = None


@router.post("/internal/qr/channels/{channel_id}/messages",include_in_schema=False)
async def journal(channel_id: UUID,payload: Journal,request: Request):
    from app.qr_channels import authenticated_channel
    from app.database import get_session_factory,tenant_transaction
    from app.automation_runtime import _notice_guard,_notice_identity
    identity=await authenticated_channel(request,phone=payload.phone)
    if not identity.central_adopted:
        control.require_enabled()
    async with get_session_factory()() as db:
        async with tenant_transaction(db,identity.tenant_id):
            guard=_notice_identity(identity.tenant_id,payload.phone,identity)
            await _notice_guard(db,guard)
            await runtime.record_inbound(db,identity.tenant_id,channel_id,payload.phone,payload.message_id,payload.text,payload.kind,
                **({'envelope':payload.envelope.model_dump(exclude_none=True)} if payload.envelope else {}))
            await _notice_guard(db,guard)
    return {"recorded":True}


class Receipt(StrictModel):
    phone: str=Field(pattern=r"^55[1-9][0-9]{9,10}$")
    operation_id: UUID
    provider_id: str=Field(min_length=1,max_length=200)
    delivery: str=Field(pattern=r"^(delivered|read)$")


@router.post("/internal/qr/channels/{channel_id}/message-receipt",include_in_schema=False)
async def receipt(channel_id: UUID,payload: Receipt,request: Request):
    async with control.bridge_control(request,payload) as (db,identity,row):
        item=(await db.execute(text("SELECT external_id FROM inbox_messages WHERE tenant_id=:t AND id=:id AND control_id=:c AND direction='out'"),
                              {"t":identity.tenant_id,"id":payload.operation_id,"c":row["id"]})).scalar_one_or_none()
        if item!=payload.provider_id:
            raise HTTPException(409,"Recibo não corresponde à mensagem")
        await runtime.provider_receipt(db,identity.tenant_id,channel_id,"+"+payload.phone,payload.provider_id,payload.delivery)
    return {"recorded":True}
