from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app import delivery_conversation_schedule as schedule


NOW = datetime(2026, 11, 29, 21, 0, tzinfo=timezone.utc)
ZONE = "America/Campo_Grande"
SHOP = {"timezone": ZONE}
WINDOW = {"coverage_mode": "areas", "scheduling_enabled": True, "timezone": ZONE,
          "lead_minutes": 60, "horizon_days": 3, "windows": [{"weekday": 0, "start": "09:00", "end": "11:00"}]}


@pytest.mark.parametrize("phrase", ["Pra hoje eu preciso de 1 água de 5 litros", "O endereço é Rua 15/11, 12",
                                    "o mercado fecha às 9", "vocês abrem amanhã?", "Fiz o Pix agendado para amanhã",
                                    "ontem às 8 recebi a água", "A água custa a 5 reais?", "quero 2 águas para hoje"])
def test_unrelated_time_does_not_schedule_an_order(phrase):
    assert schedule.request(phrase, NOW, ZONE) is None


@pytest.mark.parametrize("phrase", ["Agendar pra amanhã às 9h", "Manda entregar na segunda às 09:00",
                                    "Quero a entrega dia 30/11 às 9", "Agendar para 30/11/2026 pelas 9"])
async def test_time_zone_and_server_rules(monkeypatch, phrase):
    async def policy(*args):
        return WINDOW
    monkeypatch.setattr(schedule, "get_policy", policy)
    choice = schedule.request(phrase, NOW, ZONE)
    reply, state = await schedule.select(None, uuid4(), SHOP, {"mode": "delivery", "proposal": "old"}, choice, NOW)
    assert reply is None and state["scheduled_at"] == "2026-11-30T13:00:00+00:00"
    assert "proposal" not in state


@pytest.mark.parametrize("kind", ["closed_day", "past", "outside_window", "invalid", "disabled", "no_coverage"])
async def test_unavailable_request_never_falls_back_to_immediate(monkeypatch, kind):
    localshop = {**SHOP, "closed_dates": ["2026-11-30"] if kind == "closed_day" else []}
    config = {**WINDOW, "coverage_mode": "manual" if kind == "no_coverage" else "areas",
              "scheduling_enabled": kind != "disabled"}
    async def get_policy(*args):
        return config
    monkeypatch.setattr(schedule, "get_policy", get_policy)
    choice = {"day": "2026-11-29" if kind == "past" else "2026-11-30",
              "hour": "14:00" if kind == "outside_window" else "09:00"}
    if kind == "invalid":
        choice = schedule.request("agendar 31/02 às 25h", NOW, ZONE)
    reply, state = await schedule.select(None, uuid4(), localshop, {"summary": "old"}, choice, NOW)
    assert reply and state["stage"] == "schedule" and not state.get("scheduled_at") and "summary" not in state


async def test_fractional_answer_preserves_date_and_rechecks_edited_selection(monkeypatch):
    async def get_policy(*args):
        return WINDOW
    monkeypatch.setattr(schedule, "get_policy", get_policy)
    cart = {"items": [{"variant_id": str(uuid4()), "quantity": 1}], "stage":"address", "mode":"delivery"}
    reply, pending = await schedule.respond(None, uuid4(), "Quero agendar para amanhã", cart, SHOP, [], NOW, ["delivery"])
    assert pending["schedule_choices"] and "30/11" in reply
    reply, booked = await schedule.respond(None, uuid4(), "às 10h", pending, SHOP, [], NOW, ["delivery"])
    assert reply is None and booked["scheduled_at"] == "2026-11-30T14:00:00+00:00"
    reply, immediate = await schedule.respond(None, uuid4(), "agora", pending, SHOP, [], NOW, ["delivery"])
    assert reply is None and immediate["mode"] == "delivery" and "schedule_request" not in immediate
    reply, expired = await schedule.respond(None, uuid4(), "1", pending, {**SHOP, "closed_dates":["2026-11-30"]},
                                             [], NOW, ["delivery"])
    assert reply and not expired.get("scheduled_at")
