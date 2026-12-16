"""Chronological backtest of the same least-squares model shown in the zone plan."""
from collections import defaultdict
from datetime import timedelta
from math import isfinite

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


def backtest(zones, readings, thresholds, min_train=MIN_TRAIN):
    """Hold out (last reading - 48h, last reading] in each zone. Do not shuffle."""
    grouped, by_limit = defaultdict(list), defaultdict(lambda: defaultdict(set))
    for zid, when, outside, inside in readings:
        when = dt(when)
        if when is not None and outside is not None and inside is not None:
            x, y = float(outside), float(inside)
            if isfinite(x) and isfinite(y) and 0 <= x <= 100 and 0 <= y <= 100:
                grouped[zid].append((when, x, y))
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
        train = [(x, y) for t, x, y in points if t <= cut]
        test = [(x, y) for t, x, y in points if t > cut]
        row = {"zoneId": zid, "name": name, "trainSamples": len(train), "testSamples": len(test),
               "testStartExclusive": cut.isoformat(sep=" ") if cut else None,
               "testEndInclusive": last.isoformat(sep=" ") if last else None,
               "maeRH": None, "worstMissRH": None, "confidence": "unverified", "limits": []}
        if len(train) >= min_train and test:
            base, gain, _ = fit(train)
            pairs = [(predict(base, gain, x), y) for x, y in test]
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
    readings = q("SELECT %EXACT(r.zoneId),r.readingTime,r.outdoorRH,r.indoorRH FROM BasketGuard_Data.ZoneReading r "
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
