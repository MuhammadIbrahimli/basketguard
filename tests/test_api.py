"""End-to-end checks against a running BasketGuard (after scripts/install.sh).
Usage: python3 tests/test_api.py [base_url]   (stdlib only)"""
from collections import Counter
import base64, json, os, re, sys, urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:" + os.environ.get("BASKETGUARD_PORT", "52773")).rstrip("/")
AUTH = "Basic " + base64.b64encode(os.environ.get("IRIS_AUTH", "superuser:SYS").encode()).decode()
failures = []

def call(path, method="GET", body=None):
    req = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": AUTH, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if r.headers.get_content_type() == "application/json" else raw.decode())
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw.decode(errors="replace")

def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        failures.append(name)

def kpi(name, expand=""):
    code, d = call(f"/api/basketguard/kpi/{name}" + (f"?expandDimension={expand}" if expand else ""))
    return code, d.get("values", []) if isinstance(d, dict) else []

A = "/api/basketguard"
# Pin the as-of date so the numbers below are stable (the contest snapshot's Monday).
code, _ = call(A + "/asof", "PUT", {"asOf": "2026-12-14"})
check("set as-of date", code == 200, code)

for bad in ({}, {"asOf": ""}, {"asOf": "banana"}, {"asOf": "2026-13-45"}, {"asOf": "2026-02-30"}, {"asOf": 5}, ["2026-12-21"]):
    code, d = call(A + "/asof", "PUT", bad)
    check(f"bad as-of {json.dumps(bad)} is refused with 400", code == 400 and "error" in d, (code, d))
code, d = call(A + "/asof")
check("refused dates leave the as-of date unchanged", code == 200 and d["asOf"].startswith("2026-12-14"), d)

code, d = call(A + "/health")
check("health", code == 200 and d.get("status") == "ok", d)

code, rows = call(A + "/bi/supplier-shipments")
fields = set("Supplier ShipmentId Carrier DeliveryStatus DaysLate CommittedArrival EstimatedArrival ActualArrival".split())
valid = code == 200 and isinstance(rows, list) and bool(rows) and all(
    isinstance(row, dict) and set(row) == fields for row in rows)
check("BI shipment fields", valid, code)
if valid:
    check("one row per shipment", len({r["ShipmentId"] for r in rows}) == len(rows))
    counts = Counter(r["DeliveryStatus"] for r in rows)
    check("BI delivery statuses", set(counts) <= {"OnTime", "Late", "Overdue", "InTransit"}, counts)
    delivered = counts["OnTime"] + counts["Late"]
    check("BI on-time rounds to 60%", delivered and round(100 * counts["OnTime"] / delivered) == 60, counts)
    overdue = Counter(r["Supplier"] for r in rows if r["DeliveryStatus"] == "Overdue")
    check("BI overdue 50", counts["Overdue"] == 50, counts)
    check("BI highest overdue", overdue["Golden Oven Bakery"] == max(overdue.values(), default=0) == 13, overdue)

# Task 1: supplier on-time KPI
code, v = kpi("BG_SupplierOnTime")
check("KPI BG_SupplierOnTime returns a percentage", code == 200 and v and 0 <= v[0]["value"] <= 100, v)
code, by = kpi("BG_SupplierOnTime", "supplier")
check("on-time KPI breaks down by supplier", code == 200 and len(by) == 6, by)
code, sc = call(A + "/suppliers/ontime")
check("scorecard has 6 suppliers, worst first", code == 200 and len(sc["suppliers"]) == 6 and
      sc["suppliers"][0]["onTimePct"] <= sc["suppliers"][-1]["onTimePct"], sc)

# Task 2: next lot API
code, lot = call(A + "/lots/next/PART003")
check("next lot found for PART003", code == 200 and lot["found"], lot)
check("next lot is outside the 3-week window", lot["nextLot"]["daysToExpiry"] >= lot["shipWindowDays"], lot.get("nextLot"))
check("expired and too-soon lots are skipped with a reason",
      all(s["reason"] for s in lot["skipped"]) and lot["summary"]["expiredLots"] + lot["summary"]["tooSoonLots"] == len(lot["skipped"]), lot["summary"])
check("skipped lots all expire before the chosen lot",
      all(s["expirationDate"] <= lot["nextLot"]["expirationDate"] for s in lot["skipped"]))
code, _ = call(A + "/lots/next/NO-SUCH-ITEM")
check("unknown item gives 404", code == 404, code)

for query in ("asOf=abc", "asOf=2026-13-01", "windowDays=abc", "windowDays=-5"):
    code, d = call(A + "/lots/next/PART003?" + query)
    check(f"next lot refuses {query} with 400", code == 400 and "error" in d, (code, str(d)[:200]))
code, d = call(A + "/lots/next/PART003?asOf=2026-12-21&windowDays=0")
check("next lot accepts a valid asOf and windowDays", code == 200 and d["shipWindowDays"] in (0, "0"), (code, str(d)[:200]))
for query in ("outdoorPeak=abc", "outdoorPeak=500", "outdoorPeak=-1"):
    code, d = call(A + "/zones?" + query)
    check(f"zone plan refuses {query} with 400", code == 400 and "error" in d, (code, str(d)[:200]))

# Task 3: humidity ingest + SCO issue
code, p = call(A + "/humidity/poll?source=file", "POST", {})
check("humidity poll stores 72 hourly readings", code == 200 and p["readingsStored"] == 72, p)
check("damp forecast opens (or keeps) one SCO issue", bool(p.get("issue")), p)
code, h = call(A + "/humidity")
check("exactly one open humidity issue (no duplicates)", code == 200 and len(h["openIssues"]) == 1, h.get("openIssues"))
code, iss = call("/api/SC/scdata/v1/issues")
items = iss if isinstance(iss, list) else (iss.get("issues") or iss.get("items") or iss.get("data") or [])
check("issue is visible in SCO's own Issues API", any(str(i.get("uid", "")).startswith("BG-HUM-") for i in items), str(iss)[:200])
code, v = kpi("BG_WarehouseHumidity")
check("humidity KPI shows the 48h peak", code == 200 and v and v[0]["value"] >= 80, v)

# Own dataset: zone-by-zone humidity plan (data/own)
code, z = call(A + "/zones")
check("zone plan learns all 4 zones from 336 readings each", code == 200 and len(z["zones"]) == 4 and all(x["readings"] == 336 for x in z["zones"]), z.get("zones"))
check("zone fits are good (R2 >= 0.7)", all((x["r2"] or 0) >= 0.7 for x in z["zones"]), [x["r2"] for x in z["zones"]])
dock = next(x for x in z["zones"] if x["zoneId"] == "Z-DOCK-A")
mezz = next(x for x in z["zones"] if x["zoneId"] == "Z-MEZZ-C")
check("dock zone reacts to outside air more than the dehumidified mezzanine", dock["gain"] > 2 * mezz["gain"], (dock["gain"], mezz["gain"]))
check("every move goes to a zone that stays under the item's limit", z["moves"] and all(m["toPeakRH"] <= m["limitRH"] < m["fromPeakRH"] for m in z["moves"]), z["moves"][:2])
used = {}
for m in z["moves"]:
    used[m["toZone"]] = used.get(m["toZone"], 0) + m["unitsToMove"]
cap = {x["zoneId"]: x["freeCapacityUnits"] for x in z["zones"]}
check("moves fit the free capacity of each zone", all(u <= cap[k] for k, u in used.items()), (used, cap))
moved = Counter()
for m in z["moves"]:
    moved[m["productId"]] += m["unitsToMove"]
shippable = {pid: call(A + "/lots/next/" + pid)[1].get("summary", {}).get("shippableUnits", 0) for pid in moved}
check("zone plan moves only stock that can still ship (21-day rule)", all(moved[p] <= shippable[p] for p in moved), (moved, shippable))
check("zone plan names zones in plain words", all(m["fromZoneName"] and m["toZoneName"] and not m["toZoneName"].startswith("Z-") for m in z["moves"]), z["moves"][:1])
code, dry = call(A + "/zones?outdoorPeak=40")
check("what-if: dry air means nothing to move", code == 200 and not dry["moves"] and not dry["unmoved"], dry.get("headline"))

# Community Idea DPI-I-767: API docs generated from the compiled class
code, spec = call(A + "/openapi.json")
ops = [(m, p) for p, ms in spec.get("paths", {}).items() for m in ms]
check("OpenAPI 3.0.3 spec is generated", code == 200 and spec.get("openapi") == "3.0.3", code)
check("every UrlMap route is documented (17 operations)", len(ops) == 17 and ("get", "/bi/supplier-shipments") in ops, len(ops))
check("path parameters come from the route", any(x["name"] == "item" and x["in"] == "path" for x in spec["paths"]["/lots/next/{item}"]["get"]["parameters"]), "")
check("query parameters come from the doc comment", {"location", "asOf", "windowDays"} <= {x["name"] for x in spec["paths"]["/lots/next/{item}"]["get"]["parameters"]}, "")
check("operation ids are unique", len({o["operationId"] for ms in spec["paths"].values() for o in ms.values()}) == len(ops), "")
code, sco = call(A + "/openapi.json?class=scbiAPI.disp")
check("works for SCO's own KPI API class too", code == 200 and "/kpi/values/{kpiName}" in sco["paths"] and sco["servers"][0]["url"] == "/api/SC/scbi/v1", sco.get("servers"))
code, bad = call(A + "/openapi.json?class=No.Such.Class")
check("unknown class gives 404", code == 404, code)
code, html = call(A + "/docs")
check("API explorer page is served", code == 200 and "Try it" in html, code)

# Task 4: dashboard KPIs and the Monday plan agree
code, m = call(A + "/monday")
check("Monday plan answers", code == 200 and m["actions"], code)
texts = " ".join(a["text"] for a in m["actions"])
check("actions read like a note: no ISO dates, thousands separated",
      not re.search(r"\d{4}-\d{2}-\d{2}|\b\d{5,}\b", texts), texts)
code, late = kpi("BG_LateStoreOrders")
code2, lval = kpi("BG_LateOrderValue")
check("late-orders KPI matches the plan", late and late[0]["value"] == m["headline"]["ordersAlreadyLate"], (late, m["headline"]))
plan_late_value = round(sum(s["value"] for s in m["lateOrdersByStore"]), 2)
check("late-order value KPI matches the plan", lval and abs(lval[0]["value"] - plan_late_value) < 0.01, (lval, plan_late_value))
code, us = kpi("BG_UnshippableStock")
check("unshippable stock KPI is a percentage", code == 200 and us and 0 <= us[0]["value"] <= 100, us)
code, rev = call(A + "/revenue")
check("revenue by basket product", code == 200 and len(rev["products"]) >= 5, rev)
code, items = call(A + "/items")
check("item list for the lot finder", code == 200 and len(items) > 0 and items[0]["name"] != items[0]["name"].upper(), items[:2])
code, html = call(A + "/")
check("dashboard page is served", code == 200 and "BasketGuard" in html, code)

# Leave the live forecast behind: the humidity checks above used the bundled sample feed,
# and the dashboard should show today's weather after the tests, not made-up data.
code, p = call(A + "/humidity/poll", "POST", {})
check("live weather poll after the tests", code == 200 and p.get("source") in ("open-meteo", "sample-file"), p)
code, h = call(A + "/humidity")
if p.get("source") == "open-meteo":
    check("no sample readings left in the chart window", code == 200 and all(r["source"] == "open-meteo" for r in h["hours"]),
          Counter(r["source"] for r in h.get("hours", [])))
    peak = (p.get("peak") or {}).get("relativeHumidity")
    if peak is not None and peak >= h["threshold"]:
        check("the open humidity issue matches the live peak",
              len(h["openIssues"]) == 1 and f"Humidity {peak:g}%" in h["openIssues"][0]["description"], (peak, h.get("openIssues")))
else:
    print("NOTE live weather service not reachable from this machine; the dashboard keeps the labelled sample forecast")

print(f"\n{'ALL PASSED' if not failures else str(len(failures)) + ' FAILED'}")
sys.exit(1 if failures else 0)
