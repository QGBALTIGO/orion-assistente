"""Select delivery times from the tenant logistics policy in its own timezone."""
from datetime import date, datetime, time, timedelta, timezone
import re
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.delivery_logistics import check_schedule, get_policy
from app.qr_commerce_understanding import norm

WEEKDAYS = ("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo")
DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b")
CLOCK = re.compile(r"\b(?:as\s+|pelas?\s+)(\d{1,2})(?:(?:h|:)(\d{2})?)?\b|\b(\d{1,2})(?:h(\d{2})?|:(\d{2}))\b")
IMMEDIATE = re.compile(r"^(?:pode (?:ser |vir )?|quero |manda |entrega )?(?:agora|imediat[ao]|sem agendar|o quanto antes)$")


def request(body, now, zone, waiting=False):
    value = norm(body).strip(" .!?")
    if re.search(r"\b(?:cancel|pagament|paguei|comprovante|fiz o pix|pix agendado|pedido de ontem)\w*", value):
        return None
    if IMMEDIATE.fullmatch(value):
        return {"immediate": True} if waiting else None
    explicit_booking = bool(re.search(r"\b(?:agend\w*|marcar a entrega|outro horario)\b", value))
    delivery_words = bool(re.search(r"\b(?:entreg(?:a|ar|uem)|levar|trazer|chegar)\b", value))
    if re.search(r"\b(?:ontem|mercado fecha|voc[eê]s abrem|horario de funcionamento)\b", value):
        return None
    explicit = DATE.search(value)
    day_name = next((name for name in ("depois de amanha", "amanha", "hoje", *WEEKDAYS)
                     if re.search(r"\b" + name + r"\b", value)), None)
    clock = CLOCK.search(value)
    if not (explicit or day_name or clock or re.search(r"\b(?:agendar|agendamento|agendada|marcar a entrega|outro horario)\b", value)):
        return None
    if not (waiting or explicit_booking or delivery_words and (clock or explicit or day_name != "hoje" and day_name)):
        return None
    local_day = now.astimezone(ZoneInfo(zone)).date()
    day = None
    try:
        if explicit:
            day = date(int(explicit[3] or local_day.year), int(explicit[2]), int(explicit[1]))
        elif day_name in WEEKDAYS:
            day = local_day + timedelta(days=(WEEKDAYS.index(day_name)-local_day.weekday())%7)
        elif day_name:
            day = local_day + timedelta(days={"hoje":0, "amanha":1, "depois de amanha":2}[day_name])
        hour = time(int(clock[1] or clock[3]), int(clock[2] or clock[4] or clock[5] or 0)) if clock else None
    except ValueError:
        return {"invalid": True}
    return {"day":day.isoformat() if day else None, "hour":hour.isoformat(timespec="minutes") if hour else None}


def clear(state):
    return {k:v for k,v in state.items() if k not in {"schedule_request","schedule_choices","scheduled_at",
                                                       "summary","proposal","delivery_presentation_id"}}


def label(instant, zone):
    return datetime.fromisoformat(instant).astimezone(ZoneInfo(zone)).strftime("%d/%m/%Y às %H:%M")


async def select(db, tenant, shop, state, choice, now):
    """Never silently replace a requested appointment with immediate delivery."""
    draft = clear(state)
    if choice.get("immediate"):
        draft["mode"] = "delivery"
        return None, draft
    from app.delivery_storefront import schedule_options

    policy = await get_policy(db, tenant)
    options = schedule_options(policy, shop, now) if policy["coverage_mode"] == "areas" else []
    zone = ZoneInfo(shop["timezone"])
    selected = None
    if choice.get("day") and choice.get("hour"):
        local = datetime.fromisoformat(choice["day"]+"T"+choice["hour"]).replace(tzinfo=zone)
        # Nonexistent/ambiguous wall times cannot be selected implicitly.
        instant = local.astimezone(timezone.utc)
        if (instant.astimezone(zone).replace(tzinfo=None)==local.replace(tzinfo=None)
            and local.utcoffset()==local.replace(fold=1).utcoffset()
            and choice["day"] not in shop.get("closed_dates",()) and policy["coverage_mode"] == "areas"):
            try:
                selected = check_schedule(policy, instant, now).isoformat()
            except HTTPException:
                pass
        if selected:
            draft.update(mode="delivery", scheduled_at=selected)
            return None, draft
    # Display a bounded selection. Keep exact instants, never rebind old ordinal
    # answers to a freshly reordered list.
    if choice.get("day"):
        same_day = [s for s in options if datetime.fromisoformat(s["when"]).astimezone(zone).date().isoformat() == choice["day"]]
        if same_day:
            options = same_day
    sample = options[:5]
    draft.update(stage="schedule", schedule_request=choice, schedule_choices=[s["when"] for s in sample])
    if not sample:
        return ("Não encontrei um horário de entrega disponível para agendar. Se quiser consultar a entrega "
                "imediata, diga “agora”. Também pode escrever *atendente*."), draft
    text = "\n".join(f"{i}. {s['label']}" for i,s in enumerate(sample,1))
    return ("Qual desses horários de entrega serve para você?\n" + text +
            "\nPode responder com o número da opção ou informar o dia e a hora."), draft


async def respond(db, tenant, body, state, shop, items, now, modes):
    if not state.get("items") or state.get("choices") or state.get("partial_items"):
        return None
    waiting = state.get("stage") == "schedule"
    value = norm(body).strip(" .!?")
    option = re.fullmatch(r"(?:opcao )?(\d{1,2})", value)
    choice: dict | None
    if waiting and option:
        options = state.get("schedule_choices", [])
        number = int(option[1])
        if not 0 < number <= len(options):
            return "Escolha um dos horários listados ou diga o dia e a hora que prefere.", state
        local = datetime.fromisoformat(options[number-1]).astimezone(ZoneInfo(shop["timezone"]))
        choice = {"day": local.date().isoformat(), "hour": local.strftime("%H:%M")}
    else:
        choice = request(body, now, shop["timezone"], waiting or bool(state.get("scheduled_at")))
    if choice is None:
        if waiting and not re.search(r"\b(?:retirar|retirada|buscar|cancel\w*|atendente|humano)\b",value):
            return "Para agendar, diga o dia e o horário. Para consultar entrega imediata, diga “agora”.", state
        return None
    if waiting and not choice.get("invalid") and not choice.get("immediate"):
        previous = state.get("schedule_request") or {}
        choice = {key: choice.get(key) or previous.get(key) for key in ("day", "hour")}
    if "delivery" not in modes:
        return "Esses itens não têm entrega disponível para agendar. Se quiser falar com a equipe, escreva *atendente*.", state
    return await select(db, tenant, shop, state, choice, now)
