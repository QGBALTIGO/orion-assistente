"""Commercial customer profile using the tenant's actual orders, receipts and packaging."""
from fastapi import HTTPException
from pydantic import Field, model_validator
from sqlalchemy import text
from uuid import UUID
from app import management_models as management
from app import commercial_service as commerce
from app import delivery_customer_addresses as address_book
from app.delivery_catalog import run_once
from app.management_schemas import CustomerFields
from app.commercial_schemas import IdempotencyKey
from app.onboarding_schemas import Address
from app.business_profile_schemas import ProfileModel

from app.delivery_orders import ORDERS
from app.delivery_containers import LOAN_DELTA
from app.delivery_catalog import LIMIT


class InitialAddress(ProfileModel):
    id: UUID
    label: str = Field(min_length=1, max_length=60)
    address: Address


class CustomerEnrollment(CustomerFields):
    idempotency_key: IdempotencyKey
    delivery_address: InitialAddress | None = None

    @model_validator(mode="after")
    def address_matches_customer(self):
        if self.delivery_address:
            if not self.phone:
                raise ValueError("Informe o telefone do cliente para entrega")
            self.neighborhood = self.delivery_address.address.neighborhood
            self.city = self.delivery_address.address.city
        return self


async def enroll_customer(db, tenant, access, payload):
    """Contact and optional address commit together, including idempotent retries."""
    async def write():
        await commerce.tenant_exists(db, tenant, active=True)
        db.info["management_actor_account_id"] = access.account_id
        values = payload.model_dump(exclude={"idempotency_key", "delivery_address"})
        values["whatsapp_e164"] = values.pop("phone")
        record = await management.insert_row(db, tenant, "customers", values,
                                             payload.idempotency_key, operation="delivery_crm_customer")
        if record.get("reused_existing"):
            raise HTTPException(409, "Este telefone já pertence a um cliente. Busque o cadastro para editar os dados.")
        saved = None
        if payload.delivery_address:
            initial = payload.delivery_address
            saved = await address_book.save_address(
                db, tenant, access, record["id"], initial.id,
                address_book.AddressEdit(label=initial.label, address=initial.address, expected_revision=0))
        return {"id": record["id"], "address_id": saved["id"] if saved else None}
    return await run_once(db, tenant, payload, "crm_customer_enrollment", None, write)


async def list_customers(db, tenant, *, q, status, limit, offset):
    """Commercial directory independent of appointments and loyalty."""
    where, params = management.customer_filter(tenant, q, status)
    total = await db.scalar(text("SELECT count(*) FROM customers c WHERE " + where), params)
    active_total = await db.scalar(text("""SELECT count(*) FROM customers
        WHERE tenant_id=:tenant AND active AND deleted_at IS NULL"""), params)
    rows = (await db.execute(text("""
        WITH page AS (
            SELECT c.id,c.name,c.whatsapp_e164,c.email,c.neighborhood,c.city,c.notes,c.active,c.version,c.created_at
            FROM customers c WHERE """ + where + """
            ORDER BY lower(c.name),c.id LIMIT :limit OFFSET :offset
        )
        SELECT p.*,coalesce(a.address_count,0) AS address_count,
            a.address_label,a.address_neighborhood,a.address_city,
            coalesce(h.completed,0) AS completed,h.last_purchase_at,
            coalesce(h.open_orders,0) AS open_orders
        FROM page p
        LEFT JOIN LATERAL (
            SELECT count(*) OVER () AS address_count,label AS address_label,
                address->>'neighborhood' AS address_neighborhood,address->>'city' AS address_city
            FROM delivery_customer_addresses
            WHERE tenant_id=:tenant AND customer_id=p.id AND label IS NOT NULL
            ORDER BY updated_at DESC,id LIMIT 1
        ) a ON true
        LEFT JOIN LATERAL (
            SELECT count(*) FILTER (WHERE o.status='fulfilled') AS completed,
                max(o.created_at) FILTER (WHERE o.status='fulfilled') AS last_purchase_at,
                count(*) FILTER (WHERE o.status IN ('confirmed','dispatched')) AS open_orders
            FROM delivery_order_details d JOIN commercial_orders o
                ON (o.tenant_id,o.id)=(d.tenant_id,d.order_id)
            WHERE d.tenant_id=:tenant AND d.customer_id=p.id AND o.origin='delivery'
        ) h ON true
        ORDER BY lower(p.name),p.id
    """), {**params, "limit":limit, "offset":offset})).mappings().all()
    return {"items":[management.clean_row(row) for row in rows],
            "total":total,"active_total":active_total,"limit":limit,"offset":offset}


async def profile(db, tenant, customer, *, offset=0):
    params = {"t": tenant, "customer": customer, "limit": LIMIT + 1, "offset": offset}
    exists = await db.scalar(text("""SELECT id FROM customers WHERE tenant_id=:t
        AND id=:customer AND deleted_at IS NULL"""), params)
    if exists is None:
        raise HTTPException(404, "Cliente não encontrado.")

    # Fulfilled orders that have subsequently been returned are cancelled.
    # Count only still-fulfilled purchases; count open credit separately.
    scope = ORDERS + " AND d.customer_id=:customer"
    metrics = (await db.execute(text(f"""
        WITH sales AS ({scope}), purchases AS (
            SELECT id,created_at,total_cents,collected_cents,
                lag(created_at) OVER (ORDER BY created_at,id) AS previous_order
            FROM sales WHERE status='fulfilled'
        )
        SELECT (SELECT count(*) FROM sales) AS orders,
            (SELECT count(*) FROM sales WHERE sales_channel='whatsapp') AS whatsapp_orders,
            (SELECT count(*) FROM purchases) AS completed,
            (SELECT count(*) FROM sales WHERE status IN ('confirmed','dispatched')) AS open_orders,
            (SELECT coalesce(sum(outstanding_cents),0) FROM sales
                WHERE status='fulfilled' AND payment_due_date IS NOT NULL) AS outstanding_cents,
            (SELECT coalesce(sum(total_cents),0) FROM purchases) AS purchased_cents,
            (SELECT coalesce(sum(collected_cents),0) FROM purchases) AS received_cents,
            (SELECT max(created_at) FROM purchases) AS last_purchase_at,
            (SELECT round(avg(extract(epoch FROM (created_at-previous_order)))/86400,1)
                FROM purchases WHERE previous_order IS NOT NULL) AS average_interval_days
    """), params)).mappings().one()
    result = dict(metrics)
    completed = result["completed"]
    result["average_ticket_cents"] = ((int(result["purchased_cents"]) + completed // 2) // completed
                                      if completed else None)
    history = (await db.execute(text(scope + """
        ORDER BY o.created_at DESC,o.id DESC LIMIT :limit OFFSET :offset
    """), params)).mappings().all()
    favorites = (await db.execute(text("""
        SELECT i.snapshot->>'product_name' AS product,i.snapshot->>'variant_name' AS variant,
            sum(i.quantity) AS quantity
        FROM delivery_order_details d
        JOIN commercial_orders o ON (o.tenant_id,o.id)=(d.tenant_id,d.order_id)
        JOIN commercial_quote_items i ON (i.tenant_id,i.quote_id)=(o.tenant_id,o.quote_id)
        WHERE d.tenant_id=:t AND d.customer_id=:customer AND o.origin='delivery'
            AND o.status='fulfilled'
        GROUP BY i.product_id,i.variant_id,1,2
        ORDER BY quantity DESC,product,variant,i.variant_id LIMIT 5
    """), params)).mappings().all()
    loans = (await db.execute(text(f"""
        SELECT c.name,c.kind,sum({LOAN_DELTA}) AS quantity
        FROM delivery_container_movements m JOIN delivery_containers c
            ON (c.tenant_id,c.id)=(m.tenant_id,m.container_id)
        WHERE m.tenant_id=:t AND m.customer_id=:customer
        GROUP BY c.id,c.name,c.kind HAVING sum({LOAN_DELTA})>0
        ORDER BY c.name,c.id
    """.replace(LOAN_DELTA, LOAN_DELTA.replace("kind", "m.kind").replace("quantity", "m.quantity"))), params)).mappings().all()
    addresses = (await db.execute(text("""
        SELECT id,label,address,revision FROM delivery_customer_addresses
        WHERE tenant_id=:t AND customer_id=:customer AND label IS NOT NULL
        ORDER BY lower(label),id
    """), params)).mappings().all()
    order_ids = [row["id"] for row in history[:LIMIT]]
    lines_by_order = {identity: [] for identity in order_ids}
    if order_ids:
        lines = (await db.execute(text("""
            SELECT o.id AS order_id, i.snapshot->>'product_name' AS product,
                i.snapshot->>'variant_name' AS variant, i.quantity
            FROM commercial_orders o JOIN commercial_quote_items i
                ON (o.tenant_id,o.quote_id)=(i.tenant_id,i.quote_id)
            WHERE o.tenant_id=:t AND o.id=ANY(:ids)
            ORDER BY o.id,i.variant_id
        """), {"t":tenant,"ids":order_ids})).mappings().all()
        for line in lines:
            lines_by_order[line["order_id"]].append({k:line[k] for k in ("product","variant","quantity")})
    allowed = ("id","status","created_at","mode","sales_channel","total_cents","collected_cents",
               "outstanding_cents","receipt_status","pix_state","payment_due_date")
    return {"summary":result,"items":[{**{key:row[key] for key in allowed},"products":lines_by_order[row["id"]]} for row in history[:LIMIT]],
            "limit":LIMIT,"offset":offset,"has_more":len(history)>LIMIT,
            "favorites":[dict(row) for row in favorites],"containers":[dict(row) for row in loans],
            "address_labels":[row["label"] for row in addresses],
            "addresses":[dict(row) for row in addresses]}
