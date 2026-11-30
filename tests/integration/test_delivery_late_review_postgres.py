"""A delayed customer correction remains available for human review after checkout."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from test_delivery_broker_resilience import delivery_device, device_case, disposable_environment, event, finish, new_owner_http, onboarding_db, permit, send, to_confirmation  # noqa: F401
from test_delivery_customer_handoff_postgres import central_device, current_row, set_mode  # noqa: F401

from app import delivery_logistics, delivery_orders, delivery_storefront
from app.database import tenant_transaction
from app.tenant_access import TenantAccess


pytestmark = pytest.mark.integration


@pytest.mark.parametrize('message', [
    'Corrige o endereço. É Rua das Flores, 102, não 120.',
    'Não é no 120, é no 102.',
    'Cancela meu pedido, mandei para o local errado.',
])
async def test_confirmed_order_retains_delayed_customer_correction_for_operator(delivery_device, message):  # noqa: F811
    case = delivery_device
    phone = '5567900000619'
    access = TenantAccess('owner', case.ctx.actor.account_id)
    async with case.ctx.runtime() as db, tenant_transaction(db, case.tenant):
        policy = delivery_logistics.PolicyUpdate(expected_revision=0, coverage_mode='areas', areas=[
            {'city': 'Campo Grande', 'state': 'MS', 'neighborhood': 'Centro', 'kind': 'included', 'fee_cents': 650}])
        await delivery_logistics.save_policy(db, case.tenant, access, policy)
        settings = delivery_storefront.Storefront(revision=1, slug='broker-qa-' + case.tenant.hex[:12],
            title='Distribuidora QA', enabled=False, allow_delivery=True, allow_pickup=True,
            pickup_details='Depósito de testes', payment_methods=['cash', 'pix'], items=[])
        await delivery_storefront.save_store(db, case.tenant, access, settings)
    await send(case, phone, 'Quero uma água de 20 litros para entrega')
    await send(case, phone, 'Cliente da Simulação')
    await send(case, phone, 'Rua das Flores, 120, Centro, Campo Grande/MS')
    summary = await send(case, phone, 'dinheiro sem troco')
    assert 'Para confirmar,' in summary and '120' in summary
    at = datetime.now(timezone.utc)
    receipt = await send(case, phone, 'confirmo', occurred_at=at.isoformat(), ingress_order=10)
    assert 'registrado' in receipt
    incoming = dict(phone=phone, text=message, event_id='late-real', message_id='late-shopper-message',
                    occurred_at=(at-timedelta(seconds=1)).isoformat(), ingress_order=9)
    result = await event(case, **incoming)
    assert len(result['effects']) == 1, result
    op = result['effects'][0]
    permission = await permit(case, op)
    assert permission['authorized'] and 'revisão' in permission['payload']['text']
    await finish(case, op, 'accepted', provider_id='controlled-late-notice')
    replay = await event(case, **{**incoming, 'event_id':'alternate-relay'})
    assert replay['duplicate'] and replay['effects'] == []
    async with case.ctx.runtime() as db, tenant_transaction(db, case.tenant):
        order_id = await db.scalar(text('SELECT id FROM commercial_orders WHERE tenant_id=:t'), {'t':case.tenant})
        detail = await delivery_orders.detail(db, case.tenant, order_id)
        notes = [row for row in detail['history'] if row['action'] == 'whatsapp_late_review']
        assert len(notes) == 1 and notes[0]['details']['customer_message'] == message
        assert detail['status'] == 'confirmed' and detail['address']['number'] == '120'
        assert detail['address']['street'] == 'Rua das Flores'
        assert detail['delivery_fee_cents'] == 650
        assert await db.scalar(text('SELECT reserved_quantity FROM commercial_inventory WHERE tenant_id=:t AND variant_id=:v'), {'t':case.tenant,'v':case.water}) == 1
    async with case.ctx.migration.connect() as db:
        raw = await db.scalar(text('SELECT details::text FROM commercial_events WHERE tenant_id=:t AND action=\'whatsapp_late_review\''), {'t':case.tenant})
        marker = await db.scalar(text("SELECT payload::text FROM subscription_device_events WHERE tenant_id=:t AND payload->>'message_id'='late-shopper-message'"), {'t':case.tenant})
        assert raw and marker and message not in raw and message not in marker
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t AND status='confirmed'"), {'t':case.tenant}) == 1


async def test_human_control_and_optout_while_late_correction_is_pending(central_device):  # noqa: F811
    from app import inbox_conversations
    from app.delivery_late_messages import read

    case, phone = central_device, '5567900000618'
    await to_confirmation(case, phone)
    at = datetime.now(timezone.utc)
    await send(case, phone, 'confirmo', occurred_at=at.isoformat(), ingress_order=20)
    await set_mode(case, phone, 'human')
    address = 'Corrigindo o endereço, Rua de Teste, 75.'
    info = dict(phone=phone, text=address, event_id='late-human', message_id='private-correction',
                occurred_at=(at-timedelta(seconds=1)).isoformat(), ingress_order=19)
    muted = await event(case, **info)
    assert not muted['effects'] and muted['ignored'] == 'out_of_order'
    assert (await current_row(case,phone))['mode'] == 'human'
    operator = await inbox_conversations.messages(case.tenant,case.row['id'],'+'+phone,before=None,actor=case.ctx.actor)
    assert len([r for r in operator['items'] if r['external_id']=='private-correction' and r['body']==address]) == 1
    assert not any('late_text' in r for r in operator['items'])
    async with case.ctx.migration.connect() as db:
        item = (await db.execute(text("SELECT body,envelope FROM inbox_messages WHERE tenant_id=:t AND external_id='private-correction'"), {'t':case.tenant})).mappings().one()
        assert address not in item['body'] and address not in str(item['envelope'])
        env = item['envelope']
        assert read(case.tenant, 'channel:wrong-tenant-or-contact', env['delivery_late_ref'], env['delivery_late_text']) is None
    await set_mode(case, phone, 'ai')
    ahead = await event(case, **{**info, 'event_id':'before-optout', 'message_id':'before-optout'})
    assert len(ahead['effects']) == 1
    async with case.ctx.migration.begin() as db:
        await db.execute(text("""INSERT INTO subscription_campaign_permissions(tenant_id,phone,version,revoked,source,event_id)
            SELECT :t,:p,1,true,'optout',id FROM subscription_device_events WHERE tenant_id=:t AND payload->>'message_id'='before-optout'
            ON CONFLICT(tenant_id,phone) DO UPDATE SET revoked=true,source='optout',event_id=EXCLUDED.event_id"""), {'t':case.tenant,'p':phone})
    try:
        assert not (await permit(case, ahead['effects'][0]))['authorized']
        blocked = await event(case, **{**info,'event_id':'after-optout','message_id':'after-optout'})
        assert not blocked['effects']
        async with case.ctx.migration.connect() as db:
            count = await db.scalar(text("SELECT count(*) FROM inbox_messages WHERE tenant_id=:t AND external_id='after-optout'"), {'t':case.tenant})
            assert count == 0
    finally:
        async with case.ctx.migration.begin() as db:
            await db.execute(text("DELETE FROM subscription_campaign_permissions WHERE tenant_id=:t AND phone=:p AND source='optout'"),
                             {'t': case.tenant, 'p': phone})


async def test_retry_after_operator_note_commits_leaves_one_review_and_one_notice(central_device, monkeypatch):  # noqa: F811
    from app import subscription_devices

    case, phone = central_device, '5567900000615'
    await to_confirmation(case, phone)
    at = datetime.now(timezone.utc)
    await send(case, phone, 'confirmo', occurred_at=at.isoformat(), ingress_order=6)
    incoming = dict(phone=phone, text='Cancela meu pedido', event_id='relay-one',
                    message_id='late-retry', occurred_at=(at-timedelta(seconds=1)).isoformat(), ingress_order=5)

    async def unavailable(*args, **kwargs):
        raise ConnectionError('synthetic failure after committed operator note')

    with monkeypatch.context() as patch:
        patch.setattr(subscription_devices, '_insert_effect', unavailable)
        with pytest.raises(ConnectionError, match='synthetic failure'):
            await event(case, **incoming)
    async with case.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_events WHERE tenant_id=:t AND action='whatsapp_late_review'"), {'t':case.tenant}) == 1
        assert await db.scalar(text("SELECT count(*) FROM subscription_device_events WHERE tenant_id=:t AND payload->>'message_id'='late-retry'"), {'t':case.tenant}) == 0
    retried = await event(case, **{**incoming, 'event_id': 'relay-two'})
    assert len(retried['effects']) == 1
    notice = retried['effects'][0]
    assert (await permit(case, notice))['authorized']
    await finish(case, notice, 'accepted', provider_id='controlled-retry-ack')
    assert (await event(case, **incoming))['duplicate']
    async with case.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_events WHERE tenant_id=:t AND action='whatsapp_late_review'"), {'t':case.tenant}) == 1
        assert await db.scalar(text("SELECT count(*) FROM inbox_messages WHERE tenant_id=:t AND external_id='late-retry'"), {'t':case.tenant}) == 1
        assert await db.scalar(text("SELECT count(*) FROM subscription_device_effects WHERE tenant_id=:t AND payload->>'delivery_late_notice'='true' AND status='accepted'"), {'t':case.tenant}) == 1


async def test_ambiguous_registered_orders_and_foreign_contact_do_not_receive_an_order_note(delivery_device):  # noqa: F811
    case, phone = delivery_device, '5567900000617'
    await to_confirmation(case, phone)
    await send(case, phone, 'confirmo')
    await send(case, phone, 'Quero uma água de 20 litros para retirar')
    await send(case, phone, 'dinheiro sem troco')
    at = datetime.now(timezone.utc)
    await send(case, phone, 'confirmo', occurred_at=at.isoformat())
    # The later contact never placed either order. Its text must not surface on them.
    other = '5567900000616'
    await send(case, other, 'catálogo', occurred_at=at.isoformat())
    for recipient in (phone, other):
        result = await event(case, phone=recipient, text='Cancela meu pedido', message_id='same-late-message', event_id='same-late-event', occurred_at=(at-timedelta(seconds=1)).isoformat())
        assert not result['effects']
    async with case.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_events WHERE tenant_id=:t AND action='whatsapp_late_review'"), {'t':case.tenant}) == 0
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t AND status='confirmed'"), {'t':case.tenant}) == 2
