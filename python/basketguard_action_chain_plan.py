"""Find store orders unlocked or brought forward by a real SCO receipt change.

Inputs are independent snapshots of the same ledger window. No second copy of
expedited stock is injected, and this step never writes an order or promises
a shipment.
"""
from datetime import timedelta

from basketguard_logic import _ledger, dt, ship_dates

HORIZON_DAYS = 14


def snapshot(q, as_of, window_days, project_receipts=None):
    now = dt(as_of)
    ledger = _ledger(q, now, now + timedelta(days=HORIZON_DAYS), window_days, as_of, project_receipts)
    return ledger, ship_dates(ledger, now)


def advances(before, after, part, as_of):
    """Return orders depending on part that now have earlier complete coverage."""
    old, old_dates = before
    new, new_dates = after
    today = dt(as_of).date()
    uses = {product for product, parts in old["bom"].items() if any(p == part for p, _ in parts)}
    for order in sorted(old["orders"].values(), key=lambda o: (o["shipBy"], o["order"])):
        uid = order["order"]
        if uid not in new["orders"] or not any(p in uses for p, _ in order["lines"]):
            continue
        earlier, old_parts = old_dates[uid]
        later, _ = new_dates[uid]
        if part not in old_parts or later is None or (earlier and later.date() >= earlier.date()):
            continue
        yield uid, later.date(), later.date() == today and (not earlier or earlier.date() > today)
