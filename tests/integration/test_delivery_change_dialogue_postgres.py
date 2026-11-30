"""Replay the WhatsApp cash conversation through the broker and check the committed ledger."""
import json
import os
from pathlib import Path

import pytest
from sqlalchemy import text
from test_delivery_broker_resilience import delivery_device, device_case, disposable_environment, new_owner_http, onboarding_db, send
from test_subscription_devices_postgres import event

__all__ = ["delivery_device", "device_case", "disposable_environment", "new_owner_http", "onboarding_db"]
pytestmark = pytest.mark.integration


@pytest.mark.parametrize("case_name,turns,method,tender", [
    ("print", ["Sim, pra 100"], "cash", 10000),
    ("incompleto", ["Sim", "Tenho uma nota de cem"], "cash", 10000),
    ("insuficiente", ["Sim, pra 5", "Só tenho uma nota de 100"], "cash", 10000),
    ("duas-notas", ["50 ou 100", "Na verdade, pra 50"], "cash", 5000),
    ("exato", ["Não, sem troco"], "cash", None),
    ("valor-certo", ["Tenho o valor certo"], "cash", None),
    ("mudou-para-pix", ["Sim, pra 100", "Na verdade prefiro Pix"], "pix", None),
])
async def test_real_cash_question_in_authenticated_delivery(delivery_device, case_name, turns, method, tender):
    case = delivery_device
    phone = "5567900000456"
    conversation = []

    async def turn(message, **ids):
        answer = await send(case, phone, message, **ids)
        conversation.append({"cliente": message, "orion": answer})
        return answer

    await turn("Quero uma água de 20 litros para retirar")
    await turn("Cliente Simulado")
    initial = await turn("Dinheiro")
    assert "troco" in initial.lower()
    for phrase in turns:
        reply = await turn(phrase)
        assert reply != initial, conversation
        if phrase in {"Sim", "50 ou 100"}:
            assert "valor" in reply.lower() or "nota" in reply.lower()
            assert "Para confirmar," not in reply
        if phrase == "Sim, pra 5":
            assert "menor" in reply and "Para confirmar," not in reply
    assert "Para confirmar," in reply, conversation
    if tender is None:
        assert "Troco previsto" not in reply
    else:
        assert f"Valor entregue em dinheiro: R$ {tender // 100},00" in reply
        assert f"Troco previsto: R$ {(tender - case.price) // 100},10" in reply
    async with case.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t": case.tenant}) == 0
    ids = {"event_id": "confirm-cash-test", "message_id": "cash-confirmation"}
    assert "registrado" in (await turn("Sim, pode confirmar!", **ids)).lower()
    duplicate = await event(case, phone=phone, text="Sim, pode confirmar!", **ids)
    assert duplicate["duplicate"] and not duplicate["effects"]
    async with case.ctx.migration.connect() as db:
        result = (await db.execute(text("""
            SELECT s.payment_preference, s.change_for_cents, q.total_cents, o.payment_status
              FROM delivery_storefront_orders s
              JOIN commercial_orders o ON (o.tenant_id,o.id)=(s.tenant_id,s.order_id)
              JOIN commercial_quotes q ON (q.tenant_id,q.id)=(o.tenant_id,o.quote_id)
             WHERE o.tenant_id=:t AND q.contact_e164=:phone
        """), {"t": case.tenant, "phone": "+" + phone})).mappings().one()
        assert tuple(result.values()) == (method, tender, case.price, "not_verified")
        reserved = await db.scalar(text("SELECT reserved_quantity FROM commercial_inventory WHERE tenant_id=:t AND variant_id=:v"),
                                   {"t": case.tenant, "v": case.water})
        assert reserved == 1
    if target := os.getenv("ORION_DELIVERY_CASH_EVIDENCE_DIR"):
        path = Path(target)
        path.mkdir(parents=True, exist_ok=True)
        data = {"case": case_name, "transport": "broker autenticado com peer sintético", "turns": conversation,
                "order": dict(result), "reserved": reserved, "duplicate_effects": duplicate["effects"]}
        (path / f"{case_name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


@pytest.mark.parametrize("where", ["change", "confirm"])
async def test_store_removes_cash_mid_conversation(delivery_device, where):
    from app import delivery_storefront
    from app.database import tenant_transaction
    from app.tenant_access import TenantAccess

    case = delivery_device
    phone = "5567900000471"
    await send(case, phone, "Quero uma água de 20 litros para retirar")
    await send(case, phone, "Cliente da Simulação")
    await send(case, phone, "Dinheiro")
    if where == "confirm":
        assert "Para confirmar," in await send(case, phone, "Sim, pra 100")
    async with case.ctx.runtime() as db, tenant_transaction(db, case.tenant):
        await delivery_storefront.save_store(db, case.tenant, TenantAccess("owner", case.ctx.actor.account_id),
            delivery_storefront.Storefront(revision=1, slug="broker-qa-" + case.tenant.hex[:12], title="Distribuidora QA",
                enabled=False, allow_pickup=True, pickup_details="Depósito de testes", payment_methods=["pix"], items=[]))
    reply = await send(case, phone, "Sim, pra 100" if where == "change" else "confirmo")
    assert "Pix" in reply and "Para confirmar," not in reply and "troco" not in reply.lower(), reply
    assert "registrado" not in reply.lower()
    async with case.ctx.migration.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM commercial_orders WHERE tenant_id=:t"), {"t": case.tenant}) == 0
    summary = await send(case, phone, "Pix")
    assert "Para confirmar," in summary and "Troco previsto" not in summary
    assert "registrado" in (await send(case, phone, "confirmo")).lower()
