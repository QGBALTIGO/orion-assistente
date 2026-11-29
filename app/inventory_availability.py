"""Availability of temporary observations and Orion-maintained balances."""

# An initial or absolute count in Delivery opens a ledger. Receipts, reserves,
# releases and dispatches update that same row under lock. The physical
# observation still has its original timestamp and validity window.
DELIVERY_LEDGER = "orion.delivery.ledger.v1"
CURRENT_SQL = f"""i.mode='tracked' AND i.observed_at<=now()
    AND (i.source='{DELIVERY_LEDGER}' OR i.valid_until>now())"""


def available_quantity(row, now):
    if row["mode"] != "tracked" or not row["observed_at"] or row["observed_at"] > now:
        return None
    if row.get("source") != DELIVERY_LEDGER and (not row["valid_until"] or now >= row["valid_until"]):
        return None
    return row["quantity_on_hand"] - row["reserved_quantity"]
