"""BasketGuard decisions: each "do this first" problem becomes one SCO Issue.

For each problem this module works out 2-3 options with what each one still costs
(dollars of stock or store orders left at risk) and how long it takes. SCO's own issue
analysis runs the BasketGuard.BP.DecisionAnalysis process, which writes these options
into SCO's IssueAnalysis as scenarios. Sam picks one on the dashboard; BasketGuard
carries it out (moves stock between zones, pulls lots) and SCO closes the issue.

Pure Python over SQL rows and the two plans, like basketguard_logic.
`q(sql, *args)` must return a list of row tuples.
"""
import hashlib, json
from datetime import timedelta

from basketguard_logic import LOCAL, PULLED, count, day, dt, late_why, money, owner, receipt_to_chase, spoken, unit_costs, usd

# Stated assumptions, shown with the options.
MOVE_UNITS_PER_HOUR = 600      # two people with a pallet jack, cartons of 10-24
PULL_UNITS_PER_HOUR = 1500     # tagging and moving whole lots off the pick face
LOCAL_RECOVERY = 0.5           # share of cost a local sale or outlet price brings back


def fingerprint(obj):
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def fit(text, limit=512):
    """SCO keeps 512 characters: never cut a sentence in half, drop whole sentences from the end."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = cut.rfind(". ")
    return cut[:end + 1] if end > 0 else cut[:limit - 1].rstrip() + "\u2026"


def option(n, name, description, cost, hours, action, recommended=False, feasible=True):
    return {"number": str(n), "name": name[:64], "description": fit(description), "costImpact": money(cost),
            "timeImpact": None if hours is None else round(hours, 1), "feasibility": 1 if feasible else 0,
            "recommended": 1 if recommended else 0, "action": action}


def _names(items, key):
    seen = []
    for m in items:
        if m[key] not in seen:
            seen.append(m[key])
    return ", ".join(seen)


def _wh(utc):
    """A UTC 'YYYY-MM-DD HH:MM:SS' as warehouse time, e.g. 'Tue 7 AM'."""
    try:
        from datetime import datetime, timezone
        from zoneinfo import ZoneInfo
        t = datetime.strptime(str(utc)[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone(ZoneInfo("America/New_York"))
        return t.strftime("%a %-I %p")
    except Exception:
        return ""


def _damp_hour(plan):
    """Each zone peaks at its own hour (outside moisture over the zone's own temperature), so the
    hour of the highest outside percentage is not always the hour the zones are dampest. Name the
    zone that goes highest and its hour, in the same words as the zone table."""
    zs = [z for z in plan.get("zones", []) if z.get("predictedPeakRH") is not None and z.get("outsideAtPeak") and z.get("peakAt")]
    if not zs:
        return ""
    z = max(zs, key=lambda z: z["predictedPeakRH"])
    o, when = z["outsideAtPeak"], _wh(z["peakAt"])
    if not when:
        return ""
    return (" Each zone peaks at its own hour: %s goes highest, at %s, when the outside air is %.0f%% and %s°C."
            % ((z.get("name") or z["zoneId"]).split(",")[0], when, o["rh"], o["tempC"]))


def zone_case(plan):
    """Damp air ahead: move stock out of the zones that will go above each item's limit."""
    if plan.get("forecast", {}).get("peakOutdoorRH") is None or not (plan["moves"] or plan["unmoved"]):
        return None
    moves, total = plan["moves"], plan["valueAtRisk"]
    worst = [m for m in moves if m["overBy"] >= 15]
    peak = plan["forecast"]["peakOutdoorRH"]

    def left(ms):
        # Whole dollars, so the protected part and what stays at risk add up to the headline.
        return int(total + 0.5) - int(sum(m["value"] for m in ms) + 0.5)

    def units(ms):
        return sum(m["unitsToMove"] for m in ms)

    opts = [option(1, "Move %s to %s" % (count(units(moves), "unit"), _names(moves, "toZoneName")),
                   "Move %s that fit in the dry zones, worst first: %s. Moves %s of modeled stock exposure to dry zones%s; this is not measured spoilage avoided."
                   % ("the only item" if len({m["name"] for m in moves}) == 1 else "the %d items" % len({m["name"] for m in moves}),
                      "; ".join("%s %s %s to %s" % (format(m["unitsToMove"], ","), m["name"], m["fromZoneName"], m["toZoneName"]) for m in moves[:4])
                      + ("; and %d more" % (len(moves) - 4) if len(moves) > 4 else ""), usd(int(total + 0.5) - left(moves)),
                      "; %s remains above the modeled limit because the dry zones are full" % usd(left(moves)) if left(moves) > 0.5 else ""),
                   left(moves), units(moves) / MOVE_UNITS_PER_HOUR, {"moves": "all"}, recommended=True)]
    if worst and len(worst) < len(moves):
        nworst = len({m["name"] for m in worst})
        opts.append(option(2, ("Move only the worst item" if nworst == 1 else "Move only the %d worst items" % nworst),
                           "Move the items that will be 15 points or more above their limit (%s); leave the rest. Quicker, but %s in stock still exceeds the modeled humidity limits."
                           % (_names(worst, "name"), usd(left(worst))),
                           left(worst), units(worst) / MOVE_UNITS_PER_HOUR, {"moves": "worst"}))
    opts.append(option(len(opts) + 1, "Leave the stock where it is",
                       "Outside humidity peaks at %.0f%%. %s in stock in %s is forecast to exceed indoor humidity limits. Potential effects: %s."
                       % (peak, usd(total), _names(moves + plan["unmoved"], "fromZoneName"),
                          "; ".join(sorted({m["whatGoesWrong"].lower() for m in moves + plan["unmoved"]}))[:300]),
                       total, 0, {"moves": "none"}))
    rated = [f"{z['zoneId']} {z['maeRH']:.1f} pp MAE" + (" (low confidence)" if z["confidence"] == "low" else "")
             for z in plan.get("accuracy", {}).get("zones", []) if z.get("maeRH") is not None]
    held_out = " Synthetic logger test (last 48h): " + "; ".join(rated) + "." if rated else " No held-out logger result."
    return {"kind": "zone", "category": "Humidity", "objectType": "Location", "objectId": plan["location"],
            "title": "Damp air %s: %s go above their humidity limit, %s at cost (sample zone data)"
                     % (("by " + _wh(plan["forecast"]["at"])) if plan["forecast"].get("at") and _wh(plan["forecast"]["at"]) else "ahead",
                        count(len({m["name"] for m in moves + plan["unmoved"]}), "item"), usd(total)),
            "atStake": money(total),
            "root": "Outside humidity peaks at %.0f%%%s (%s).%s Each zone's inside humidity follows from that moisture and the zone's own temperature, fitted to sample (synthetic) logger data, so %s %s above the limit for the items stored there."
                    % (peak, (" on %s warehouse time" % _wh(plan["forecast"]["at"])) if plan["forecast"].get("at") else "",
                       {"open-meteo": "today's live Open-Meteo forecast", "open-meteo-replay": "Open-Meteo weather for the replayed days", "sample-file": "bundled sample forecast"}.get(plan["forecast"].get("source"), "forecast"),
                       _damp_hour(plan),
                       _names(moves + plan["unmoved"], "fromZoneName"),
                       "go" if len({m["fromZoneName"] for m in moves + plan["unmoved"]}) > 1 else "goes"),
            "impact": "%s across %s is modeled at risk of going %s, not measured damaged stock." % (usd(total), count(len({(m["productId"], m["fromZone"]) for m in moves + plan["unmoved"]}), "stock slot"),
                                                     "soft, sticky or bloomed") + held_out,
            "recommendation": "Move %s to %s before the peak." % (count(units(moves), "unit"), _names(moves, "toZoneName")),
            "lead": "Move %s to %s before the damp peak (zone readings are sample data)." % (count(units(moves), "unit"), _names(moves, "toZoneName")),
            "fingerprint": fingerprint(["zone", 2, peak, [(m["productId"], m["fromZone"], m["toZone"], m["unitsToMove"]) for m in moves]]),
            "options": opts}


def shortage_case(brief, costs, lead_days):
    """The most valuable short part: speed up what is coming, buy extra, or wait."""
    if not brief["shortages"]:
        return None
    s = brief["shortages"][0]
    now = dt(brief["asOf"])
    short, value = s["unitsShort"], s["valueAtRisk"]
    inbound = s["inboundSoon"][0] if s["inboundSoon"] else None
    best = s.get("bestSupplier")
    cost_extra = short * costs.get(s["part"], 0)
    opts = []
    expedited = receipt_to_chase(s["inboundSoon"], short, now)
    late_truck = bool(expedited and expedited["type"] == "in transit" and expedited.get("eta") and dt(expedited["eta"]).date() < now.date())
    if expedited:
        e = expedited
        covers = e["qty"] >= short
        hours = 1   # one call to the supplier; the arrival date is in the text
        what = "shipment already on the way" if e["type"] == "in transit" else "open purchase order"
        arrives = day(now)
        if late_truck:
            name = "Chase %s late truck" % owner(e["supplier"])
            where = (" It was last reported %s km from the warehouse%s." % (format(e["kmAway"], ","), " on " + spoken(e["seenAt"], now) if e.get("seenAt") else "")
                     if e.get("kmAway") is not None else "")
            text = ("A truck with %s units left %s and was due %s; it is now likely %s%s.%s Ask them to get it in on %s. "
                    "No purchase ($0). In SCO this records the requested arrival (%s) on the truck; nothing else changes "
                    "until the supplier confirms. Undo removes it."
                    % (format(int(e["qty"]), ","), e["supplier"], spoken(e["eta"], now), spoken(e["likely"], now), late_why(e), where, spoken(arrives, now), spoken(arrives, now)))
        else:
            name = "Plan a faster arrival from %s" % e["supplier"]
            text = ("%s %s units are expected %s. Move the planning date to %s on the %s. "
                    "No purchase ($0). In SCO this sets the planning date and plans the store dispatches it frees, both waiting for the supplier to confirm; nothing is sent."
                    % (owner(e["supplier"]), format(int(e["qty"]), ","), spoken(e["likely"], now), spoken(arrives, now), what))
        opts.append(option(1, name, text,
                           0 if covers else value, hours, {"type": "expedite", "supplier": e["supplier"],
                           "supplierId": e["supplierId"], "shipment": e.get("shipment"),
                           "purchaseOrder": e.get("purchaseOrder"), "line": e.get("purchaseOrderLine"),
                           "arrives": arrives, "previousLikely": e["likely"]}, recommended=covers))
    why_best = None
    if best:
        why_best = "%s has the best on-time record (%s%%)." % (best["supplier"], best["onTimePct"])
    if late_truck and best and best["supplierId"] == expedited.get("supplierId"):
        # Do not buy more from the supplier whose truck for this part is already late.
        other = next((x for x in s.get("partSuppliers", []) if x["supplierId"] != best["supplierId"]), None)
        if other:
            why_best = "%s is on time %s%% of the time, the best of this part's other suppliers; %s truck is already late." % (other["supplier"], other["onTimePct"], owner(best["supplier"]))
            best = other
    if best:
        opts.append(option(len(opts) + 1, "Buy %s extra from %s" % (count(short, "unit"), best["supplier"]),
                           "%s SCO lists it as a supplier of %s. %s at what CrunchCo usually pays; the usual lead time is %s."
                           % (why_best, s["name"], usd(cost_extra), count(lead_days.get(s["part"]) or 0, "day") if lead_days.get(s["part"]) else "not on file"),
                           cost_extra, (lead_days.get(s["part"]) or 0) * 24, {"type": "buy", "supplier": best["supplier"], "supplierId": best["supplierId"],
                            "arrives": day(now + timedelta(days=max(1, lead_days.get(s["part"]) or 0))), "units": short},
                           recommended=not opts or not opts[0]["recommended"]))
    if inbound:
        late_by = max(0, (dt(inbound["likely"]).date() - now.date()).days)
        wait_text = ("No purchase ($0): %s worth %s (%s), the first due %s, wait for the next delivery, likely %s, "
                     "and ship %s later than if the late truck comes in on time."
                     % (count(s["ordersAtRisk"], "store order"), usd(value), ", ".join(s["baskets"]), spoken(s["firstShipBy"], now),
                        spoken(inbound["likely"], now), count(late_by, "day") if late_by else "no"))
        wait_cost = 0
    else:
        wait_text = ("%s worth %s (%s) stay unpacked: nothing is on the way, so these orders are lost unless stock is bought."
                     % (count(s["ordersAtRisk"], "store order"), usd(value), ", ".join(s["baskets"])))
        wait_cost = value
    opts.append(option(len(opts) + 1, "Wait for the regular deliveries", wait_text,
                       wait_cost, None if not inbound else max(0, (dt(inbound["likely"]) - now).days) * 24, {"type": "wait"}))
    rec = next((o for o in opts if o["recommended"]), opts[0])
    wait = "%s wait for %s more %s." % (count(s["ordersAtRisk"], "store order"), format(int(short), ","), s["name"])
    if rec["action"].get("type") == "expedite" and late_truck:
        do = "Chase %s truck that was expected %s: its %s cover them once the supplier confirms." % (owner(rec["action"]["supplier"]), spoken(expedited["eta"], now), count(expedited["qty"], "unit"))
    elif rec["action"].get("type") == "expedite":
        do = "Ask %s to deliver on %s instead of %s." % (rec["action"]["supplier"], spoken(rec["action"]["arrives"], now), spoken(expedited["likely"], now))
    elif rec["action"].get("type") == "buy":
        do = "Buy them from %s for %s." % (rec["action"]["supplier"], usd(rec["costImpact"]))
    else:
        do = rec["name"] + "."
    return {"kind": "shortage", "category": "BG-Shortage", "objectType": "Product", "objectId": s["part"],
            "lead": wait + " " + do,
            "title": "%s short: %s of store orders waiting" % (s["name"], usd(value)), "atStake": money(value),
            "root": "%s is %s short for %s (%s): they need %s and %s on hand can still ship; the first was due %s."
                    % (s["name"], count(short, "unit"), count(s["ordersAtRisk"], "store order"), ", ".join(s["baskets"]),
                       format(int(short + s.get("shippableStock", 0)), ","), format(int(s.get("shippableStock", 0)), ","), spoken(s["firstShipBy"], now)),
            "impact": "%s of store orders cannot be packed." % usd(value),
            "recommendation": opts[[o["recommended"] for o in opts].index(1)]["name"] if any(o["recommended"] for o in opts) else opts[0]["name"],
            "fingerprint": fingerprint(["shortage", 2, s["part"], short, s["ordersAtRisk"], inbound and (inbound["qty"], inbound["likely"], inbound.get("shipment"), inbound.get("purchaseOrder"), inbound.get("purchaseOrderLine")), opts]),
            "options": opts}


def stock_value(q, costs):
    """All stock on hand at what CrunchCo pays per unit: the scale for the expiry figures."""
    return sum(float(n or 0) * costs.get(item, 0) for item, n in q(
        "SELECT %EXACT(productId), quantity FROM SC_Data.ProductInventory WHERE quantity > 0"))


def expiry_lots(q, as_of, window_days):
    now = dt(as_of)
    out = []
    for uid, lot, item, qty, exp, status in q("SELECT uid, lotNumber, %EXACT(productId), quantity, expirationDate, status "
                                              "FROM SC_Data.ProductInventory WHERE quantity > 0"):
        e = dt(exp)
        if e is None:
            continue
        days = (e.date() - now.date()).days   # whole calendar days, as the lot API
        if days < window_days:
            out.append({"uid": uid, "lot": lot or uid, "item": item, "quantity": float(qty), "days": days, "status": status or ""})
    return out


def expiry_case(lots, costs, window_days, on_hand=0):
    dead = [x for x in lots if x["days"] <= 0 and x["status"] != PULLED]
    soon = [x for x in lots if x["days"] > 0 and x["status"] not in (PULLED, LOCAL)]
    if not dead and not soon:
        return None
    val = lambda xs: sum(x["quantity"] * costs.get(x["item"], 0) for x in xs)
    qty = lambda xs: sum(x["quantity"] for x in xs)
    dv, sv = val(dead), val(soon)
    opts = []
    if soon:
        opts.append(option(1, "Pull expired lots, sell the rest locally",
                           "Take %s (%s) off the pick face as written off, and send %s (%s) that expire within %d days to local outlets now, while they can still sell. "
                           "If a local sale brings back about %d%% of cost (an assumption), that wins back about %s of the %s."
                           % (count(len(dead), "expired lot"), usd(dv), count(len(soon), "lot"), usd(sv), window_days,
                              LOCAL_RECOVERY * 100, usd(sv * LOCAL_RECOVERY), usd(dv + sv)),
                           dv + sv * (1 - LOCAL_RECOVERY), (qty(dead) + qty(soon)) / PULL_UNITS_PER_HOUR, {"pull": True, "local": True}, recommended=True))
    if dead:
        opts.append(option(len(opts) + 1, "Pull only the expired lots",
                           "Take %s (%s) off the pick face so nobody packs them.%s The money lost is the same as leaving them; what it buys is that no expired lot can reach a store basket."
                           % (count(len(dead), "expired lot"), usd(dv), " The %s of lots inside %d days stay in the racks and expire unsold." % (usd(sv), window_days) if soon else ""),
                           dv + sv, qty(dead) / PULL_UNITS_PER_HOUR, {"pull": True, "local": False}, recommended=not soon))
    opts.append(option(len(opts) + 1, "Leave the lots in the racks",
                       "%s of stock stays where pickers can reach it: expired lots can end up in a store basket, and the rest expires unsold." % usd(dv + sv),
                       dv + sv, 0, {"pull": False, "local": False}))
    return {"kind": "expiry", "category": "BG-Expiry", "objectType": "Location", "objectId": "LOC-WARE-001",
            "title": "%s of stock cannot go to stores (%s)" % (usd(dv + sv), count(len(dead) + len(soon), "lot")), "atStake": money(dv + sv),
            "root": "%s already expired and %s expire within %d days, inside the store ship window.%s"
                    % (count(len(dead), "lot"), count(len(soon), "lot"), window_days,
                       " By value that is %.0f%% of the %s of stock on hand, at what CrunchCo pays per unit (the tile counts units)." % (100 * (dv + sv) / on_hand, usd(on_hand)) if on_hand else ""),
            "impact": "%s is already lost to expiry; %s more expires unsold unless the lots go to local outlets now." % (usd(dv), usd(sv)),
            "recommendation": opts[0]["name"],
            "lead": "%s cannot go to stores: %s." % (count(len(dead) + len(soon), "lot"), opts[0]["name"][0].lower() + opts[0]["name"][1:]),
            "fingerprint": fingerprint(["expiry", sorted(x["uid"] for x in dead), sorted(x["uid"] for x in soon), opts, round(on_hand)]),
            "options": opts}


def cases(q, brief, plan, as_of, window_days):
    costs = unit_costs(q)
    lead = {p: int(v) for p, v in q("SELECT %EXACT(uid), defaultLeadTime FROM SC_Data.Product WHERE defaultLeadTime > 0")}
    out = [c for c in (zone_case(plan), shortage_case(brief, costs, lead),
                       expiry_case(expiry_lots(q, as_of, window_days), costs, window_days, stock_value(q, costs))) if c]
    nothing = sum(min(o["costImpact"] for o in c["options"] if o["action"] in ({"moves": "none"}, {"type": "wait"}, {"pull": False, "local": False}))
                  for c in out)
    return {"cases": out, "costOfDoingNothing": money(nothing),
            "byKind": {c["kind"]: c["atStake"] for c in out}}


def apply_moves(q, journal, plan, mode):
    """Carry out a zone move: shift each item's share of stock from one zone to another
    and update both zones' free room. Returns what was moved."""
    moves = plan["moves"] if mode == "all" else [m for m in plan["moves"] if m["overBy"] >= 15] if mode == "worst" else []
    stock_share = {(p, z): float(s) / 1000000 for p, z, s in q("SELECT %EXACT(productId), %EXACT(zoneId), shareOfStockPpm FROM SC_Data.BGZoneSlot")}
    done = []
    for m in moves:
        old = stock_share.get((m["productId"], m["fromZone"]), 0.0)
        if old <= 0 or not m["units"]:
            continue
        part = old * min(1.0, m["unitsToMove"] / float(m["units"]))
        stock_share[(m["productId"], m["fromZone"])] = old - part if m["unitsToMove"] < m["units"] else 0.0
        stock_share[(m["productId"], m["toZone"])] = stock_share.get((m["productId"], m["toZone"]), 0.0) + part
        m["units"] -= m["unitsToMove"]
        for key in ((m["productId"], m["fromZone"]), (m["productId"], m["toZone"])):
            table = "SC_Data.BGZoneSlot"   # SCO custom object, written through SCO's Data Model API
            rowid = journal.id_for(table, *key)
            ppm = int(round(stock_share[key] * 1000000))
            if rowid is not None:
                journal.update(table, rowid, {"shareOfStockPpm": ppm})
            else:
                journal.insert(table, {"uid": key[0] + "@" + key[1], "productId": key[0], "zoneId": key[1], "shareOfStockPpm": ppm})
        for zone, direction in ((m["toZone"], -1), (m["fromZone"], 1)):
            table = "SC_Data.BGZone"
            rowid = journal.id_for(table, zone)
            old_cap = journal.values(table, rowid, ("freeCapacityUnits",))["freeCapacityUnits"]
            journal.update(table, rowid, {"freeCapacityUnits": int(old_cap) + direction * m["unitsToMove"]})
        done.append({"item": m["name"], "units": m["unitsToMove"], "from": m["fromZoneName"], "to": m["toZoneName"], "value": m["value"]})
    return {"moved": done, "units": sum(d["units"] for d in done), "value": money(sum(d["value"] for d in done))}


def apply_expiry(journal, lots, action):
    pulled = [x for x in lots if x["days"] <= 0 and x["status"] != PULLED] if action.get("pull") else []
    local = [x for x in lots if x["days"] > 0 and x["status"] not in (PULLED, LOCAL)] if action.get("local") else []
    table = "SC_Data.ProductInventory"
    for rows, status in ((pulled, PULLED), (local, LOCAL)):
        for x in rows:
            journal.update(table, journal.id_for(table, x["uid"]), {"status": status})
    return {"pulledLots": len(pulled), "pulledUnits": sum(x["quantity"] for x in pulled),
            "localLots": len(local), "localUnits": sum(x["quantity"] for x in local),
            }
