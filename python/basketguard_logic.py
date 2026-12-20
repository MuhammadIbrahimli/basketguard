"""BasketGuard decision logic: the Monday brief and the supplier scorecard.

Pure Python over SQL rows, so it runs inside IRIS (embedded Python) and in tests
from the host. `q(sql, *args)` must return a list of row tuples.
"""
from collections import defaultdict
from datetime import datetime, timedelta

OPEN_ORDER = ("Open", "PartialShip")


def dt(v):
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v
    s = str(v)
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:26], fmt)
        except ValueError:
            pass
    return None


def day(d):
    return d.strftime("%Y-%m-%d") if d else None


def money(x):
    return round(float(x or 0), 2)


def count(n, word):
    """"1 lot", "54 lots", "65,333 units"."""
    return "%s %s%s" % (format(int(round(n)), ","), word, "" if int(round(n)) == 1 else "s")


def spoken(d, now):
    """A date the way Sam would say it: "Tue, Dec 15" (with the year when it is not this one)."""
    d = dt(d)
    text = "%s %d" % (d.strftime("%a, %b"), d.day)
    return text if d.year == now.year else "%s, %d" % (text, d.year)


def owner(name):
    """ "Cocoa Ridge Chocolatiers'" and "Golden Oven Bakery's"."""
    return name + ("'" if name.endswith("s") else "'s")


def receipt_to_chase(inbound, short, now):
    """The receipt Sam should push first: a truck already on the road and past its promised
    day that covers the shortage (most overdue first), else the first receipt still to come."""
    later = [r for r in inbound if dt(r["likely"]).date() > now.date()]
    late_trucks = [r for r in later if r["type"] == "in transit" and r.get("eta") and dt(r["eta"]).date() < now.date() and r["qty"] >= short]
    if late_trucks:
        return min(late_trucks, key=lambda r: dt(r["eta"]))
    return later[0] if later else None


PULLED, LOCAL = "BG-Pulled", "BG-LocalSale"   # ProductInventory.status after a decision on expiring stock
DISPOSED_FROM_STORE_PICK = frozenset((PULLED, LOCAL))  # exact BasketGuard-owned statuses only


def usd(x):
    """Whole dollars, halves rounded up (as the SCO side rounds them)."""
    x = float(x or 0)
    return ("-$" if x < 0 else "$") + format(int(abs(x) + 0.5), ",")


def unit_costs(q):
    """What CrunchCo pays per unit, from its own purchase order lines."""
    out = {}
    for p, v, n in q("SELECT %EXACT(productId), SUM(value), SUM(quantity) FROM SC_Data.PurchaseOrderLine "
                     "WHERE quantity > 0 GROUP BY %EXACT(productId)"):
        if n:
            out[p] = float(v or 0) / float(n)
    return out


def _names(q, table):
    return {r[0]: r[1] for r in q(f"SELECT uid, name FROM SC_Data.{table}")}


def scorecard(q, as_of):
    """Per supplier: delivery record, typical delay, and what is still coming."""
    now = dt(as_of)
    names = _names(q, "Supplier")
    stats = {s: {"supplierId": s, "supplier": n, "delivered": 0, "onTime": 0, "late": 0, "daysLateTotal": 0.0,
                 "inTransit": 0, "inTransitPastPromise": 0, "openPOs": 0, "openPOValue": 0.0, "byRequested": 0}
             for s, n in names.items()}
    for sup, actual, committed, eta, requested in q(
            "SELECT supplierId, actualTimeOfArrival, committedTimeOfArrival, estimatedTimeOfArrival, requestedTimeOfArrival FROM SC_Data.SupplyShipment"):
        s = stats.setdefault(sup, {"supplierId": sup, "supplier": sup, "delivered": 0, "onTime": 0, "late": 0, "daysLateTotal": 0.0,
                                   "inTransit": 0, "inTransitPastPromise": 0, "openPOs": 0, "openPOValue": 0.0, "byRequested": 0})
        a, c, e, r = dt(actual), dt(committed), dt(eta), dt(requested)
        if a:
            s["delivered"] += 1
            if r and a.date() <= r.date():
                s["byRequested"] += 1   # arrived by the date CrunchCo asked for
            if c and a.date() > c.date():
                s["late"] += 1
                s["daysLateTotal"] += (a - c).total_seconds() / 86400
            else:
                s["onTime"] += 1
        else:
            s["inTransit"] += 1
            if c and ((e and e.date() > c.date()) or now.date() > c.date()):
                s["inTransitPastPromise"] += 1
    for sup, n, val in q("SELECT %EXACT(supplierId), COUNT(*), SUM(orderValue) FROM SC_Data.PurchaseOrder "
                         "WHERE %EXACT(orderStatus) IN ('Open','PartialShip') GROUP BY %EXACT(supplierId)"):
        if sup in stats:
            stats[sup]["openPOs"] = int(n)
            stats[sup]["openPOValue"] = money(val)
    out = []
    for s in stats.values():
        d = s["delivered"]
        s["onTimePct"] = round(100.0 * s["onTime"] / d, 1) if d else None
        s["byRequestedPct"] = round(100.0 * s["byRequested"] / d, 1) if d else None
        s["avgDaysLateWhenLate"] = round(s["daysLateTotal"] / s["late"], 1) if s["late"] else 0.0
        # expected slip per delivery, used to turn a promised date into a likely date
        s["expectedSlipDays"] = round(s["daysLateTotal"] / d, 1) if d else 0.0
        s.pop("daysLateTotal")
        out.append(s)
    # Every CrunchCo supplier misses its own promise often (about 55-67%), so a fixed bar would
    # call them all the same. Rank them against each other instead: that is who to call first.
    rated = [s for s in out if s["onTimePct"] is not None]
    avg = round(sum(s["onTimePct"] for s in rated) / len(rated), 1) if rated else None
    for i, s in enumerate(sorted(rated, key=lambda s: (-s["onTimePct"], -(s["byRequestedPct"] or 0)))):
        s["rank"] = i + 1
        s["rating"] = ("better than most" if s["onTimePct"] >= avg + 3 else
                       "worse than most" if s["onTimePct"] <= avg - 3 else "about average")
    out.sort(key=lambda s: s.get("rank", 99))
    return {"asOf": as_of,
            "definition": ("On time = delivered no later than the supplier's committed arrival date. byRequested counts deliveries "
                           "that arrived by the date CrunchCo asked for. rank 1 is the most often on time. rating compares a supplier "
                           "with the average of all suppliers (%s%% on time): 3 points or more above is 'better than most', 3 or more "
                           "below is 'worse than most'. expectedSlipDays is the average days late per delivery, counting on-time "
                           "deliveries as 0; BasketGuard adds it to a promised date to get the likely date." % avg),
            "averageOnTimePct": avg, "suppliers": out}


def _ledger(q, now, horizon, window_days, as_of, project_receipts=None):
    """Everything the plan and the what-if need: stock that can ship, what is coming and when,
    and the open store orders due by the horizon with what is left to ship on them."""
    products = _names(q, "Product")
    customers = _names(q, "Customer")
    card = scorecard(q, as_of)
    sup_by_id = {s["supplierId"]: s for s in card["suppliers"]}

    # Bill of materials: basket -> [(part, qty)]
    bom = defaultdict(list)
    for prod, item, qty, alt in q("SELECT productId, itemId, quantity, isAlternate FROM SC_Data.BOM"):
        if not alt:
            bom[prod].append((item, float(qty)))

    # Shippable stock per part (not expired, not inside the ship window)
    stock = defaultdict(float)
    expiring = []
    cost = unit_costs(q)
    for uid, lot, item, qty, exp, status in q("SELECT uid, lotNumber, productId, quantity, expirationDate, status FROM SC_Data.ProductInventory WHERE quantity > 0"):
        e = dt(exp)
        # Whole calendar days, the same rule as the lot API and the KPI.
        days = (e.date() - now.date()).days if e else None
        if days is None or days >= window_days:
            # A planning-date replay does not undo a real disposition in the current warehouse.
            if status not in DISPOSED_FROM_STORE_PICK:
                stock[item] += float(qty)
        else:
            state = ("pulled" if status == PULLED else "sent to local sales" if status == LOCAL and days > 0
                     else "expired" if days <= 0 else "expires within %d days" % window_days)
            expiring.append({"lot": lot or uid, "item": item, "itemName": products.get(item, item), "quantity": float(qty),
                             "expirationDate": day(e), "daysToExpiry": days, "state": state,
                             "value": money(float(qty) * cost.get(item, 0))})
    expiring.sort(key=lambda x: x["daysToExpiry"])

    # Inbound supply per part with a likely arrival date
    inbound = defaultdict(list)  # part -> [(date, qty, source)]
    shipped_po_line = defaultdict(float)
    receipt_rows = q(
            "SELECT s.uid, s.supplierId, s.estimatedTimeOfArrival, s.committedTimeOfArrival, s.actualTimeOfArrival, "
            "l.productId, l.quantityShipped, l.purchaseOrderLineId FROM SC_Data.SupplyShipmentLine l "
            "JOIN SC_Data.SupplyShipment s ON s.uid = l.supplyShipmentId")
    if project_receipts is not None:
        receipt_rows = project_receipts(receipt_rows)
    # Where each truck on the road was last reported, as km from where it is going (great-circle distance).
    def point(text):
        try:
            lat, lon = (float(x) for x in str(text or "").split(","))
            return lat, lon
        except ValueError:
            return None
    places = {uid: point(c) for uid, c in q("SELECT uid, coordinates FROM SC_Data.Location")}
    seen = {}
    for sid_, coord, at, dest in q("SELECT uid, latestCoordinate, latestCoordinateTime, destinationLocationId "
                                   "FROM SC_Data.SupplyShipment WHERE actualTimeOfArrival IS NULL"):
        a, b = point(coord), places.get(dest)
        if a and b:
            from math import asin, cos, radians, sin, sqrt
            h = sin(radians(b[0] - a[0]) / 2) ** 2 + cos(radians(a[0])) * cos(radians(b[0])) * sin(radians(b[1] - a[1]) / 2) ** 2
            seen[sid_] = {"kmAway": round(2 * 6371 * asin(sqrt(h))), "seenAt": day(dt(at)) if at else None}
    for sid, sup, eta, committed, actual, item, qty, poline in receipt_rows:
        shipped_po_line[poline] += float(qty or 0)
        if actual:
            continue
        slip = sup_by_id.get(sup, {}).get("expectedSlipDays", 0)
        e = dt(eta) or dt(committed) or now
        likely = max(e, now + timedelta(days=slip if e < now else 0))
        inbound[item].append((likely, float(qty), {"type": "in transit", "supplierId": sup, "shipment": sid, "purchaseOrderLine": poline,
                                                   "eta": day(e), "likely": day(likely), "slipDays": slip, **seen.get(sid, {})}))
    for po, sup, req, line, item, qty, line_req in q(
            "SELECT p.uid, p.supplierId, p.requestedDeliveryDate, l.uid, l.productId, l.quantity, l.requestedDeliveryDate "
            "FROM SC_Data.PurchaseOrderLine l JOIN SC_Data.PurchaseOrder p ON p.uid = l.purchaseOrderId "
            "WHERE %EXACT(p.orderStatus) IN ('Open','PartialShip')"):
        left = float(qty) - shipped_po_line.get(line, 0)
        if left <= 0:
            continue
        slip = sup_by_id.get(sup, {}).get("expectedSlipDays", 0)
        # A line date is a specific planning override. An unsent BasketGuard
        # order also carries a planning date, not a supplier promise.
        promised = dt(line_req) or dt(req) or horizon
        exact_plan = bool(line_req) or po.startswith("BG-PO-")
        likely = max(promised + timedelta(days=0 if exact_plan else round(slip)), now)
        inbound[item].append((likely, left, {"type": "open PO", "supplierId": sup, "purchaseOrder": po, "purchaseOrderLine": line,
                                             "promised": day(promised), "likely": day(likely)}))
    for v in inbound.values():
        v.sort(key=lambda x: x[0])

    # Who supplies each part (from purchase history)
    part_suppliers = defaultdict(set)
    for sup, item in q("SELECT DISTINCT %EXACT(p.supplierId), %EXACT(l.productId) FROM SC_Data.PurchaseOrderLine l "
                       "JOIN SC_Data.PurchaseOrder p ON p.uid = l.purchaseOrderId"):
        part_suppliers[item].add(sup)

    # Open store orders due by the horizon (late ones first), remaining basket quantities
    shipped_so_line = defaultdict(float)
    for line, qty in q("SELECT %EXACT(salesOrderLineId), SUM(quantityShipped) FROM SC_Data.SalesShipmentLine GROUP BY %EXACT(salesOrderLineId)"):
        shipped_so_line[line] = float(qty or 0)
    orders = {}
    for oid, cust, status, cship, rship, oline, prod, qty, val in q(
            "SELECT o.uid, o.customerId, o.orderStatus, o.committedShipDate, o.requestedShipDate, l.uid, l.productId, l.quantity, l.value "
            "FROM SC_Data.SalesOrderLine l JOIN SC_Data.SalesOrder o ON o.uid = l.salesOrderId "
            "WHERE %EXACT(o.orderStatus) IN ('Open','PartialShip')"):
        ship = dt(cship) or dt(rship)
        if not ship or ship > horizon:
            continue
        left = float(qty) - shipped_so_line.get(oline, 0)
        if left <= 0:
            continue
        o = orders.setdefault(oid, {"order": oid, "storeId": cust, "store": customers.get(cust, cust),
                                    "shipBy": ship, "late": ship.date() < now.date(), "lines": [], "value": 0.0})
        unit = float(val or 0) / float(qty) if qty else 0
        o["lines"].append((prod, left))
        o["value"] += unit * left

    return {"products": products, "card": card, "supByID": sup_by_id, "bom": bom, "stock": stock,
            "expiring": expiring, "inbound": inbound, "orders": orders, "partSuppliers": part_suppliers}


def brief(q, as_of, horizon_days=14, window_days=21):
    now = dt(as_of)
    horizon = now + timedelta(days=horizon_days)
    L = _ledger(q, now, horizon, window_days, as_of)
    products, card, sup_by_id, bom = L["products"], L["card"], L["supByID"], L["bom"]
    stock, expiring, inbound, orders = L["stock"], L["expiring"], L["inbound"], L["orders"]

    # Allocate parts to orders in ship-date order; arrivals count once they are likely in
    pool = defaultdict(float, stock)
    arrived_idx = defaultdict(int)
    at_risk, fillable = [], []
    shortage = defaultdict(lambda: {"units": 0.0, "orders": 0, "value": 0.0, "firstShipBy": None, "baskets": set()})
    for o in sorted(orders.values(), key=lambda o: (o["shipBy"], o["order"])):
        for part, lst in inbound.items():
            while arrived_idx[part] < len(lst) and lst[arrived_idx[part]][0] <= max(o["shipBy"], now):
                pool[part] += lst[arrived_idx[part]][1]
                arrived_idx[part] += 1
        need = defaultdict(float)
        for prod, n in o["lines"]:
            for part, per in bom.get(prod, []):
                need[part] += per * n
        missing = {p: need[p] - pool[p] for p in need if pool[p] < need[p]}
        o["value"] = money(o["value"])
        rec = {"order": o["order"], "store": o["store"], "shipBy": day(o["shipBy"]), "alreadyLate": o["late"],
               "value": o["value"], "baskets": [{"product": p, "name": products.get(p, p), "qty": n} for p, n in o["lines"]]}
        if missing:
            rec["missingParts"] = [{"part": p, "name": products.get(p, p), "short": round(m, 1)} for p, m in missing.items()]
            at_risk.append(rec)
            for p, m in missing.items():
                s = shortage[p]
                s["units"] += m
                s["orders"] += 1
                s["value"] += o["value"]
                s["firstShipBy"] = s["firstShipBy"] or day(o["shipBy"])
                for prod, _ in o["lines"]:
                    if any(pp == p for pp, _ in bom.get(prod, [])):
                        s["baskets"].add(products.get(prod, prod))
        else:
            for p, n in need.items():
                pool[p] -= n
            fillable.append(rec)

    ranked = sorted(card["suppliers"], key=lambda x: (-(x["onTimePct"] or 0), x["supplierId"]))
    shortages = []
    for p, s in shortage.items():
        for_part = [x for x in ranked if x["supplierId"] in L["partSuppliers"].get(p, set())]
        best = for_part[0] if for_part else None
        coming = [{"likely": day(x[0]), "qty": x[1], "supplier": sup_by_id.get(x[2]["supplierId"], {}).get("supplier", x[2]["supplierId"]),
                   "supplierOnTimePct": sup_by_id.get(x[2]["supplierId"], {}).get("onTimePct"), **x[2]}
                  for x in inbound.get(p, []) if x[0] <= horizon][:5]
        shortages.append({"part": p, "name": products.get(p, p), "unitsShort": round(s["units"], 1), "ordersAtRisk": s["orders"],
                          "valueAtRisk": money(s["value"]), "firstShipBy": s["firstShipBy"], "baskets": sorted(s["baskets"]),
                          "shippableStock": round(stock.get(p, 0), 1), "inboundSoon": coming,
                          "bestSupplier": ({"supplier": best["supplier"], "supplierId": best["supplierId"], "onTimePct": best["onTimePct"]} if best else None),
                          "partSuppliers": [{"supplier": x["supplier"], "supplierId": x["supplierId"], "onTimePct": x["onTimePct"]} for x in for_part]})
    shortages.sort(key=lambda s: -s["valueAtRisk"])

    late_orders = [o for o in orders.values() if o["late"]]
    by_store = defaultdict(lambda: {"orders": 0, "value": 0.0})
    for o in late_orders:
        by_store[o["store"]]["orders"] += 1
        by_store[o["store"]]["value"] += o["value"]
    late_by_store = sorted(({"store": k, "orders": v["orders"], "value": money(v["value"])} for k, v in by_store.items()),
                           key=lambda x: -x["value"])

    risk_value = money(sum(o["value"] for o in at_risk))
    total_value = money(sum(o["value"] for o in orders.values()))
    actions = []
    for s in shortages[:3]:
        first = dt(s["firstShipBy"])
        when = "the oldest was due to ship" if first.date() < now.date() else "the first is due to ship"
        text = "%s: %s short for %s worth $%s (%s); %s %s." % (
            s["name"], count(s["unitsShort"], "unit"), count(s["ordersAtRisk"], "store order"), format(s["valueAtRisk"], ",.2f"),
            ", ".join(s["baskets"]), when, spoken(first, now))
        n = receipt_to_chase(s["inboundSoon"], s["unitsShort"], now) if s["inboundSoon"] else None
        if n and n["type"] == "in transit" and n.get("eta") and dt(n["eta"]).date() < now.date():
            text += " Chase %s truck that was due %s (%s), now likely %s%s." % (owner(n["supplier"]), spoken(n["eta"], now), count(n["qty"], "unit"), spoken(n["likely"], now), late_why(n))
        elif s["inboundSoon"]:
            n = n or s["inboundSoon"][0]
            what = "shipment already on the way" if n["type"] == "in transit" else "open PO"
            text += " Ask %s to speed up the %s, likely %s (%s)." % (n["supplier"], what, spoken(n["likely"], now), count(n["qty"], "unit"))
        else:
            text += " Nothing is on the way."
        if s["bestSupplier"]:
            b = s["bestSupplier"]
            chased = n["supplierId"] if n and n.get("type") == "in transit" and n.get("eta") and dt(n["eta"]).date() < now.date() else None
            if chased and chased == b["supplierId"]:
                other = next((x for x in s.get("partSuppliers", []) if x["supplierId"] != chased), None)
                if other:
                    text += " For extra units, %s is on time %s%% of the time, the best of this part's other suppliers." % (other["supplier"], other["onTimePct"])
            else:
                text += " For extra units, %s has the best on-time record (%s%%)." % (b["supplier"], b["onTimePct"])
        actions.append({"priority": len(actions) + 1, "kind": "shortage", "part": s["part"], "text": text})
    if late_orders:
        top = late_by_store[0]
        actions.append({"priority": len(actions) + 1, "kind": "orders",
                        "text": "%s already past the ship date ($%s). %s has the most value waiting (%s, $%s)."
                                % (count(len(late_orders), "store order"), format(money(sum(o["value"] for o in late_orders)), ",.2f"),
                                   top["store"], count(top["orders"], "order"), format(top["value"], ",.2f"))})
    soon = [e for e in expiring if e["state"].startswith("expires")]
    if soon:
        actions.append({"priority": len(actions) + 1, "kind": "stock",
                        "text": "%s (%s) in %s expire within %d days and cannot go to stores. Move them to local sales or donation now; the first expires %s."
                                % (count(sum(e["quantity"] for e in soon), "unit"), usd(sum(e["value"] for e in soon)), count(len(soon), "lot"), window_days,
                                   spoken(soon[0]["expirationDate"], now))})
    dead = [e for e in expiring if e["state"] == "expired"]
    if dead:
        actions.append({"priority": len(actions) + 1, "kind": "stock",
                        "text": "Already expired: %s (%s, %s written off). Pull from the pick face so nobody packs them."
                                % (count(len(dead), "lot"), count(sum(e["quantity"] for e in dead), "unit"), usd(sum(e["value"] for e in dead)))})

    return {"asOf": as_of, "horizonDays": horizon_days, "shipWindowDays": window_days,
            "headline": {"openOrdersDue": len(orders), "openValueDue": total_value, "ordersAtRisk": len(at_risk),
                         "valueAtRisk": risk_value, "ordersAlreadyLate": len(late_orders),
                         "partsShort": len(shortages), "lotsExpiringOrExpired": len(expiring),
                         "valueExpired": money(sum(e["value"] for e in expiring if e["daysToExpiry"] <= 0)),
                         "valueExpiring": money(sum(e["value"] for e in expiring if e["daysToExpiry"] > 0))},
            "actions": actions, "shortages": shortages, "ordersAtRisk": at_risk[:50],
            "lateOrdersByStore": late_by_store, "expiringLots": expiring[:50], "expiringLotsNote": ("The first 50 of %d lots, soonest first; the headline counts all of them." % len(expiring) if len(expiring) > 50 else "All lots."), "suppliers": card["suppliers"], "suppliersAverageOnTimePct": card["averageOnTimePct"]}


def ship_dates(L, now, extra=None):
    """When each open store order can ship, if store orders take stock first come, first served
    (ship-by date order) and each delivery lands on its likely date. `extra` is a list of
    (part, date, units) deliveries to add. Returns {order: (ready, parts)}: ready is a datetime,
    or None when no stock or delivery that we know of covers the order; parts are the parts that
    keep it from shipping on its date (or that nothing covers)."""
    batches = defaultdict(list)                       # part -> [[date, units]] in date order
    for part, units in L["stock"].items():
        batches[part].append([now, units])
    for part, lst in L["inbound"].items():
        for when, units, _ in lst:
            batches[part].append([max(when, now), units])
    for part, when, units in extra or []:
        batches[part].append([max(when, now), float(units)])
    for lst in batches.values():
        lst.sort(key=lambda b: b[0])
    ready = {}
    for o in sorted(L["orders"].values(), key=lambda o: (o["shipBy"], o["order"])):
        need = defaultdict(float)
        for prod, n in o["lines"]:
            for part, per in L["bom"].get(prod, []):
                need[part] += per * n
        # can this order be covered at all? if not, it takes nothing and waits
        uncovered = {p for p, n in need.items() if sum(b[1] for b in batches.get(p, [])) < n - 1e-9}
        if uncovered:
            ready[o["order"]] = (None, uncovered)
            continue
        due, when, late = max(o["shipBy"], now).date(), now, set()
        for part, n in need.items():
            for b in batches[part]:
                if n <= 1e-9:
                    break
                take = min(b[1], n)
                if take > 0:
                    b[1] -= take
                    n -= take
                    when = max(when, b[0])
                    if b[0].date() > due:
                        late.add(part)
        ready[o["order"]] = (when, late)
    return ready


def whatif(q, as_of, part, units, arrives, horizon_days=14, window_days=21):
    """What happens to the store orders waiting on `part` if `units` more arrive on `arrives`."""
    now = dt(as_of)
    horizon = now + timedelta(days=horizon_days)
    L = _ledger(q, now, horizon, window_days, as_of)
    name = L["products"].get(part, part)
    arrive = max(dt(arrives), now)
    before = ship_dates(L, now)
    after = ship_dates(L, now, [(part, arrive, units)])
    uses = {prod for prod, items in L["bom"].items() if any(p == part for p, _ in items)}
    rows = []
    for o in sorted(L["orders"].values(), key=lambda o: (o["shipBy"], o["order"])):
        if not any(prod in uses for prod, _ in o["lines"]):
            continue
        (b, b_parts), (a, a_parts) = before[o["order"]], after[o["order"]]
        if part not in b_parts | a_parts:
            continue        # this part is not what the order waits for
        rows.append({"order": o["order"], "store": o["store"], "shipBy": day(o["shipBy"]), "value": money(o["value"]),
                     "before": day(b), "after": day(a), "waitingBefore": bool(b_parts), "waitingAfter": bool(a_parts),
                     "daysSooner": ((b.date() - a.date()).days if b and a else None),
                     "stillWaitsFor": sorted(L["products"].get(p, p) for p in a_parts if p != part)})

    def tally(key, date_key):
        w = [r for r in rows if r[key]]
        dates = [dt(r[date_key]) for r in w if r[date_key]]
        return {"ordersWaiting": len(w), "valueWaiting": money(sum(r["value"] for r in w)),
                "notCovered": sum(1 for r in w if not r[date_key]),
                "lastShips": day(max(dates)) if dates else None}
    b, a = tally("waitingBefore", "before"), tally("waitingAfter", "after")
    freed = [r for r in rows if r["waitingBefore"] and not r["waitingAfter"]]
    sooner = [r for r in rows if r["waitingAfter"] and r["daysSooner"]]
    when = spoken(arrive, now)
    if not rows:
        text = "No store order due in the next %d days waits on %s." % (horizon_days, name)
    elif not freed and not sooner:
        text = "With %s more %s on %s, nothing changes: %s (%s) still wait" % (
            format(int(round(units)), ","), name, when, count(a["ordersWaiting"], "store order"), usd(a["valueWaiting"]))
        text += (", and the last ships %s." % spoken(a["lastShips"], now)) if a["lastShips"] and not a["notCovered"] else "."
    else:
        text = "With %s more %s on %s, " % (format(int(round(units)), ","), name, when)
        parts = []
        if freed:
            today = all(r["after"] == day(now) for r in freed)
            parts.append("%s (%s) %s" % (count(len(freed), "store order"), usd(sum(r["value"] for r in freed)),
                                          "can ship today" if today else "ship by their ship date"))
        if a["ordersWaiting"]:
            w = "%s (%s) still wait" % (count(a["ordersWaiting"], "store order"), usd(a["valueWaiting"]))
            if sooner:
                w += ", %d of them ship sooner" % len(sooner)
            if a["lastShips"] and not a["notCovered"]:
                w += ", and the last ships %s" % spoken(a["lastShips"], now)
            parts.append(w)
        text += "; ".join(parts) + "."
    others = sorted({n for r in rows if r["waitingAfter"] for n in r["stillWaitsFor"]})
    if others:
        text += " Some also wait for %s." % ", ".join(others)
    return {"asOf": as_of, "part": part, "name": name, "delivery": {"units": units, "arrives": day(arrive)},
            "baselineInbound": [{"arrives": day(when), "units": units, **src}
                                for when, units, src in L["inbound"].get(part, []) if when <= horizon][:30],
            "before": b, "after": a, "ordersFreed": len(freed), "valueFreed": money(sum(r["value"] for r in freed)),
            "summary": text, "orders": rows[:60]}


def transit_days(q, share=0.8):
    """Usual truck time to each store, in whole days: the time that 4 of 5 past deliveries
    to that store took or beat (shipped -> arrived, from SCO's own sales shipments)."""
    seen = defaultdict(list)
    for cust, shipped, arrived in q("SELECT customerId, actualShipDate, actualTimeOfArrival FROM SC_Data.SalesShipment "
                                    "WHERE actualShipDate IS NOT NULL AND actualTimeOfArrival IS NOT NULL"):
        s, a = dt(shipped), dt(arrived)
        if s and a and a >= s:
            seen[cust].append((a.date() - s.date()).days)
    return {c: sorted(v)[int(share * (len(v) - 1))] for c, v in seen.items() if v}


def late_why(n):
    """Why a late truck's likely date is what it is, in a clause that follows the date."""
    slip = n.get("slipDays")
    if slip is None:
        return ""
    if not slip:
        return " (its date has passed, so the earliest day it can still come)"
    return (" (its date has passed; %s usual slip is %s %s from today)"
            % (owner(n["supplier"]), ("%.1f" % slip).rstrip("0").rstrip("."), "day" if abs(slip - 1) < 0.05 else "days"))


def christmas(q, as_of, window_days=21, eve="2026-12-24"):
    """Christmas Eve countdown: every open store order whose store asked for delivery by
    Christmas Eve, when it can ship (same first-come, first-served plan as the Monday sheet),
    when it lands at the store (usual truck time to that store), and why it is late if it is."""
    now = dt(as_of)
    last = dt(eve + " 00:00:00").date()
    days_left = (last - now.date()).days
    horizon = max(now + timedelta(days=14), dt(eve + " 00:00:00") + timedelta(days=7))
    L = _ledger(q, now, horizon, window_days, as_of)
    ready = ship_dates(L, now)
    wanted = {o: dt(r) for o, r in q("SELECT uid, requestedDeliveryDate FROM SC_Data.SalesOrder "
                                    "WHERE %EXACT(orderStatus) IN ('Open','PartialShip')")}
    transit = transit_days(q)
    default_transit = max(transit.values()) if transit else 3
    rows, reasons, parts_late, stores = [], defaultdict(int), defaultdict(int), defaultdict(lambda: {"late": 0, "orders": 0})
    for o in sorted(L["orders"].values(), key=lambda o: (o["shipBy"], o["order"])):
        want = wanted.get(o["order"])
        if not want or want.date() > last:
            continue
        t = transit.get(o["storeId"], default_transit)
        when, late_parts = ready[o["order"]]
        row = {"order": o["order"], "store": o["store"], "storeId": o["storeId"], "value": money(o["value"]),
               "wanted": day(want), "truckDays": t}
        if when is None:
            row.update(ships=None, arrives=None, status="no stock", why="no stock or delivery covers " + ", ".join(sorted(L["products"].get(p, p) for p in late_parts)))
            reasons["noStock"] += 1
        else:
            ships = max(when, now).date()
            arrives = ships + timedelta(days=t)
            row.update(ships=ships.isoformat(), arrives=arrives.isoformat())
            if arrives <= want.date():
                row["status"] = "by the asked date"
            else:
                row["status"] = "by Christmas Eve" if arrives <= last else "after Christmas Eve"
                if want.date() < now.date() + timedelta(days=t):
                    row["why"] = "the asked date is closer than a truck can make it"
                    reasons["dateGone"] += 1
                elif late_parts:
                    names = sorted(L["products"].get(p, p) for p in late_parts)
                    row["why"] = "waits for " + ", ".join(names)
                    reasons["parts"] += 1
                    for p in late_parts:
                        parts_late[L["products"].get(p, p)] += 1
                else:
                    row["why"] = "waits its turn for stock"
                    reasons["queue"] += 1
        stores[o["store"]]["orders"] += 1
        if row["status"] != "by the asked date":
            stores[o["store"]]["late"] += 1
        rows.append(row)
    n = len(rows)
    by_eve = sum(1 for r in rows if r["status"] in ("by the asked date", "by Christmas Eve"))
    on_date = sum(1 for r in rows if r["status"] == "by the asked date")
    days = []
    for i in range(max(days_left, 0) + 1):
        d = (now.date() + timedelta(days=i)).isoformat()
        days.append({"date": d, "arrive": sum(1 for r in rows if r["arrives"] == d),
                     "wanted": sum(1 for r in rows if r["wanted"] == d)})
    earlier = [r for r in rows if r["wanted"] and r["wanted"] < now.date().isoformat()]
    wanted_before = {"before": now.date().isoformat(), "wanted": len(earlier),
                     "arrive": sum(1 for r in earlier if r["arrives"] and r["arrives"] < now.date().isoformat()),
                     "from": min((r["wanted"] for r in earlier), default=None),
                     "to": max((r["wanted"] for r in earlier), default=None)}
    return {
        "asOf": as_of, "christmasEve": last.isoformat(), "daysLeft": days_left,
        "definition": "Christmas orders: open store orders whose store asked for delivery by Christmas Eve. "
                      "Ship date from the same first-come, first-served plan as the Monday sheet; arrival adds the "
                      "truck time that 4 of 5 past deliveries to that store took or beat.",
        "orders": n, "value": money(sum(r["value"] for r in rows)),
        "byChristmasEve": by_eve, "onAskedDate": on_date, "afterChristmasEve": n - by_eve - reasons["noStock"],
        "noStock": reasons["noStock"],
        "lateAgainstAsked": {"dateGone": reasons["dateGone"], "parts": reasons["parts"], "queue": reasons["queue"]},
        "lateParts": [{"part": k, "orders": v} for k, v in sorted(parts_late.items(), key=lambda x: -x[1])],
        "truckDays": transit,
        "days": days,
        "wantedBefore": wanted_before,
        "daysNote": "days[] counts orders asked for or landing on each day from the as-of date to Christmas Eve; "
                    "wantedBefore counts the orders whose asked date was already before the as-of date, so "
                    "wantedBefore.wanted plus the days[] 'wanted' counts equals orders.",
        "stores": sorted(({"store": k, **v} for k, v in stores.items()), key=lambda s: (-s["late"], s["store"])),
        "list": rows,
    }
