"""One independent native expiry case in the disposable contest database."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

import replay as r
from replay_current import wait_sam

APP = r.APP
NAME = "BasketGuardCIExpiryDisposition"
CLS = "##class(BasketGuardSpike.SAM.Expiry)."
OPTIONS = (
    ("pull-route", "PullAndRoute", "Pull expired lots, sell the rest locally"),
    ("pull-expired", "PullExpired", "Pull only the expired lots"),
    ("leave", "Leave", "Leave the lots in the racks"),
)
IMPACTS = ("ExpiredPulled", "NearExpiryRouted")


def native(method):
    src = f'write !,"EXPIRY_NATIVE:",{CLS}{method}(),!\nhalt\n'
    proc = subprocess.run(r.IRI_COMMAND, input=src, text=True, capture_output=True, check=True, timeout=30)
    lines = [line.split("EXPIRY_NATIVE:", 1)[1] for line in proc.stdout.splitlines() if "EXPIRY_NATIVE:{" in line]
    assert len(lines) == 1, proc.stdout[-3500:]
    return json.loads(lines[0])


def rule(name, method, *params):
    return {"name": name, "description": name, "type": "ObjectScript",
            "expression": CLS + method + "()", "parameters": list(params)}


def template():
    dims = ("asOf", "shipWindow")
    checks = "VerifyLocation"
    return {
        "name": NAME, "description": "Temporary expiry scenario proof; no resolver",
        "transformation": {"name": NAME + "Transforms", "rules": [rule(m, m, *dims) for _, m, _ in OPTIONS]},
        "validation": {"name": NAME + "Checks", "rules": [rule(checks, checks, "location")]},
        "impact": {"name": NAME + "Impacts", "rules": [rule(metric, metric, *dims) for metric in IMPACTS]},
        "recommendation": "BasketGuardSpike.SAM.ExpiryCompare",
        "transformationValidationRulesMapping": [{"transformationRuleName": m, "validationRuleNames": [checks]} for _, m, _ in OPTIONS],
    }


def wait_for(p, budget=120):
    deadline = time.monotonic() + budget
    while time.monotonic() < deadline:
        value = p(r.call(APP + "/decisions"))
        if value:
            return value
        time.sleep(2)
    raise AssertionError("Native expiry Issue or receipt not ready")


def by_kind(state):
    return next((x for x in state.get("open", []) if x["kind"] == "expiry" and x["analysis"]["status"] == "ready" and x["workflow"]["status"] == "waiting"), None)


def main():
    r.call(APP + "/asof", "PUT", {"asOf": "2026-12-14"})
    baseline = native("SourceLots")
    assert baseline["asOf"] == "2026-12-14 08:00:00" and baseline["shipWindow"] == 21
    lots = {lot["uid"]: lot for lot in baseline["lots"]}
    dead = {key for key, lot in lots.items() if lot["days"] <= 0 and lot["status"] != "BG-Pulled"}
    soon = {key for key, lot in lots.items() if lot["days"] > 0 and lot["status"] not in ("BG-Pulled","BG-LocalSale")}
    assert dead and soon and not dead & soon and len(dead | soon) == 64, (dead, soon)
    issue = wait_for(by_kind)
    identity = native("ActiveCaseJSON")
    assert identity["uid"] == issue["uid"] and re.fullmatch("[a-f0-9]{16}", identity["caseKey"]), identity
    assert [o["name"] for o in issue["analysis"]["options"]] == [x[2] for x in OPTIONS], issue
    args = {"asOf": baseline["asOf"], "shipWindow": "21", "location": "LOC-WARE-001"}
    uri = r.SAM + "/templates/" + NAME
    r.call(r.SAM + "/templates", "POST", template())
    try:
        assert r.call(uri)
        uid = r.uuid(r.call(r.SAM + "/scenarioanalysis", "POST", {
            "templateName": NAME, "contexts": [{"parameterName": k, "value": v} for k, v in args.items()]
        }))
        assert uid
        output, wait = wait_sam(uid)
        rows = {row["transformationRuleName"]: row for row in output["report"]}
        assert set(rows) == {k[1] for k in OPTIONS}, rows
        outcomes = []
        expected = [(len(dead),len(soon)), (len(dead),0), (0,0)]
        for (key,m,_),want in zip(OPTIONS,expected):
            row=rows[m]
            observed={x["impactName"]: float(x["impactResult"]) for x in row["impactResultItems"]}
            assert set(observed)==set(IMPACTS), observed
            actual=(observed[IMPACTS[0]],observed[IMPACTS[1]])
            assert actual==want, (key,actual,want)
            outcomes.append({"key":key,"snapshot":row["snapshotId"],"expiredPulled":int(actual[0]),"nearExpiryRouted":int(actual[1])})
        assert len({x["snapshot"] for x in outcomes})==3 and output["recommendation"]==outcomes[0]["snapshot"]
        assert native("SourceLots")==baseline and native("ActiveCaseJSON")==identity
    finally:
        r.call(uri,"DELETE")
    print("PASS exact active expiry Issue and 3 native snapshots; operational inventory stayed unchanged")
    packaged = json.loads(Path("dashboard/native-expiry-sam.v1.json").read_text("utf8"))
    fields = lambda rows: [(x["key"],x["expiredPulled"],x["nearExpiryRouted"]) for x in rows]
    assert fields(packaged["outcomes"]) == fields(outcomes)
    assert packaged["model"]["caseKey"] == identity["caseKey"]
    assert packaged["model"]["sourceDigest"] == hashlib.sha256(json.dumps(baseline,sort_keys=True).encode()).hexdigest()
    def checked_match():
        current = r.call(APP + "/native-sam-expiry")
        assert current.get("status") == "matched" and current["issueUid"] == issue["uid"] and current["result"] == packaged,current
        assert current["milliseconds"] < 450
        print("PASS actual issue and lot digest match; bounded read took",current["milliseconds"],"ms")
    checked_match()
    assert native("SourceLots")==baseline and native("ActiveCaseJSON")==identity
    r.call(APP + "/asof","PUT",{"asOf":"2026-12-15"})
    assert r.call(APP + "/native-sam-expiry") == {"status":"stale"}
    r.call(APP + "/asof","PUT",{"asOf":"2026-12-14"})
    checked_match()
    # A mismatched native case key must not expose an otherwise identical replay.
    mismatch_file = Path("dashboard/native-expiry-sam.v1.json")
    original_bytes = mismatch_file.read_bytes()
    bad = json.loads(original_bytes)
    bad["model"]["caseKey"] = "0000000000000000"
    try:
        mismatch_file.write_text(json.dumps(bad),"utf8")
        assert r.call(APP + "/native-sam-expiry") == {"status":"unavailable"}
    finally:
        mismatch_file.write_bytes(original_bytes)
    print("PASS changed plan date and mismatched native Issue fail closed")

    # Separate Workflow acceptance on the same disposable data, not a SAM Resolve call.
    number=issue["analysis"]["options"][0]["number"]
    route=APP+"/decisions/"+issue["uid"]
    r.call(route,"POST",{"option":number,"why":"Disposable native expiry snapshot parity and Undo"})
    decision=wait_for(lambda s:next((x for x in s.get("done",[]) if x["issue"]==issue["uid"]),None),70)
    assert decision.get("path")=="workflow",decision
    after={lot["uid"]:lot for lot in native("SourceLots")["lots"]}
    assert after.keys()==lots.keys()
    for key in lots:
        status="BG-Pulled" if key in dead else ("BG-LocalSale" if key in soon else lots[key]["status"])
        assert after[key]=={**lots[key],"status":status},key
    assert r.call(APP+"/native-sam-expiry") == {"status":"stale"}
    assert r.call(route+"/undo","POST",{"why":"Restore every expiry lot in disposable verification"}).get("undone")
    assert native("SourceLots")==baseline
    reopened=wait_for(by_kind)
    assert reopened["uid"] != issue["uid"]
    issue=reopened
    checked_match()
    print("PASS native expiry Workflow matched all snapshot-predicted lot dispositions; Undo restored every tracked row")
    proof={"scope":"contest dry run; no completed sale or shipment", "model":{"kind":"expiry","asOf":baseline["asOf"],"windowDays":21,
           "location":args["location"],"issueUid":identity["uid"],"caseKey":identity["caseKey"],
           "sourceDigest":hashlib.sha256(json.dumps(baseline,sort_keys=True).encode()).hexdigest()},
           "outcomes":outcomes,"nativeRecommendation":outcomes[0]["key"],"sourceUnchanged":True,"nativeWorkflowAndUndo":True,
           "evidence":{"run":os.environ["GITHUB_RUN_ID"],"commit":os.environ["GITHUB_SHA"],"nativeRunId":uid,"waitSeconds":wait}}
    print("BASKETGUARD_NATIVE_EXPIRY_CASE "+json.dumps(proof,sort_keys=True))
    out=os.environ.get("BASKETGUARD_EXPIRY_PROOF")
    if out:
        Path(out).write_text(json.dumps(proof,indent=2,sort_keys=True)+"\n","utf8")


if __name__=="__main__":
    main()
