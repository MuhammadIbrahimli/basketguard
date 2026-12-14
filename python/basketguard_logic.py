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


PULLED, LOCAL = "BG-Pulled", "BG-LocalSale"   # ProductInventory.status after a decision on expiring stock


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
                 "inTransit": 0, "inTransitPastPromise": 0, "openPOs": 0, "openPOValue": 0.0}
             for s, n in names.items()}
    for sup, actual, committed, eta in q(
            "SELECT supplierId, actualTimeOfArrival, committedTimeOfArrival, estimatedTimeOfArrival FROM SC_Data.SupplyShipment"):
        s = stats.setdefault(sup, {"supplierId": sup, "supplier": sup, "delivered": 0, "onTime": 0, "late": 0, "daysLateTotal": 0.0,
                                   "inTransit": 0, "inTransitPastPromise": 0, "openPOs": 0, "openPOValue": 0.0})
        a, c, e = dt(actual), dt(committed), dt(eta)
        if a:
            s["delivered"] += 1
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
        s["avgDaysLateWhenLate"] = round(s["daysLateTotal"] / s["late"], 1) if s["late"] else 0.0
        # expected slip per delivery, used to turn a promised date into a likely date
        s["expectedSlipDays"] = round(s["daysLateTotal"] / d, 1) if d else 0.0
        s.pop("daysLateTotal")
        s["rating"] = "good" if (s["onTimePct"] or 0) >= 90 else "watch" if (s["onTimePct"] or 0) >= 75 else "poor"
        out.append(s)
    out.sort(key=lambda s: (s["onTimePct"] if s["onTimePct"] is not None else 101))
    return {"asOf": as_of, "definition": "On time = delivered no later than the supplier's committed arrival date.",
            "suppliers": out}


def brief(q, as_of, horizon_days=14, window_days=21):
    now = dt(as_of)
    horizon = now + timedelta(days=horizon_days)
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
        days = (e - now).total_seconds() / 86400 if e else None
        if days is None or days >= window_days:
            stock[item] += float(qty)
        else:
            state = ("pulled" if status == PULLED else "sent to local sales" if status == LOCAL and days > 0
                     else "expired" if days <= 0 else "expires within %d days" % window_days)
            expiring.append({"lot": lot or uid, "item": item, "itemName": products.get(item, item), "quantity": float(qty),
                             "expirationDate": day(e), "daysToExpiry": round(days, 1), "state": state,
                             "value": money(float(qty) * cost.get(item, 0))})
    expiring.sort(key=lambda x: x["daysToExpiry"])

    # Inbound supply per part with a likely arrival date
    inbound = defaultdict(list)  # part -> [(date, qty, source)]
    shipped_po_line = defaultdict(float)
    for sid, sup, eta, committed, actual, item, qty, poline in q(
            "SELECT s.uid, s.supplierId, s.estimatedTimeOfArrival, s.committedTimeOfArrival, s.actualTimeOfArrival, "
            "l.productId, l.quantityShipped, l.purchaseOrderLineId FROM SC_Data.SupplyShipmentLine l "
            "JOIN SC_Data.SupplyShipment s ON s.uid = l.supplyShipmentId"):
        shipped_po_line[poline] += float(qty or 0)
        if actual:
            continue
        slip = sup_by_id.get(sup, {}).get("expectedSlipDays", 0)
        e = dt(eta) or dt(committed) or now
        likely = max(e, now + timedelta(days=slip if e < now else 0))
        inbound[item].append((likely, float(qty), {"type": "in transit", "supplierId": sup, "shipment": sid,
                                                   "eta": day(e), "likely": day(likely)}))
    for po, sup, req, line, item, qty in q(
            "SELECT p.uid, p.supplierId, p.requestedDeliveryDate, l.uid, l.productId, l.quantity "
            "FROM SC_Data.PurchaseOrderLine l JOIN SC_Data.PurchaseOrder p ON p.uid = l.purchaseOrderId "
            "WHERE %EXACT(p.orderStatus) IN ('Open','PartialShip')"):
        left = float(qty) - shipped_po_line.get(line, 0)
        if left <= 0:
            continue
        slip = sup_by_id.get(sup, {}).get("expectedSlipDays", 0)
        promised = dt(req) or horizon
        likely = max(promised + timedelta(days=round(slip)), now)
        inbound[item].append((likely, left, {"type": "open PO", "supplierId": sup, "purchaseOrder": po,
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

    best = next((x for x in sorted(card["suppliers"], key=lambda x: -(x["onTimePct"] or 0))), None)
    shortages = []
    for p, s in shortage.items():
        coming = [{"likely": day(x[0]), "qty": x[1], "supplier": sup_by_id.get(x[2]["supplierId"], {}).get("supplier", x[2]["supplierId"]),
                   "supplierOnTimePct": sup_by_id.get(x[2]["supplierId"], {}).get("onTimePct"), **x[2]}
                  for x in inbound.get(p, []) if x[0] <= horizon][:5]
        shortages.append({"part": p, "name": products.get(p, p), "unitsShort": round(s["units"], 1), "ordersAtRisk": s["orders"],
                          "valueAtRisk": money(s["value"]), "firstShipBy": s["firstShipBy"], "baskets": sorted(s["baskets"]),
                          "shippableStock": round(stock.get(p, 0), 1), "inboundSoon": coming,
                          "bestSupplier": ({"supplier": best["supplier"], "onTimePct": best["onTimePct"]} if best else None)})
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
        if s["inboundSoon"]:
            n = s["inboundSoon"][0]
            what = "shipment already on the way" if n["type"] == "in transit" else "open PO"
            text += " Ask %s to speed up the %s, likely %s (%s)." % (n["supplier"], what, spoken(n["likely"], now), count(n["qty"], "unit"))
        else:
            text += " Nothing is on the way."
        if s["bestSupplier"]:
            text += " For extra units, %s has the best on-time record (%s%%)." % (s["bestSupplier"]["supplier"], s["bestSupplier"]["onTimePct"])
        actions.append({"priority": len(actions) + 1, "kind": "shortage", "part": s["part"], "text": text})
    if late_orders:
        top = late_by_store[0]
        actions.append({"priority": len(actions) + 1, "kind": "orders",
                        "text": "%s already past the ship date ($%s). %s has the most waiting (%s)."
                                % (count(len(late_orders), "store order"), format(money(sum(o["value"] for o in late_orders)), ",.2f"),
                                   top["store"], count(top["orders"], "order"))})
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
            "lateOrdersByStore": late_by_store, "expiringLots": expiring[:50], "suppliers": card["suppliers"]}
