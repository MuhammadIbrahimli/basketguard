"""Generate the initial shift brief from the committed example SCO responses."""
from html import escape
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def build():
    d, m = (json.loads((ROOT / "docs/data" / (name + ".json")).read_text(encoding="utf-8"))
            for name in ("decisions", "monday"))
    issue, shortage = d["open"][0], m["shortages"][0]
    if (d["asOf"] != m["asOf"] or issue["kind"] != "shortage"
            or not issue["title"].startswith(shortage["name"])
            or issue["atStake"] != shortage["valueAtRisk"]):
        raise ValueError("Expected matching sample shortage and decision")
    choice = next(o for o in issue["analysis"]["options"] if o["recommended"])
    change = choice["description"].split(". ", 1)[0] + "."
    if not change.startswith("A truck with "):
        raise ValueError("Expected the sample supplier follow-up")
    requested = re.search(r"In SCO this records the requested arrival \(([^()\r\n]{1,48})\) on the truck", choice["description"])
    ask = "; ask for " + escape(requested[1]) if requested else ""
    return f"""<!-- Generated from docs/data/decisions.json and monday.json. -->
<div id="briefSnapshot">
  <p class="brief-source">Saved contest example · {escape(d["asOf"][:16])} warehouse time. <span id="briefCopyStatus">Not current warehouse state.</span></p>
  <dl>
    <div><dt>What changed</dt><dd>{escape(change)}</dd></div>
    <div><dt>Do now in this example</dt><dd>{escape(choice["name"])}. Follow up yourself{ask}. No message is sent and delivery is not confirmed.</dd></div>
    <div><dt>Store orders affected</dt><dd>{shortage["ordersAtRisk"]:,} orders wait for {escape(shortage["name"])} · ${shortage["valueAtRisk"]:,.2f}. Delivery is not confirmed.</dd></div>
  </dl>
</div>
"""


if __name__ == "__main__":
    target = ROOT / "dashboard/brief-snapshot.html"
    contents = build()
    if "--check" in sys.argv:
        if target.read_text(encoding="utf-8") != contents:
            sys.exit("Shift brief out of date. Run scripts/build_shift_brief.py.")
    else:
        target.write_text(contents, encoding="utf-8")
