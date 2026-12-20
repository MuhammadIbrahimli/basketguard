"""Save a read-only online demo of the BasketGuard dashboard (docs/ -> GitHub Pages).

It calls every GET endpoint the dashboard uses on a running install, saves each answer
under docs/data/, and copies the dashboard with window.BG_STATIC set, so the page reads
the saved files instead of the API. Nothing is edited by hand.

    python3 scripts/build_static_demo.py [http://localhost:42773/api/basketguard] [user:pass]

After a change to the dashboard's look only, rebuild the page and keep the saved answers
(and the time they were saved):

    python3 scripts/build_static_demo.py --page-only
"""
import base64, json, os, re, shutil, sys, urllib.request
from datetime import datetime, timezone

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:42773/api/basketguard"
AUTH = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("IRIS_AUTH", "superuser:SYS")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs")
KPIS = ["BG_SupplierOnTime", "BG_UnshippableStock", "BG_LateStoreOrders", "BG_LateOrderValue", "BG_WarehouseHumidity"]


def get(path):
    req = urllib.request.Request(BASE + path, headers={"Authorization": "Basic " + base64.b64encode(AUTH.encode()).decode()})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def save(path, data):
    if path == "/decisions":
        for record in data.get("done", []):
            record["canUndo"] = False
    name = re.sub(r"[^A-Za-z0-9]+", "_", path.lstrip("/")) + ".json"
    with open(os.path.join(OUT, "data", name), "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))


def summary():
    """The saved Monday decisions as plain HTML, for readers without JavaScript."""
    import html as h
    try:
        with open(os.path.join(OUT, "data", "decisions.json"), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return ""
    rows = []
    for c in d.get("open", []):
        opts = (c.get("analysis") or {}).get("options") or []
        rec = next((o for o in opts if o.get("recommended")), opts[0] if opts else None)
        rows.append("<li><b>%s</b>%s</li>" % (h.escape(c.get("title", "")),
                    (": recommended <i>%s</i>. %s" % (h.escape(rec.get("name", "")), h.escape(rec.get("description", "")))) if rec else "")
                    + (" <i>Modeled humidity exposure, not measured spoilage.</i>" if c.get("kind") == "zone" else ""))
    return ("<p><b>%s</b></p><p>Saved answers as of %s. Each problem below is an SCO issue with priced options:</p><ul>%s</ul>"
            % (h.escape(d.get("headline", "")), h.escape(d.get("asOf", "")[:10]), "".join(rows)))


def assemble(html):
    """Put the page together from its parts, as the server does (BasketGuard.API ServeFile)."""
    def part(m):
        if m.group(1) == "CASES":   # the saved decisions, for readers without JavaScript
            return summary() or '<p class="muted">Loading…</p>'
        name = {"FONTS": "fonts/fonts.css", "BRIEF": "brief-snapshot.html",
                "BRIEF_LINKS": "brief-links.html"}.get(m.group(1), m.group(1)[5:])
        with open(os.path.join(ROOT, "dashboard", name), encoding="utf-8") as f:
            return f.read()
    return re.sub(r"/\*BG_(FONTS|CASES|BRIEF|BRIEF_LINKS|FILE:[A-Za-z0-9_./-]+)\*/", part, html)


def write_page(saved):
    with open(os.path.join(ROOT, "dashboard", "index.html"), encoding="utf-8") as f:
        html = f.read()
    html = assemble(html)
    # The no-JavaScript links point at live routes; in the snapshot they open the saved JSON files.
    def local(m):
        target = m.group(1)
        if target.startswith("http"):
            return m.group(0)
        if target == "openapi.json":
            return 'href="https://basketguard.developer.iris-cloud.app/api/basketguard/openapi.json"'
        return 'href="data/%s.json"' % re.sub(r"[^A-Za-z0-9]+", "_", target)
    start, end = html.find("<noscript>"), html.find("</noscript>")
    if start >= 0 and end > start:
        html = html[:start] + re.sub(r'href="([^"]+)"', local, html[start:end]) + html[end:]
    html = html.replace("<script>", '<script>window.BG_STATIC = {"savedAt": "%s"};</script>\n<script>' % saved, 1)
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)


def accuracy_from_bundled_loggers():
    import csv
    sys.path.insert(0, os.path.join(ROOT, "python"))
    from basketguard_humidity_accuracy import backtest

    def read(path):
        with open(os.path.join(ROOT, "data", path), newline="", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))

    location = "LOC-WARE-001"
    zones = sorted((r["ZoneId"], r["Name"]) for r in read("own/zones.csv") if r["LocationId"] == location)
    zone_ids = {z[0] for z in zones}
    readings = [(r["ZoneId"], r["ReadingTime"], r["OutdoorRH"], r["IndoorRH"], r.get("IndoorTempC"), r.get("OutdoorTempC"))
                for r in read("own/zoneReadings.csv") if r["ZoneId"] in zone_ids]
    limits = {r["Family"]: r["MaxIndoorRH"] for r in read("own/humidityLimits.csv")}
    stocked = {r["ProductId"] for r in read("productInventory.csv")
               if r["LocationId"] == location and float(r["Quantity"] or 0) > 0}
    products = {r["ID"]: r["Family"] for r in read("products.csv")}
    thresholds = []
    for row in read("own/zoneSlotting.csv"):
        part, zone = row["ProductId"], row["ZoneId"]
        family = products.get(part)
        if zone in zone_ids and part in stocked and family in limits and float(row["ShareOfStock"]) > 0:
            thresholds.append((zone, limits[family], family))
    return backtest(zones, readings, thresholds)


def main():
    if "--accuracy-only" in sys.argv:
        save("/zones/accuracy", accuracy_from_bundled_loggers())
        print("saved bundled synthetic logger backtest; other snapshot data unchanged")
        return
    if "--page-only" in sys.argv:
        with open(os.path.join(OUT, "index.html"), encoding="utf-8") as f:
            saved = re.search(r'window\.BG_STATIC = \{"savedAt": "([^"]*)"\}', f.read()).group(1)
        write_page(saved)
        print(f"rebuilt docs/index.html, saved answers from {saved} kept")
        return
    # Save only once SCO has analysed every open issue, so the snapshot shows ready cards.
    import time
    deadline = time.time() + 600
    while True:
        d = get("/decisions")
        waiting = [o for o in d.get("open", []) if (o.get("analysis") or {}).get("status") != "ready"]
        if not waiting or time.time() > deadline:
            if waiting:
                print("warning: %d issue(s) still being analysed; saving anyway" % len(waiting))
            break
        print("waiting for SCO to analyse %d issue(s)..." % len(waiting))
        time.sleep(15)
    shutil.rmtree(os.path.join(OUT, "data"), ignore_errors=True)
    os.makedirs(os.path.join(OUT, "data"))
    paths = ["/asof", "/items", "/monday", "/christmas", "/humidity", "/revenue", "/zones", "/zones/accuracy", "/shift?crew=6&hours=8", "/decisions", "/selftest", "/suppliers/ontime"] + ["/kpi/" + k for k in KPIS] + ["/kpi/BG_SupplierOnTime?expandDimension=supplier"]
    for p in paths:
        save(p, get(p))
    items = get("/items")
    # The page asks for the next lot as of its own date; the snapshot keeps that answer.
    asof = get("/asof")["asOf"][:10]
    for it in items:
        try:
            save("/lots/next/" + it["id"], get("/lots/next/" + it["id"] + "?asOf=" + asof))
        except urllib.error.HTTPError as e:   # 404: no stock, still a valid answer
            save("/lots/next/" + it["id"], json.loads(e.read().decode("utf-8")))
    saved = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    from build_shift_brief import build
    try:
        brief = build()
    except (IndexError, StopIteration, ValueError, KeyError) as e:
        print(f"saved REST answers; kept the previous labeled contest example: {e}")
    else:
        with open(os.path.join(ROOT, "dashboard", "brief-snapshot.html"), "w", encoding="utf-8") as f:
            f.write(brief)
    write_page(saved)
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    print(f"saved {len(paths) + len(items)} answers and docs/index.html ({saved})")


if __name__ == "__main__":
    main()
