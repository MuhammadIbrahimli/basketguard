"""Follow-up checks: every decision says what should be true by the next shift, and BasketGuard
checks it when the plan date reaches that shift.

A chase works only if the supplier confirms and the truck comes; a zone move works only if no
stock is still above its limit at the damp peak; a pull works only if the expired lots really
leave the pick face. When the check fails, SCO raises a follow-up issue (through the same issue
KPI as the original problem) with fresh options, so a decision that did not work comes back to
Sam instead of being forgotten.
"""
from datetime import timedelta

from basketguard_decisions import expiry_lots
from basketguard_logic import LOCAL, PULLED, dt

CHECK_HOUR = 8   # the next shift starts at 8 AM warehouse time


def due_after(as_of):
    day = dt(as_of).date() + timedelta(days=1)
    return "%s %02d:00:00" % (day.isoformat(), CHECK_HOUR)


def spoken(ts):
    t = dt(ts)
    return t.strftime("%a, %b %-d, %-I %p")


def promise(q, kind, action, object_id, brief, plan, as_of, window_days):
    """What the chosen option promises for the next shift, or None when it promises nothing
    (waiting, leaving the stock, leaving the lots)."""
    due = due_after(as_of)
    if kind == "shortage":
        if action.get("type") not in ("expedite", "buy"):
            return None
        s = next((x for x in brief.get("shortages", []) if x["part"] == object_id), None)
        name = s["name"] if s else object_id
        how = ("%s confirms and delivers its truck, or another delivery covers them" % action.get("supplier") if action.get("type") == "expedite"
               else "the new order from %s covers them" % action.get("supplier"))
        return {"promise": "By %s, no store order waits for %s: %s." % (spoken(due), name, how),
                "scope": object_id, "dueAsOf": due}
    if kind == "zone":
        if action.get("moves") not in ("all", "worst"):
            return None
        # Both options promise the same outcome: Sam can move only the worst item and accept the rest,
        # and the check then says plainly that the rest is still above its limit.
        items = sorted({m["productId"] for m in plan.get("moves", []) + plan.get("unmoved", []) if m.get("productId")})
        if not items:
            return None
        return {"promise": "By %s, none of the %d items above their humidity limit today is still above it." % (spoken(due), len(items)),
                "scope": ",".join(items), "dueAsOf": due}
    if kind == "expiry":
        if not (action.get("pull") or action.get("local")):
            return None
        lots = [x["uid"] for x in expiry_lots(q, as_of, window_days)
                if x["status"] not in (PULLED, LOCAL) and ((x["days"] <= 0 and action.get("pull")) or (x["days"] > 0 and action.get("local")))]
        if not lots:
            return None
        return {"promise": "By %s, none of the %d lots in this decision can be picked for a store basket." % (spoken(due), len(lots)),
                "scope": ",".join(lots), "dueAsOf": due}
    return None


def check(q, kind, scope, brief, plan, as_of, window_days):
    """(kept, detail) for one expectation, judged on the data as of as_of."""
    if kind == "shortage":
        s = next((x for x in brief.get("shortages", []) if x["part"] == scope), None)
        if not s or not s.get("ordersAtRisk"):
            name = next((n for (n,) in q("SELECT name FROM SC_Data.Product WHERE uid = ?", scope)), scope)
            return True, "No store order waits for %s any more." % name
        inbound = next((x for x in s.get("inboundSoon") or [] if x.get("type") == "in transit"), {})
        where = (" %s's truck is still not in%s." % (inbound.get("supplier"), "" if inbound.get("kmAway") is None else ", last seen %s km away" % format(int(inbound["kmAway"]), ","))
                 if inbound.get("type") == "in transit" else "")
        return False, "%d store orders still wait for %s %s.%s" % (s["ordersAtRisk"], format(int(s["unitsShort"]), ","), s["name"], where)
    if kind == "zone":
        items = set(scope.split(","))
        left = [m for m in plan.get("moves", []) + plan.get("unmoved", []) if m.get("productId") in items]
        if not left:
            return True, "None of those items is above its humidity limit in its zone."
        names = sorted({m.get("name") or m["productId"] for m in left})
        return False, "%d item%s still above %s humidity limit: %s." % (len(names), "" if len(names) == 1 else "s",
                                                                        "its" if len(names) == 1 else "their", ", ".join(names[:4]) + ("" if len(names) <= 4 else " and more"))
    if kind == "expiry":
        lots = set(scope.split(","))
        left = [x for x in expiry_lots(q, as_of, window_days) if x["uid"] in lots and x["status"] not in (PULLED, LOCAL)]
        if not left:
            return True, "All %d lots are off the pick face." % len(lots)
        return False, "%d of the %d lots can still be picked." % (len(left), len(lots))
    return True, ""
