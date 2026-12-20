"""End-to-end checks against a running BasketGuard (after scripts/install.sh).
Usage: python3 tests/test_api.py [base_url]   (stdlib only)"""
from collections import Counter
import base64, datetime, json, os, re, sys, urllib.parse, urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:" + os.environ.get("BASKETGUARD_PORT", "42773")).rstrip("/")
from decimal import Decimal
from xml.etree import ElementTree as ET
UBL_NS = {"a": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
          "b": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"}

def xml_doc(raw):
    try:
        return ET.fromstring(raw)
    except (ET.ParseError, TypeError):
        return ET.Element("invalid")

AUTH = "Basic " + base64.b64encode(os.environ.get("IRIS_AUTH", "superuser:SYS").encode()).decode()
failures = []

def call(path, method="GET", body=None, opener=None, extra_headers=None, auth=AUTH):
    headers = {"Content-Type": "application/json", **(extra_headers or {})}
    if auth: headers["Authorization"] = auth
    req = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(), headers=headers)
    try:
        with (opener.open if opener else urllib.request.urlopen)(req, timeout=120) as r:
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
check("scorecard has 6 suppliers, best first, rated against each other", code == 200 and len(sc["suppliers"]) == 6 and
      sc["suppliers"][0]["onTimePct"] >= sc["suppliers"][-1]["onTimePct"] and sc["suppliers"][0]["rank"] == 1 and
      len({x["rating"] for x in sc["suppliers"]}) > 1, sc)

# Task 2: next lot API
code, lot = call(A + "/lots/next/PART003")
check("next lot found for PART003", code == 200 and lot["found"], lot)
check("next lot is outside the 3-week window", lot["nextLot"]["daysToExpiry"] >= lot["shipWindowDays"], lot.get("nextLot"))
code, asof_now = call(A + "/asof")
check("next lot is counted from the app's as-of date, in whole days",
      lot["asOf"] == asof_now["asOf"][:10] and all(isinstance(x["daysToExpiry"], int) for x in [lot["nextLot"]] + lot["skipped"] if x.get("expirationDate")), (lot["asOf"], lot.get("nextLot")))
code, lot14 = call(A + "/lots/next/PART003?asOf=2026-12-14")
check("next lot follows the asOf the dashboard passes", code == 200 and lot14["asOf"] == "2026-12-14", lot14.get("asOf"))
check("expired and too-soon lots are skipped with a reason",
      all(s["reason"] for s in lot["skipped"]) and lot["summary"]["expiredLots"] + lot["summary"]["tooSoonLots"] == len(lot["skipped"]), lot["summary"])
check("skipped lots all expire before the chosen lot",
      all(s["expirationDate"] <= lot["nextLot"]["expirationDate"] for s in lot["skipped"]))
check("next lot says its last ship day and where the item is stored",
      lot["nextLot"].get("lastShipDate", "") >= lot["asOf"] and lot.get("pickZones") and all(z.get("name") for z in lot["pickZones"]), (lot["nextLot"], lot.get("pickZones")))
today = [s for s in lot14["skipped"] if s["daysToExpiry"] == 0]
check("a lot that expires on the as-of day says 'expires today', not 'expired'",
      all(s["reason"].startswith("expires today") for s in today), today[:1])
code, unknown = call(A + "/lots/next/NO-SUCH-ITEM")
check("unknown item gives 404 and says the item is unknown", code == 404 and "Unknown item" in str(unknown.get("message", "")), (code, unknown))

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
hum = [i for i in items if i.get("issueCategory") == "Humidity" and i.get("status") != "closed"]
check("issue is visible in SCO's own Issues API", len(hum) >= 1, str(iss)[:200])
check("SCO raised the humidity issue itself, through the damp-air issue KPI",
      any(i.get("triggerType") == "KPI" and i.get("triggerObjectId") == "BG_DampAirIssue" and i.get("impactedObjectType") == "BGProblem" for i in hum),
      [(i.get("uid"), i.get("triggerType"), i.get("triggerObjectId")) for i in hum])
kpi_hum = [i for i in hum if i.get("impactedObjectType") == "BGProblem"]
code, prob = call("/api/SC/scdata/v1/bgproblems/" + (kpi_hum[0]["impactedObjectId"] if kpi_hum else "none"))
check("the problem behind the humidity issue is an SCO custom-object record in SCO's Data API",
      code == 200 and isinstance(prob, dict) and prob.get("kind") == "zone" and prob.get("state") == "open", str(prob)[:300])
for path, least in (("bgzones", 4), ("bgzonereadings", 100), ("bgweatherreadings", 48), ("bgzoneslots", 10), ("bghumiditylimits", 3)):
    code, rows = call("/api/SC/scdata/v1/" + path)
    rows = rows if isinstance(rows, list) else (rows.get("items") or rows.get("data") or [])
    check(f"BasketGuard's own data is an SCO custom object in SCO's Data API: /{path}", code == 200 and len(rows) >= least, (code, len(rows)))
code, proxied = call(A + "/sco/bgproblems")
check("GET /sco/bgproblems passes SCO's own Data API answer through, read-only", code == 200 and isinstance(proxied, list) and any(p.get("kind") for p in proxied), str(proxied)[:200])
code, bad = call(A + "/sco/nosuchthing")
check("GET /sco/{entity} refuses an entity outside its list", code == 400, code)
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

# Monday shift plan: the recommended work fitted into the crew and the clock, saved as SCO work orders
code, sh = call(A + "/shift?crew=6&hours=8")
today_h = sum(t["hours"] for t in sh.get("today", []))
check("shift plan fits today's tasks into 6 people x 8 hours", code == 200 and sh["crewHours"] == 48 and today_h <= 48.5 and sh["today"], (code, today_h))
check("shift plan starts with the late-truck call and keeps every task inside the shift",
      sh["today"][0]["kind"] == "shortage" and all(t["startAt"] <= t["endAt"] <= sh["today"][-1]["endAt"] for t in sh["today"]), sh["today"][:1])
check("shift plan counts all the work once: today plus next shift", abs(today_h + sum(t["hours"] for t in sh["nextShift"]) - sh["workNeededHours"]) < 1.0, (today_h, sh["workNeededHours"]))
first = sh["today"][0]
check("a six-person crew reserves one person for the full one-hour call; other work can run in parallel",
      first.get("reservedWorkers") == 1 and first.get("reservedRole") == "Supplier follow-up"
      and first["hours"] == 1 and first["startAt"].endswith("08:00:00")
      and first["endAt"].endswith("09:00:00") and first["endAt"] == first["deadlineAt"]
      and any(t["startAt"] < first["endAt"] for t in sh["today"][1:]), sh["today"][:2])
solo_code, solo = call(A + "/shift?crew=1&hours=8")
check("one-person crew keeps the same call and does no overlapping warehouse work",
      solo_code == 200 and solo["today"][0]["startAt"] == first["startAt"] and solo["today"][0]["endAt"] == first["endAt"]
      and all(t["startAt"] >= first["endAt"] for t in solo["today"][1:]), solo["today"][:2])
code, small = call(A + "/shift?crew=2&hours=4")
check("a smaller crew pushes more work to the next shift", code == 200 and len(small["nextShift"]) > len(sh["nextShift"]) and sum(t["hours"] for t in small["today"]) <= 8.5, (len(small.get("nextShift", [])), len(sh["nextShift"])))
code, _ = call(A + "/shift?crew=0")
check("shift plan refuses a crew of 0", code == 400, code)
code, saved = call(A + "/shift?crew=6&hours=8", "POST")
code2, orders = call("/api/SC/scdata/v1/bgworkorders")
check("Save writes one SCO work order (custom object BGWorkOrder) per task through SCO's Data API",
      code == 200 and saved["saved"] == len(sh["today"]) and code2 == 200 and len(orders) == saved["saved"] and all(o["state"] == "planned" and o["startAt"].endswith("Z") for o in orders), (code, saved, code2, len(orders) if isinstance(orders, list) else orders))
native_call = next(o for o in orders if o["kind"] == "shortage")
check("the native call work order stores the full reserved hour and existing cutoff",
      float(native_call["crewHours"]) == 1 and native_call["startAt"] == first["startUtc"]
      and native_call["endAt"] == first["endUtc"] == native_call["deadlineAt"], native_call)
code, again = call(A + "/shift?crew=6&hours=8")
check("the plan shows the saved work orders", len(again.get("saved", [])) == saved.get("saved"), len(again.get("saved", [])))
planned_uids = {o["uid"] for o in orders}
check("queue links scheduled tasks to exact planned native work orders (not an execution)",
      code == 200 and {t.get("workOrder") for t in again["today"]} == planned_uids
      and len(planned_uids) == len(again["today"]) and not any(t.get("workOrder") for t in again["nextShift"]),
      [t.get("workOrder") for t in again["today"][:4]])
code, replanned = call(A + "/shift?crew=2&hours=4")
check("re-planning retains the exact unchanged call but never links a differently timed physical task",
      code == 200 and replanned["today"][0].get("workOrder") == again["today"][0].get("workOrder")
      and any(not t.get("workOrder") for t in replanned["today"][1:]) and len(replanned["saved"]) == len(planned_uids),
      replanned["today"][:2])
code, issue_state = call(A + "/decisions")
issues = {i["kind"]: i["uid"] for i in issue_state.get("open", [])}
code, linked = call(A + "/shift?crew=6&hours=8")
check("queue references the same native SCO Issues as decision cards and never decides them",
      code == 200 and bool(issues) and all(t["native"].get("issue") == issues[t["kind"]]
           and t["native"].get("workflow") in ("waiting", "pending", "fallback", "error")
           for t in linked["today"] + linked["nextShift"] if t["kind"] in issues)
      and any(t["kind"] in issues for t in linked["today"]), linked["today"][:1])
# A local supervisor reports a call already made. This neither contacts the supplier nor completes the Issue.
from concurrent.futures import ThreadPoolExecutor
first_call = linked["confirmation"]["eligible"][0]
path_call = A + "/shift/" + first_call["uid"] + "/confirm-call"
# Replacing a schedule invalidates the original proof even if the visible UID is reused.
code, _ = call(A + "/shift?crew=2&hours=4", "POST")
code_old, old = call(path_call, "POST", {"performed": True, "proof": first_call["proof"], "note": "stale"})
check("a replaced shift cannot confirm using an old work-order proof", code == 200 and code_old == 409, (code, code_old, old))
code, changed_schedule = call(A + "/shift?crew=2&hours=4")
new_call = changed_schedule["confirmation"]["eligible"][0]
path_call = A + "/shift/" + new_call["uid"] + "/confirm-call"
non_call = next(t for t in changed_schedule["saved"] if t["kind"] != "shortage")
payload = {"performed": True, "proof": new_call["proof"], "note": "I made the call; no arrival was confirmed."}
wrong, _ = call(A + "/shift/" + non_call["uid"] + "/confirm-call", "POST", payload)
not_performed, _ = call(path_call, "POST", {**payload, "performed": False})
check("a lot/zone order or unperformed call cannot enter the call audit", wrong == 409 and not_performed == 400, (wrong, not_performed))
get_before, shipment_before = call(A + "/sco/supplyshipments")
_, before_call_issue = call(A + "/decisions")
with ThreadPoolExecutor(max_workers=2) as pool:
    results = list(pool.map(lambda _: call(path_call, "POST", payload), range(2)))
check("concurrent call reports can record exactly one completion", sorted(status for status, _ in results) == [200, 409], results)
code, native = call("/api/SC/scdata/v1/bgworkorders")
done = [r for r in native if r["uid"] == new_call["uid"] and r["state"] == "done"]
code, after = call(A + "/shift?crew=2&hours=4")
history = [r for r in after["confirmation"]["history"] if r["uid"] == new_call["uid"]]
check("reload reads native done state and one authenticated audit entry",
      len(done) == 1 and len(history) == 1 and history[0]["confirmedBy"].lower() == os.environ.get("IRIS_AUTH", "superuser:SYS").split(":",1)[0].lower()
      and history[0]["confirmedAtUtc"].endswith("Z") and history[0]["note"] == payload["note"]
      and not after["confirmation"]["eligible"]
      and any(t.get("workOrder") == new_call["uid"] and t.get("workOrderState") == "done" for t in after["today"]), (done, history))
for query in ("crew=2&hours=4", "crew=6&hours=8"):
    rejected, reason = call(A + "/shift?" + query, "POST")
    check("saving the same or a changed plan cannot replace completed native work",
          rejected == 409 and "completed work" in reason.get("error", ""), (rejected, reason))
native_status, native_after_rejection = call("/api/SC/scdata/v1/bgworkorders")
plan_status, still_saved = call(A + "/shift?crew=2&hours=4")
preview_status, preview = call(A + "/shift?crew=6&hours=8")
repeat_status, _ = call(path_call, "POST", payload)
check("refused saves preserve native rows, order UIDs, the audit and non-repeatable completion",
      native_status == plan_status == preview_status == 200 and native_after_rejection == native
      and still_saved["saved"] == after["saved"]
      and still_saved["confirmation"] == after["confirmation"]
      and not preview["confirmation"]["eligible"]
      and preview["today"] and repeat_status == 409)
get_after, shipment_after = call(A + "/sco/supplyshipments")
_, after_call_issue = call(A + "/decisions")
check("reporting the call did not change shipments or record an issue decision",
      get_before == get_after == 200 and isinstance(shipment_before, list) and bool(shipment_before)
      and shipment_before == shipment_after and before_call_issue["done"] == after_call_issue["done"])
code, gone = call(A + "/shift", "DELETE")
code2, orders = call("/api/SC/scdata/v1/bgworkorders")
check("Remove deletes the saved schedule, not the separate audit", code == 200 and gone["removed"] == len(native) and orders == [], (gone, orders))
_, readback = call(A + "/shift?crew=2&hours=4")
check("the local call audit remains after schedule removal", any(r["uid"] == new_call["uid"] for r in readback["confirmation"]["history"]))

# Ordinary local installs do not have a Developer Cloud build record.
code, info = call(A + "/build-info")
check("local install reports that cloud build fingerprints are unavailable",
      code == 200 and info == {"status": "unavailable"}, (code, info))

# Community Idea DPI-I-767: API docs generated from the compiled class
code, spec = call(A + "/openapi.json")
ops = [(m, p) for p, ms in spec.get("paths", {}).items() for m in ms]
check("OpenAPI 3.0.3 spec is generated", code == 200 and spec.get("openapi") == "3.0.3", code)
from pathlib import Path
api_source = (Path(__file__).resolve().parents[1] / "src" / "BasketGuard" / "API.cls").read_text(encoding="utf-8")
route_count = len(re.findall(r"^\s*<Route\b", api_source, re.M))
check("every UrlMap route is documented, including the shift confirmation", len(ops) == route_count and
      {("get", "/build-info"), ("get", "/christmas"), ("get", "/demo/inbound-notice"), ("post", "/demo/inbound-notice"),
       ("get", "/demo/partner-sample"), ("get", "/demo/partner-sample/preview"),
       ("post", "/demo/partner-sample/apply/{proof}"), ("post", "/demo/partner-sample/undo"),
       ("get", "/demo/partner-despatch/sample"), ("post", "/demo/partner-despatch/preview"),
       ("post", "/demo/partner-despatch/apply/{proof}"),
       ("post", "/demo/inbound-notice/undo"), ("get", "/decisions/{uid}/documents/{docId}"),
       ("get", "/demo/state"), ("get", "/zones/accuracy"), ("post", "/decisions/{uid}/undo"),
       ("get", "/bi/supplier-shipments"), ("get", "/shortages/whatif"),
       ("get", "/shift"), ("post", "/shift"), ("delete", "/shift"), ("post", "/shift/{uid}/confirm-call"),
       ("post", "/decisions/{uid}/sample-truck-response/{outcome}"), ("post", "/decisions/{uid}/supplier-response/{outcome}")} <= set(ops), (len(ops), route_count))
check("path parameters come from the route", any(x["name"] == "item" and x["in"] == "path" for x in spec["paths"]["/lots/next/{item}"]["get"]["parameters"]), "")
check("query parameters come from the doc comment", {"location", "asOf", "windowDays"} <= {x["name"] for x in spec["paths"]["/lots/next/{item}"]["get"]["parameters"]}, "")
documented = {"/lots/next/{item}": "/lots/next/PART003", "/suppliers/ontime": "/suppliers/ontime", "/humidity": "/humidity",
              "/decisions": "/decisions", "/kpi/{name}": "/kpi/BG_SupplierOnTime", "/christmas": "/christmas",
              "/zones": "/zones", "/shift": "/shift?crew=6&hours=8", "/monday": "/monday", "/shortages/whatif": "/shortages/whatif?part=PART001&units=50&arrives=2026-12-14"}
drift = {}
for path, live in documented.items():
    schema = spec["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    answer = call(A + live)[1]
    keys = set(schema.get("properties", {}))
    if not keys or not isinstance(answer, dict) or keys - set(answer):
        drift[path] = sorted(keys - set(answer) if isinstance(answer, dict) else keys)
check("response schemas are documented for the main GET routes and match the live answers", not drift, drift)
check("the lot API schema names the picked lot and every skipped lot", {"nextLot", "skipped", "shipWindowDays"} <= set(
    spec["paths"]["/lots/next/{item}"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]["properties"]), "")
check("operation ids are unique", len({o["operationId"] for ms in spec["paths"].values() for o in ms.values()}) == len(ops), "")
code, sco = call(A + "/openapi.json?class=scbiAPI.disp")
check("works for SCO's own KPI API class too", code == 200 and "/kpi/values/{kpiName}" in sco["paths"] and sco["servers"][0]["url"] == "/api/SC/scbi/v1", sco.get("servers"))
code, bad = call(A + "/openapi.json?class=No.Such.Class")
check("unknown class gives 404", code == 404, code)
code, html = call(A + "/docs")
check("API explorer page is served", code == 200 and "Try it" in html, code)

# Christmas Eve countdown: the store orders that asked for delivery by Dec 24
code, x = call(A + "/christmas")
check("Christmas countdown answers", code == 200 and x.get("orders", 0) > 0 and x["christmasEve"] == "2026-12-24", code)
check("every Christmas order is counted once",
      x["orders"] == len(x["list"]) == x["byChristmasEve"] + x["afterChristmasEve"] + x["noStock"], x and {k: x[k] for k in ("orders", "byChristmasEve", "afterChristmasEve", "noStock")})
check("late-against-asked reasons add up",
      sum(x["lateAgainstAsked"].values()) == x["byChristmasEve"] + x["afterChristmasEve"] - x["onAskedDate"], (x["lateAgainstAsked"], x["onAskedDate"]))
check("one day per day left, and every asked date is on or before Christmas Eve",
      len(x["days"]) == x["daysLeft"] + 1 and all(r["wanted"] <= x["christmasEve"] for r in x["list"]), x["daysLeft"])
check("arrival is the ship date plus that store's truck days",
      all(r["arrives"] is None or (datetime.date.fromisoformat(r["arrives"]) - datetime.date.fromisoformat(r["ships"])).days == r["truckDays"] for r in x["list"]), "")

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

# What if a delivery of a short part comes in: which store orders can ship?
short = m["shortages"][0]
code, w = call(A + f"/shortages/whatif?part={short['part']}&units={short['unitsShort']:g}")
check("what-if starts from the same orders the plan shows as waiting",
      code == 200 and w["before"]["ordersWaiting"] == short["ordersAtRisk"] and abs(w["before"]["valueWaiting"] - short["valueAtRisk"]) < 0.01,
      (code, w.get("before"), short["ordersAtRisk"], short["valueAtRisk"]))
check("the units the plan says are short, arriving today, free every waiting order",
      w["after"]["ordersWaiting"] == 0 and w["ordersFreed"] == short["ordersAtRisk"] and "can ship today" in w["summary"], w.get("summary"))
code, half = call(A + f"/shortages/whatif?part={short['part']}&units={max(1, int(short['unitsShort'] // 2))}")
check("half the units free some orders, not all",
      code == 200 and 0 < half["ordersFreed"] < short["ordersAtRisk"] and half["after"]["ordersWaiting"] + half["ordersFreed"] == short["ordersAtRisk"],
      half.get("summary"))
code, late_del = call(A + f"/shortages/whatif?part={short['part']}&units=1000&arrives=2027-01-20")
check("a delivery after the open orders already land changes nothing", code == 200 and late_del["ordersFreed"] == 0, late_del.get("summary"))
for q, want in (("", 400), ("part=NO-SUCH-PART&units=5", 404), (f"part={short['part']}&units=-1", 400), (f"part={short['part']}&units=abc", 400),
                (f"part={short['part']}&units=5&arrives=2026-02-30", 400), (f"part={short['part']}&units=5&arrives=2027-06-01", 400)):
    code, r = call(A + "/shortages/whatif?" + q)
    check(f"what-if ?{q or '(nothing)'} gives {want}", code == want and "error" in r, (code, r))

code, accuracy = call(A + "/zones/accuracy")
zones = accuracy.get("zones", []) if isinstance(accuracy, dict) else []
check("zone accuracy reports four held-out synthetic logger series and average RH error",
      code == 200 and len(zones) == 4 and accuracy.get("windowHours") == 48 and
      accuracy.get("testSamples") == 192 and 0 < accuracy.get("maeRH", 0) < 10 and
      all(z["trainSamples"] == 288 and z["testSamples"] == 48 and 0 <= z["maeRH"] <= z["worstMissRH"] for z in zones),
      accuracy.get("summary") if isinstance(accuracy, dict) else accuracy)
checks = [l for z in zones for l in z["limits"]]
check("zone limit hits, misses, false alarms and correct-below counts add up",
      bool(checks) and sum(l["checks"] for l in checks) == accuracy["limitChecks"] and
      sum(l["correct"] for l in checks) == accuracy["correctLimitChecks"] and
      all(l["hits"] + l["misses"] + l["falseAlarms"] + l["correctBelow"] == l["checks"] == 48 and
          l["hits"] + l["correctBelow"] == l["correct"] for l in checks), len(checks))

# Sam's decisions: each problem is an SCO Issue, SCO's issue analysis fills in the options,
# a pick carries the option out and closes the issue in SCO.
import time
code, d = call(A + "/decisions")
check("decisions answer", code == 200 and "open" in d, (code, str(d)[:200]))
kinds = {c["kind"] for c in d.get("open", [])}
check("damp air, the short part and spoiling stock each have an open SCO issue", kinds == {"zone", "shortage", "expiry"}, kinds)
check("headline is one decision: chase the receipt for the short part, no cost claim and no summed savings figure",
      "store orders wait for" in d["headline"] and ("Chase" in d["headline"] or "Ask" in d["headline"]) and "nothing extra" not in d["headline"] and "save" not in d["headline"]
      and "more problems below" in d["headline"] and "costOfDoingNothing" not in d and "recommendedSaves" not in d
      and "50%" in d.get("estimateNote", "") and "synthetic" in d.get("estimateNote", ""), d.get("headline"))
check("the first card is the decision the headline names", (d.get("open") or [{}])[0].get("kind") == "shortage", [c["kind"] for c in d.get("open", [])])
check("a choice SCO could not carry out is reported, not hidden (lastFailure field)", "lastFailure" in d and (d["lastFailure"] in ("", None) or "message" in d["lastFailure"]), d.get("lastFailure"))
for _ in range(40):
    if not d.get("pending"):
        break
    time.sleep(5)
    code, d = call(A + "/decisions")
check("SCO's issue analysis fills in the options for every issue", not d.get("pending") and all(c["analysis"]["status"] == "ready" for c in d["open"]),
      [(c["uid"], c["analysis"]["status"]) for c in d["open"]])
by = {c["kind"]: c for c in d["open"]}
check("the damp-air issue says its zone readings are sample data",
      "synthetic" in by["zone"]["analysis"]["rootCause"], by["zone"]["analysis"]["rootCause"])
code, iss = call("/api/SC/scdata/v1/issues")
items = iss if isinstance(iss, list) else (iss.get("issues") or iss.get("items") or iss.get("data") or [])
sco_uids = {i.get("uid") for i in items}
check("the issues are SCO's own (visible in SCO's Issues API)", all(c["uid"] in sco_uids for c in d["open"]), [c["uid"] for c in d["open"]])
for c in d["open"]:
    opts = c["analysis"]["options"]
    rec = [o for o in opts if o["recommended"]]
    # A shortage with stock on the way: waiting loses nothing, it only ships later, so the recommended
    # option is no dearer than waiting and is the faster one; elsewhere it must be cheaper than doing nothing.
    no_dearer = rec and (rec[0]["costImpact"] <= opts[-1]["costImpact"] if c["kind"] == "shortage" and opts[-1]["costImpact"] == 0
                         else rec[0]["costImpact"] < opts[-1]["costImpact"])
    check(f"{c['kind']}: 2-3 options in dollars, one recommended, no dearer than doing nothing",
          2 <= len(opts) <= 3 and len(rec) == 1 and no_dearer and all("$" in o["description"] for o in opts), opts)
    if c["kind"] == "shortage" and opts[-1]["costImpact"] == 0:
        check("shortage: waiting is priced as a delay, not a loss", "ship 1 day later" in opts[-1]["description"] or "later than" in opts[-1]["description"], opts[-1])
zone = by["zone"]
check("the zone SCO analysis reports held-out logger error", "last 48h" in zone["analysis"].get("impact", "") and "MAE" in zone["analysis"].get("impact", ""), zone["analysis"].get("impact"))
code, r = call(A + "/decisions/" + zone["uid"], "POST", {})
check("a decision without an option is refused with 400", code == 400 and "error" in r, (code, r))
code, r = call(A + "/decisions/" + zone["uid"], "POST", {"option": "9"})
check("an option SCO did not offer is refused with 400", code == 400 and "error" in r, (code, r))
code, r = call(A + "/decisions/NO-SUCH-ISSUE", "POST", {"option": "1"})
check("an unknown issue gives 404", code == 404, (code, r))
def pick(issue, option, why):
    code, result = call(A + "/decisions/" + issue["uid"], "POST", {"option": option, "why": why})
    if code == 202:
        for _ in range(18):
            time.sleep(2)
            _, state = call(A + "/decisions")
            current = next((x for x in state.get("open", []) if x["uid"] == issue["uid"]), {})
            if current.get("workflow", {}).get("status") == "error":
                return code, current["workflow"]
            receipt = next((x for x in state.get("done", []) if x["issue"] == issue["uid"]), None)
            if receipt:
                return code, receipt
        return code, result
    return code, result

def undo(issue):
    return call(A + "/decisions/" + issue["uid"] + "/undo", "POST", {"why": "Verify exact restoration"})

def find_ready(uid):
    result = {}
    for _ in range(45):
        _, st = call(A + "/decisions")
        result = next((x for x in st["open"] if x["uid"] == uid), {})
        if result.get("analysis", {}).get("status") == "ready" and result.get("workflow", {}).get("status") == "waiting":
            return result
        time.sleep(3)
    return result

code, before = call(A + "/zones")
code, fixed_before = call(A + "/zones?outdoorPeak=95")

# Read native lot IDs/locations separately from the app's modeled zone shares.
move_products = sorted({m["productId"] for m in before["moves"]})
def move_readback():
    facts = {}
    for product in move_products:
        status, data = call(A + "/lots/next/" + urllib.parse.quote(product, safe=""))
        assert status == 200, (product, status)
        lots = {row["inventoryId"]: (row["location"], row["quantity"])
                for row in data["shippable"] + data["skipped"]}
        facts[product] = (lots, data["pickZones"])
    return facts

move_before = move_readback()
check("the zone issue is waiting in native SCO Workflow", zone["workflow"]["status"] == "waiting", zone["workflow"])
if os.environ.get("BASKETGUARD_TEST_REQUIRED_WORKFLOW") == "1":
    from test_required_workflow import required_workflow_suite
    required_workflow_suite(BASE, A, call, check, zone)
code, r = pick(zone, "1", "Mezzanine C has room")
check("Sam's pick completes native SCO Workflow and records stock changes", code == 202 and r.get("path") == "workflow" and len(r.get("changes", [])) > 0, (code, str(r)[:350]))
code, after = call(A + "/zones")
move_after = move_readback()
check("the zone receipt says the allocation is modeled and physical movement is not confirmed",
      "modeled dry-zone allocation" in r.get("summary", "") and "Physical movement not confirmed" in r.get("summary", ""), r.get("summary"))
check("the approved zone allocation changes, but native lot IDs, site locations and quantities do not",
      bool(move_before) and any(lots for lots, _ in move_before.values())
      and all(move_before[p][0] == move_after[p][0] for p in move_products)
      and any(move_before[p][1] != move_after[p][1] for p in move_products))
check("the zone plan sees the updated allocation", after["valueAtRisk"] < before["valueAtRisk"] and not after["moves"],
      (before["valueAtRisk"], after["valueAtRisk"]))
code, r = call(A + "/decisions/" + zone["uid"], "POST", {"option": "1"})
check("the same issue cannot be decided twice", code == 409, (code, r))
code, iss = call("/api/SC/scdata/v1/issues")
items = iss if isinstance(iss, list) else (iss.get("issues") or iss.get("items") or iss.get("data") or [])
closed = next((i for i in items if i.get("uid") == zone["uid"]), {})
check("SCO keeps who decided and why", closed.get("status") == "closed" and closed.get("resolutionUser") and "Mezzanine C has room" in (closed.get("resolutionNote") or ""),
      {k: closed.get(k) for k in ("status", "resolutionUser", "resolutionNote")})
code, p = call(A + "/humidity/poll?source=file", "POST", {})
check("the same damp spell does not open a second issue after the decision", code == 200 and not p.get("issue") and
      ("already decided" in p.get("action", "") or "no zone goes above" in p.get("action", "")), p)
exp = by["expiry"]
code, r = pick(exp, "1", "Outlet store takes them on Tuesday")
check("spoiling stock: the workflow logs changed lot statuses", code == 202 and any(x["field"] == "status" for x in r.get("changes", [])), (code, str(r)[:300]))
code, m = call(A + "/monday")
states = Counter(e["state"] for e in m["expiringLots"])
check("the Monday plan shows the lots as pulled and sent to local sales", states["pulled"] > 0 and states["sent to local sales"] > 0, states)
# A planning rewind changes shelf-life eligibility, not the recorded SCO disposition.
disposed = [next((x for x in m["expiringLots"] if x["state"] == state), None)
            for state in ("pulled", "sent to local sales")]
disposed = [t for t in disposed if t]
rewind = (min(datetime.date.fromisoformat(t["expirationDate"][:10]) for t in disposed) - datetime.timedelta(days=22)).isoformat() if disposed else "2026-10-01"
def lots_for(item, date=None):
    return call(A + "/lots/next/" + urllib.parse.quote(item, safe="") + ("?asOf=" + date if date else ""))[1]

status, _ = call(A + "/asof", "PUT", {"asOf": rewind})
live_lots = {t["lot"]: lots_for(t["item"]) for t in disposed}
for removed in disposed:
    result = live_lots[removed["lot"]]
    match = next((row for row in result["skipped"] if (row["lot"] or row["inventoryId"]) == removed["lot"]), {})
    check("rewind does not make the disposed " + removed["state"] + " lot pickable or change its quantity",
          status == 200 and match.get("quantity") == removed["quantity"] and match.get("daysToExpiry", 0) >= 22
          and "Already " in match.get("reason", "") and not any((row["lot"] or row["inventoryId"]) == removed["lot"] for row in result["shippable"]), match)
check("normal stock stays eligible across the rewind", lots_for("PART003")["summary"]["shippableUnits"] > 0)
status, _ = call(A + "/asof", "PUT", {"asOf": "2026-12-14"})
check("return to the contest shift without resetting warehouse decisions", status == 200)

code, d = call(A + "/decisions")
check("done today lists both decisions with who and the dollars protected",
      len(d["done"]) == 2 and all(x["decidedBy"] and x["valueProtected"] > 0 for x in d["done"]) and "zone" not in {c["kind"] for c in d["open"]}, d.get("done"))
code, restored = undo(zone)
check("undo restores zone allocations and opens a linked new issue", code == 200 and restored.get("undone") and restored.get("reopenedIssue") != zone["uid"], restored)
code, z = call(A + "/zones?outdoorPeak=95")
check("undo restores the exact dry-zone plan", z["moves"] == fixed_before["moves"] and z["zones"] == fixed_before["zones"])
check("undo restores the modeled zone shares without changing native lot locations or quantities",
      move_readback() == move_before)
if restored.get("reopenedIssue"):
    rz = find_ready(restored["reopenedIssue"])
    check("the replacement issue gets fresh SCO options", rz.get("workflow", {}).get("status") == "waiting", rz.get("analysis"))
    code, r = pick(rz, "1", "Second decision after undo")
    check("the newly analysed issue can be decided", code == 202 and r.get("path") == "workflow", (code, str(r)[:300]))
code, r = undo(zone)
check("a second undo cannot undo the replacement issue", code == 409, (code, r))
code, r = undo(exp)
code2, m = call(A + "/monday")
restored_states = Counter(e["state"] for e in m["expiringLots"])
check("undo restores previous lot states", code == 200 and code2 == 200 and not restored_states["pulled"] and not restored_states["sent to local sales"], restored_states)
for removed in disposed:
    restored_lots = lots_for(removed["item"], rewind)["shippable"]
    check("native Undo returns the " + removed["state"] + " lot to eligibility on the exact same rewound date",
          any((row["lot"] or row["inventoryId"]) == removed["lot"] and row["quantity"] == removed["quantity"] and row["daysToExpiry"] >= 22
              for row in restored_lots), restored_lots[:2])
if os.environ.get("CI") == "true" and r.get("reopenedIssue"):
    import subprocess
    inbox = find_ready(r["reopenedIssue"])
    uid = inbox.get("uid", "")
    check("the restored expiry issue opens a native Inbox task", bool(re.fullmatch(r"[A-Za-z0-9-]+", uid)), inbox)
    if re.fullmatch(r"[A-Za-z0-9-]+", uid):
        option = inbox["analysis"]["options"][-1]["number"]
        check("SCO supplied a numeric option for Inbox", str(option).isdigit(), option)
        if str(option).isdigit():
            setup = [
                f'set uid="{uid}"',
                'set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT ID FROM SC_Data.Issue WHERE uid=?",uid)',
                'set actor="_SYSTEM",sc=0 if rs.%Next() set i=##class(SC.Data.Issue).%OpenId(rs.ID),a=##class(BasketGuard.Decisions).LatestAnalysis(i),task=##class(EnsLib.Workflow.TaskResponse).%OpenId(a.workflowId) if $isobject(task) set sc=1',
                'set item="" if sc set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT TOP 1 ID FROM EnsLib_Workflow.Worklist WHERE Task=? AND UserName=?",task.%Id(),actor) if rs.%Next() set item=rs.ID',
                'write !,"INBOX ITEM:",item,! if item="" set sc=0',
                'if sc set sc=##class(EnsLib.Workflow.Engine).%TakeOwnershipForTask(item,actor,.msg)',
                'write !,"INBOX CLAIM:",sc,!',
                'if sc do task.%Reload() do task.%FormValues.SetAt("Leave these lots in place for this fixture","Reason") set sc=task.%Save()',
                f'if sc set sc=##class(EnsLib.Workflow.Engine).%ProcessAction("{option}",item,actor,.msg)',
                'write !,"INBOX COMPLETE:",sc,! if $data(msg) write "INBOX MESSAGE:",msg,!',
                'halt',
            ]
            shell = subprocess.run(["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"],
                                   input="\n".join(setup) + "\n", text=True, capture_output=True, timeout=30)
            check("Inbox completes the actual native task", shell.returncode == 0 and "INBOX COMPLETE:1" in shell.stdout, shell.stdout[-800:])
            receipt = {}
            for _ in range(15):
                _, current = call(A + "/decisions")
                receipt = next((x for x in current.get("done", []) if x["issue"] == uid), {})
                if receipt:
                    break
                time.sleep(2)
            check("native Inbox records the planner and reason", receipt.get("path") == "workflow" and receipt.get("decidedBy", "").lower() == "_system" and
                  "Leave these lots" in receipt.get("why", ""), receipt)
shortage = by["shortage"]
expedite = next((o for o in shortage["analysis"]["options"] if o["name"].startswith(("Plan a faster", "Chase"))), {})
check("SCO offers to bring an existing receipt forward", bool(expedite), shortage["analysis"])
query = A + f"/shortages/whatif?part={short['part']}&units=20"
if expedite and expedite["name"].startswith("Chase"):
    # A late truck: chasing records CrunchCo's requested arrival only; nothing is planned until the supplier confirms.
    _, before_supply = call(query)
    def native_truck(shipment):
        return call(A + "/sco/supplyshipments/" + urllib.parse.quote(shipment, safe=""))

    # Read the candidate native rows before the decision tells us which truck was changed.
    candidate_shipments = {row["shipment"] for row in before_supply.get("baselineInbound", []) if row.get("shipment")}
    before_rows = {shipment: native_truck(shipment) for shipment in sorted(candidate_shipments)}
    code, rec = pick(shortage, expedite["number"], "Truck is 55 km away; chase it before buying")
    changes = rec.get("changes", [])
    check("chase records only the requested arrival on the truck, no estimate change, no dispatch, no purchase",
          code == 202 and len(changes) == 1 and changes[0]["table"] == "SC_Data.SupplyShipment" and changes[0]["field"] == "requestedTimeOfArrival"
          and changes[0]["new"].startswith("2026-12-14"), (code, changes))
    # The journal's "id" is an internal SQL row ID, not the native REST business UID.
    # Identify the single changed native row from the pre/post observations, then read it again after Undo.
    requested = "requestedTimeOfArrival"
    unchanged_fields = ("estimatedTimeOfArrival", "actualTimeOfArrival", "status")
    after_rows = {uid: native_truck(uid) for uid in before_rows}

    def valid_read(uid, response):
        status, row = response
        return status == 200 and isinstance(row, dict) and row.get("uid") == uid

    all_reads_ok = bool(before_rows) and all(
        valid_read(uid, before_rows[uid]) and valid_read(uid, after_rows[uid]) for uid in before_rows
    )
    changed_uids = [uid for uid in before_rows
                    if valid_read(uid, before_rows[uid]) and valid_read(uid, after_rows[uid])
                    and before_rows[uid][1].get(requested) != after_rows[uid][1].get(requested)]
    shipment = changed_uids[0] if len(changed_uids) == 1 else ""
    native_before = before_rows[shipment][1] if shipment else {}
    native_after = after_rows[shipment][1] if shipment else {}

    def day(value):
        return str(value)[:10] if value else None

    native_chase_ok = (all_reads_ok and bool(shipment) and len(changes) == 1
                       and day(native_before.get(requested)) == day(changes[0].get("old"))
                       and day(native_after.get(requested)) == day(changes[0].get("new")) == "2026-12-14"
                       and all(native_before.get(k) == native_after.get(k) for k in unchanged_fields))
    check("native SCO readback confirms the requested date changed, not the estimate or receipt status", native_chase_ok,
          {"beforeHTTP": [x[0] for x in before_rows.values()], "afterHTTP": [x[0] for x in after_rows.values()],
           "nativeChanges": len(changed_uids), "nativeDays": [day(x.get(requested)) for x in (native_before, native_after)],
           "journalDays": [[day(x.get("old")), day(x.get("new"))] for x in changes]})
    check("chase says it waits for the supplier to confirm", "until the supplier confirms" in rec.get("summary", "") and not rec.get("documents"), rec.get("summary"))
    _, after_supply = call(query)
    check("chase changes no planned arrival until the supplier confirms", after_supply.get("baselineInbound") == before_supply.get("baselineInbound"), after_supply.get("baselineInbound"))
    code, d = call(A + "/decisions")
    check("no second shortage issue opens for the chased part", code == 200 and "shortage" not in {c["kind"] for c in d["open"]}, [c["kind"] for c in d["open"]])
    status, restored = undo(shortage)
    _, restored_supply = call(query)
    check("undo removes the requested arrival", status == 200 and restored.get("undone") and restored_supply.get("baselineInbound") == before_supply.get("baselineInbound"), (status, restored))
    status_undone, native_undone = native_truck(shipment) if shipment else (0, {})
    native_undo_ok = (bool(shipment) and valid_read(shipment, (status_undone, native_undone))
                      and all(native_before.get(k) == native_undone.get(k) for k in (requested,) + unchanged_fields))
    check("native SCO readback confirms Undo restored the original requested date", native_undo_ok,
          (status_undone, day(native_before.get(requested)), day(native_undone.get(requested)) if isinstance(native_undone, dict) else None))
    if native_chase_ok and native_undo_ok and rec.get("path") == "workflow" and restored.get("undone"):
        # Small allowlist: no raw response, comments, credentials, locations, or generated issue IDs.
        print("BASKETGUARD_JUDGE_RECEIPT " + json.dumps({
            "shipment": shipment,
            "requested": [row.get(requested) for row in (native_before, native_after, native_undone)],
            "estimated": [row.get("estimatedTimeOfArrival") for row in (native_before, native_after, native_undone)],
        }, separators=(",", ":")))
    if restored.get("reopenedIssue"):
        shortage = find_ready(restored["reopenedIssue"])
    # The pinned CI runs this test inside the authenticated local SCO container.
    # Standalone callers do not enable the opt-in operator feature on an external install.
    if shipment and Path("/usr/irissys/bin/iris").is_file() and restored.get("reopenedIssue"):
        import subprocess
        def iris_reply(command):
            result = subprocess.run(["/usr/irissys/bin/iris", "session", "IRIS", "-U", "SC"], input=command + '\nwrite !,"REPLY FIXTURE OK",!\nhalt\n', text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30, check=True)
            assert "REPLY FIXTURE OK" in result.stdout and "<" not in result.stdout, result.stdout[-1000:]
            return result.stdout
        origin = urllib.parse.urlsplit(BASE)
        origin = origin.scheme + "://" + origin.netloc
        browser = {"Origin": origin, "Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin"}
        spec_reply = "/supplier-response/"
        base_path = A + "/decisions"
        refusal = {"shipment": shipment, "etaUTC": "", "reference": "Disposable operator reply"}
        # The app must remain closed before the installer/admin opts in.
        check("supplier browser reply is disabled by default",
              call(base_path + "/" + shortage["uid"] + spec_reply + "refused", "POST", refusal,
                   extra_headers={**browser, "X-BasketGuard-Reply": "0"*32})[0] == 403)
        iris_reply('set ^BasketGuard("supplierResponsesEnabled")=1')
        try:
            for outcome in ("confirmed", "refused"):
                old = native_truck(shipment)[1]
                expedite = next(o for o in shortage["analysis"]["options"] if o["name"].startswith("Chase"))
                status, chased = pick(shortage, expedite["number"], "Test exact received supplier reply")
                assert status == 202 and chased["issue"] == shortage["uid"], (status, chased)
                uid = chased["issue"]
                path = base_path + "/" + uid + spec_reply + outcome
                same_headers = {"Sec-Fetch-Site": "same-origin"}
                _, private = call(base_path, extra_headers=same_headers)
                _, external = call(base_path, extra_headers={"Sec-Fetch-Site": "cross-site", "Origin": "http://other.invalid"})
                receipt = lambda state: next(x for x in state["done"] if x["issue"] == uid)["truckResponse"]
                view = receipt(private)
                assert re.fullmatch(r"[a-f0-9]{32}", view.get("localReplyKey","")) and view["shipment"] == shipment, view
                check("cross-origin reads never receive the privileged reply key", "localReplyKey" not in receipt(external))
                headers = {**browser, "X-BasketGuard-Reply": view["localReplyKey"]}
                payload = {**refusal, "etaUTC": "2026-12-14T14:00:00Z" if outcome == "confirmed" else ""}
                after_request = native_truck(shipment)[1]
                if outcome == "confirmed":
                    iris_reply('set ^BasketGuard("demo")=1')
                    try:
                        check("the public demo cannot record an actual reply even with operator credentials",
                              call(path, "POST", payload, extra_headers=headers)[0] == 403)
                    finally:
                        iris_reply('kill ^BasketGuard("demo")')
                check("unauthenticated requests cannot submit a supplier reply", call(path, "POST", payload, extra_headers=headers, auth=None)[0] in (401,403))
                check("cross-origin, missing Fetch Metadata and missing key writes are denied",
                      all(call(path, "POST", payload, extra_headers=h)[0] == 403 for h in (
                          {**headers, "Origin": "http://other.invalid"},
                          {**headers, "Sec-Fetch-Site": "same-site"},
                          {k: v for k,v in headers.items() if k != "Sec-Fetch-Mode"},
                          browser, {**headers, "Origin": "null"})))
                check("form payloads and a different truck cannot write",
                      call(path, "POST", payload, extra_headers={**headers, "Content-Type": "text/plain"})[0] == 400
                      and call(path, "POST", {**payload, "shipment": ""}, extra_headers=headers)[0] == 400
                      and call(path, "POST", {**payload, "shipment": "different-truck"}, extra_headers=headers)[0] == 409
                      and call(path, "POST", payload, extra_headers={**headers, "X-BasketGuard-Reply":"0"*32})[0] == 409
                      and native_truck(shipment)[1] == after_request)
                if outcome == "confirmed":
                    check("invalid reported UTC arrival cannot write",
                          call(path, "POST", {**payload, "etaUTC": "2026-12-14T25:00:00Z"}, extra_headers=headers)[0] == 409)
                else:
                    check("refusal cannot carry an ETA",
                          call(path, "POST", {**payload, "etaUTC": "2026-12-14T14:00:00Z"}, extra_headers=headers)[0] == 409)
                status, recorded = call(path, "POST", payload, extra_headers=headers)
                new = native_truck(shipment)[1]
                estimated = "estimatedTimeOfArrival"
                other = (requested, "committedTimeOfArrival", "actualTimeOfArrival", "status", "notifyCarrier")
                check("real reported reply changes only the native estimate, and refusal changes nothing",
                      status == 200 and recorded["outcome"] == outcome and not recorded["sample"] and recorded["shipment"] == shipment
                      and recorded["noContactFromApp"] and all(new.get(k) == after_request.get(k) for k in other)
                      and (new.get(estimated) == payload["etaUTC"] if outcome == "confirmed" else new.get(estimated) == after_request.get(estimated)),
                      (status, recorded, new.get(estimated)))
                check("a duplicate browser reply cannot change the native record again",
                      call(path, "POST", payload, extra_headers=headers)[0] == 409 and native_truck(shipment)[1] == new)
                status, again = undo(shortage)
                reread = native_truck(shipment)[1]
                check("Undo restores both original requested time and estimate for the exact truck",
                      status == 200 and again["undone"] and all(reread.get(k) == old.get(k) for k in other + (estimated,)))
                shortage = find_ready(again["reopenedIssue"])
        finally:
            iris_reply('kill ^BasketGuard("supplierResponsesEnabled")')
elif expedite:
    _, before_supply = call(query)
    code, rec = pick(shortage, expedite["number"], "Bring this receipt forward for holiday orders")
    changes = rec.get("changes", [])
    inbound_edits = [c for c in changes if c["table"] in ("SC_Data.SupplyShipment", "SC_Data.PurchaseOrderLine")]
    check("expedite writes exactly one native forecast date, no purchase",
          code == 202 and len(inbound_edits) == 1 and inbound_edits[0]["field"] in ("estimatedTimeOfArrival", "requestedDeliveryDate")
          and not any(c["table"] == "SC_Data.PurchaseOrder" for c in changes), (code, changes))
    dispatches = [c["new"] for c in changes if c["table"] == "SC_Data.SalesShipment" and c["field"] == "uid"]
    shipped = [c["new"] for c in changes if c["table"] == "SC_Data.SalesShipmentLine" and c["field"] == "quantityShipped"]
    check("expedite creates linked planned ship-today rows without recording any actual shipped units",
          bool(dispatches) and bool(shipped) and all(float(x) == 0 for x in shipped), (dispatches, shipped))
    # The judge-facing receipt must use real native Planned headers and their linked store orders.
    planned_headers = {c["id"]: c["new"] for c in changes if c["table"] == "SC_Data.SalesShipment"
                       and c["field"] == "uid" and c["old"] is None}
    planned_status = {c["id"] for c in changes if c["table"] == "SC_Data.SalesShipment"
                      and c["field"] == "status" and c["old"] is None and c["new"] == "Planned"}
    linked_lines = {}
    for c in changes:
        if c["table"] == "SC_Data.SalesShipmentLine" and c["old"] is None:
            linked_lines.setdefault(c["id"], {})[c["field"]] = c["new"]
    check("journal exposes the real store order on every planned SCO dispatch",
          bool(planned_headers) and bool(linked_lines)
          and set(planned_headers) == planned_status
          and all(line.get("salesOrderId") for line in linked_lines.values())
          and {line.get("salesShipmentId") for line in linked_lines.values()} == set(planned_headers.values()),
          (planned_headers, planned_status, linked_lines))
    docs = rec.get("documents", [])
    doc_urls = [A + "/decisions/" + shortage["uid"] + "/documents/" + d["id"] for d in docs if d["type"] == "856"]
    check("each planned dispatch has exactly one unsent document", len(doc_urls) == len(dispatches) and bool(doc_urls), docs)
    references = []
    for url in doc_urls:
        status, doc = call(url)
        check("downloaded 856-style draft records planned quantities, never actual shipment",
              status == 200 and doc.get("status") == "not sent, demo" and doc.get("style") == "856"
              and bool(doc.get("lines")) and all(float(line["plannedQuantity"]) > 0 for line in doc["lines"]), (status, doc))
        if status == 200:
            references.append(doc.get("shipment"))
        xmlstatus, xml = call(url + "?format=ubl")
        xml = xml_doc(xml)
        check("UBL store draft links native ship record without asserting dispatch",
              xmlstatus == 200 and xml.findtext("a:Shipment/b:ID", namespaces=UBL_NS) == doc.get("shipment")
              and xml.findtext("a:DespatchLine/a:OrderLineReference/a:OrderReference/b:ID", namespaces=UBL_NS) == doc.get("order")
              and xml.find(".//b:DeliveredQuantity", UBL_NS) is None and xml.find(".//b:ActualDespatchDate", UBL_NS) is None,
              (xmlstatus, xml.tag))
    check("856 draft references match the exact native dispatches", set(references) == set(dispatches), references)
    for shipment in dispatches:
        response, plan = call("/api/SC/scdata/v1/salesshipments/" + shipment)
        check("SCO reads the draft as Planned, not shipped", response == 200 and plan.get("status") == "Planned"
              and not plan.get("actualShipDate") and not plan.get("notifyCarrier"), (response, plan))
    _, after_supply = call(query)
    def key(row):
        return row.get("shipment"), row.get("purchaseOrder"), row.get("purchaseOrderLine")
    previous = {key(row): row for row in before_supply.get("baselineInbound", [])}
    improved = [row for row in after_supply.get("baselineInbound", []) if key(row) in previous and
                row["units"] == previous[key(row)]["units"] and row["arrives"] < previous[key(row)]["arrives"]]
    check("the same receipt and quantity now arrive earlier in what-if", len(improved) == 1, improved)
    status, restored = undo(shortage)
    _, restored_supply = call(query)
    check("undo restores the exact earlier forecast date", status == 200 and restored.get("undone") and restored_supply.get("baselineInbound") == before_supply.get("baselineInbound"), (status, restored))
    for url in doc_urls:
        missing, _ = call(url)
        check("undo cancels each JSON and UBL dispatch draft", missing == 404 and call(url + "?format=ubl")[0] == 404, (url, missing))
    check("undo receipt marks the same documents cancelled",
          len(restored.get("documents", [])) == len(doc_urls) and all(d.get("status") == "cancelled by undo"
          for d in restored.get("documents", [])), restored)
    for shipment in dispatches:
        missing, _ = call("/api/SC/scdata/v1/salesshipments/" + shipment)
        check("undo removes each complete planned outbound dispatch", missing == 404, (shipment, missing))
    if restored.get("reopenedIssue"):
        shortage = find_ready(restored["reopenedIssue"])
buy = next((o for o in shortage.get("analysis", {}).get("options", []) if o["name"].startswith("Buy ")), {})
check("SCO offers an unsent purchase for the short part", bool(buy), shortage.get("analysis"))
if buy:
    if shortage["title"].startswith("Candy Canes (12 ct)") or "lead time is not on file" in buy["description"]:
        check("unknown alternative supplier lead time stays JSON null on the native SCO decision",
              "timeImpact" in buy and buy["timeImpact"] is None and buy["deadlineFeasibility"] == "unverified"
              and "Confirm the ETA" in buy["description"] and "planning only" in buy["description"], buy)
    code, rec = pick(shortage, buy["number"], "Test the internal purchase plan")
    changes = rec.get("changes", [])
    ids = [x["new"] for x in changes if x["table"] == "SC_Data.PurchaseOrder" and x["field"] == "uid"]
    check("buy writes SCO order header and line through the workflow", code == 202 and len(ids) == 1 and any(x["table"] == "SC_Data.PurchaseOrderLine" and x["field"] == "quantity" and float(x["new"]) > 0 for x in changes), (code, changes))
    if ids:
        status, po = call("/api/SC/scdata/v1/purchaseorders/" + ids[0])
        check("SCO itself reads the new open, unsent PO", status == 200 and po.get("orderStatus") == "Open", (status, po))
        _, supply = call(query)
        added = [row for row in supply.get("baselineInbound", []) if row.get("purchaseOrder") == ids[0]]
        check("the new order contributes exactly its line quantity and date to what-if",
              len(added) == 1 and added[0]["units"] == short["unitsShort"] and added[0]["arrives"] == po.get("requestedDeliveryDate", "")[:10], added)
        docs = [d for d in rec.get("documents", []) if d.get("type") == "850"]
        check("buy stores one unsent 850-style draft", len(docs) == 1, docs)
        if docs:
            url = A + "/decisions/" + shortage["uid"] + "/documents/" + docs[0]["id"]
            docstatus, doc = call(url)
            check("850 download matches the native PO and its ordered quantity",
                  docstatus == 200 and doc.get("purchaseOrder") == ids[0] and doc.get("status") == "not sent, demo"
                  and float(doc["lines"][0]["quantity"]) == short["unitsShort"], (docstatus, doc))
            xmlstatus, xml = call(url + "?format=ubl")
            xml = xml_doc(xml)
            check("UBL purchase draft matches native PO and its quantity, and is explicitly unsent",
                  xmlstatus == 200 and xml.findtext("b:ID", namespaces=UBL_NS) == ids[0]
                  and Decimal(xml.findtext("a:OrderLine/a:LineItem/b:Quantity", default="-1", namespaces=UBL_NS)) == Decimal(str(short["unitsShort"]))
                  and "not sent" in (xml.findtext("b:Note", namespaces=UBL_NS) or ""), (xmlstatus, xml.tag))
        status, back = undo(shortage)
        if docs:
            docstatus, _ = call(url)
            check("undo cancels both purchase draft formats", docstatus == 404 and call(url + "?format=ubl")[0] == 404, docstatus)
        missing, _ = call("/api/SC/scdata/v1/purchaseorders/" + ids[0])
        _, supply = call(query)
        check("undo removes the generated order and its inbound supply", status == 200 and back.get("undone") and
              missing == 404 and not any(row.get("purchaseOrder") == ids[0] for row in supply.get("baselineInbound", [])), (status, missing, back))
code, t = call(A + "/selftest")
check("check everything passes", code == 200 and t.get("allPassed"), [c for c in t.get("checks", []) if not c["pass"]] if isinstance(t, dict) else t)
code, r = call(A + "/demo/reset", "POST", {})
check("demo reset", code == 200 and isinstance(r, dict) and r.get("reset"), (code, str(r)[:300]))
call(A + "/humidity/poll?source=file", "POST", {})   # the same weather hours as before the decisions
code, z = call(A + "/zones?outdoorPeak=95")
check("reset puts the stock back in the damp zones", z["moves"] and abs(z["valueAtRisk"] - fixed_before["valueAtRisk"]) < 1, (z.get("headline"), fixed_before.get("headline")))
code, d = call(A + "/decisions")
check("reset forgets the decisions", code == 200 and not d["done"], d.get("done"))

# Follow-up check: a decision promises an outcome for the next shift; when it does not hold,
# SCO raises a follow-up issue through the same issue KPI, with fresh options.
code, d = call(A + "/decisions")
zone2 = next((c for c in d["open"] if c["kind"] == "zone"), None)
zone2 = find_ready(zone2["uid"]) if zone2 else {}
worst = next((o for o in zone2.get("analysis", {}).get("options", []) if "worst" in o["name"]), None)
check("the zone issue offers moving only the worst items", worst is not None, zone2.get("analysis"))
if worst:
    code, r = pick(zone2, worst["number"], "Only the worst ones today")
    ck = r.get("check") or {}
    check("the decision saves what it promises for the next shift (SCO custom object BGExpectation)",
          ck.get("state") == "waiting" and ck.get("dueAsOf", "").startswith("2026-12-15") and "humidity limit" in ck.get("promise", ""), ck)
    code, recs = call(A + "/sco/bgexpectations")
    check("the promise is an SCO record, read back through SCO's Data API", code == 200 and any(x.get("uid") == ck.get("uid") for x in recs), recs)
    check("moving the plan date to the next shift is accepted", call(A + "/asof", "PUT", {"asOf": "2026-12-15"})[0] == 200)
    code, d = call(A + "/decisions")
    ck = next((x.get("check") or {} for x in d["done"] if x["issue"] == zone2["uid"]), {})
    check("at the next shift the check finds the items left behind still above their limit",
          ck.get("state") == "broken" and "still above" in ck.get("detail", "") and ck.get("followUpIssue"), ck)
    fu = next((c for c in d["open"] if c["uid"] == ck.get("followUpIssue")), {})
    check("SCO raises the follow-up issue through the damp-air issue KPI, and the card says why",
          fu.get("kind") == "zone" and fu.get("raisedBy") == "BG_DampAirIssue" and "still above" in (fu.get("followUp") or ""), {k: fu.get(k) for k in ("uid", "raisedBy", "followUp")})
    code, d2 = call(A + "/decisions")
    check("the check runs once: a second read raises no second follow-up", sum(1 for c in d2["open"] if c["kind"] == "zone") == 1, [c["uid"] for c in d2["open"]])
code, r = call(A + "/demo/reset", "POST", {})
code2, recs = call(A + "/sco/bgexpectations")
check("reset removes the saved checks and returns to Monday", code == 200 and r.get("asOf", "").startswith("2026-12-14") and recs == [], (r.get("asOf"), recs))
call(A + "/humidity/poll?source=file", "POST", {})

code, local = call(A + "/demo/state")
check("a local install does not advertise or enable automatic reset", code == 200 and local.get("shared") is False, local)

# The shortened interval is private to a disposable CI container: no production endpoint can set it.
from urllib.parse import urlparse
if os.environ.get("CI") == "true" and urlparse(BASE).hostname in ("localhost", "127.0.0.1"):
    import subprocess

    def iris_demo(script):
        shell = subprocess.run(["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"],
                               input=script + '\nwrite !,"DEMO FIXTURE READY",!\nhalt\n', text=True,
                               capture_output=True, timeout=30)
        if shell.returncode or "DEMO FIXTURE READY" not in shell.stdout or "<" in shell.stdout:
            raise AssertionError("Could not set demo test fixture: " + shell.stdout[-900:])

    from http.cookiejar import CookieJar
    jar_a, jar_b = CookieJar(), CookieJar()
    visitor_a = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar_a))
    visitor_b = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar_b))

    def set_day(value, visitor=None):
        return call(A + "/asof", "PUT", {"asOf": value}, opener=visitor)

    try:
        # A stale cloud timestamp and lease must have no effect on a local install.
        check("fixture can set another planning date", set_day("2026-12-18")[0] == 200)
        iris_demo('set ^BasketGuard("demoIdleSeconds")=120,^BasketGuard("demoChanged")=$listbuild(##class(BasketGuard.Demo).Now()-200,"demo visitor","date"),^BasketGuard("demoLease")=$listbuild("stale",1)')
        page, local_html = call(A + "/dashboard")
        check("local install never shows the public contest sample or demo links",
              'id="briefSnapshot"' not in local_html and "SCO decision and Undo test evidence" not in local_html)
        _, kept = call(A + "/asof")
        check("local page and write ignore expired cloud metadata",
              page == 200 and kept["asOf"].startswith("2026-12-18") and set_day("2026-12-14")[0] == 200, kept)

        iris_demo('set ^BasketGuard("demo")=1,^BasketGuard("demoAllowHttpCookie")=1 kill ^BasketGuard("demoLease"),^BasketGuard("demoChanged"),^BasketGuard("demoResetAt")')
        page_a, _ = call(A + "/dashboard", opener=visitor_a)
        page_b, _ = call(A + "/dashboard", opener=visitor_b)
        check("two clean visitors get separate opaque demo cookies", page_a == page_b == 200 and
              len(list(jar_a)) == len(list(jar_b)) == 1 and next(iter(jar_a)).value != next(iter(jar_b)).value)
        denied, _ = set_day("2026-12-20")
        check("a write without a visitor cookie cannot reserve the warehouse", denied == 409, denied)
        check("invalid first action does not reserve the demo", set_day("nope", visitor_a)[0] == 400 and
              call(A + "/asof", opener=visitor_b)[0] == 200)
        code, _ = call(A + "/humidity/poll?source=file", "POST", {}, opener=visitor_a)
        _, wx = call(A + "/demo/state", opener=visitor_a)
        check("first actual weather change grants the fixed lease", code == 200 and wx.get("heldByYou") and
              wx.get("lastChange", {}).get("kind") == "weather", (code, wx))
        _, waiting = call(A + "/demo/state", opener=visitor_b)
        check("second visitor sees only time and read-only snapshot", waiting.get("blocked") and
              waiting.get("secondsRemaining", 0) > 0 and waiting.get("snapshotUrl") and "lastChange" not in waiting,
              waiting)
        check("holder can take another action", set_day("2026-12-20", visitor_a)[0] == 200)
        _, holder = call(A + "/demo/state", opener=visitor_a)
        _, kept = call(A + "/asof", opener=visitor_a)
        check("holder keeps the changed date without extending the lease", kept["asOf"].startswith("2026-12-20") and
              0 < holder.get("secondsRemaining", 0) <= wx["secondsRemaining"], (holder, kept))
        for route, method, payload in (("/asof", "GET", None), ("/decisions", "GET", None),
                                        ("/monday", "GET", None), ("/selftest", "GET", None),
                                        ("/decisions/some-uid/documents/PO-00000000000000000000000000000000", "GET", None),
                                        ("/asof", "PUT", {"asOf": "2026-12-19"}), ("/demo/reset", "POST", {}),
                                        ("/humidity/poll?source=file", "POST", {}),
                                        ("/decisions/some-uid", "POST", {"option": "1"}),
                                        ("/decisions/some-uid/undo", "POST", {})):
            code, denied = call(A + route, method, payload, opener=visitor_b)
            check(f"other visitor cannot access {method} {route}", code == 423 and denied.get("blocked") and
                  "open" not in denied and "done" not in denied and "asOf" not in denied, (code, denied))
        iris_demo('set ^BasketGuard("demoIdleSeconds")=2,$list(^BasketGuard("demoLease"),2)=##class(BasketGuard.Demo).Now()+2')
        time.sleep(3.1)
        _, overdue = call(A + "/demo/state", opener=visitor_b)
        check("after expiry polling still does not expose the old warehouse",
              overdue.get("secondsRemaining") == 0 and call(A + "/asof", opener=visitor_b)[0] == 423, overdue)
        page, _ = call(A + "/dashboard", opener=visitor_b)
        _, fresh = call(A + "/demo/state", opener=visitor_b)
        _, restored = call(A + "/asof", opener=visitor_b)
        check("next visitor gets the reset warehouse, not the former visitor's date",
              page == 200 and not fresh.get("blocked") and not fresh.get("used") and fresh.get("resetAt") and
              restored.get("asOf", "").startswith("2026-12-14"), (fresh, restored))
        check("second visitor can take over after reset", set_day("2026-12-19", visitor_b)[0] == 200 and
              call(A + "/asof", opener=visitor_a)[0] == 423)
    finally:
        iris_demo('kill ^BasketGuard("demo"),^BasketGuard("demoAllowHttpCookie"),^BasketGuard("demoLease"),^BasketGuard("demoRevision"),^BasketGuard("demoIdleSeconds"),^BasketGuard("demoChanged"),^BasketGuard("demoResetAt")')
        call(A + "/demo/reset", "POST", {})

    # SCO accepted a choice but its workflow callback never arrived: BasketGuard carries it out once.
    _, st = call(A + "/decisions")
    late = find_ready(next((x["uid"] for x in st.get("open", []) if x["kind"] == "shortage"), ""))
    if late.get("uid"):
        iris_demo('set uid="' + late["uid"] + '",^BasketGuard("workflowSubmit",uid)=$listbuild(' + str(late["analysis"]["analysisId"]) +
                  ',"1","ci","late callback",##class(BasketGuard.Demo).Now()-200) do ##class(BasketGuard.IssueApi).Update(uid,{"status":"workflow action triggered"})')
        call(A + "/decisions")
        _, st = call(A + "/decisions")
        receipt = next((x for x in st.get("done", []) if x["issue"] == late["uid"]), {})
        check("a choice SCO accepted but never called back is carried out once and says so",
              receipt.get("path") == "workflow" and receipt.get("lateCallback") and receipt.get("why") == "late callback" and
              all(x["uid"] != late["uid"] for x in st.get("open", [])), (receipt.get("path"), receipt.get("lateCallback"), [x["uid"] for x in st.get("open", [])]))
        code, back = undo(late)
        check("the late-callback choice can be undone", code == 200 and back.get("undone"), (code, str(back)[:300]))
    else:
        check("a shortage card was ready for the late-callback check", False, st.get("open"))
    call(A + "/demo/reset", "POST", {})

# Bundled UBL sample matches a single native SCO shipment; verify exact fields through
# a separate read API, not the mutation response, and verify instance reset also restores it.
notice = A + "/demo/inbound-notice"
def sample_shipment(row_id):
    _, rows = call(A + "/bi/supplier-shipments")
    return next(x for x in rows if str(x["ShipmentId"]) == str(row_id))
def same_shipment_except_eta(before, after):
    return all(before[k] == after[k] for k in before if k != "EstimatedArrival")
check("reset before inbound notice example", call(A + "/demo/reset", "POST")[0] == 200)
check("sample does not affect the default Monday scenario", call(notice, "POST")[0] == 409)
check("sample uses December 15", call(A + "/asof", "PUT", {"asOf": "2026-12-15"})[0] == 200)
check("sample rejects caller-supplied uploads", call(notice, "POST", {"xml": "<not-supported/>"})[0] == 400)
if "iris_demo" in globals():
    # CI-only writes exercise the native conflict guards. No public fault injection.
    target = "99571a54-2447-4517-bc51-04cd31d803c3"
    def set_sample_eta(ts):
        iris_demo('set r=##class(%SQL.Statement).%ExecDirect(,"UPDATE SC_Data.SupplyShipment SET estimatedTimeOfArrival = ? WHERE uid = ?", "'+ts+'","'+target+'")')
    def set_sample_part(part):
        iris_demo('set r=##class(%SQL.Statement).%ExecDirect(,"UPDATE SC_Data.SupplyShipmentLine SET productId = ? WHERE supplyShipmentId = ?", "'+part+'","'+target+'")')
    try:
        set_sample_eta("2026-12-16 09:00:00")
        check("sample refuses stale native ETA", call(notice, "POST")[0] == 409 and not call(notice)[1].get("active"))
    finally:
        set_sample_eta("2026-12-15 09:00:00")
    try:
        set_sample_part("PART005")
        check("sample refuses incorrect shipment line identity", call(notice, "POST")[0] == 409 and not call(notice)[1].get("active"))
    finally:
        set_sample_part("PART004")
code, sample = call(notice, "POST")
row_id = (sample.get("journal") or [{}])[0].get("id") if isinstance(sample, dict) else None
if row_id is None:
    raise AssertionError(f"Native ETA sample did not supply a journal row: {code} {sample}")
written_shipment = sample_shipment(row_id)
base_shipment = {**written_shipment, "EstimatedArrival": sample["journal"][0]["old"]["estimatedTimeOfArrival"]}
check("decoded UBL wrote native estimated arrival only", code == 200 and sample.get("active") is True and
      base_shipment["EstimatedArrival"].startswith("2026-12-15") and written_shipment["EstimatedArrival"].startswith("2026-12-22"), (code, sample))
check("independent allocator comparison identifies dates, not invented missed orders",
      code == 200 and sample.get("ordersReadyLater") == 74 and sample.get("newMissedShipDates") == 0 and
      all(x["readyBefore"] == "2026-12-15" and x["readyAfter"] == "2026-12-16" for x in sample.get("examples", [])), sample)
code, replay = call(notice, "POST")
check("sample replay is idempotent", code == 200 and replay.get("repeated") == 1 and replay.get("journal") == sample.get("journal"), replay)
def native_sample_restored():
    restored = sample_shipment(row_id)
    return restored["EstimatedArrival"].startswith("2026-12-15") and same_shipment_except_eta(restored, written_shipment)
if "iris_demo" in globals():
    try:
        set_sample_eta("2026-12-23 09:00:00")
        code, _ = call(notice + "/undo", "POST")
        check("stale Undo does not overwrite a later native ETA", code == 409 and
              sample_shipment(row_id)["EstimatedArrival"].startswith("2026-12-23") and call(notice)[1].get("active"))
    finally:
        set_sample_eta("2026-12-22 09:00:00")
code, undo = call(notice + "/undo", "POST")
check("sample Undo restores native ETA and clears active receipt",
      code == 200 and undo.get("restored") is True and native_sample_restored() and
      call(notice)[1].get("active") is False, undo)
check("undo replay does not change native ETA", call(notice + "/undo", "POST")[1].get("repeated") == 1 and native_sample_restored())
check("sample can be replayed after undo", call(notice, "POST")[0] == 200)
check("ordinary demo reset also restores sample ETA and inactive state",
      call(A + "/demo/reset", "POST")[0] == 200 and native_sample_restored() and call(notice)[1].get("active") is False)

# Public fixed starter: preview leaves SCO and the current scene untouched.
partner_sample = A + "/demo/partner-sample"
code, snapshot_before = call(A + "/asof")
code, before = call(A + "/bi/supplier-shipments")
initial_ids = {str(r["ShipmentId"]) for r in before}
code, proof = call(partner_sample + "/preview")
check("partner despatch preview is private-state read-only",
      code == 200 and proof.get("active") is False and proof.get("changed") == 27 and
      proof.get("missedBefore") == 134 and proof.get("missedAfter") == 127 and
      str(call(A + "/asof")[1]) == str(snapshot_before) and
      {str(r["ShipmentId"]) for r in call(A + "/bi/supplier-shipments")[1]} == initial_ids, proof)
code, _ = call(partner_sample + "/apply/" + proof.get("confirmation", "missing"), "POST", {"xml": "not accepted"})
check("public partner sample refuses arbitrary body", code == 400)
code, _ = call(partner_sample + "/apply/" + "0" * 64, "POST")
check("public partner sample refuses invalid preview proof without side effects",
      code == 409 and not call(partner_sample)[1].get("active"))
url = partner_sample + "/apply/" + proof.get("confirmation", "missing")
code, applied = call(url, "POST")
if not isinstance(applied, dict):
    applied = {"response": str(applied)[:150]}
def new_native_shipments():
    return [r for r in call(A + "/bi/supplier-shipments")[1] if str(r["ShipmentId"]) not in initial_ids]
created = new_native_shipments()
check("public sample creates a native shipment and recomputes exactly the preview",
      code == 200 and applied.get("active") is True and len(created) == 1 and
      created[0]["EstimatedArrival"].startswith("2026-12-14") and not created[0]["ActualArrival"] and
      applied.get("orders") == proof.get("orders") and not applied.get("audit"), applied)
check("public replay cannot create a second native shipment", call(url, "POST")[0] == 409 and len(new_native_shipments()) == 1)
code, undone = call(partner_sample + "/undo", "POST")
check("public Undo removes the native shipment", code == 200 and undone.get("restored") and not new_native_shipments())
check("public sample can preview again", call(partner_sample + "/preview")[0] == 200)
code, again = call(partner_sample + "/preview")
check("public sample can apply again after Undo", code == 200 and
      call(partner_sample + "/apply/" + again.get("confirmation", "missing"), "POST")[0] == 200)
check("Reset restores the public native sample and clears all page evidence",
      call(A + "/demo/reset", "POST")[0] == 200 and not new_native_shipments() and not call(partner_sample)[1].get("active"))

# Public "paste your own" despatch: same strict profile, checked against this warehouse.
own = A + "/demo/partner-despatch"
code, sample_doc = call(own + "/sample")
sample_xml = sample_doc.get("xml", "") if isinstance(sample_doc, dict) else ""
check("own despatch: sample text is served for editing", code == 200 and "<DespatchAdvice" in sample_xml)
mine = sample_xml.replace('unitCode="C62">60<', 'unitCode="C62">40<')
check("own despatch: edited copy differs from the sample", mine != sample_xml)
check("own despatch: empty body is refused", call(own + "/preview", "POST", {})[0] == 400)
check("own despatch: oversize document is refused", call(own + "/preview", "POST", {"xml": "<a>" + "x" * 13000 + "</a>"})[0] == 400)
check("own despatch: DOCTYPE is refused",
      call(own + "/preview", "POST", {"xml": '<?xml version="1.0"?><!DOCTYPE a [<!ENTITY e "x">]><a>&e;</a>'})[0] == 409)
check("own despatch: not well-formed XML is refused", call(own + "/preview", "POST", {"xml": "<DespatchAdvice>"})[0] == 409)
code, bad = call(own + "/preview", "POST", {"xml": mine.replace("CRUNCHCO-DEMO", "SOMEONE-ELSE")})
check("own despatch: another buyer is refused with a reason", code == 409 and "buyer" in str(bad.get("error", "")), bad)
code, mine_preview = call(own + "/preview", "POST", {"xml": mine})
check("own despatch: preview is read-only and uses the edited quantity",
      code == 200 and mine_preview.get("own") is True and mine_preview.get("quantity") == 40 and
      mine_preview.get("active") is False and not new_native_shipments(), mine_preview)
own_proof = mine_preview.get("confirmation", "missing")
check("own despatch: proof does not fit another document",
      call(own + "/apply/" + own_proof, "POST", {"xml": sample_xml})[0] == 409 and not new_native_shipments())
code, own_applied = call(own + "/apply/" + own_proof, "POST", {"xml": mine})
check("own despatch: record creates one native shipment",
      code == 200 and own_applied.get("active") is True and own_applied.get("own") is True and
      len(new_native_shipments()) == 1 and not own_applied.get("audit"), own_applied)
check("own despatch: state shows it", call(partner_sample)[1].get("own") is True)
check("own despatch: a second record is refused", call(own + "/apply/" + own_proof, "POST", {"xml": mine})[0] == 409
      and len(new_native_shipments()) == 1)
code, undone = call(partner_sample + "/undo", "POST")
check("own despatch: Undo removes it", code == 200 and undone.get("restored") and not new_native_shipments())
code, again = call(own + "/preview", "POST", {"xml": mine})
check("own despatch: Reset also removes it",
      call(own + "/apply/" + again.get("confirmation", "missing"), "POST", {"xml": mine})[0] == 200 and
      call(A + "/demo/reset", "POST")[0] == 200 and not new_native_shipments() and not call(partner_sample)[1].get("active"))

# Leave the live forecast behind: the humidity checks above used the bundled sample feed,
# and the dashboard should show today's weather after the tests, not made-up data.
code, p = call(A + "/humidity/poll", "POST", {})
if not isinstance(p, dict):
    p = {"httpStatus": code, "body": str(p)[:200] or "(empty)"}
check("live weather poll after the tests", code == 200 and p.get("source") in ("open-meteo", "open-meteo-replay", "sample-file"), p)
code, h = call(A + "/humidity")
if p.get("source") == "open-meteo-replay":
    check("the weather follows the replayed Monday: chart, clock and readings are on Dec 13 to 16",
          h.get("now", "").startswith("2026-12-14") and h["hours"] and all("2026-12-13" <= r["time"][:10] <= "2026-12-16" for r in h["hours"]),
          (h.get("now"), h["hours"][:1], h["hours"][-1:]))
if p.get("source") in ("open-meteo", "open-meteo-replay"):
    check("no sample readings left in the chart window", code == 200 and all(r["source"] == p["source"] for r in h["hours"]),
          Counter(r["source"] for r in h.get("hours", [])))
    peak = (p.get("peak") or {}).get("relativeHumidity")
    if peak is not None and peak >= h["threshold"]:
        check("the open humidity issue matches the live peak",
              len(h["openIssues"]) == 1 and f"Humidity {peak:g}%" in h["openIssues"][0]["description"], (peak, h.get("openIssues")))
else:
    print("NOTE live weather service not reachable from this machine; the dashboard keeps the labelled sample forecast")

print(f"\n{'ALL PASSED' if not failures else str(len(failures)) + ' FAILED'}")
sys.exit(1 if failures else 0)
