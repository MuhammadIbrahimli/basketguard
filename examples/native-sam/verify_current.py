"""Disposable container acceptance for matching the saved native evidence."""
import json
from pathlib import Path
import sys
import time

import replay as r


def fields(case):
    return (
        case["model"], case["recommended"],
        [(o["key"], o["ready"], o["purchaseCostUsd"]) for o in case["outcomes"]],
        case["sourceUnchanged"], case["evidence"]["container"],
    )


def check():
    bundle = json.loads(Path("dashboard/native-sam-current.v1.json").read_text("utf8"))
    fresh = [json.loads(Path(p).read_text("utf8")) for p in sys.argv[1:]]
    saved = bundle["cases"]
    assert bundle["schemaVersion"] == 1 and len(saved) == len(fresh) == 2
    assert saved[0]["model"]["shipment"] == "d9882c88-e199-4d8b-a7c6-42243814230c", "baseline must follow the dashboard’s actual selected truck"
    assert saved[0]["model"]["asOf"] != saved[1]["model"]["asOf"]
    assert saved[0]["model"]["inputDigest"] != saved[1]["model"]["inputDigest"]
    assert fields(saved[0]) != fields(saved[1])
    for s, p in zip(saved, fresh):
        assert fields(s) == fields(p), (fields(s), fields(p))
        assert all(c["sourceUnchanged"] and len({o["snapshotId"] for o in c["outcomes"]}) == 3 for c in (s, p))
    def match(s):
        date = s["model"]["asOf"][:10]
        r.call(r.APP + "/asof", "PUT", {"asOf": date})
        # In this private test only: the ordinary dashboard endpoint prepares the native issue.
        deadline = time.monotonic() + 95
        while time.monotonic() < deadline:
            visible = r.call(r.APP + "/decisions")["open"]
            current = next((x for x in visible if x["kind"] == "shortage"), None)
            got = r.call(r.APP + "/native-sam-case")
            if current and got["status"] == "matched":
                break
            if got["status"] == "stale":
                break
            time.sleep(2)
        assert current, "No active native shortage issue"
        assert got["status"] == "matched" and got["result"] == s and got["issueUid"] == current["uid"], got
        print(f"PASS active Issue/source match on {date}; check measured {got['milliseconds']} ms")
        assert got["milliseconds"] < 700
        return current["uid"]

    for case in saved:
        match(case)

    baseline = saved[0]
    dated = baseline["model"]["asOf"][:10]
    r.call(r.APP + "/asof", "PUT", {"asOf": "2026-12-21"})
    stale = r.call(r.APP + "/native-sam-case")
    assert stale == {"status": "stale"}, stale
    match(baseline)

    target = r.APP + "/demo/partner-sample"
    preview = r.call(target + "/preview")
    assert preview["confirmation"] and not preview["active"]
    assert r.call(target + "/apply/" + preview["confirmation"], "POST")["active"]
    try:
        assert r.call(r.APP + "/asof")["asOf"][:10] == dated
        stale = r.call(r.APP + "/native-sam-case")
        assert stale == {"status": "stale"}, stale
        print("PASS changing native supply inputs on the same date suppresses saved output")
    finally:
        assert r.call(target + "/undo", "POST")["restored"]
    match(baseline)
    print("PASS exact source restored by native Undo and the original receipt matches again")


if __name__ == "__main__":
    check()
