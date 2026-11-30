"""Preserve a delayed customer message without replaying a business command."""

import json
import re
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

from cryptography.fernet import InvalidToken
from sqlalchemy import text

from app import inbox_control, qr_channels
from app.delivery_conversation_edits import CANCEL, CODE, KEEP_CANCEL, simplify

REVIEW = 'whatsapp_late_review'
NOTICE = ('Sua mensagem chegou fora de ordem. A solicitação ficou registrada no histórico '
          'do pedido para revisão da loja.')
PRIVATE_WINDOW = 30 * 24 * 60 * 60


def seal(tenant, scope, reference, body):
    content = json.dumps([str(tenant), scope, str(reference), body], ensure_ascii=False).encode()
    return qr_channels._cipher().encrypt(content).decode()


def read(tenant, scope, reference, encrypted):
    try:
        saved_tenant, saved_scope, saved_ref, body = json.loads(
            qr_channels._cipher().decrypt(encrypted.encode(), ttl=PRIVATE_WINDOW))
    except (InvalidToken, ValueError, AttributeError, TypeError):
        return None
    if (saved_tenant, saved_scope, saved_ref) == (str(tenant), scope, str(reference)) and isinstance(body, str):
        return body
    return None


def subject(body):
    value = simplify(body)
    if KEEP_CANCEL.search(value) or '?' in body:
        return None
    if CANCEL.search(value):
        return 'cancel'
    if re.search(r'\bnao (?:e|eh) (?:(?:no|na|o) )?\d{1,6}[ ,.]+(?:e|eh) (?:(?:no|na|o) )?\d{1,6}\b', value):
        return 'correction'
    if re.search(r'\b(?:endereco|entrega|rua|avenida|av|bairro|numero|complemento|cep|apartamento)\b', value) and (
        re.search(r'\b(?:corrig\w*|muda\w*|alter\w*|troca\w*|errad[oa]|correto|certo|na verdade|nao [eé])\b', value)
        or re.search(r'\b(?:rua|avenida)\s+.+\d', value)):
        return 'address'
    return None


async def order_for_review(db, tenant, phone, body, at):
    value = simplify(body)
    match = CODE.search(value)
    if not match and re.search(r'\b(?:ontem|antig[oa]|anterior|semana passada|outro pedido)\b', value):
        return None
    rows = (await db.execute(text('''SELECT o.id, o.created_at FROM commercial_orders o
        JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
        JOIN delivery_order_details d ON (d.tenant_id,d.order_id)=(o.tenant_id,o.id)
        WHERE o.tenant_id=:tenant AND o.origin='delivery' AND d.intake_channel='whatsapp'
          AND q.contact_e164=:phone AND o.status IN ('confirmed','dispatched')
          AND ((CAST(:code AS text) IS NOT NULL AND left(o.id::text,8)=:code)
               OR (CAST(:code AS text) IS NULL AND o.created_at>=now()-interval '24 hours'))
        ORDER BY o.created_at DESC LIMIT 2'''),
        {'tenant': tenant, 'phone': phone, 'code': match[1].lower() if match else None})).all()
    if len(rows) != 1 or (not match and abs(rows[0].created_at - at) > timedelta(minutes=10)):
        return None
    return rows[0].id


async def review(db, device, phone, payload, reference, body, prior):
    """Only an authenticated tenant/phone can leave a note on its own WhatsApp order."""
    tenant, channel = device['tenant_id'], device['channel_id']
    kind = subject(body)
    order = await order_for_review(db, tenant, phone, body, payload.occurred_at) if kind else None
    central = inbox_control.enabled()
    muted = prior.get('delivery_paused') is True
    if central:
        row = await inbox_control.lock_control(db, tenant, channel, phone)
        muted = muted or row['mode'] != 'ai' or bool(row['pending_operation'] or row['assigned_account_id'])
        envelope = {'version':1,'delivery_device_id':str(device['id']),'delivery_late_ref':str(reference),
                    'delivery_late_text':seal(tenant, f'channel:{channel}:{phone}', reference, body),
                    'delivery_handoff':'Mensagem recebida fora de ordem. Confira o pedido antes de agir.'}
        # Do not replay handoff, opt-in, default delivery address or inbox control
        # transitions from a historical message. The original message ID deduplicates this note.
        await db.execute(text('''INSERT INTO inbox_messages(tenant_id,control_id,direction,source,kind,body,
                external_id,control_revision,status,provider_at,envelope)
            VALUES(:t,:id,'in','customer','text','Mensagem atrasada do cliente',:external,:revision,'received',:at,CAST(:envelope AS jsonb))
            ON CONFLICT(tenant_id,control_id,direction,external_id) DO NOTHING'''),
            {'t':tenant,'id':row['id'],'external':payload.message_id,'revision':row['revision'],
             'at':payload.occurred_at,'envelope':json.dumps(envelope)})
    elif prior.get('delivery_central'):
        from app.delivery_handoff import held_while_disabled
        muted = muted or await held_while_disabled(db, device, phone)
    if order:
        details = {'reference':str(reference), 'reason':kind, 'provider_at':payload.occurred_at.isoformat(),
                   'encrypted':seal(tenant, f'order:{order}', reference, body)}
        await db.execute(text('''INSERT INTO commercial_events(id,tenant_id,entity,entity_id,action,actor_role,details)
            VALUES(:id,:t,'order',:order,:action,'customer',CAST(:details AS jsonb)) ON CONFLICT (id) DO NOTHING'''),
            {'id':reference,'t':tenant,'order':order,'action':REVIEW,'details':json.dumps(details)})
    return order is not None and not muted, central


async def receive(db, device, params, phone, payload, last):
    from app import delivery_conversation_events as events
    from app.database import get_session_factory, tenant_transaction
    from app.subscription_devices import _insert_effect

    body = payload.text or ''
    if not body.strip() or payload.selection_id or payload.delivery_text_overflow or len(body)>1500:
        await events.record_late(db, params, payload)
        return {'effects':[], 'duplicate':False, 'ignored':'out_of_order'}
    tenant = device['tenant_id']
    # Stable across bridge retries and rollback of the outer broker transaction.
    key = [str(tenant),str(device['id']),str(device['generation']),phone,payload.message_id]
    reference = uuid5(NAMESPACE_URL, json.dumps(['orion/delivery/late', *key], separators=(',', ':')))
    async with get_session_factory()() as runtime, tenant_transaction(runtime, tenant):
        notify, central = await review(runtime, device, phone, payload, reference, body, last['payload'])
    notify = notify and payload.occurred_at > datetime.now(UTC) - timedelta(hours=24)
    extra = {'late_ref':str(reference),'late_text':seal(tenant, f'device:{device["id"]}:{phone}', reference, body)}
    if notify:
        extra['delivery_late_notice'] = True
    event_id = await events.record_late(db, params, payload, extra=extra)
    effects = []
    if notify and event_id is not None:
        data = {'phone':payload.phone, 'text':NOTICE, 'delivery_late_notice':True}
        if central:
            data['delivery_central'] = True
        op = await _insert_effect(db,device,event_id,'delivery-late-review',
            {'type':'send_text','purpose':'delivery_reply','payload':data})
        effects.append({'operation_id':str(op),'type':'send_text'})
    return {'effects':effects, 'duplicate':event_id is None, 'ignored':'out_of_order'}


def operator_history(tenant, order, events):
    result = []
    for event in events:
        data = dict(event)
        if data['action'] == REVIEW:
            details = dict(data['details'])
            encrypted = details.pop('encrypted', None)
            details['customer_message'] = read(tenant, f'order:{order}', details.get('reference'), encrypted)
            data['details'] = details
        result.append(data)
    return result
