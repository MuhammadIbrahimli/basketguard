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


def write_page(saved):
    with open(os.path.join(ROOT, "dashboard", "index.html"), encoding="utf-8") as f:
        html = f.read()
    with open(os.path.join(ROOT, "dashboard", "fonts", "fonts.css"), encoding="utf-8") as f:
        html = html.replace("/*BG_FONTS*/", f.read(), 1)
    html = html.replace("<script>", '<script>window.BG_STATIC = {"savedAt": "%s"};</script>\n<script>' % saved, 1)
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)


def main():
    if "--page-only" in sys.argv:
        with open(os.path.join(OUT, "index.html"), encoding="utf-8") as f:
            saved = re.search(r'window\.BG_STATIC = \{"savedAt": "([^"]*)"\}', f.read()).group(1)
        write_page(saved)
        print(f"rebuilt docs/index.html, saved answers from {saved} kept")
        return
    shutil.rmtree(os.path.join(OUT, "data"), ignore_errors=True)
    os.makedirs(os.path.join(OUT, "data"))
    paths = ["/asof", "/items", "/monday", "/humidity", "/revenue", "/zones", "/decisions", "/selftest"] + ["/kpi/" + k for k in KPIS] + ["/kpi/BG_SupplierOnTime?expandDimension=supplier"]
    for p in paths:
        save(p, get(p))
    items = get("/items")
    for it in items:
        try:
            save("/lots/next/" + it["id"], get("/lots/next/" + it["id"]))
        except urllib.error.HTTPError as e:   # 404: no stock, still a valid answer
            save("/lots/next/" + it["id"], json.loads(e.read().decode("utf-8")))
    saved = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    write_page(saved)
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    print(f"saved {len(paths) + len(items)} answers and docs/index.html ({saved})")


if __name__ == "__main__":
    main()
