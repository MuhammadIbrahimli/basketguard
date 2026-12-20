/// Zone-level humidity plan, built on BasketGuard's own dataset (data/own/).
///
/// The weather feed gives outside temperature and humidity, hour by hour. Each zone reacts
/// differently: BasketGuard learns, per zone, its temperature from outside temperature and its
/// water-vapour pressure from outside vapour pressure (outside dew point), two least-squares
/// lines over two weeks of logger readings. A zone's humidity is its vapour pressure over
/// saturation at its own temperature, worked out for every forecast hour; the zone's peak over
/// the next 48 hours decides which stock will sit above its family's limit, where to move it
/// and how many units fit there.
Class BasketGuard.Zones
{

Parameter LOCATION = "LOC-WARE-001";

/// Load data/own/*.csv into BasketGuard's SCO custom objects (BGZone, BGZoneSlot, BGZoneReading,
/// BGHumidityLimit) through SCO's Data Model API. Zones and slotting go back to the dataset.
ClassMethod Load(home As %String = "/opt/basketguard") As %Status [ Language = python ]
{
    import csv, json, os, iris
    own = os.path.join(home, "data", "own")
    api = iris.cls("BasketGuard.DataApi")

    def rows(name):
        with open(os.path.join(own, name), newline="") as f:
            return list(csv.DictReader(f))

    def iso(ts):
        return ts[:10] + "T" + ts[11:19] + "Z"

    def write(op, entity, uid="", body=None):
        err = api.Call(op, entity, uid, "" if body is None else json.dumps(body))
        if err:
            raise ValueError(err)

    def replace(entity, records):
        # Every write goes through SCO's Data Model API for the custom object.
        for (uid,) in iris.sql.exec(f"SELECT uid FROM SC_Data.{entity}"):
            write("Delete", entity, uid)
        for r in records:
            write("Create", entity, body=r)

    try:
        # Zones and slotting change when Sam moves stock: always back to the dataset.
        replace("BGZone", [{"uid": r["ZoneId"], "zoneId": r["ZoneId"], "locationId": r["LocationId"], "name": r["Name"],
                            "nearDockDoors": r["NearDockDoors"] == "Y", "dehumidifier": r["Dehumidifier"] == "Y",
                            "freeCapacityUnits": int(r["FreeCapacityUnits"])} for r in rows("zones.csv")])
        replace("BGZoneSlot", [{"uid": r["ProductId"] + "@" + r["ZoneId"], "productId": r["ProductId"], "zoneId": r["ZoneId"],
                                "shareOfStockPpm": int(round(float(r["ShareOfStock"]) * 1000000))} for r in rows("zoneSlotting.csv")])
        # Limits and logger readings never change: load them only when they differ from the files.
        limits = rows("humidityLimits.csv")
        if list(iris.sql.exec("SELECT COUNT(*) FROM SC_Data.BGHumidityLimit"))[0][0] != len(limits):
            replace("BGHumidityLimit", [{"uid": r["Family"], "family": r["Family"], "maxIndoorRH": float(r["MaxIndoorRH"]),
                                         "whatGoesWrong": r["WhatGoesWrong"]} for r in limits])
        readings = rows("zoneReadings.csv")
        if list(iris.sql.exec("SELECT COUNT(*) FROM SC_Data.BGZoneReading"))[0][0] != len(readings):
            replace("BGZoneReading", [{"uid": r["ZoneId"] + "@" + r["ReadingTime"][:19], "zoneId": r["ZoneId"], "readingTime": iso(r["ReadingTime"]),
                                       "indoorRH": float(r["IndoorRH"]), "outdoorRH": float(r["OutdoorRH"]),
                                       "indoorTempC": float(r["IndoorTempC"]), "outdoorTempC": float(r["OutdoorTempC"])} for r in readings])
        n = list(iris.sql.exec("SELECT COUNT(*) FROM SC_Data.BGZoneReading"))[0][0]
        if n != len(readings):
            return iris.system.Status.Error(5001, f"Zone readings: loaded {n} of {len(readings)}")
    except Exception as e:
        return iris.system.Status.Error(5001, "Zone dataset: " + str(e))
    return iris.system.Status.OK()
}

/// The plan as a JSON string. outdoorPeak lets a caller try "what if" values.
ClassMethod PlanJSON(outdoorPeak As %String = "") As %String [ Language = python ]
{
    import json, iris
    loc = "LOC-WARE-001"
    q = lambda sql, *a: [list(r) for r in iris.sql.exec(sql, *a)]

    import sys
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketguard_humidity_accuracy import dew_point_c, fit, fit_zone, from_sql, move_confidence, predict, predict_zone, zone_temp
    from basketguard_logic import DISPOSED_FROM_STORE_PICK
    accuracy = from_sql(q, loc)
    audited = {z["zoneId"]: z for z in accuracy["zones"]}

    # 1. learn each zone's response to outside air
    zones = {}
    for zid, name, dock, dehum, cap in q("SELECT %EXACT(zoneId), name, nearDockDoors, dehumidifier, freeCapacityUnits FROM SC_Data.BGZone WHERE locationId = ? ORDER BY zoneId", loc):
        pts = q("SELECT outdoorRH, outdoorTempC, indoorRH, indoorTempC FROM SC_Data.BGZoneReading WHERE zoneId = ?", zid)
        n = len(pts)
        if n < 24:
            continue
        z = {"zoneId": zid, "name": name, "shortName": str(name).split(",")[0].strip(), "nearDockDoors": bool(dock), "dehumidifier": bool(dehum),
             "freeCapacityUnits": int(cap or 0), "readings": n,
             "confidence": audited.get(zid, {}).get("confidence", "unverified"),
             "productsAtRisk": 0, "unitsAtRisk": 0}
        if all(p[1] is not None and p[3] is not None for p in pts):
            m = fit_zone([(float(ro), float(to), float(ri), float(ti)) for ro, to, ri, ti in pts])
            z.update(model="dew point", gain=m["vapourGain"], r2=m["r2"], fit=m)
        else:
            base, gain, r2 = fit([(ro, ri) for ro, _, ri, _ in pts])
            z.update(model="outside RH line", base=base, gain=gain, r2=r2)
        zones[zid] = z

    # 2. the outdoor peak for the next 48 hours (weather feed, stored in UTC)
    mon = iris.cls("BasketGuard.Weather.Monitor")
    forecast = {"source": None, "peakOutdoorRH": None, "at": None}
    hours = [(float(rh), None if t in (None, "") else float(t), str(at), src) for rh, t, at, src in q(
        "SELECT relativeHumidity, temperatureC, readingTime, source FROM SC_Data.BGWeatherReading WHERE locationId = ? AND readingTime BETWEEN ? AND ? ORDER BY readingTime",
        loc, mon.NowUTC(0), mon.NowUTC(2))]
    if outdoorPeak not in ("", None):
        # What if the air gets this damp: the same hours and temperatures, at that humidity.
        hours = [(float(outdoorPeak), t, at, "what-if") for _, t, at, _ in hours] or [(float(outdoorPeak), None, None, "what-if")]
    if hours:
        top = max(hours, key=lambda h: h[0])
        forecast.update(peakOutdoorRH=top[0], at=top[2], source=top[3], tempC=top[1],
                        dewPointC=None if top[1] is None else dew_point_c(top[0], top[1]))
    peak = forecast["peakOutdoorRH"]
    for z in zones.values():
        z["predictedPeakRH"] = z["peakAt"] = z["tempAtPeakC"] = None
        if peak is None:
            continue
        if z["model"] == "dew point" and all(t is not None for _, t, _, _ in hours):
            # The zone's own peak over the hours ahead: dew point outside, temperature inside.
            best = max(hours, key=lambda h: predict_zone(z["fit"], h[0], h[1]))
            z.update(predictedPeakRH=predict_zone(z["fit"], best[0], best[1]), peakAt=best[2], tempAtPeakC=zone_temp(z["fit"], best[1]))
            # The outside air at the zone's own peak hour, and the zone's own dew point then: a zone can
            # be damper than outside because it also gives off moisture (wet pallets, door traffic).
            z["outsideAtPeak"] = {"rh": best[0], "tempC": best[1], "dewPointC": dew_point_c(best[0], best[1])}
            z["dewPointAtPeakC"] = dew_point_c(min(100.0, z["predictedPeakRH"]), z["tempAtPeakC"])
        elif "base" in z:
            z["predictedPeakRH"] = predict(z["base"], z["gain"], peak)
        else:
            # No outside temperature in the feed: assume a December day at 5 C outside.
            z["predictedPeakRH"] = predict_zone(z["fit"], peak, 5.0)

    # 3. stock per zone, and which of it will sit above its family's limit
    limits = {f: (float(m), why) for f, m, why in q("SELECT %EXACT(family), maxIndoorRH, whatGoesWrong FROM SC_Data.BGHumidityLimit")}
    # Only stock that can still ship counts: the same 21-day rule as the lot API and the
    # BG_UnshippableStock KPI. Expired and soon-expiring lots go to local sales or donation
    # (the plan's "cannot ship" list), so moving them would waste the crew's time.
    from datetime import datetime
    util = iris.cls("BasketGuard.Util")
    asof = util.AsOf()
    try:
        window = int(util._GetParameter("SHIPWINDOWDAYS"))
    except Exception:
        window = 21
    def ts(v):
        v = str(v)[:19]
        return datetime.strptime(v, "%Y-%m-%d %H:%M:%S") if len(v) == 19 else datetime.strptime(v[:10], "%Y-%m-%d")
    now = ts(asof)
    stock, unshippable = {}, {}
    for pid, qty, exp, state in q("SELECT %EXACT(productId), quantity, expirationDate, status FROM SC_Data.ProductInventory WHERE siteLocationId = ? AND quantity > 0", loc):
        ok = exp in (None, "") or (ts(exp).date() - now.date()).days >= window
        # Do not plan a store-stock move for a lot already pulled or assigned to local sale.
        bucket = stock if ok and state not in DISPOSED_FROM_STORE_PICK else unshippable
        bucket[pid] = bucket.get(pid, 0.0) + float(qty or 0)
    products = {p: (n, f) for p, n, f in q("SELECT %EXACT(uid), name, %EXACT(productFamily) FROM SC_Data.Product")}
    # What CrunchCo pays per unit, from its own purchase orders: puts a dollar figure on each move.
    cost = {p: float(v) / float(n) for p, v, n in q("SELECT %EXACT(productId), SUM(value), SUM(quantity) FROM SC_Data.PurchaseOrderLine WHERE quantity > 0 GROUP BY %EXACT(productId)") if n}
    at_risk = []
    for pid, zid, share in q("SELECT %EXACT(productId), %EXACT(zoneId), shareOfStockPpm / 1000000.0 FROM SC_Data.BGZoneSlot"):
        z = zones.get(zid)
        name, fam = products.get(pid, (pid, None))
        if not z or fam not in limits or z["predictedPeakRH"] is None:
            continue
        units = int(round(stock.get(pid, 0) * float(share)))
        limit, why = limits[fam]
        if units and z["predictedPeakRH"] > limit:
            at_risk.append({"productId": pid, "name": name, "family": fam, "limitRH": limit, "whatGoesWrong": why,
                            "fromZone": zid, "fromZoneName": z["shortName"], "fromPeakRH": z["predictedPeakRH"], "units": units,
                            "overBy": round(z["predictedPeakRH"] - limit, 1), "unitCost": round(cost.get(pid, 0.0), 2),
                            "valueAtRisk": round(units * cost.get(pid, 0.0), 2)})
            z["productsAtRisk"] += 1
            z["unitsAtRisk"] += units

    # 4. moves: worst first, into the driest zone that stays under the limit and has room
    room = {zid: z["freeCapacityUnits"] for zid, z in zones.items()}
    moves, unmoved = [], []
    for item in sorted(at_risk, key=lambda a: (-a["overBy"], -a["units"])):
        left = item["units"]
        for z in sorted(zones.values(), key=lambda z: z["predictedPeakRH"]):
            if left <= 0:
                break
            if z["zoneId"] == item["fromZone"] or z["predictedPeakRH"] > item["limitRH"] or room[z["zoneId"]] <= 0:
                continue
            n = min(left, room[z["zoneId"]])
            room[z["zoneId"]] -= n
            left -= n
            move = dict(item, toZone=z["zoneId"], toZoneName=z["shortName"], toPeakRH=z["predictedPeakRH"], unitsToMove=n,
                        value=round(n * item["unitCost"], 2))
            move["confidence"], move["confidenceNote"] = move_confidence(move, audited)
            moves.append(move)
        if left > 0:
            unmoved.append(dict(item, unitsLeft=left, value=round(left * item["unitCost"], 2)))

    moved_units = sum(m["unitsToMove"] for m in moves)
    value_at_risk = round(sum(a["valueAtRisk"] for a in at_risk), 2)
    value_moved = round(sum(m["value"] for m in moves), 2)
    if peak is None:
        headline = "No outdoor forecast stored yet; poll the weather first."
    elif not at_risk:
        headline = f"No stock sits above its humidity limit: at {peak:.0f}% outside humidity, every zone stays under its items' limits."
    else:
        to = sorted({m["toZoneName"] for m in moves})
        headline = (f"${int(value_at_risk + 0.5):,} of stock in {len(at_risk)} slot{'' if len(at_risk) == 1 else 's'} ({sum(a['units'] for a in at_risk):,} units) is forecast to exceed its humidity limit; "
                    f"move {moved_units:,} units to {', '.join(to) if to else 'no dry zone with room'}"
                    + (f" to move ${int(value_moved + 0.5):,} of modeled exposure out of those zones." if to else "."))
    from datetime import datetime as _dt, timedelta as _td
    def wh(t):
        """A UTC time as warehouse time with its offset (December: UTC-5), for readers who skip timesAreUTC."""
        try:
            return (_dt.strptime(str(t)[:19], "%Y-%m-%d %H:%M:%S") - _td(hours=5)).strftime("%Y-%m-%dT%H:%M:%S-05:00")
        except Exception:
            return None
    for z in zones.values():
        z["peakAtWarehouse"] = wh(z["peakAt"]) if z.get("peakAt") else None
    if forecast and forecast.get("at"):
        forecast["atWarehouse"] = wh(forecast["at"])
    left_out = int(round(sum(unshippable.get(pid, 0.0) * float(share) for pid, zid, share in q("SELECT %EXACT(productId), %EXACT(zoneId), shareOfStockPpm / 1000000.0 FROM SC_Data.BGZoneSlot") if zid in zones)))
    out = {"location": loc, "asOf": asof, "timesAreUTC": True, "warehouseTimeZone": "America/New_York, UTC-5 in December (issue texts and the dashboard show warehouse time)",
           "forecast": forecast, "headline": headline, "shipWindowDays": window,
           "unshippableUnitsLeftOut": left_out,
           "accuracy": {"summary": accuracy["summary"], "zones": [
               {"zoneId": z["zoneId"], "maeRH": z["maeRH"], "worstMissRH": z["worstMissRH"], "confidence": z["confidence"]} for z in accuracy["zones"]]},
           "zones": sorted(zones.values(), key=lambda z: -(z["predictedPeakRH"] or 0)),
           "moves": moves, "unmoved": unmoved, "unitsToMove": moved_units,
           "valueAtRisk": value_at_risk, "valueMoved": value_moved, "valueNotMoved": round(value_at_risk - value_moved, 2), "currency": "USD",
           "dataset": "BasketGuard own dataset (data/own), synthetic logger readings, see data/own/README.md"}
    return json.dumps(out)
}

/// Hold out the last 48 hours per zone and compare predictions with logger readings.
ClassMethod AccuracyJSON() As %String [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketguard_humidity_accuracy import from_sql
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    return json.dumps(from_sql(q, "LOC-WARE-001"))
}

ClassMethod Accuracy() As %DynamicObject
{
    quit {}.%FromJSON(..AccuracyJSON())
}

ClassMethod Plan(outdoorPeak As %String = "") As %DynamicObject
{
    quit {}.%FromJSON(..PlanJSON(outdoorPeak))
}

/// One line for the humidity issue (SCO keeps issueData short).
ClassMethod IssueNote() As %String
{
    set p = ..Plan()
    if 'p.moves.%Size() quit ""
    set from = "", to = "", it = p.moves.%GetIterator()
    while it.%GetNext(, .m) {
        set:(", "_from_", ")'[(", "_m.fromZoneName_", ") from = from_$select(from = "": "", 1: ", ")_m.fromZoneName
        set:(", "_to_", ")'[(", "_m.toZoneName_", ") to = to_$select(to = "": "", 1: ", ")_m.toZoneName
    }
    quit "Move "_p.unitsToMove_" units from "_from_" to "_to
}

}
