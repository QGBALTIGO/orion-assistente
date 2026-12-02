"""Tenant-scoped SQL operations for the management panel.

Callers must enter tenant_transaction after resolving account membership.
No function sends messages, creates charges, or contacts an external service.
"""
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
import re
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import text

from app.catalog_api import audit
from app.management_schemas import MAX_REPORT_DAYS, SitePreferences
from app.customer_names import display_customer
from app import site_branding

WRITE_FIELDS = {
    "customers": frozenset({"name", "whatsapp_e164", "instagram", "neighborhood", "city", "email", "birth_date", "birth_month", "birth_day", "notes", "active", "deleted_at"}),
    "financial_entries": frozenset({"kind", "description", "amount_cents", "category", "payment_method", "status", "entry_type", "occurred_at", "customer_id", "professional_id", "appointment_id", "notes",
        "fleet_vehicle_id", "fleet_phase", "fleet_expense_type", "fleet_supplier", "fleet_odometer_km",
        "fleet_fuel_ml", "fleet_unit_price_mills"}),
    "loyalty_rules": frozenset({"name", "earning_mode", "points_per_visit", "spend_step_cents", "points_per_step", "reward_points", "reward_description", "active",
                              "reward_type", "reward_percent", "reward_value_cents", "reward_service_id", "reward_valid_days"}),
    "loyalty_transactions": frozenset({"customer_id", "rule_id", "appointment_id", "points_delta", "reason"}),
    "professional_goals": frozenset({"professional_id", "metric", "start_date", "end_date", "target_value", "active", "recurrence", "deleted_at"}),
    "campaigns": frozenset({"name", "message", "audience", "scheduled_at", "template_name", "status"}),
}


def checked_fields(table, values):
    if table not in WRITE_FIELDS or not values or not set(values) <= WRITE_FIELDS[table]:
        raise ValueError("Unsupported internal management columns")


def clean_row(row):
    if row is None:
        return None
    data = dict(row)
    data.pop("tenant_id", None)
    if "fleet_vehicle_id" in data and data["fleet_vehicle_id"] is None:
        for field in tuple(data):
            if field.startswith("fleet_"):
                data.pop(field)
    if "whatsapp_e164" in data:
        data["phone"] = data.pop("whatsapp_e164")
        data = display_customer(data)
    return data


def report_period(start_date: date | None, end_date: date | None, tz: str, now=None):
    zone = ZoneInfo(tz)
    today = (now or datetime.now(timezone.utc)).astimezone(zone).date()
    end = end_date or today
    start = start_date or end.replace(day=1)
    if not 0 <= (end - start).days < MAX_REPORT_DAYS or start.year < 1900 or end.year > 2100:
        raise HTTPException(422, "Selecione um período de até 366 dias, com início anterior ou igual ao fim")
    lower = datetime.combine(start, time.min, zone).astimezone(timezone.utc)
    upper = datetime.combine(end + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
    return {"start_date": start, "end_date": end, "timezone": tz}, lower, upper


async def period_for(db, tenant_id, start_date=None, end_date=None):
    tz = (await db.execute(text("SELECT timezone FROM tenants WHERE id=:tenant"), {"tenant": tenant_id})).scalar_one_or_none()
    if tz is None:
        raise HTTPException(404, "Empresa não encontrada")
    return report_period(start_date, end_date, tz)


async def request_identity(db, tenant_id, operation, key, payload, *, entity_id=None):
    fingerprint = hashlib.sha256(json.dumps(jsonable_encoder(payload), ensure_ascii=False, sort_keys=True,
                                           separators=(",", ":")).encode()).hexdigest()
    identity = entity_id or uuid4()
    inserted = (await db.execute(text("""
        INSERT INTO management_requests (tenant_id,operation,idempotency_key,fingerprint,entity_id)
        VALUES (:tenant,:operation,:key,:fingerprint,:id)
        ON CONFLICT (tenant_id,operation,idempotency_key) DO NOTHING RETURNING entity_id
    """), {"tenant": tenant_id, "operation": operation, "key": key, "fingerprint": fingerprint, "id": identity})).scalar_one_or_none()
    if inserted is not None:
        return identity, False
    existing = (await db.execute(text("""
        SELECT fingerprint,entity_id FROM management_requests
        WHERE tenant_id=:tenant AND operation=:operation AND idempotency_key=:key
    """), {"tenant": tenant_id, "operation": operation, "key": key})).mappings().one()
    if existing["fingerprint"] != fingerprint:
        raise HTTPException(409, "Esta chave de operação já foi utilizada com outros dados")
    return existing["entity_id"], True


async def get_row(db, tenant_id, table, identity, *, lock=False):
    if table not in WRITE_FIELDS:
        raise ValueError("Unknown internal management table")
    result = (await db.execute(text(f"SELECT * FROM {table} WHERE tenant_id=:tenant AND id=:id" + (" FOR UPDATE" if lock else "")),
                               {"tenant": tenant_id, "id": identity})).mappings().one_or_none()
    if result is None:
        raise HTTPException(404, "Registro não encontrado nesta empresa")
    return dict(result)


async def insert_row(db, tenant_id, table, values, key, operation=None):
    checked_fields(table, values)
    if table == "customers" and values.get("whatsapp_e164"):
        from app.customer_identity import resolve_customer
        async with db.begin_nested() as attempt:
            row, created = await resolve_customer(db, tenant_id, values["whatsapp_e164"], values["name"], attributes=values)
            identity, replay = await request_identity(db, tenant_id, operation or table, key, values, entity_id=row["id"])
            if replay:
                # The original customer may have changed phone since this
                # request. Roll back any tentative insert before its replay.
                await attempt.rollback()
            elif row.get("deleted_at") is not None:
                raise HTTPException(409, "Este telefone já está vinculado a um cliente removido. Revise o cadastro antes de continuar")
        if replay:
            return {**await get_row(db, tenant_id, table, identity), "reused_existing": True}
        if created:
            await audit(db, tenant_id, "management_created", table, identity)
        return row if created else {**row, "reused_existing": True}
    if table == "financial_entries":
        from app.financial_settlements import lock_professionals
        await lock_professionals(db, tenant_id, [values.get("professional_id")])
    identity, replay = await request_identity(db, tenant_id, operation or table, key, values)
    if replay:
        row = await get_row(db, tenant_id, table, identity)
        return {**row, "reused_existing": True} if table == "customers" else row
    if table == "financial_entries" and values.get("fleet_vehicle_id"):
        from app.fleet_expenses import validate_vehicle_link
        await validate_vehicle_link(db, tenant_id, values["fleet_vehicle_id"])
    fields = list(values)
    result = (await db.execute(text(f"INSERT INTO {table} (tenant_id,id,{','.join(fields)}) "
        f"VALUES (:tenant,:id,{','.join(':'+field for field in fields)}) RETURNING *"),
        {"tenant": tenant_id, "id": identity, **values})).mappings().one()
    await audit(db, tenant_id, "management_created", table, identity)
    return dict(result)


async def update_row(db, tenant_id, table, identity, version, values):
    checked_fields(table, values)
    if table == "loyalty_transactions":
        raise ValueError("Point history is append-only")
    if table == "financial_entries":
        from app.financial_settlements import ensure_editable_entry, lock_professionals
        previous = await get_row(db, tenant_id, table, identity)
        await lock_professionals(db, tenant_id, [previous.get("professional_id"), values.get("professional_id")])
        previous = await get_row(db, tenant_id, table, identity, lock=True)
        if previous.get("category") == "Delivery" and (await db.execute(text("""
            SELECT EXISTS(SELECT 1 FROM management_requests WHERE tenant_id=:t
                AND operation IN ('delivery_order_receipt','delivery_order_refund') AND entity_id=:id)
        """), {"t":tenant_id,"id":identity})).scalar_one():
            raise HTTPException(409, "Este recebimento está vinculado a um pedido de Delivery")
        if previous.get("category") == "Compras de distribuição" and (await db.execute(text("""
            SELECT EXISTS(SELECT 1 FROM management_requests WHERE tenant_id=:t
                AND operation='delivery_supplier_purchase' AND entity_id=:id)
        """), {"t":tenant_id,"id":identity})).scalar_one():
            changed = {key for key, value in values.items() if value != previous.get(key)}
            if changed - {"status", "payment_method", "notes"}:
                raise HTTPException(409, "O valor e a origem são definidos pelo recebimento da compra")
            if "status" in changed and (previous["status"], values["status"]) != ("pending", "paid"):
                raise HTTPException(409, "A compra só permite baixar a despesa pendente")
            if "payment_method" in changed and "status" not in changed:
                raise HTTPException(409, "Informe a forma de pagamento no momento da baixa")
        await ensure_editable_entry(db, tenant_id, identity)
        from app.service_receipts import prepare_edit
        values = await prepare_edit(db, tenant_id, previous, values)
        if not values:
            raise HTTPException(422, "A data do serviço é preservada; informe a data ao registrar o recebimento")
    assignments = ",".join(f"{column}=:{column}" for column in values)
    row = (await db.execute(text(f"""
        UPDATE {table} SET {assignments},version=version+1,updated_at=now()
        WHERE tenant_id=:tenant AND id=:id AND version=:expected RETURNING *
    """), {"tenant": tenant_id, "id": identity, "expected": version, **values})).mappings().one_or_none()
    if row is None:
        await get_row(db, tenant_id, table, identity)
        raise HTTPException(409, "O registro foi alterado. Atualize os dados antes de salvar novamente")
    await audit(db, tenant_id, "management_updated", table, identity)
    if table == "financial_entries" and previous.get("service_receivable"):
        from app.service_receipts import history as receipt_history
        await receipt_history(db, tenant_id, identity, "edit", previous, dict(row))
    return dict(row)


async def validate_links(db, tenant_id, values):
    for key, table in (("customer_id", "customers"), ("professional_id", "professionals"), ("rule_id", "loyalty_rules")):
        if values.get(key) is not None:
            found = (await db.execute(text(f"SELECT id FROM {table} WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": tenant_id, "id": values[key]})).scalar_one_or_none()
            if found is None:
                raise HTTPException(404, "O vínculo informado não pertence a esta empresa")
    if values.get("appointment_id") is not None:
        appointment = (await db.execute(text("""
            SELECT customer_id,professional_id FROM appointments WHERE tenant_id=:tenant AND id=:id
        """), {"tenant": tenant_id, "id": values["appointment_id"]})).mappings().one_or_none()
        if appointment is None:
            raise HTTPException(404, "Agendamento não encontrado nesta empresa")
        for key in ("customer_id", "professional_id"):
            if values.get(key) is not None and values[key] != appointment[key]:
                raise HTTPException(422, "Cliente ou profissional não corresponde ao agendamento")


CUSTOMER_SELECT = """
    SELECT c.*,
       (SELECT count(*) FROM appointments a WHERE a.tenant_id=c.tenant_id AND a.customer_id=c.id
          AND (a.status <> 'hold' OR a.hold_expires_at > now())) AS total_appointments,
       (SELECT max(a.start_at) FROM appointments a WHERE a.tenant_id=c.tenant_id AND a.customer_id=c.id
          AND a.status='completed') AS last_visit_at,
       (SELECT count(*) FROM appointments a WHERE a.tenant_id=c.tenant_id AND a.customer_id=c.id
          AND a.status='completed') AS completed_appointments,
       (SELECT COALESCE(sum(a.total_cents),0) FROM appointments a WHERE a.tenant_id=c.tenant_id
          AND a.customer_id=c.id AND a.status='completed') AS total_spent_cents,
       (SELECT COALESCE(sum(l.points_delta),0) FROM loyalty_transactions l
          WHERE l.tenant_id=c.tenant_id AND l.customer_id=c.id) AS loyalty_points,
       (SELECT COALESCE(sum(h.reported_appointments),0) FROM customer_legacy_history h
          WHERE h.tenant_id=c.tenant_id AND h.customer_id=c.id) AS legacy_appointments,
       (SELECT COALESCE(sum(h.reported_spent_cents),0) FROM customer_legacy_history h
          WHERE h.tenant_id=c.tenant_id AND h.customer_id=c.id) AS legacy_spent_cents
    FROM customers c
"""


def customer_filter(tenant_id, q="", status="all", birthday_month=None, risk_days=30, name_phones=None):
    if risk_days not in (30, 60, 90):
        raise HTTPException(422, "O filtro de risco permite 30, 60 ou 90 dias")
    clauses = ["c.tenant_id=:tenant", "c.deleted_at IS NULL"]
    parameters = {"tenant": tenant_id}
    if q:
        # Treat SQL wildcard characters as literal search text.
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        search = "c.name ILIKE :search OR c.whatsapp_e164 ILIKE :search OR c.email ILIKE :search"
        if re.fullmatch(r"[+0-9\s().-]+", q):
            digits = re.sub(r"[^0-9]", "", q)
            if digits:
                search += " OR c.whatsapp_e164 ILIKE :phone_search"
                parameters["phone_search"] = "%" + digits + "%"
        if name_phones:
            search += " OR c.whatsapp_e164=ANY(CAST(:name_phones AS text[]))"
            parameters["name_phones"] = name_phones
        clauses.append("(" + search + ")")
        parameters["search"] = "%" + escaped + "%"
    if status in ("active", "inactive"):
        clauses.append("c.active=:active")
        parameters["active"] = status == "active"
    elif status == "at_risk":
        clauses.append("""c.active AND (SELECT max(a.start_at) FROM appointments a
            WHERE a.tenant_id=c.tenant_id AND a.customer_id=c.id AND a.status='completed')
            < now() - CAST(:risk_days AS integer) * interval '1 day'
            AND NOT EXISTS (SELECT 1 FROM appointments future WHERE future.tenant_id=c.tenant_id
                AND future.customer_id=c.id AND future.start_at>now()
                AND (future.status='confirmed' OR (future.status='hold' AND future.hold_expires_at>now())))""")
        parameters["risk_days"] = risk_days
    elif status == "birthday" and birthday_month is None:
        clauses.append("""coalesce(to_char(c.birth_date,'MM-DD'),lpad(c.birth_month::text,2,'0')||'-'||lpad(c.birth_day::text,2,'0')) IN (
            SELECT to_char(date(now() AT TIME ZONE t.timezone)
                - EXTRACT(DOW FROM now() AT TIME ZONE t.timezone)::integer + days.day_offset,'MM-DD')
            FROM tenants t CROSS JOIN generate_series(0,6) AS days(day_offset) WHERE t.id=:tenant)""")
    if birthday_month is not None:
        clauses.append("coalesce(EXTRACT(MONTH FROM c.birth_date),c.birth_month)=:birthday_month")
        parameters["birthday_month"] = birthday_month
    return " AND ".join(clauses), parameters


async def customers(db, tenant_id, q="", status="all", birthday_month=None, limit=50, offset=0, risk_days=30, name_phones=None):
    where, parameters = customer_filter(tenant_id, q, status, birthday_month, risk_days, name_phones)
    total = (await db.execute(text("SELECT count(*) FROM customers c WHERE " + where), parameters)).scalar_one()
    rows = (await db.execute(text(CUSTOMER_SELECT + " WHERE " + where + " ORDER BY c.name,c.id LIMIT :limit OFFSET :offset"),
                            {**parameters, "limit": limit, "offset": offset})).mappings().all()
    return {"items": [clean_row(row) for row in rows], "total": total, "limit": limit, "offset": offset}


async def customer_detail(db, tenant_id, customer_id):
    row = (await db.execute(text(CUSTOMER_SELECT + " WHERE c.tenant_id=:tenant AND c.id=:id AND c.deleted_at IS NULL"),
        {"tenant": tenant_id, "id": customer_id})).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Cliente não encontrado")
    return clean_row(row)


async def customer_service_history(db, tenant_id, customer_id, limit=6, offset=0):
    """Paginated completed bookings with immutable per-service snapshots.

    A customer must be visible in the currently authenticated tenant. All
    reads run under tenant RLS; never fetch records by an unscoped UUID.
    Cancelled, future, no-show and temporary bookings are excluded.
    """
    exists = (await db.execute(text("""
        SELECT 1 FROM customers WHERE tenant_id=:tenant AND id=:customer AND deleted_at IS NULL
    """), {"tenant": tenant_id, "customer": customer_id})).scalar_one_or_none()
    if exists is None:
        raise HTTPException(404, "Cliente não encontrado")

    args = {"tenant": tenant_id, "customer": customer_id, "limit": limit, "offset": offset}
    total = (await db.execute(text("""
        SELECT count(*) FROM appointments
        WHERE tenant_id=:tenant AND customer_id=:customer AND status='completed'
    """), args)).scalar_one()
    bookings = (await db.execute(text("""
        SELECT a.id,a.protocol,a.start_at,a.end_at,a.total_cents,
               a.original_total_cents,a.discount_cents,
               p.name AS professional_name
        FROM appointments a
        JOIN professionals p ON p.tenant_id=a.tenant_id AND p.id=a.professional_id
        WHERE a.tenant_id=:tenant AND a.customer_id=:customer AND a.status='completed'
        ORDER BY a.start_at DESC,a.id DESC LIMIT :limit OFFSET :offset
    """), args)).mappings().all()
    ids = [row["id"] for row in bookings]
    services_by_appointment = {identity: [] for identity in ids}
    if ids:
        service_rows = (await db.execute(text("""
            SELECT appointment_id,name_snapshot,duration_snapshot_min,price_snapshot_cents,price_mode_snapshot
            FROM appointment_items WHERE tenant_id=:tenant
              AND appointment_id=ANY(CAST(:ids AS uuid[]))
            ORDER BY appointment_id,item_order
        """), {"tenant": tenant_id, "ids": ids})).mappings().all()
        for item in service_rows:
            services_by_appointment[item["appointment_id"]].append({
                "name": item["name_snapshot"],
                "duration_min": item["duration_snapshot_min"],
                "price_cents": item["price_snapshot_cents"],
                "price_mode_snapshot": item["price_mode_snapshot"],
            })

    items = [{**dict(row), "services": services_by_appointment[row["id"]]} for row in bookings]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def finance_filter(tenant_id, lower, upper, kind=None, status=None, category=None, payment_method=None,
                   entry_type=None, professional_id=None, *, fleet_only=False, fleet_vehicle_id=None):
    clauses = ["e.tenant_id=:tenant", "COALESCE(e.received_at,e.occurred_at)>=:lower", "COALESCE(e.received_at,e.occurred_at)<:upper"]
    parameters = {"tenant": tenant_id, "lower": lower, "upper": upper}
    for name, value in (("kind", kind), ("status", status), ("category", category), ("payment_method", payment_method),
                        ("entry_type", entry_type), ("professional_id", professional_id),
                        ("fleet_vehicle_id", fleet_vehicle_id)):
        if value is not None:
            clauses.append(f"e.{name}=:{name}")
            parameters[name] = value
    if fleet_only and fleet_vehicle_id is None:
        clauses.append("e.fleet_vehicle_id IS NOT NULL")
    return " AND ".join(clauses), parameters


FINANCE_TOTALS = """
    count(*) AS count,
    COALESCE(sum(e.amount_cents) FILTER (WHERE e.kind='income' AND e.status='paid'),0) AS income_cents,
    COALESCE(sum(e.amount_cents) FILTER (WHERE e.kind='expense' AND e.status='paid'),0) AS expense_cents,
    COALESCE(sum(e.amount_cents) FILTER (WHERE e.kind='income' AND e.status='pending'),0) AS pending_income_cents,
    COALESCE(sum(e.amount_cents) FILTER (WHERE e.kind='expense' AND e.status='pending'
        AND (to_jsonb(e)->>'fleet_phase') IS DISTINCT FROM 'quote'),0) AS pending_expense_cents
"""


async def finance_summary(db, where, parameters, tz):
    result = dict((await db.execute(text("SELECT " + FINANCE_TOTALS + " FROM financial_entries e WHERE " + where), parameters)).mappings().one())
    for key in result:
        result[key] = int(result[key])
    result["balance_cents"] = result["income_cents"] - result["expense_cents"]
    ticket_scope = " AND professional_id=:professional_id" if parameters.get("professional_id") else ""
    ticket = (await db.execute(text("""
        SELECT count(*) AS completed,COALESCE(sum(total_cents),0) AS revenue_cents FROM appointments
        WHERE tenant_id=:tenant AND status='completed' AND start_at>=:lower AND start_at<:upper
    """ + ticket_scope), parameters)).mappings().one()
    result["completed"] = ticket["completed"]
    result["average_ticket_cents"] = int(ticket["revenue_cents"]) // ticket["completed"] if ticket["completed"] else 0
    result["ticket_basis"] = "completed_appointments_in_period"
    for column, target in (("category", "by_category"), ("payment_method", "by_payment_method")):
        result[target] = [dict(row) for row in (await db.execute(text(f"SELECT {column}," + FINANCE_TOTALS +
            " FROM financial_entries e WHERE " + where + f" GROUP BY {column} ORDER BY {column}"), parameters)).mappings().all()]
    result["daily"] = [dict(row) for row in (await db.execute(text("SELECT date(COALESCE(received_at,occurred_at) AT TIME ZONE :tz) AS date," + FINANCE_TOTALS +
        " FROM financial_entries e WHERE " + where + " GROUP BY date(COALESCE(received_at,occurred_at) AT TIME ZONE :tz) ORDER BY date"),
        {**parameters, "tz": tz})).mappings().all()]
    return result


async def finance(db, tenant_id, start_date=None, end_date=None, kind=None, status=None, category=None,
                  payment_method=None, limit=50, offset=0, entry_type=None, professional_id=None,
                  receivables=False, *, fleet_only=False, fleet_vehicle_id=None):
    period, lower, upper = await period_for(db, tenant_id, start_date, end_date)
    where, parameters = finance_filter(tenant_id, lower, upper, kind, status, category, payment_method,
                                       entry_type, professional_id, fleet_only=fleet_only, fleet_vehicle_id=fleet_vehicle_id)
    if receivables:
        where = "e.tenant_id=:tenant AND e.kind='income' AND e.entry_type='general' AND e.status='pending' AND e.appointment_id IS NOT NULL"
        if professional_id:
            where += " AND e.professional_id=:professional_id"
    summary = await finance_summary(db, where, parameters, period["timezone"])
    rows = (await db.execute(text("""
        SELECT e.*,
               CASE WHEN c.deleted_at IS NULL THEN c.name END AS customer_name,
               CASE WHEN c.deleted_at IS NULL THEN c.whatsapp_e164 END AS _customer_phone,
               c.deleted_at IS NOT NULL AS customer_deleted,
               p.name AS professional_name,
               a.id AS _appointment_id,a.protocol AS _appointment_protocol,
               a.start_at AS _appointment_start_at,a.end_at AS _appointment_end_at
        FROM financial_entries e
        LEFT JOIN appointments a ON a.tenant_id=e.tenant_id AND a.id=e.appointment_id
        LEFT JOIN customers c ON c.tenant_id=e.tenant_id AND c.id=COALESCE(e.customer_id,a.customer_id)
        LEFT JOIN professionals p ON p.tenant_id=e.tenant_id AND p.id=COALESCE(e.professional_id,a.professional_id)
    """ + " WHERE " + where + " ORDER BY COALESCE(e.received_at,e.occurred_at) DESC,e.id LIMIT :limit OFFSET :offset"),
        {**parameters, "limit": limit, "offset": offset})).mappings().all()

    # Enrich only the requested ledger page. Historical service snapshots are
    # fetched once in bulk, never from the current catalog or one query per row.
    appointment_ids = list(dict.fromkeys(row["_appointment_id"] for row in rows if row["_appointment_id"] is not None))
    services = {identity: [] for identity in appointment_ids}
    if appointment_ids:
        service_rows = (await db.execute(text("""
            SELECT appointment_id,service_id,name_snapshot,duration_snapshot_min,
                   price_snapshot_cents,price_mode_snapshot
            FROM appointment_items
            WHERE tenant_id=:tenant AND appointment_id=ANY(CAST(:ids AS uuid[]))
            ORDER BY appointment_id,item_order
        """), {"tenant": tenant_id, "ids": appointment_ids})).mappings().all()
        for service in service_rows:
            services[service["appointment_id"]].append({
                "service_id": service["service_id"],
                "name": service["name_snapshot"],
                "duration_min": service["duration_snapshot_min"],
                "price_cents": service["price_snapshot_cents"],
                "price_mode_snapshot": service["price_mode_snapshot"],
            })

    vehicle_ids = list({row.get("fleet_vehicle_id") for row in rows} - {None})
    vehicles = {}
    if vehicle_ids:
        vehicles = {v["id"]: v for v in (await db.execute(text("""
            SELECT id,name,plate FROM delivery_fleet_vehicles
            WHERE tenant_id=:tenant AND id=ANY(CAST(:ids AS uuid[]))
        """), {"tenant": tenant_id, "ids": vehicle_ids})).mappings()}
    items = []
    from app.service_receipts import settings as receipt_settings
    policy = await receipt_settings(db, tenant_id)
    for row in rows:
        item = clean_row(row)
        if vehicle := vehicles.get(item.get("fleet_vehicle_id")):
            item["fleet_vehicle_name"], item["fleet_plate"] = vehicle["name"], vehicle["plate"]
        item['auto_receipt_active'] = bool(row['service_receivable'] and row['status']=='pending'
            and not row['keep_pending'] and row['auto_receipt_due_at'] and policy['mode']=='after_24h'
            and row['auto_receipt_policy_version']==policy['version'])
        item["customer_display_name"] = display_customer({
            "name": item["customer_name"], "phone": item.pop("_customer_phone"),
        })["display_name"]
        identity = item.pop("_appointment_id")
        appointment = {
            "id": identity,
            "protocol": item.pop("_appointment_protocol"),
            "start_at": item.pop("_appointment_start_at"),
            "end_at": item.pop("_appointment_end_at"),
            "timezone": period["timezone"],
            "services": services.get(identity, []),
        }
        item["appointment"] = appointment if identity is not None else None
        items.append(item)
    return {"items": items, "total": summary["count"], "limit": limit, "offset": offset,
            "summary": summary, "period": period}


APPOINTMENT_RANGE = "a.tenant_id=:tenant AND a.start_at>=:lower AND a.start_at<:upper AND (a.status <> 'hold' OR a.hold_expires_at>now())"


async def dashboard(db, tenant_id, start_date=None, end_date=None):
    period, lower, upper = await period_for(db, tenant_id, start_date, end_date)
    params = {"tenant": tenant_id, "lower": lower, "upper": upper, "tz": period["timezone"]}
    status_rows = (await db.execute(text("SELECT a.status,count(*) AS count FROM appointments a WHERE " +
        APPOINTMENT_RANGE + " GROUP BY a.status"), params)).mappings().all()
    counts = {status: 0 for status in ("hold", "confirmed", "completed", "cancelled", "no_show")}
    counts.update({row["status"]: row["count"] for row in status_rows})
    revenue = (await db.execute(text("""
        SELECT COALESCE(sum(a.total_cents) FILTER (WHERE a.status IN ('confirmed','completed')),0) AS projected,
               COALESCE(sum(a.total_cents) FILTER (WHERE a.status='completed'),0) AS completed
        FROM appointments a WHERE """ + APPOINTMENT_RANGE), params)).mappings().one()
    customer_counts = (await db.execute(text("""
        SELECT count(*) FILTER (WHERE active) AS customers,
               count(*) FILTER (WHERE created_at>=:lower AND created_at<:upper) AS new_customers
        FROM customers WHERE tenant_id=:tenant AND deleted_at IS NULL
    """), params)).mappings().one()
    # These milestones describe stored facts across the business's lifetime.
    # A cancelled appointment still proves a first confirmation when its audit
    # event exists; a transient hold does not. Configuration is not a promise
    # that a particular future slot is available or that a public site is live.
    onboarding = (await db.execute(text("""
        SELECT (
            EXISTS (SELECT 1 FROM appointments WHERE tenant_id=:tenant
                AND status IN ('confirmed','completed','no_show'))
            OR EXISTS (SELECT 1 FROM appointment_history WHERE tenant_id=:tenant AND event='confirmed')
        ) AS has_appointment,
        EXISTS (
            SELECT 1 FROM services s
            JOIN professional_services ps ON ps.tenant_id=s.tenant_id AND ps.service_id=s.id
            JOIN professionals p ON p.tenant_id=ps.tenant_id AND p.id=ps.professional_id
            JOIN working_hours w ON w.tenant_id=p.tenant_id AND w.professional_id=p.id
            WHERE s.tenant_id=:tenant AND s.active AND s.catalog_kind='base'
                AND p.active AND p.accepts_appointments AND w.start_time<w.end_time
        ) AS scheduling_ready,
        (SELECT count(*) FROM customers WHERE tenant_id=:tenant AND active
            AND deleted_at IS NULL AND whatsapp_e164 IS NOT NULL) AS customers_with_phone
    """), {"tenant": tenant_id})).mappings().one()
    service_rows = (await db.execute(text("""
        WITH item_values AS (
            SELECT i.tenant_id,i.service_id,i.appointment_id,i.item_order,i.name_snapshot,
                   i.price_snapshot_cents,a.status,a.total_cents,
                   COALESCE(a.original_total_cents,a.total_cents) AS gross_cents,
                   COALESCE(sum(i.price_snapshot_cents) OVER (
                       PARTITION BY i.tenant_id,i.appointment_id),0) AS quote_cents
            FROM appointment_items i JOIN appointments a
                ON a.tenant_id=i.tenant_id AND a.id=i.appointment_id
            WHERE """ + APPOINTMENT_RANGE + """ AND a.status IN ('confirmed','completed')
        ), item_floors AS (
            SELECT *,COALESCE(floor(price_snapshot_cents::numeric*
                   total_cents/NULLIF(quote_cents,0)),0) AS net_floor,
                   COALESCE(floor(price_snapshot_cents::numeric*
                   gross_cents/NULLIF(quote_cents,0)),0) AS gross_floor
            FROM item_values
        ), distributed AS (
            SELECT *,CASE WHEN row_number() OVER (
                PARTITION BY tenant_id,appointment_id ORDER BY item_order DESC)=1
                THEN total_cents-COALESCE(sum(net_floor) OVER (
                    PARTITION BY tenant_id,appointment_id ORDER BY item_order
                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING),0)
                ELSE net_floor END AS net_value,
                CASE WHEN row_number() OVER (
                    PARTITION BY tenant_id,appointment_id ORDER BY item_order DESC)=1
                    THEN gross_cents-COALESCE(sum(gross_floor) OVER (
                        PARTITION BY tenant_id,appointment_id ORDER BY item_order
                        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING),0)
                    ELSE gross_floor END AS gross_value
            FROM item_floors
        )
        SELECT d.service_id AS id,COALESCE(s.name,max(d.name_snapshot)) AS name,count(DISTINCT d.appointment_id) AS bookings,
            COALESCE(sum(d.net_value) FILTER (WHERE d.status='completed'),0) AS revenue_cents,
            COALESCE(sum(d.gross_value) FILTER (WHERE d.status='completed'),0) AS gross_revenue_cents,
            COALESCE(sum(d.gross_value-d.net_value) FILTER (WHERE d.status='completed'),0) AS discount_cents
        FROM distributed d LEFT JOIN services s ON s.tenant_id=d.tenant_id AND s.id=d.service_id
        GROUP BY d.service_id,s.name ORDER BY bookings DESC,name LIMIT 20
    """), params)).mappings().all()
    day_rows = (await db.execute(text("""
        SELECT date(a.start_at AT TIME ZONE :tz) AS date,count(*) AS appointments,
               COALESCE(sum(a.total_cents) FILTER (WHERE a.status='completed'),0) AS revenue_cents
        FROM appointments a WHERE """ + APPOINTMENT_RANGE + " GROUP BY date(a.start_at AT TIME ZONE :tz) ORDER BY date"), params)).mappings().all()
    days = {row["date"]: dict(row) for row in day_rows}
    day = period["start_date"]
    daily = []
    while day <= period["end_date"]:
        daily.append(days.get(day, {"date": day, "appointments": 0, "revenue_cents": 0}))
        day += timedelta(days=1)
    staff = await performance(db, tenant_id, start_date, end_date)
    summary = {"appointments": sum(counts.values()), **{key: counts[key] for key in ("confirmed", "completed", "cancelled", "no_show")},
        "projected_revenue_cents": int(revenue["projected"]), "completed_revenue_cents": int(revenue["completed"]),
        "average_ticket_cents": int(revenue["completed"]) // counts["completed"] if counts["completed"] else 0,
        **dict(customer_counts)}
    return {"period": period, "summary": summary, "appointments_by_status": [{"status": key, "count": value} for key, value in counts.items()],
        "services": [dict(row) for row in service_rows], "daily": daily, "professionals": staff["items"],
        "onboarding": dict(onboarding)}


async def loyalty(db, tenant_id):
    rules = (await db.execute(text("SELECT * FROM loyalty_rules WHERE tenant_id=:tenant ORDER BY active DESC,name,id"),
                              {"tenant": tenant_id})).mappings().all()
    summary = dict((await db.execute(text("""
        SELECT COALESCE(sum(points_delta) FILTER (WHERE points_delta>0),0) AS points_issued,
               COALESCE(-sum(points_delta) FILTER (WHERE points_delta<0),0) AS points_redeemed,
               COALESCE(sum(points_delta),0) AS points_balance,count(DISTINCT customer_id) AS customers
        FROM loyalty_transactions WHERE tenant_id=:tenant
    """), {"tenant": tenant_id})).mappings().one())
    coupons = dict((await db.execute(text("""
        SELECT count(*) AS coupons_generated,count(*) FILTER (WHERE status='redeemed') AS coupons_used,
            count(*) FILTER (WHERE status='available' AND expires_at>now()) AS coupons_available
        FROM loyalty_coupons WHERE tenant_id=:tenant
    """), {"tenant": tenant_id})).mappings().one())
    summary.update(coupons)
    summary["redemption_rate_percent"] = round(coupons["coupons_used"] * 100 / coupons["coupons_generated"], 2) if coupons["coupons_generated"] else 0
    return {"rules": [clean_row(row) for row in rules], "summary": summary,
            "automatic_accrual_enabled": any(row["active"] for row in rules),
            "automatic_coupon_issuance_enabled": any(row["active"] and row["reward_type"] != "manual" for row in rules),
            "max_automatic_coupons_per_appointment": 1, "excess_points_preserved": True}


async def point_history(db, tenant_id, customer_id=None, limit=50, offset=0):
    where = "l.tenant_id=:tenant" + (" AND l.customer_id=:customer" if customer_id else "")
    parameters = {"tenant": tenant_id, "customer": customer_id}
    total = (await db.execute(text("SELECT count(*) FROM loyalty_transactions l WHERE " + where), parameters)).scalar_one()
    rows = (await db.execute(text("""
        SELECT l.*,c.name AS customer_name,r.name AS rule_name FROM loyalty_transactions l
        JOIN customers c ON c.tenant_id=l.tenant_id AND c.id=l.customer_id
        LEFT JOIN loyalty_rules r ON r.tenant_id=l.tenant_id AND r.id=l.rule_id
        WHERE """ + where + " ORDER BY l.created_at DESC,l.id LIMIT :limit OFFSET :offset"),
        {**parameters, "limit": limit, "offset": offset})).mappings().all()
    return {"items": [clean_row(row) for row in rows], "total": total, "limit": limit, "offset": offset}


async def record_points(db, tenant_id, values, key):
    await validate_links(db, tenant_id, values)
    # Serialize credits and redemptions for one customer across concurrent workers.
    customer = await get_row(db, tenant_id, "customers", values["customer_id"], lock=True)
    if customer.get("deleted_at") is not None:
        raise HTTPException(404, "Cliente não encontrado no diretório")
    identity, replay = await request_identity(db, tenant_id, "loyalty_transactions", key, values)
    balance = (await db.execute(text("SELECT COALESCE(sum(points_delta),0) FROM loyalty_transactions WHERE tenant_id=:tenant AND customer_id=:customer"),
                              {"tenant": tenant_id, "customer": values["customer_id"]})).scalar_one()
    if replay:
        return {**await get_row(db, tenant_id, "loyalty_transactions", identity), "balance": balance}
    if balance + values["points_delta"] < 0:
        raise HTTPException(409, "O cliente não possui pontos suficientes para este resgate")
    fields = list(values)
    checked_fields("loyalty_transactions", values)
    row = (await db.execute(text("INSERT INTO loyalty_transactions (tenant_id,id," + ",".join(fields) + ") VALUES (:tenant,:id," +
        ",".join(":"+field for field in fields) + ") RETURNING *"), {"tenant": tenant_id, "id": identity, **values})).mappings().one()
    await audit(db, tenant_id, "points_recorded", "loyalty_transactions", identity)
    return {**dict(row), "balance": balance + values["points_delta"]}


def goal_now():
    """One clock seam for calendar rollover; never reset appointment facts."""
    return datetime.now(timezone.utc)


def month_end(month):
    return (month.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


async def goal_calendar(db, tenant_id):
    tz = (await db.execute(text("SELECT timezone FROM tenants WHERE id=:tenant"), {"tenant": tenant_id})).scalar_one_or_none()
    if tz is None:
        raise HTTPException(404, "Empresa não encontrada")
    now = goal_now()
    today = now.astimezone(ZoneInfo(tz)).date()
    month = today.replace(day=1)
    return {"now": now, "today": today, "month": month, "end": month_end(month), "timezone": tz}


def goal_template(row, calendar):
    result = clean_row(row)
    result["scope"] = "company" if result["professional_id"] is None else "professional"
    result["template_version"] = result["version"]
    result["timezone"] = result.get("timezone") or calendar["timezone"]
    result["can_edit"] = result.get("deleted_at") is None and (
        result["recurrence"] == "monthly" or result["end_date"] >= calendar["today"])
    if result["recurrence"] == "monthly":
        result["series_start_date"] = result["start_date"]
        result["start_date"], result["end_date"] = calendar["month"], calendar["end"]
    return result


async def enable_goal_writer(db):
    await db.execute(text("SELECT set_config('app.monthly_goal_writer','on',true)"))


async def reserve_monthly_goal(db, tenant_id, values, *, identity=None):
    if values["recurrence"] != "monthly" or not values["active"]:
        return
    # Different idempotency keys, concurrent workers and company NULL scopes
    # must all share one slot. The partial unique index is a second invariant.
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": f"monthly-goal:{tenant_id}:{values['professional_id'] or 'company'}:{values['metric']}"})
    duplicate = (await db.execute(text("""
        SELECT id FROM professional_goals WHERE tenant_id=:tenant
          AND professional_id IS NOT DISTINCT FROM CAST(:professional AS uuid)
          AND metric=:metric AND recurrence='monthly' AND active AND deleted_at IS NULL
          AND id<>CAST(:identity AS uuid)
    """), {"tenant": tenant_id, "professional": values["professional_id"], "metric": values["metric"],
             "identity": identity or UUID(int=0)})).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(409, "Já existe uma meta mensal ativa dessa métrica para a empresa ou profissional")


async def append_goal_revision(db, tenant_id, row, calendar):
    await db.execute(text("""INSERT INTO professional_goal_revisions
        (tenant_id,goal_id,version,effective_month,professional_id,metric,target_value,active,deleted,timezone)
        VALUES (:tenant,:id,:version,:month,:professional_id,:metric,:target_value,:active,:deleted,:timezone)
    """), {"tenant": tenant_id, "id": row["id"], "version": row["version"], "month": calendar["month"],
             "professional_id": row["professional_id"], "metric": row["metric"], "target_value": row["target_value"],
             "active": row["active"], "deleted": row["deleted_at"] is not None, "timezone": calendar["timezone"]})


async def create_goal(db, tenant_id, values, key):
    calendar = await goal_calendar(db, tenant_id)
    # Preserve hashes produced by clients of the former fixed-period endpoint.
    fingerprint = {name: value for name, value in values.items() if name not in {"scope", "recurrence"}} if values["recurrence"] == "none" else values
    identity, replay = await request_identity(db, tenant_id, "professional_goals", key, fingerprint)
    if replay:
        return goal_template(await get_row(db, tenant_id, "professional_goals", identity), calendar)
    fields = {name: value for name, value in values.items() if name != "scope"}
    if fields["recurrence"] == "monthly":
        if fields["start_date"] not in (None, calendar["month"]) or fields["end_date"] not in (None, calendar["end"]):
            raise HTTPException(422, "Uma nova meta mensal começa no mês atual da empresa")
        fields["start_date"], fields["end_date"] = calendar["month"], calendar["end"]
    await validate_links(db, tenant_id, fields)
    await reserve_monthly_goal(db, tenant_id, fields)
    await enable_goal_writer(db)
    checked_fields("professional_goals", fields)
    columns = list(fields)
    row = dict((await db.execute(text("INSERT INTO professional_goals (tenant_id,id," + ",".join(columns) +
        ") VALUES (:tenant,:id," + ",".join(":" + name for name in columns) + ") RETURNING *"),
        {"tenant": tenant_id, "id": identity, **fields})).mappings().one())
    if row["recurrence"] == "monthly":
        await append_goal_revision(db, tenant_id, row, calendar)
    await audit(db, tenant_id, "management_created", "professional_goals", identity)
    return goal_template(row, calendar)


async def update_goal(db, tenant_id, current, expected_version, changes, *, delete=False):
    if current["deleted_at"] is not None:
        raise HTTPException(404, "Meta excluída")
    if current["version"] != expected_version:
        raise HTTPException(409, "O registro foi alterado. Atualize os dados antes de salvar novamente")
    calendar = await goal_calendar(db, tenant_id)
    changes = dict(changes)
    if "scope" in changes:
        changes.pop("scope")
        changes.setdefault("professional_id", current["professional_id"])
    if changes.get("recurrence", current["recurrence"]) != current["recurrence"]:
        raise HTTPException(422, "Cadastre uma nova meta para mudar o tipo de recorrência")
    if current["recurrence"] == "monthly":
        dates = (changes.get("start_date", current["start_date"]), changes.get("end_date", current["end_date"]))
        if dates not in ((current["start_date"], current["end_date"]), (calendar["month"], calendar["end"])):
            raise HTTPException(422, "Os ciclos mensais seguem o calendário da empresa")
        changes.pop("start_date", None)
        changes.pop("end_date", None)
        latest_month = (await db.execute(text("""SELECT max(effective_month) FROM professional_goal_revisions
            WHERE tenant_id=:tenant AND goal_id=:id"""), {"tenant": tenant_id, "id": current["id"]})).scalar_one()
        if latest_month is not None and calendar["month"] < latest_month:
            raise HTTPException(409, "O mês atual é anterior à última revisão da meta")
    elif current["end_date"] < calendar["today"] and not delete:
        raise HTTPException(409, "Metas de períodos encerrados são apenas para consulta")
    if delete:
        changes.update(active=False, deleted_at=calendar["now"])
    if not changes:
        raise HTTPException(422, "Informe pelo menos um campo para alterar")
    values = {**current, **changes}
    await validate_links(db, tenant_id, values)
    await reserve_monthly_goal(db, tenant_id, values, identity=current["id"])
    await enable_goal_writer(db)
    row = await update_row(db, tenant_id, "professional_goals", current["id"], expected_version, changes)
    if row["recurrence"] == "monthly":
        await append_goal_revision(db, tenant_id, row, calendar)
    return goal_template(row, calendar)


async def goals(db, tenant_id, start_date=None, end_date=None):
    calendar = await goal_calendar(db, tenant_id)
    period, _, _ = report_period(start_date, end_date, calendar["timezone"], calendar["now"])
    parameters = {"tenant": tenant_id, "start_date": period["start_date"], "end_date": period["end_date"],
                  "tz": period["timezone"]}
    # Expand only the bounded report months, not every month since creation.
    # A revision is effective for that month and later months until superseded.
    # Inactive revisions keep their stopping cycle, but create no later cycles.
    rows = (await db.execute(text("""
        WITH months AS (
            SELECT generate_series(date_trunc('month',CAST(:start_date AS timestamp)),
                date_trunc('month',CAST(:end_date AS timestamp)),interval '1 month')::date AS cycle_start
        ), cycles AS (
            SELECT g.tenant_id,g.id,g.version,g.created_at,g.updated_at,g.recurrence,g.deleted_at,
                g.start_date AS series_start_date,r.professional_id,r.metric,m.cycle_start AS start_date,
                (m.cycle_start+interval '1 month'-interval '1 day')::date AS end_date,
                r.target_value,r.active,r.version AS cycle_version,r.timezone
            FROM professional_goals g CROSS JOIN months m
            JOIN LATERAL (
                SELECT r.* FROM professional_goal_revisions r
                WHERE r.tenant_id=g.tenant_id AND r.goal_id=g.id AND r.effective_month<=m.cycle_start
                ORDER BY r.effective_month DESC,r.version DESC LIMIT 1
            ) r ON true
            WHERE g.tenant_id=:tenant AND g.recurrence='monthly' AND NOT r.deleted
              AND (r.active OR r.effective_month=m.cycle_start)
            UNION ALL
            SELECT g.tenant_id,g.id,g.version,g.created_at,g.updated_at,g.recurrence,g.deleted_at,
                g.start_date,g.professional_id,g.metric,g.start_date,g.end_date,
                g.target_value,g.active,g.version,CAST(:tz AS varchar)
            FROM professional_goals g
            WHERE g.tenant_id=:tenant AND g.recurrence='none'
              AND g.end_date>=:start_date AND g.start_date<=:end_date
              AND (g.deleted_at IS NULL OR g.end_date < (g.deleted_at AT TIME ZONE :tz)::date
                   OR :end_date < (g.deleted_at AT TIME ZONE :tz)::date)
        ) SELECT c.*,p.name AS professional_name,
            CASE WHEN c.metric='appointments' THEN actual.appointments ELSE actual.revenue_cents END AS actual_value
        FROM cycles c LEFT JOIN professionals p ON p.tenant_id=c.tenant_id AND p.id=c.professional_id
        CROSS JOIN LATERAL (
            SELECT count(*) AS appointments,COALESCE(sum(a.total_cents),0) AS revenue_cents
            FROM appointments a WHERE a.tenant_id=c.tenant_id AND a.status='completed'
              AND (c.professional_id IS NULL OR a.professional_id=c.professional_id)
              AND a.start_at >= (c.start_date::timestamp AT TIME ZONE c.timezone)
              AND a.start_at < ((c.end_date+1)::timestamp AT TIME ZONE c.timezone)
        ) actual ORDER BY c.active DESC,c.start_date DESC,c.id
    """), parameters)).mappings().all()
    items = []
    for row in rows:
        item = clean_row(row)
        monthly = item["recurrence"] == "monthly"
        item["scope"] = "company" if item["professional_id"] is None else "professional"
        item["template_version"] = item["version"]
        item["cycle_id"] = f"{item['id']}:{item['start_date']:%Y-%m}" if monthly else str(item["id"])
        item["is_current_cycle"] = item["start_date"] == calendar["month"] if monthly else item["start_date"] <= calendar["today"] <= item["end_date"]
        item["can_edit"] = item["deleted_at"] is None and (item["is_current_cycle"] if monthly else item["end_date"] >= calendar["today"])
        item["actual_value"] = int(item["actual_value"])
        item["progress_percent"] = round(item["actual_value"] * 100 / item["target_value"], 2)
        items.append(item)
    templates = (await db.execute(text("""
        SELECT g.*,p.name AS professional_name,r.timezone FROM professional_goals g
        LEFT JOIN professionals p ON p.tenant_id=g.tenant_id AND p.id=g.professional_id
        JOIN professional_goal_revisions r ON r.tenant_id=g.tenant_id AND r.goal_id=g.id AND r.version=g.version
        WHERE g.tenant_id=:tenant AND g.recurrence='monthly' AND g.deleted_at IS NULL
        ORDER BY g.active DESC,g.created_at,g.id
    """), {"tenant": tenant_id})).mappings().all()
    return {"items": items, "period": period, "templates": [goal_template(row, calendar) for row in templates]}


async def performance(db, tenant_id, start_date=None, end_date=None):
    period, lower, upper = await period_for(db, tenant_id, start_date, end_date)
    rows = (await db.execute(text("""
        SELECT p.id,p.name,p.active,count(a.id) AS appointments,
          count(a.id) FILTER (WHERE a.status='completed') AS completed,
          count(a.id) FILTER (WHERE a.status='cancelled'
            AND cancellation.event IS DISTINCT FROM 'hold_expired') AS cancelled,
          count(a.id) FILTER (WHERE a.status='no_show') AS no_show,
          COALESCE(sum(a.total_cents) FILTER (WHERE a.status='completed'),0) AS revenue_cents
        FROM professionals p LEFT JOIN appointments a ON a.tenant_id=p.tenant_id AND a.professional_id=p.id
          AND a.start_at>=:lower AND a.start_at<:upper AND (a.status <> 'hold' OR a.hold_expires_at>now())
        LEFT JOIN LATERAL (
          SELECT h.event FROM appointment_history h
          WHERE a.status='cancelled' AND h.tenant_id=a.tenant_id AND h.appointment_id=a.id
            AND h.event IN ('cancelled','hold_expired')
          ORDER BY h.occurred_at DESC,h.id DESC LIMIT 1
        ) cancellation ON true
        WHERE p.tenant_id=:tenant GROUP BY p.id,p.name,p.active ORDER BY revenue_cents DESC,p.name
    """), {"tenant": tenant_id, "lower": lower, "upper": upper})).mappings().all()
    targets = (await goals(db, tenant_id, period["start_date"], period["end_date"]))["items"]
    items = []
    for row in rows:
        item = dict(row)
        item["revenue_cents"] = int(item["revenue_cents"])
        item["average_ticket_cents"] = item["revenue_cents"] // item["completed"] if item["completed"] else 0
        item["goals"] = [goal for goal in targets if goal["professional_id"] == item["id"]]
        items.append(item)
    return {"period": period, "items": items, "company_goals": [goal for goal in targets if goal["scope"] == "company"]}


async def site(db, tenant_id):
    # This local import avoids the public router's management-session dependency
    # forming an import cycle. Both endpoints use the same approved whitelist.
    from app.public_site_api import PUBLIC_FIELDS
    from app.site_address import ADDRESS_DEFAULTS, read_address_fields
    row = (await db.execute(text("SELECT * FROM management_site_preferences WHERE tenant_id=:tenant"),
                           {"tenant": tenant_id})).mappings().one_or_none()
    result = clean_row(row) if row else {**SitePreferences().model_dump(), "version": 0}
    result.update(await read_address_fields(db, tenant_id))
    result["hide_orion_brand"] = site_branding.effective_hide_orion_brand(result.get("hide_orion_brand"))
    snapshot = result.pop("public_snapshot", None)
    published = bool(result.get("public_enabled", False))
    draft = {field: result.get(field) for field in PUBLIC_FIELDS}
    # Old published snapshots predate amenities; missing flags mean "disabled"
    # and must not appear as artificial pending draft changes after migration.
    if isinstance(snapshot, dict):
        snapshot = dict(snapshot)
        snapshot["hide_orion_brand"] = site_branding.effective_hide_orion_brand(snapshot.get("hide_orion_brand"))
        for key in ("amenity_wifi", "amenity_parking", "amenity_accessibility", "amenity_children"):
            snapshot.setdefault(key, False)
        for key, default in ADDRESS_DEFAULTS.items():
            snapshot.setdefault(key, default)
    has_changes = bool(snapshot and draft != {field: snapshot.get(field) for field in PUBLIC_FIELDS})
    if snapshot and snapshot.get("_catalogue") is not None and not has_changes:
        from app.public_site_api import catalogue, restrict_dental_catalogue
        from app.public_site_rendering import visual_catalogue_fingerprint
        current_catalogue = await catalogue(db, tenant_id, preview=True)
        current_catalogue = restrict_dental_catalogue(current_catalogue, snapshot.get('_dental_booking'))
        has_changes = visual_catalogue_fingerprint(current_catalogue) != visual_catalogue_fingerprint(snapshot["_catalogue"])
    return {**result, "published": published, "public_enabled": published,
            "hide_orion_brand_locked": site_branding.ORION_BRAND_HIDING_LOCKED,
            "public_url": f"/s/{result['public_slug']}" if published and result.get("public_slug") else None,
            "preview_url": f"/app/site-preview/{tenant_id}",
            "has_unpublished_changes": has_changes}


async def save_site(db, tenant_id, values, expected_version, *, provided_fields=None):
    from app.site_publication import reserve_slug, release_unused_drafts, enable_publication_writer
    from app.site_address import ADDRESS_FIELDS, merge_address_fields, read_address_fields, save_address_fields
    allowed = set(SitePreferences.model_fields)
    if set(values) != allowed:
        raise ValueError("Incomplete site preference values")
    current = (await db.execute(text("SELECT version FROM management_site_preferences WHERE tenant_id=:tenant FOR UPDATE"),
                                {"tenant": tenant_id})).scalar_one_or_none()
    if (current or 0) != expected_version:
        raise HTTPException(409, "As preferências foram alteradas. Atualize antes de salvar")
    previous_address = await read_address_fields(db, tenant_id)
    next_address = merge_address_fields(previous_address, values, provided_fields if provided_fields is not None else allowed)
    await enable_publication_writer(db)
    await reserve_slug(db, tenant_id, values["slug"])
    columns = [name for name in values if name not in ADDRESS_FIELDS]
    # Tolerate cached clients sending the old toggle without changing the saved
    # choice. New rows use the existing false default; reads apply the lock even
    # to older drafts and published snapshots that stored true.
    if site_branding.ORION_BRAND_HIDING_LOCKED:
        columns.remove("hide_orion_brand")
    if expected_version == 0:
        row = (await db.execute(text("INSERT INTO management_site_preferences (tenant_id," + ",".join(columns) +
            ") VALUES (:tenant," + ",".join(":"+name for name in columns) + ") ON CONFLICT (tenant_id) DO NOTHING RETURNING *"),
            {"tenant": tenant_id, **values})).mappings().one_or_none()
    else:
        row = (await db.execute(text("UPDATE management_site_preferences SET " + ",".join(name+"=:"+name for name in columns) +
            ",version=version+1,updated_at=now() WHERE tenant_id=:tenant AND version=:expected RETURNING *"),
            {"tenant": tenant_id, "expected": expected_version, **values})).mappings().one_or_none()
    if row is None:
        raise HTTPException(409, "As preferências foram alteradas. Atualize antes de salvar")
    if next_address != previous_address:
        await save_address_fields(db, tenant_id, next_address)
    await release_unused_drafts(db, tenant_id, values["slug"])
    await audit(db, tenant_id, "site_preferences_saved", "management_site_preferences", tenant_id)
    return await site(db, tenant_id)


async def marketing(db, tenant_id, limit=50, offset=0):
    total = (await db.execute(text("SELECT count(*) FROM campaigns WHERE tenant_id=:tenant"), {"tenant": tenant_id})).scalar_one()
    rows = (await db.execute(text("SELECT * FROM campaigns WHERE tenant_id=:tenant ORDER BY created_at DESC,id LIMIT :limit OFFSET :offset"),
                            {"tenant": tenant_id, "limit": limit, "offset": offset})).mappings().all()
    from app.automation_runtime import execution_enabled, execution_approved, settings_for
    active = execution_enabled() and execution_approved(await settings_for(db, tenant_id))
    return {"items": [clean_row(row) for row in rows], "total": total, "limit": limit, "offset": offset, "delivery_enabled": active}


async def transition_appointment(db, tenant_id, appointment_id, target, payload, operator, *, automated=False, authorized_professional_id=None):
    from app.plan_permissions import require_feature
    await require_feature(db, tenant_id, "agenda.manage")
    from app.booking_service import acquire_professional_lock, history, read_appointment
    from app.appointment_lifecycle import CAS_SQL, LifecycleActor, allowed_actions, check_expected_updated_at, operation_payload, completion_due_at
    if target not in ("completed", "no_show"):
        raise ValueError("Unsupported management appointment transition")
    if target == "no_show" and payload.final_total_cents is not None:
        raise HTTPException(422, "O valor final só pode ser informado ao finalizar o atendimento")
    if target == "no_show" and payload.coupon_id is not None:
        raise HTTPException(422, "Cupons só podem ser usados na conclusão de um atendimento")
    params = {"tenant": tenant_id, "id": appointment_id}
    professional = (await db.execute(text("SELECT professional_id FROM appointments WHERE tenant_id=:tenant AND id=:id"), params)).scalar_one_or_none()
    if professional is None or (authorized_professional_id is not None and professional != authorized_professional_id):
        raise HTTPException(404, "Agendamento não encontrado")
    # Match booking_service's lock order to prevent deadlocks with confirmation,
    # cancellation and rescheduling running on another worker.
    await acquire_professional_lock(db, tenant_id, professional)
    row = (await db.execute(text("SELECT * FROM appointments WHERE tenant_id=:tenant AND id=:id FOR UPDATE"), params)).mappings().one()
    if row["professional_id"] != professional:
        raise HTTPException(409, "O profissional mudou. Atualize o agendamento")
    if authorized_professional_id is not None and row["professional_id"] != authorized_professional_id:
        raise HTTPException(404, "Agendamento não encontrado na sua agenda")
    context = LifecycleActor(role="system" if automated else operator,
                             source="system" if automated else "panel",
                             account_id=None if automated else db.info.get("management_actor_account_id"))
    identity_payload = {"appointment_id": appointment_id, "expected_status": payload.expected_status,
                        "target": target, "coupon_id": payload.coupon_id,
                        "final_total_cents": payload.final_total_cents}
    if payload.expected_updated_at is not None:
        identity_payload = operation_payload(appointment_id, payload.expected_updated_at, context,
            expected_status=payload.expected_status, target=target, coupon_id=payload.coupon_id,
            final_total_cents=payload.final_total_cents)
    _, replay = await request_identity(db, tenant_id, "appointment_" + target, payload.idempotency_key,
                                      identity_payload, entity_id=appointment_id)
    if replay:
        result = await read_appointment(db, tenant_id, appointment_id)
        return {**clean_row(result), "allowed_actions": allowed_actions(result, can_write=True)}
    check_expected_updated_at(row, payload.expected_updated_at)
    now = datetime.now(timezone.utc)
    if row["status"] != payload.expected_status:
        raise HTTPException(409, "Somente agendamentos confirmados podem receber este resultado")
    if row["start_at"] > now:
        raise HTTPException(409, "Aguarde o horário de início para registrar o resultado")
    completion_facts = None
    if target == "completed":
        completion_facts = (await db.execute(text("""SELECT
            COALESCE(bool_or(item_origin='extra'),false) AS has_extras,
            COALESCE(sum(COALESCE(added_duration_min,duration_snapshot_min)),0)::integer AS service_minutes
            FROM appointment_items WHERE tenant_id=:tenant AND appointment_id=:id"""), params)).mappings().one()
    due_at = completion_due_at(row, completion_facts["service_minutes"] if completion_facts else None)
    if automated and due_at > now:
        raise HTTPException(409, "Aguarde o término previsto do atendimento")
    percent = None
    commission = None
    discount = 0
    gross = row["total_cents"]
    variable = False
    if target == "completed":
        variable = (await db.execute(text("""
            SELECT EXISTS (SELECT 1 FROM appointment_items
                WHERE tenant_id=:tenant AND appointment_id=:id
                  AND price_mode_snapshot='from')
        """), params)).scalar_one()
        if variable:
            if automated:
                raise HTTPException(409, "Preço variável exige confirmação do valor final pela equipe")
            if payload.final_total_cents is None:
                raise HTTPException(422, "Informe o valor final combinado com o cliente para este atendimento")
            if payload.final_total_cents < row["total_cents"]:
                raise HTTPException(422, "O valor final não pode ser inferior ao mínimo informado no agendamento")
            gross = payload.final_total_cents
        elif payload.final_total_cents is not None:
            raise HTTPException(422, "Este atendimento tem preço fixo e não permite alterar o valor")
        from app.loyalty_rewards import completion_discount
        discount = await completion_discount(db, tenant_id, row, payload.coupon_id, now, gross_cents=gross)
        from app.professional_commissions import commission_on_completion
        commission = await commission_on_completion(
            db, tenant_id, professional, appointment_id, gross-discount,
            gross_cents=gross,
        )
        percent = commission["percent"]
    changed = (await db.execute(text("""
        UPDATE appointments SET status=CAST(:target AS varchar),
            updated_at=GREATEST(:now,updated_at+interval '1 microsecond'),hold_expires_at=NULL,
            commission_percent_snapshot=:percent,
            commission_mode_snapshot=:mode,
            commission_cents=:commission,
            total_cents=CAST(:net AS integer),original_total_cents=:gross,discount_cents=:discount
        WHERE tenant_id=:tenant AND id=:id AND status=:expected AND start_at<=clock_timestamp()
          AND (NOT :automated OR CAST(:completion_due_at AS timestamptz)<=clock_timestamp())
          AND """ + CAS_SQL + " RETURNING *"),
        {**params, "target": target, "now": now, "percent": percent,
         "mode": commission["mode"] if commission else None,
         "commission": commission["commission_cents"] if commission else None,
         "expected": payload.expected_status,
         "expected_updated_at": payload.expected_updated_at, "net": gross-discount,
         "gross": gross if target == "completed" else None, "discount": discount,
         "automated": automated, "completion_due_at": due_at})).mappings().one_or_none()
    if changed is None:
        raise HTTPException(409, "O agendamento mudou. Atualize os detalhes antes de continuar")
    await history(db, tenant_id, appointment_id, target, context=context, previous=row)
    await audit(db, tenant_id, "appointment_" + target, "appointments", appointment_id)
    result = clean_row(await read_appointment(db, tenant_id, appointment_id))
    result["allowed_actions"] = allowed_actions(result, can_write=True)
    if target == "completed":
        from app.loyalty_rewards import award_completion
        from app.appointment_finance import record_service_receivable
        result["loyalty"] = await award_completion(db, tenant_id, changed, now)
        await record_service_receivable(db, tenant_id, changed)
    return result


# Legacy completed bookings have no snapshot. These rows are explicitly counted
# in reports so estimates using the current profile rate are never disguised as
# a historical rate. New completions always persist both snapshot values.
COMMISSION_VALUE = "COALESCE(a.commission_cents,round(a.total_cents*p.commission_percent/100)::bigint)"


async def daily_performance(db, tenant_id, start_date=None, end_date=None, professional_id=None):
    period, lower, upper = await period_for(db, tenant_id, start_date, end_date)
    condition = " AND a.professional_id=:professional" if professional_id else ""
    rows = (await db.execute(text("""
        SELECT date(a.start_at AT TIME ZONE :tz) AS date,p.id AS professional_id,p.name AS professional_name,
            count(*) AS completed,COALESCE(sum(a.total_cents),0) AS revenue_cents,
            COALESCE(sum(""" + COMMISSION_VALUE + """),0) AS commission_cents,
            count(*) FILTER (WHERE a.commission_cents IS NULL) AS legacy_rate_estimates
        FROM appointments a JOIN professionals p ON p.tenant_id=a.tenant_id AND p.id=a.professional_id
        WHERE a.tenant_id=:tenant AND a.status='completed' AND a.start_at>=:lower AND a.start_at<:upper
    """ + condition + " GROUP BY date(a.start_at AT TIME ZONE :tz),p.id,p.name ORDER BY date,p.name,p.id"),
        {"tenant": tenant_id, "lower": lower, "upper": upper, "tz": period["timezone"], "professional": professional_id})).mappings().all()
    return {"period": period, "items": [dict(row) for row in rows], "legacy_rate_source": "current_profile"}


async def hourly_revenue(db, tenant_id, day, professional_id=None):
    """Sum the final amounts by wall-clock start hour in the company's time zone."""
    period, lower, upper = await period_for(db, tenant_id, day, day)
    params = {"tenant": tenant_id, "lower": lower, "upper": upper, "tz": period["timezone"]}
    professional_filter = ""
    if professional_id is not None:
        professional_filter = " AND a.professional_id=:professional"
        params["professional"] = professional_id
    rows = (await db.execute(text("""
        SELECT EXTRACT(HOUR FROM (a.start_at AT TIME ZONE :tz))::integer AS hour,
            count(*) AS completed, sum(a.total_cents) AS revenue_cents
        FROM appointments a
        WHERE a.tenant_id=:tenant AND a.status='completed' AND a.start_at>=:lower AND a.start_at<:upper
    """ + professional_filter + " GROUP BY 1 ORDER BY 1"), params)).mappings().all()
    return {"period": period, "granularity": "hour", "items": [
        {"hour": row["hour"], "completed": row["completed"], "revenue_cents": int(row["revenue_cents"])}
        for row in rows
    ]}


async def commission_report(db, tenant_id, start_date=None, end_date=None, *, professional_id=None):
    """Optional server-authorized professional filter prevents reading colleagues' rows."""
    period, lower, upper = await period_for(db, tenant_id, start_date, end_date)
    params = {"tenant": tenant_id, "lower": lower, "upper": upper}
    if professional_id is not None:
        params["professional_id"] = professional_id
    professional_where = " AND p.id=:professional_id" if professional_id is not None else ""
    appointment_where = " AND a.professional_id=:professional_id" if professional_id is not None else ""
    movement_where = " AND professional_id=:professional_id" if professional_id is not None else ""
    rows = (await db.execute(text("""
        SELECT p.id,p.name,p.commission_percent,p.commission_mode,
            count(a.id) FILTER (WHERE a.status='completed' AND a.start_at>=:lower AND a.start_at<:upper) AS completed,
            COALESCE(sum(a.total_cents) FILTER (WHERE a.status='completed' AND a.start_at>=:lower AND a.start_at<:upper),0) AS revenue_cents,
            COALESCE(sum(""" + COMMISSION_VALUE + """) FILTER (WHERE a.status='completed' AND a.start_at>=:lower AND a.start_at<:upper),0) AS earned_cents,
            COALESCE(sum(""" + COMMISSION_VALUE + """) FILTER (WHERE a.status='completed'),0) AS lifetime_earned_cents,
            count(a.id) FILTER (WHERE a.status='completed' AND a.commission_cents IS NULL AND a.start_at>=:lower AND a.start_at<:upper) AS legacy_rate_estimates,
            COALESCE(sum(round(a.total_cents*p.commission_percent/100)) FILTER
                (WHERE a.status='confirmed' AND a.start_at>=:lower AND a.start_at<:upper
                    AND a.start_at>=now() AND p.commission_mode='percent'),0) AS scheduled_cents
        FROM professionals p LEFT JOIN appointments a ON a.tenant_id=p.tenant_id AND a.professional_id=p.id
        WHERE p.tenant_id=:tenant""" + professional_where + """ GROUP BY p.id,p.name,p.commission_percent,p.commission_mode ORDER BY p.name,p.id
    """), params)).mappings().all()
    # Forecasts for per-service professionals use each service's actual rule.
    # These are estimates for upcoming appointments, not accrued earnings.
    from app.professional_commissions import calculate_commission
    quoted = (await db.execute(text("""
        SELECT a.id AS appointment_id,a.professional_id,a.total_cents,
            p.commission_percent,
            i.id,i.price_snapshot_cents,r.commission_kind,
            r.commission_percent AS rate_percent,r.commission_fixed_cents
        FROM appointments a
        JOIN professionals p ON p.tenant_id=a.tenant_id AND p.id=a.professional_id
        JOIN appointment_items i ON i.tenant_id=a.tenant_id AND i.appointment_id=a.id
        LEFT JOIN professional_commission_rules r ON r.tenant_id=i.tenant_id
            AND r.professional_id=a.professional_id AND r.service_id=i.service_id
        WHERE a.tenant_id=:tenant AND a.status='confirmed'
          AND a.start_at>=:lower AND a.start_at<:upper AND a.start_at>=now()
          AND p.commission_mode='per_service'""" + appointment_where + """
        ORDER BY a.id,i.item_order,i.id
    """), params)).mappings().all()
    forecasts = {}
    for line in quoted:
        record = forecasts.setdefault(line["appointment_id"], {
            "professional_id": line["professional_id"], "total_cents": line["total_cents"],
            "commission_percent": line["commission_percent"], "items": [],
        })
        record["items"].append(dict(line))
    scheduled_by_professional = {}
    for record in forecasts.values():
        estimate = calculate_commission(
            record["total_cents"], record["items"], "per_service", record["commission_percent"]
        )
        key = record["professional_id"]
        scheduled_by_professional[key] = scheduled_by_professional.get(key, 0) + estimate["commission_cents"]
    movements = (await db.execute(text("""
        SELECT professional_id,
          COALESCE(sum(amount_cents) FILTER (WHERE entry_type='advance'),0) AS lifetime_advances_cents,
          COALESCE(sum(amount_cents) FILTER (WHERE entry_type='commission_payment'),0) AS lifetime_payments_cents,
          COALESCE(sum(amount_cents) FILTER (WHERE entry_type='advance' AND occurred_at>=:lower AND occurred_at<:upper),0) AS advances_cents,
          COALESCE(sum(amount_cents) FILTER (WHERE entry_type='commission_payment' AND occurred_at>=:lower AND occurred_at<:upper),0) AS payments_cents
        FROM financial_entries WHERE tenant_id=:tenant AND kind='expense' AND status='paid'
            AND entry_type IN ('advance','commission_payment')""" + movement_where + """ GROUP BY professional_id
    """), params)).mappings().all()
    by_professional = {row["professional_id"]: row for row in movements}
    today = datetime.now(timezone.utc).astimezone(ZoneInfo(period["timezone"])).date()
    period_days = (period["end_date"] - period["start_date"]).days + 1
    elapsed_days = max(1, min(period_days, (today - period["start_date"]).days + 1))
    items = []
    for row in rows:
        item = dict(row)
        movement = by_professional.get(item["id"], {})
        for key in ("lifetime_advances_cents", "lifetime_payments_cents", "advances_cents", "payments_cents"):
            item[key] = int(movement.get(key, 0))
        for key in ("revenue_cents", "earned_cents", "lifetime_earned_cents", "scheduled_cents"):
            item[key] = int(item[key])
        item["scheduled_cents"] += scheduled_by_professional.get(item["id"], 0)
        item["balance_cents"] = item["lifetime_earned_cents"] - item["lifetime_advances_cents"] - item["lifetime_payments_cents"]
        item["payable_cents"] = max(0, item["balance_cents"])
        item["daily_average_cents"] = item["earned_cents"] // elapsed_days
        item["projected_cents"] = item["earned_cents"] * period_days // elapsed_days
        items.append(item)
    return {"period": period, "items": items, "projection_basis": "completed_daily_average",
            "balance_basis": "all_recorded_completions_minus_paid_advances_and_commissions",
            "legacy_rate_source": "current_profile", "transfers_enabled": False}


async def income_statement(db, tenant_id, start_date=None, end_date=None):
    period, lower, upper = await period_for(db, tenant_id, start_date, end_date)
    params = {"tenant": tenant_id, "lower": lower, "upper": upper}
    service = dict((await db.execute(text("""
        SELECT COALESCE(sum(a.total_cents),0) AS service_revenue_cents,
            COALESCE(sum(""" + COMMISSION_VALUE + """),0) AS commissions_cents,
            count(*) FILTER (WHERE a.commission_cents IS NULL) AS legacy_rate_estimates
        FROM appointments a JOIN professionals p ON p.tenant_id=a.tenant_id AND p.id=a.professional_id
        WHERE a.tenant_id=:tenant AND a.status='completed' AND a.start_at>=:lower AND a.start_at<:upper
    """), params)).mappings().one())
    ledger = dict((await db.execute(text("""
        SELECT COALESCE(sum(amount_cents) FILTER (WHERE kind='income' AND appointment_id IS NULL),0) AS other_income_cents,
            COALESCE(sum(amount_cents) FILTER (WHERE kind='expense' AND entry_type='general'),0) AS operating_expenses_cents,
            COALESCE(sum(amount_cents) FILTER (WHERE entry_type='advance'),0) AS advances_cents,
            COALESCE(sum(amount_cents) FILTER (WHERE entry_type='commission_payment'),0) AS commission_payments_cents
        FROM financial_entries WHERE tenant_id=:tenant AND status='paid' AND COALESCE(received_at,occurred_at)>=:lower AND COALESCE(received_at,occurred_at)<:upper
    """), params)).mappings().one())
    summary = {key: int(value) for key, value in {**service, **ledger}.items()}
    summary["gross_revenue_cents"] = summary["service_revenue_cents"] + summary["other_income_cents"]
    summary["net_result_cents"] = summary["gross_revenue_cents"] - summary["commissions_cents"] - summary["operating_expenses_cents"]
    return {"period": period, "summary": summary,
            "revenue_basis": "completed_appointments_plus_unlinked_paid_income",
            "expense_basis": "earned_commissions_and_paid_general_expenses",
            "legacy_rate_source": "current_profile"}
