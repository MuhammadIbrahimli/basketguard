"""Independent oracle: recompute key BasketGuard answers straight from the contest CSV files in data/
with the Python standard library, and compare them with the running API.

Nothing here imports BasketGuard code, so a bug in the app's SQL or logic cannot hide in the test.
Run after a clean install or a Reset demo:  python3 tests/test_oracle.py [baseUrl] [user:pass]
"""
import base64, csv, json, os, sys, urllib.request
from datetime import date, datetime

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:42773/api/basketguard"
AUTH = "Basic " + base64.b64encode((sys.argv[2] if len(sys.argv) > 2 else "superuser:SYS").encode()).decode()
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
AS_OF, WINDOW = date(2026, 12, 14), 21
fails = 0


def get(path):
    req = urllib.request.Request(BASE + path, headers={"Authorization": AUTH})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def rows(name):
    with open(os.path.join(DATA, name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def day(text):
    return datetime.strptime(text[:10], "%Y-%m-%d").date() if text else None


def check(name, cond, detail=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + str(detail)[:400]))
    fails += 0 if cond else 1


# 1. Supplier on-time: delivered = has a delivery date; on time = delivered on or before the committed day.
oracle = {}
for s in rows("supplyShipments.csv"):
    if not s["DeliveryDate"]:
        continue
    o = oracle.setdefault(s["SupplierId"], [0, 0])
    o[0] += 1
    o[1] += 1 if day(s["DeliveryDate"]) <= day(s["CommittedDeliveryDate"]) else 0
api = {x["supplierId"]: (x["delivered"], x["onTime"]) for x in get("/suppliers/ontime")["suppliers"]}
check("supplier scorecard: delivered and on-time counts match the CSV for every supplier",
      all(api.get(k) == tuple(v) for k, v in oracle.items()) and len(oracle) == len(api), (oracle, api))
total = [sum(v[0] for v in oracle.values()), sum(v[1] for v in oracle.values())]
kpi = get("/kpi/BG_SupplierOnTime")["values"][0]
check("SCO KPI BG_SupplierOnTime counts the same shipments (%d of %d on time)" % (total[1], total[0]),
      (kpi["details"]["rawValue"], kpi["details"]["baseValue"]) == (total[1], total[0]), kpi)

# 2. Next lot to pick: whole calendar days from the as-of date; expired if 0 days or fewer, skipped if fewer than 21.
lots = {}
for r in rows("productInventory.csv"):
    if float(r["Quantity"] or 0) <= 0 or not r["ExpirationDate"]:
        continue
    lots.setdefault(r["ProductId"], []).append(r)
wrong = {}
for item, rs in sorted(lots.items()):
    ok = [r for r in rs if (day(r["ExpirationDate"]) - AS_OF).days >= WINDOW]
    want = min(ok, key=lambda r: (r["ExpirationDate"], r["id"]))["id"] if ok else None
    got = get("/lots/next/%s?asOf=%s" % (item, AS_OF.isoformat()))
    picked = (got.get("nextLot") or {}).get("lot")
    skipped = sum(1 for r in rs if (day(r["ExpirationDate"]) - AS_OF).days < WINDOW)
    if picked != want or len(got.get("skipped", [])) != skipped:
        wrong[item] = {"want": want, "got": picked, "skippedWant": skipped, "skippedGot": len(got.get("skipped", []))}
check("lot API picks the same lot as the CSV for all %d items, and skips the same lots" % len(lots), not wrong, wrong)

# 3. Lots that can no longer ship: count and units, expired or inside the 21-day window.
bad = [r for rs in lots.values() for r in rs if (day(r["ExpirationDate"]) - AS_OF).days < WINDOW]
monday = get("/monday")
check("Monday plan lists the same %d lots that cannot ship" % len(bad),
      monday["headline"]["lotsExpiringOrExpired"] == len(bad), (monday["headline"]["lotsExpiringOrExpired"], len(bad)))

print("\nALL PASSED" if not fails else "\n%d FAILED" % fails)
sys.exit(1 if fails else 0)
