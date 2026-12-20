"""Run a selected shortage case against disposable native SCO snapshots."""
import argparse
import datetime as dt
import json
import os
import subprocess
from pathlib import Path
import time

import replay as r


def probe_case():
    command = 'write !,"SAM_CASE:",##class(BasketGuard.NativeSam).ProbeJSON(),!'
    result = subprocess.run(r.IRI_COMMAND, input=command + "\nhalt\n",
                            text=True, capture_output=True, check=True, timeout=30)
    matches = [line.split("SAM_CASE:", 1)[1] for line in result.stdout.splitlines() if "SAM_CASE:{" in line]
    assert len(matches) == 1, result.stdout[-2000:]
    return json.loads(matches[0])


def wait_sam(u):
    path = r.SAM + "/scenarioanalysis/" + u
    started = time.monotonic()
    while time.monotonic() - started < 100:
        status = r.call(path)
        phase = status["status"].lower()
        if phase == "complete":
            return status, round(time.monotonic() - started, 2)
        if phase in ("error", "failed", "resolved", "cancelled"):
            raise RuntimeError(json.dumps(r.call(r.SAM + "/scenarioanalysistrace/" + u))[-6000:])
        time.sleep(2)
    raise RuntimeError("Native scenario timeout")


def run(date, part=None, probe=False):
    r.call(r.APP + "/asof", "PUT", {"asOf": date})
    if probe:
        for day in ("2026-12-11", "2026-12-12", "2026-12-13", "2026-12-14"):
            r.call(r.APP + "/asof", "PUT", {"asOf": day})
            print("Native case discovery", day, probe_case())
        return
    plan = probe_case()
    assert plan.get("eligible"), plan
    model = plan["model"]
    assert not part or model["partId"] == part, plan
    assert model["asOf"][:10] == date and model["buyUnits"] > 0, plan
    before = r.receipt(model["shipment"], model["partId"], model["asOf"])
    args = dict(asOf=model["asOf"], part=model["partId"], shipment=model["shipment"],
                supplier=model["supplier"], units=str(model["buyUnits"]), buyArrival=model["buyArrival"])
    uri = r.SAM + "/templates/" + r.NAME
    r.call(r.SAM + "/templates", "POST", r.config())
    try:
        assert r.call(uri), "Missing registered native template"
        start = time.monotonic()
        u = r.uuid(r.call(r.SAM + "/scenarioanalysis", "POST", {
            "templateName": r.NAME, "contexts": [{"parameterName": k, "value": v} for k, v in args.items()]
        }))
        assert u
        result, seconds = wait_sam(u)
        rows = {x["transformationRuleName"]: x for x in result["report"]}
        assert set(rows) == set(r.LABELS)
        keys = ("wait", "early", "buy")
        values = []
        for key, name in zip(keys, r.LABELS):
            row = rows[name]
            impact = {x["impactName"]: float(x["impactResult"]) for x in row["impactResultItems"]}
            assert set(impact) == {r.ORDERS, r.COST}, row
            assert impact[r.ORDERS] >= 0 and impact[r.ORDERS].is_integer(), row
            values.append({"key": key, "snapshotId": row["snapshotId"], "ready": int(impact[r.ORDERS]),
                           "purchaseCostUsd": f"{impact[r.COST]:.2f}"})
        assert len({v["snapshotId"] for v in values}) == 3, values
        assert values[0]["ready"] == before["ready"], (values, before)
        assert float(values[0]["purchaseCostUsd"]) == float(values[1]["purchaseCostUsd"]) == 0 < float(values[2]["purchaseCostUsd"])
        recommended = next(x for x in values if x["snapshotId"] == result["recommendation"])
        score = lambda v: (v["ready"], -float(v["purchaseCostUsd"]))
        assert score(recommended) == max(map(score, values)), (recommended, values)
        assert r.receipt(model["shipment"], model["partId"], model["asOf"]) == before
        assert probe_case()["model"] == model, "Operational source fingerprint changed"
        return {"schemaVersion": 1, "model": model, "outcomes": values, "recommended": recommended["key"],
                "sourceUnchanged": True,
                "evidence": {"commit": os.environ["GITHUB_SHA"], "run": os.environ["GITHUB_RUN_ID"],
                             "nativeRunId": u, "nativeStart": result["startTime"], "nativeEnd": result["endTime"],
                             "container": os.environ["BASKETGUARD_SAM_IMAGE_DIGEST"],
                             "observedWaitSeconds": seconds,
                             "elapsedSeconds": round(time.monotonic() - start, 2)}}
    finally:
        r.call(uri, "DELETE")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--date", required=True)
    cli.add_argument("--part")
    cli.add_argument("--discover", action="store_true")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    assert dt.date.fromisoformat(args.date).isoformat() == args.date
    p = run(args.date, args.part, args.discover)
    if p:
        if args.output:
            args.output.write_text(json.dumps(p, indent=2, sort_keys=True) + "\n", "utf8")
        print("BASKETGUARD_NATIVE_SAM_CASE " + json.dumps(p, sort_keys=True, separators=(",", ":")))
