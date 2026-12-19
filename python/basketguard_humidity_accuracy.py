"""Zone humidity model and its chronological backtest.

With temperatures on the loggers (the normal case) each zone gets two least-squares lines:
zone temperature from outside temperature, and zone water-vapour pressure from outside
vapour pressure (that is, outside dew point). A zone's relative humidity is its vapour
pressure over saturation at its own temperature, so cold damp air warmed indoors reads dry
and an unheated dock stays as damp as outside. Without temperatures the older single line
(indoor RH from outdoor RH) is used.
"""
from collections import defaultdict
from datetime import timedelta
from math import exp, isfinite, log

from basketguard_logic import dt

HOLDOUT_HOURS = 48
MIN_TRAIN = 24
LOW_MAE = 5.0  # RH percentage points; a warning, not a statistical confidence interval
LOW_WORST = 10.0


def fit(points):
    """Return the displayed model coefficients and R² of the fitted points."""
    points = [(float(x), float(y)) for x, y in points]
    n = len(points)
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    sxx = sum((x - mx) ** 2 for x, _ in points)
    gain = sum((x - mx) * (y - my) for x, y in points) / sxx if sxx else 0.0
    base = my - gain * mx
    total = sum((y - my) ** 2 for _, y in points)
    err = sum((y - (base + gain * x)) ** 2 for x, y in points)
    return round(base, 2), round(gain, 3), round(1 - err / total, 3) if total else None


def predict(base, gain, outdoor):
    return round(min(99.0, base + gain * float(outdoor)), 1)


def saturation_hpa(t):
    """Saturation vapour pressure over water (Magnus formula, WMO coefficients), hPa."""
    return 6.112 * exp(17.62 * float(t) / (243.12 + float(t)))


def vapour_hpa(rh, t):
    return float(rh) / 100 * saturation_hpa(t)


def dew_point_c(rh, t):
    g = log(max(float(rh), 1) / 100) + 17.62 * float(t) / (243.12 + float(t))
    return round(243.12 * g / (17.62 - g), 1)


def fit_zone(rows):
    """rows: (outside RH, outside C, zone RH, zone C). Returns the zone's two lines and the R² of its RH."""
    t_base, t_gain, _ = fit([(to, ti) for _, to, _, ti in rows])
    v_base, v_gain, _ = fit([(vapour_hpa(ro, to), vapour_hpa(ri, ti)) for ro, to, ri, ti in rows])
    model = {"tempBase": t_base, "tempGain": t_gain, "vapourBase": v_base, "vapourGain": v_gain}
    obs = [float(ri) for _, _, ri, _ in rows]
    pred = [predict_zone(model, ro, to) for ro, to, _, _ in rows]
    mean = sum(obs) / len(obs)
    total = sum((y - mean) ** 2 for y in obs)
    model["r2"] = round(1 - sum((y - p) ** 2 for y, p in zip(obs, pred)) / total, 3) if total else None
    return model


def zone_temp(model, outside_c):
    return round(model["tempBase"] + model["tempGain"] * float(outside_c), 1)


def predict_zone(model, outside_rh, outside_c):
    """A zone's relative humidity for one outside hour (RH %, C)."""
    tin = model["tempBase"] + model["tempGain"] * float(outside_c)
    vin = model["vapourBase"] + model["vapourGain"] * vapour_hpa(outside_rh, outside_c)
    return round(max(0.0, min(99.0, 100 * vin / saturation_hpa(tin))), 1)


def backtest(zones, readings, thresholds, min_train=MIN_TRAIN):
    """Hold out (last reading - 48h, last reading] in each zone. Do not shuffle."""
    grouped, by_limit = defaultdict(list), defaultdict(lambda: defaultdict(set))
    for row in readings:
        zid, when, outside, inside = row[:4]
        temps = row[4:6] if len(row) >= 6 and None not in row[4:6] and "" not in row[4:6] else None
        when = dt(when)
        if when is not None and outside is not None and inside is not None:
            x, y = float(outside), float(inside)
            if isfinite(x) and isfinite(y) and 0 <= x <= 100 and 0 <= y <= 100:
                grouped[zid].append((when, x, y, tuple(float(v) for v in temps) if temps else None))
    for zid, limit, family in thresholds:
        limit = float(limit)
        if isfinite(limit) and 0 <= limit <= 100:
            by_limit[zid][limit].add(family)

    report, all_errors = [], []
    total_checks = total_correct = 0
    for zid, name in zones:
        points = sorted(grouped[zid])
        last = points[-1][0] if points else None
        cut = last - timedelta(hours=HOLDOUT_HOURS) if last else None
        physics = bool(points) and all(p[3] for p in points)
        train = [(x, y, c) for t, x, y, c in points if t <= cut]
        test = [(x, y, c) for t, x, y, c in points if t > cut]
        row = {"zoneId": zid, "name": name, "trainSamples": len(train), "testSamples": len(test),
               "testStartExclusive": cut.isoformat(sep=" ") if cut else None,
               "testEndInclusive": last.isoformat(sep=" ") if last else None,
               "maeRH": None, "worstMissRH": None, "confidence": "unverified", "limits": []}
        if len(train) >= min_train and test:
            if physics:
                # c = (zone C, outside C) as stored on the logger row
                model = fit_zone([(x, c[1], y, c[0]) for x, y, c in train])
                pairs = [(predict_zone(model, x, c[1]), y) for x, y, c in test]
            else:
                base, gain, _ = fit([(x, y) for x, y, _ in train])
                pairs = [(predict(base, gain, x), y) for x, y, _ in test]
            errors = [abs(pred - observed) for pred, observed in pairs]
            all_errors.extend(errors)
            mae, worst = sum(errors) / len(errors), max(errors)
            row.update(maeRH=round(mae, 2), worstMissRH=round(worst, 2),
                       confidence="low" if mae >= LOW_MAE or worst >= LOW_WORST else "checked")
            for limit, families in sorted(by_limit[zid].items()):
                hit = miss = false = below = 0
                for predicted, observed in pairs:
                    if observed > limit:
                        if predicted > limit:
                            hit += 1
                        else:
                            miss += 1
                    elif predicted > limit:
                        false += 1
                    else:
                        below += 1
                total_checks += len(pairs)
                total_correct += hit + below
                row["limits"].append({"limitRH": limit, "families": sorted(families), "hits": hit,
                    "misses": miss, "falseAlarms": false, "correctBelow": below,
                    "checks": len(pairs), "correct": hit + below,
                    "accuracyPct": round(100 * (hit + below) / len(pairs), 1)})
        report.append(row)

    avg = round(sum(all_errors) / len(all_errors), 2) if all_errors else None
    if avg is None:
        summary = "Not enough synthetic logger data for a held-out check."
    else:
        summary = f"Checked on our synthetic loggers: off by {avg:.1f} %RH on average"
        if total_checks:
            summary += f"; {total_correct} of {total_checks} above/below-limit checks were right"
        summary += "."
    return {"dataset": "BasketGuard's own synthetic logger data", "windowHours": HOLDOUT_HOURS,
            "units": "RH percentage points", "summary": summary, "maeRH": avg, "testSamples": len(all_errors),
            "correctLimitChecks": total_correct, "limitChecks": total_checks, "zones": report}


def from_sql(q, loc):
    zones = q("SELECT %EXACT(zoneId),name FROM BasketGuard_Data.Zone WHERE locationId=? ORDER BY zoneId", loc)
    readings = q("SELECT %EXACT(r.zoneId),r.readingTime,r.outdoorRH,r.indoorRH,r.indoorTempC,r.outdoorTempC FROM BasketGuard_Data.ZoneReading r "
                 "JOIN BasketGuard_Data.Zone z ON z.zoneId=r.zoneId WHERE z.locationId=?", loc)
    thresholds = q("SELECT DISTINCT %EXACT(s.zoneId),l.maxIndoorRH,%EXACT(l.family) FROM BasketGuard_Data.ZoneSlot s "
                   "JOIN BasketGuard_Data.Zone z ON z.zoneId=s.zoneId JOIN SC_Data.Product p ON p.uid=s.productId "
                   "JOIN BasketGuard_Data.HumidityLimit l ON %EXACT(l.family)=%EXACT(p.productFamily) "
                   "WHERE z.locationId=? AND s.shareOfStock>0 AND EXISTS "
                   "(SELECT ID FROM SC_Data.ProductInventory i WHERE i.productId=s.productId AND i.siteLocationId=z.locationId AND i.quantity>0)", loc)
    return backtest(zones, readings, thresholds)


def move_confidence(move, audit):
    """Warn when error is large or the receiving zone is too close to the limit."""
    source, target = [audit.get(move[k], {}) for k in ("fromZone", "toZone")]
    if any(z.get("maeRH") is None for z in (source, target)):
        return "unverified", "A held-out check is missing. Check the loggers before moving."
    if source["confidence"] == "low" or target["confidence"] == "low":
        return "low", "Logger errors were large for a zone in this move. Check both loggers first."
    if move["limitRH"] - move["toPeakRH"] <= target["worstMissRH"]:
        return "low", "The target is near the limit compared with past misses. Check its logger first."
    return "checked", ""
