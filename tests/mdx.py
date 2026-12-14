"""Run an MDX query against SCO's DeepSee REST API and print a small table."""
import base64, json, os, sys, urllib.request

BASE = os.environ.get("SCO_URL", "http://localhost:" + os.environ.get("BASKETGUARD_PORT", "42773"))
AUTH = base64.b64encode(f"{os.environ.get('SCO_USER','superuser')}:{os.environ.get('SCO_PASSWORD','SYS')}".encode()).decode()

def mdx(query):
    req = urllib.request.Request(f"{BASE}/api/deepsee/v3/SC/Data/MDXExecute", data=json.dumps({"MDX": query}).encode(),
                                 headers={"Authorization": "Basic " + AUTH, "Content-Type": "application/json"}, method="POST")
    d = json.load(urllib.request.urlopen(req))
    if d["Info"].get("Error"):
        raise RuntimeError(d["Info"]["Error"])
    axes = d["Result"]["Axes"]
    cols = [" ".join(m["Name"] for m in t["Members"]) for t in axes[0]["Tuples"]]
    rows = [" ".join(m["Name"] for m in t["Members"]) for t in axes[1]["Tuples"]] if len(axes) > 1 else ["(all)"]
    cells = [c.get("ValueLogical") for c in d["Result"]["CellData"]]
    return cols, [(r, cells[i * len(cols):(i + 1) * len(cols)]) for i, r in enumerate(rows)]

if __name__ == "__main__":
    cols, rows = mdx(sys.argv[1])
    print(cols)
    for r in rows:
        print(r)
