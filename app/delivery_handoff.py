"""Bridge verified Delivery contacts to the existing operator conversation and send slot."""
from datetime import date, time

from sqlalchemy import text

from app import delivery_customer_requests as requests, inbox_control, inbox_runtime
from app.database import get_session_factory, tenant_transaction


async def change_mode(db, tenant, row, mode):
    await inbox_control.control_event(db, tenant, row, mode, "customer")
    await db.execute(text("""UPDATE inbox_controls SET mode=:mode,revision=revision+1,
        updated_at=clock_timestamp() WHERE tenant_id=:t AND id=:id"""),
        {"mode": mode, "t": tenant, "id": row["id"]})


async def start(db, device, phone, payload, body, state, media, *, emergency=False, voice_source_id=None):
    tenant, channel = device["tenant_id"], device["channel_id"]
    kind = media.type if media else ("interactive" if payload.selection_id else "text")
    record = body or {"audio": "[Áudio]", "image": "[Imagem]", "document": "[Documento]",
                      "location": "[Localização fixa]", "live_location": "[Localização em tempo real]",
                      "sticker": "[Figurinha]", "interactive": "[Resposta a uma opção]"}.get(kind, "[Mídia]")
    envelope = {"version": 1, "kind": kind, "delivery_device_id": str(device["id"])}
    external = voice_source_id or payload.message_id or payload.event_id
    if voice_source_id:
        # Keep the transcription on the original audio. Never submit ASR text as a
        # new customer message: the inbox applies consent rules on new messages.
        kind, record = "audio", "[Áudio]"
        envelope["kind"] = kind
    await inbox_runtime.record_inbound(db, tenant, channel, phone, external,
        (record if voice_source_id else payload.text or record)[:1500], kind if kind in {"text", "audio"} else "unsupported",
        payload.occurred_at, envelope=envelope, detect_handoff=False)
    row = await inbox_control.lock_control(db, tenant, channel, phone)
    if voice_source_id:
        await db.execute(text("""UPDATE inbox_messages
            SET body=:label,envelope=envelope || jsonb_build_object('source','speech_recognition',
                    'source_message_id',CAST(:external AS text)),updated_at=clock_timestamp()
            WHERE tenant_id=:t AND control_id=:control AND direction='in' AND source='customer'
                AND kind='audio' AND external_id=:external AND envelope->>'delivery_device_id'=:device"""),
            {"label": ("[Transcrição automática do áudio] " + (payload.text or ""))[:1500],
             "t": tenant, "control": row["id"], "external": external, "device": str(device["id"])})
    if row["mode"] == "human" and not row["assigned_account_id"] and not row["pending_operation"]:
        if not voice_source_id and state.get("central_handoff") and requests.requested_resume(body or ""):
            await change_mode(db, tenant, row, "ai")
            row = {**row, "mode": "ai"}
    if row["mode"] != "ai":
        if emergency:
            await save_context(db, tenant, row["id"], external,
                "Relato de risco imediato durante atendimento humano. Verifique a segurança do cliente.")
        elif media and media.subject in {"receipt", "scheduled_receipt"}:
            await save_context(db, tenant, row["id"], external,
                "Arquivo de pagamento recebido durante o atendimento humano. " + receipt_note(media.model_dump(mode="json")))
        return row, {**requests.pause(state, state.get("handoff_reason", "operator")), "central_handoff": True}, True
    if state.get("central_handoff"):
        # The operator released this conversation (or an unassigned customer
        # resumed it). A delivered pre-transfer summary is never valid again.
        state = {**requests.resume(state), "on_hold": True}
    return row, state, False


async def held_while_disabled(db, device, phone):
    # An operator takeover survives a flag change. Previously adopted contacts
    # consult the committed row without collecting more Central history.
    return not await db.scalar(text("""SELECT mode='ai' AND pending_operation IS NULL
        FROM inbox_controls WHERE tenant_id=:t AND channel_id=:c AND contact_e164=:phone"""),
        {"t": device["tenant_id"], "c": device["channel_id"], "phone": phone})


REASONS = {
    "safety": "Relato de risco imediato", "customer_request": "Cliente solicitou uma pessoa",
    "payment_review": "Cliente solicitou conferência de pagamento",
    "payment_and_order_review": "Conferir pagamento e solicitação sobre o pedido",
    "order_complaint": "Reclamação sobre o pedido", "refund": "Pedido de reembolso para revisão",
}


def receipt_note(observation):
    fields = []
    amount = observation.get("amount_cents")
    if type(amount) is int and 0 < amount <= 99_999_999_999:
        fields.append(f"R$ {amount // 100},{amount % 100:02d}")
    for field, validator, formatting in (("payment_date", date, "%d/%m/%Y"), ("payment_time", time, "%H:%M")):
        try:
            fields.append(validator.fromisoformat(observation[field]).strftime(formatting))
        except (KeyError, TypeError, ValueError):
            continue
    data = "Dados lidos no arquivo: " + ", ".join(fields) + ". " if fields else ""
    return data + "Conferência do crédito no extrato pendente."


async def save_context(db, tenant, control, external, context):
    await db.execute(text("""UPDATE inbox_messages SET envelope=jsonb_set(envelope,'{delivery_handoff}',
       to_jsonb(CAST(:context AS text)),true) WHERE tenant_id=:t AND control_id=:id
       AND direction='in' AND source='customer' AND external_id=:external"""),
       {"context": context[:1500], "t": tenant, "id": control, "external": external})


async def register_request(db, device, control, state, reply, external, draft_summary):
    if not state.get("paused") or control["mode"] != "ai" or not reply:
        return state, reply, False
    await change_mode(db, device["tenant_id"], control, "human")
    reason = REASONS.get(state.get("handoff_reason"), "Solicitação de atendimento da equipe")
    reference = (state.get("order_case") or {}).get("code") or state.get("last_order")
    context = [reason]
    if reference:
        context.append("Pedido relacionado: " + str(reference))
    if state.get("handoff_reason", "").startswith("payment") and state.get("delivery_receipt_observation"):
        context.append(receipt_note(state["delivery_receipt_observation"]))
    if draft_summary:
        context.append("Resumo anterior à pausa, sujeito a nova validação:\n" + draft_summary.partition("Está tudo certinho?")[0].strip())
    await save_context(db, device["tenant_id"], control["id"], external, "\n".join(context))
    state = {**state, "central_handoff": True}
    if state.get("handoff_reason") != "safety":
        reply = reply.replace(requests.RESUME, "").strip()
        reply += (" A solicitação ficou registrada na Central da loja. Se quiser voltar ao atendimento automático "
                  "antes de alguém assumir, escreva *retomar atendimento*.")
    return state, reply, True


async def send_slot(device, effect, *, recheck):
    """The operator cannot take over during this signed recipient's provider call."""
    if not inbox_control.enabled():
        return not effect["payload"].get("delivery_central", False)
    tenant, channel = device["tenant_id"], device["channel_id"]
    payload = effect["payload"]
    phone, body = "+" + payload["phone"].removeprefix("+"), payload["text"]
    digest = inbox_runtime.fingerprint(phone, body)
    async with get_session_factory()() as db, tenant_transaction(db, tenant):
        row = await inbox_control.lock_control(db, tenant, channel, phone)
        if payload.get("delivery_handoff_notice"):
            if row["mode"] != "human" or row["assigned_account_id"] is not None:
                return False
        elif row["mode"] != "ai":
            return False
        if row["pending_operation"]:
            return row["pending_operation"] == effect["id"] and row["pending_fingerprint"] == digest
        if recheck:
            return False
        await inbox_runtime.record_outbound(db, tenant, row, effect["id"], "assistant", body[:1500], digest, status="sending")
        await db.execute(text("""UPDATE inbox_controls SET pending_operation=:operation,pending_fingerprint=:digest,
                    pending_since=clock_timestamp() WHERE id=:id AND tenant_id=:t"""),
                    {"operation": effect["id"], "digest": digest, "id": row["id"], "t": tenant})
        return True


async def finish_slot(device, effect, outcome, provider_id):
    if outcome not in {"uncertain", "accepted", "failed", "not_sent"}:
        return
    tenant = device["tenant_id"]
    phone = "+" + effect["payload"]["phone"].removeprefix("+")
    # A flag change does not abandon an outstanding send. No inbox read/write
    # is needed for an effect created while the integration was switched off.
    if not effect["payload"].get("delivery_central") and not inbox_control.enabled():
        return
    async with get_session_factory()() as db, tenant_transaction(db, tenant):
        row = (await db.execute(text("""SELECT id,pending_operation FROM inbox_controls
          WHERE tenant_id=:t AND channel_id=:c AND contact_e164=:phone FOR UPDATE"""),
          {"t": tenant, "c": device["channel_id"], "phone": phone})).mappings().one_or_none()
        if not row or row["pending_operation"] != effect["id"]:
            return
        if outcome == "accepted":
            await inbox_runtime.accepted(db, tenant, effect["id"], provider_id)
        else:
            await db.execute(text("""UPDATE inbox_messages SET status=:status,updated_at=clock_timestamp()
                WHERE id=:op AND tenant_id=:t AND direction='out'"""),
                {"status": "uncertain" if outcome == "uncertain" else "failed", "op": effect["id"], "t": tenant})
        if outcome != "uncertain":
            await db.execute(text("""UPDATE inbox_controls SET pending_operation=NULL,pending_fingerprint=NULL,pending_since=NULL
                WHERE id=:id AND tenant_id=:t"""), {"id": row["id"], "t": tenant})
