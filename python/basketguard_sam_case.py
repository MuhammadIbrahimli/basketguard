"""Key and input fingerprint for read-only, published native SCO comparisons."""
from hashlib import sha256
import json
from pathlib import Path
import time

from basketguard_logic import brief, unit_costs
from basketguard_decisions import shortage_case

MAX_ROWS = 12000
MAX_CHARS = 3500000
MAX_SECONDS = .7
LEAD = "SELECT %EXACT(uid), defaultLeadTime FROM SC_Data.Product WHERE defaultLeadTime > 0"
PRICE = ("SELECT l.unitOfMeasure,l.valueCurrency,l.value,l.quantity,o.orderPlacedDate,l.uid "
         "FROM SC_Data.PurchaseOrderLine l JOIN SC_Data.PurchaseOrder o ON o.uid=l.purchaseOrderId "
         "WHERE o.supplierId=? AND l.productId=? AND l.quantity>0 AND l.value>0 "
         "AND l.unitOfMeasure IS NOT NULL AND l.valueCurrency IS NOT NULL ORDER BY o.orderPlacedDate DESC,l.uid DESC")
SOURCES = ("python/basketguard_sam_case.py", "python/basketguard_logic.py",
           "python/basketguard_decisions.py", "python/basketguard_action_chain_plan.py")


def compact(val):
    return json.dumps(val, ensure_ascii=True, separators=(",", ":"), sort_keys=True)


def context(iris):
    util = iris.cls("BasketGuard.Util")
    return (str(util.AsOf()), int(util._GetParameter("SHIPWINDOWDAYS")),
            Path(iris.gref("^BasketGuard")["home"]))


def input_queries(asof, window):
    # Collect the finite SQL recipe with no data and without executing queries.
    queries = []
    def collect(sql, *params):
        assert not params and sql.startswith("SELECT ")
        queries.append((sql, params))
        return []
    brief(collect, asof, 14, window)
    unit_costs(collect)
    collect(LEAD)
    return list(dict.fromkeys(queries))


def read_inputs(iris, asof, window, sources, limit=MAX_SECONDS):
    began = time.monotonic()
    memo, chars, rows = {}, 0, 0
    def query(sql, *params):
        nonlocal chars, rows
        key = sql, params
        if key in memo:
            return memo[key][0]
        if time.monotonic() - began > limit:
            raise TimeoutError(f"rows={rows} bytes={chars} elapsed={time.monotonic()-began:.3f}")
        batch, encoded = [], []
        for row in iris.sql.exec(sql, *params):
            if rows >= MAX_ROWS or chars >= MAX_CHARS or time.monotonic() - began > limit:
                raise TimeoutError(f"rows={rows} bytes={chars} elapsed={time.monotonic()-began:.3f}")
            items = tuple(row)
            line = compact([str(x) if x is not None else None for x in items])
            rows += 1
            chars += len(line)
            batch.append(items)
            encoded.append(line)
        memo[key] = batch, sorted(encoded)
        return batch

    required = input_queries(asof, window)
    for sql, params in required:
        query(sql, *params)
    def digest(model):
        extra = PRICE, (model["supplier"], model["partId"])
        query(extra[0], *extra[1])
        bits = sha256()
        header = [1, asof, 14, window, model["caseKey"], model["shipment"], model["supplier"], model["buyUnits"], model["buyArrival"]]
        bits.update(compact(header).encode())
        for p in SOURCES:
            bits.update(sha256((sources / p).read_bytes()).digest())
        for key in required + [extra]:
            bits.update(compact([key, memo[key][1]]).encode())
        if time.monotonic() - began > limit:
            raise TimeoutError(f"rows={rows} bytes={chars} elapsed={time.monotonic()-began:.3f}")
        return bits.hexdigest()
    return query, digest, began


def probe(iris):
    # Disposable operator/CI only. The public GET never calls this planner.
    asof, window, root = context(iris)
    try:
        q, digest, began = read_inputs(iris, asof, window, root, 6)
        current = brief(q, asof, 14, window)
        case = shortage_case(current, unit_costs(q), {p: int(v) for p,v in q(LEAD)})
        if not case:
            return compact({"eligible": False, "reason": "No shortage"})
        actions = {o["action"].get("type"): o["action"] for o in case["options"]}
        early, buy = actions.get("expedite", {}), actions.get("buy", {})
        if not early.get("shipment") or not buy.get("supplierId") or not buy.get("units"):
            return compact({"eligible": False, "reason": "Top case has no matching physical truck and purchase alternative", "caseKey": case["fingerprint"]})
        model = {"asOf": asof, "caseKey": str(case["fingerprint"]), "partId": case["objectId"],
                 "partName": current["shortages"][0]["name"], "shipment": early["shipment"],
                 "supplier": buy["supplierId"], "buyUnits": int(buy["units"]),
                 "buyArrival": buy["arrives"][:10] + " 08:00:00", "windowDays": window, "orderWindowDays": 14}
        model["inputDigest"] = digest(model)
        return compact({"eligible": True, "model": model, "milliseconds": round((time.monotonic() - began)*1000)})
    except Exception as e:
        return compact({"eligible": False, "reason": type(e).__name__ + ": " + (str(e) if isinstance(e, TimeoutError) else "")})


def status(iris):
    try:
        asof, window, root = context(iris)
        path = root / "dashboard/native-sam-current.v1.json"
        if not path.is_file() or path.stat().st_size > 24000:
            return compact({"status": "unavailable"})
        packaged = json.loads(path.read_text(encoding="utf8"))
        possible = [r for r in packaged["cases"] if r["model"]["asOf"] == asof and r["model"]["windowDays"] == window]
        if packaged["schemaVersion"] != 1 or not possible:
            return compact({"status": "stale"})
        _, fingerprint, began = read_inputs(iris, asof, window, root)
        for saved in possible:
            m = saved["model"]
            if fingerprint(m) != m["inputDigest"]:
                continue
            # Read an existing issue only. This never creates/stages a native run or issue.
            issue_id = iris.cls("BasketGuard.Decisions").OpenIssueId("shortage", "BG-Shortage", m["partId"])
            if not issue_id:
                return compact({"status": "unavailable"})
            r = iter(iris.sql.exec("SELECT uid, status FROM SC_Data.Issue WHERE ID=?", issue_id))
            found = next(r, None)
            if not found or str(found[1]) not in ("open", "workflow"):
                return compact({"status": "unavailable"})
            return compact({"status": "matched", "caseKey": m["caseKey"], "inputDigest": m["inputDigest"],
                            "issueUid": str(found[0]), "result": saved,
                            "milliseconds": round((time.monotonic() - began)*1000)})
        return compact({"status": "stale"})
    except Exception:
        return compact({"status": "unavailable"})
