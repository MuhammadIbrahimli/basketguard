"""Operator-reported response for one native truck chase, not transport or receipt."""
import re
from decimal import Decimal
from datetime import datetime, timedelta

from basketguard_action_chain_plan import snapshot
from basketguard_journal import Journal, api_value
from basketguard_logic import dt
from basketguard_partner_intake import guard_native

TABLE = "SC_Data.SupplyShipment"
REQUEST = "requestedTimeOfArrival"
ETA = "estimatedTimeOfArrival"
COMMITTED = "committedTimeOfArrival"
ACTUAL = "actualTimeOfArrival"
FIELDS = ("uid", "supplierId", "status", "destinationLocationId", REQUEST, ETA, COMMITTED, ACTUAL)
SAMPLE_UID = "d9882c88-e199-4d8b-a7c6-42243814230c"
SAMPLE_PART = "PART001"
SAMPLE_SUPPLIER = "SUP-0003"
SAMPLE_ASOF = "2026-12-14 08:00:00"


def read(q, rowid, uid, part):
    rows = q("SELECT " + ",".join(FIELDS) + " FROM " + TABLE + " WHERE ID=? AND %EXACT(uid)=?", rowid, uid)
    lines = q("SELECT COUNT(*),SUM(quantityShipped) FROM SC_Data.SupplyShipmentLine "
              "WHERE %EXACT(supplyShipmentId)=? AND %EXACT(productId)=?", uid, part)
    if len(rows) != 1 or len(lines) != 1 or not lines[0][0] or not lines[0][1] or rows[0][2] != "Shipped" or rows[0][-1]:
        raise ValueError("The exact in-transit truck and item could not be verified. Nothing changed.")
    return {**{k: api_value(v, k) if v != "" else None for k, v in zip(FIELDS, rows[0])},
            "lineCount": int(lines[0][0]), "units": str(Decimal(str(lines[0][1])).normalize())}


def capture(q, rowid, uid, part):
    # Optional handoff evidence must not change whether the original chase can be saved.
    try:
        return read(q, rowid, uid, part)
    except ValueError:
        return None


def sample_case(chase, part, asof):
    return (part == SAMPLE_PART and chase.get("uid") == SAMPLE_UID and
            chase.get("supplierId") == SAMPLE_SUPPLIER and chase.get("destinationLocationId") == "LOC-WARE-001" and
            Decimal(chase.get("units", "0")) == 440 and dt(asof) == dt(SAMPLE_ASOF) and
            chase.get(REQUEST) == "2026-12-14T08:00:00Z" and chase.get(ETA) == "2026-12-08T09:00:00Z")


def target(journal, original, chase):
    rows = [entry for entry in original if entry.get("op") == "update" and
            entry.get("table") == TABLE and set(entry.get("new", {})) == {REQUEST}]
    if len(rows) != 1 or api_value(rows[0]["new"][REQUEST], REQUEST) != chase.get(REQUEST):
        raise ValueError("No exact requested-arrival record is available for this Issue.")
    rowid = str(rows[0]["id"])
    if journal.id_for(TABLE, chase["uid"]) != rowid:
        raise ValueError("The shipment no longer matches the original decision.")
    return rowid


def impact(before, after, part):
    ledger, old_dates = before
    _, new_dates = after
    uses = {product for product, components in ledger["bom"].items() if any(p == part for p, _ in components)}
    earlier, later, examples = 0, 0, []
    date = lambda t: t.date().isoformat() if t else None
    for order in sorted(ledger["orders"].values(), key=lambda r: (r["shipBy"], r["order"])):
        uid = order["order"]
        if uid not in new_dates or not any(p in uses for p, _ in order["lines"]):
            continue
        prev, new = old_dates[uid][0], new_dates[uid][0]
        if date(prev) == date(new):
            continue
        better = bool(new and (not prev or new.date() < prev.date()))
        earlier += better
        later += not better
        if len(examples) < 3:
            examples.append({"order": uid, "before": date(prev), "after": date(new)})
    return {"modeledOrdersEarlier": earlier, "modeledOrdersLater": later, "examples": examples}


def apply(q, run, issue, orig, chase, part, asof, window, outcome, date, sample):
    if outcome not in ("confirmed", "refused"):
        raise ValueError("Use confirmed or refused.")
    if sample:
        if not sample_case(chase, part, asof):
            raise ValueError("The sample response is only for the exact seeded Cocoa Ridge truck and shift.")
        date = chase[REQUEST] if outcome == "confirmed" else ""
    if outcome == "confirmed":
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", date):
            raise ValueError("Use an exact UTC ETA such as 2026-12-14T10:00:00Z.")
        try:
            new_time = datetime.strptime(date, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            raise ValueError("The reported ETA is not a valid UTC date and time.") from None
        now = dt(asof)
        if not new_time or not now or new_time < now or new_time > now + timedelta(days=60):
            raise ValueError("The reported ETA must be within 60 days of the plan time and not already past.")
    elif date:
        raise ValueError("A refusal does not supply a new ETA.")
    else:
        new_time = None

    journal = Journal(q, run)
    with guard_native(run):
        rowid = target(journal, orig, chase)
        before = read(q, rowid, chase["uid"], part)
        if before != chase:
            raise ValueError("Truck, dates or shipment quantity changed since the request. Nothing was overwritten.")
        projected_before = snapshot(q, asof, window) if new_time else None
        if new_time:
            journal.update(TABLE, rowid, {ETA: new_time.strftime("%Y-%m-%d %H:%M:%S")})
        after = read(q, rowid, chase["uid"], part)
        expected = {**before, ETA: date} if new_time else before
        if after != expected:
            raise ValueError("SCO readback did not match the expected dates and shipment. Nothing was committed.")
        changes = impact(projected_before, snapshot(q, asof, window), part) if journal.entries else {
            "modeledOrdersEarlier": 0, "modeledOrdersLater": 0, "examples": []}
        return {"issue": issue, "shipment": chase["uid"], "part": part, "sample": bool(sample), "outcome": outcome,
                "asOf": asof, "requested": after[REQUEST], "estimatedBefore": before[ETA], "estimatedAfter": after[ETA],
                "committed": after[COMMITTED], "actual": after[ACTUAL], "noContactFromApp": True, **changes,
                "observed": after, "changes": journal.entries}


def assert_reverse(q, run, original, chase, part, response):
    # Existing journal still does the inverse of both entries. Guard extra dates, identities
    # and the fact that the shipment has not actually arrived before that inverse is allowed.
    with guard_native(run):
        rowid = target(Journal(q, run), original, chase)
        if read(q, rowid, chase["uid"], part) != response["observed"]:
            raise ValueError("The truck, dates or quantity changed since the recorded response; Undo did not overwrite it.")
