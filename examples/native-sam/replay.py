"""CI-only. Start and read native SAM; never resolve. Bound to a disposable localhost warehouse."""
import base64
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:42773"
APP = "/api/basketguard"
SAM = "/api/SC/scsam/v1"
NAME = "BasketGuardCIShortageHypothesis"
CLASS = "##class(BasketGuardSpike.SAM.Shortage)."
LABELS = ("WaitForScheduledReceipts", "EarlyEstimateHypothesis", "BuyMissingUnits")
ORDERS = "OrdersReadyThisShift"
COST = "ModeledPurchaseCostUSD"
AUTH = "Basic " + base64.b64encode(os.environ.get("IRIS_AUTH", "superuser:SYS").encode()).decode()
IRI_COMMAND = ["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"]


def call(path, method="GET", body=None):
    req = urllib.request.Request(BASE + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": AUTH})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            raw = response.read().decode()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{method} {path} returned {exc.code}: {exc.read().decode()[:1500]}") from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw.strip()


def rule(name, method, *parameters):
    return {"name": name, "description": name, "type": "ObjectScript",
            "expression": CLASS + method + "()", "parameters": list(parameters)}


def config():
    return {
        "name": NAME,
        "description": "CI only; compare projected shortage choices, never execute any",
        "transformation": {"name": NAME + "Transforms", "rules": [
            rule(LABELS[0], "Wait", "asOf", "part"),
            rule(LABELS[1], "Early", "asOf", "part", "shipment"),
            rule(LABELS[2], "Buy", "asOf", "part", "supplier", "units", "buyArrival"),
        ]},
        "validation": {"name": NAME + "Validation", "rules": [rule("ProductExists", "Valid", "part")]},
        "impact": {"name": NAME + "Impacts", "rules": [
            rule(ORDERS, "Ready", "asOf", "part"),
            rule(COST, "Cost", "part"),
        ]},
        "recommendation": "BasketGuardSpike.SAM.Compare",
        "transformationValidationRulesMapping": [
            {"transformationRuleName": name, "validationRuleNames": ["ProductExists"]} for name in LABELS
        ],
    }


def receipt(shipment, part, as_of):
    assert re.fullmatch("[A-Za-z0-9_-]+", shipment) and re.fullmatch("[A-Za-z0-9_-]+", part)
    assert re.fullmatch(r"[0-9:\- T]+", as_of), as_of
    line = f'write !,"SAM_SOURCE:",{CLASS}SourceReceipt("{shipment}","{part}","{as_of}"),!'
    cp = subprocess.run(IRI_COMMAND,
                        input=line + "\nhalt\n", text=True, capture_output=True, timeout=30, check=True)
    relevant = [row.split("SAM_SOURCE:", 1)[1] for row in cp.stdout.splitlines()
                if "SAM_SOURCE:{" in row]
    assert len(relevant) == 1, cp.stdout[-1500:]
    return json.loads(relevant[0])


def uuid(value):
    if isinstance(value, str) and re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", value):
        return value
    if isinstance(value, dict):
        for k in ("uid", "scenarioAnalysisId", "scenarioAnalysisUid", "ScenarioAnalysisId", "id", "data", "result"):
            if u := uuid(value.get(k)):
                return u
    return None


def main():
    call(APP + "/asof", "PUT", {"asOf": "2026-12-14"})
    brief = call(APP + "/monday")
    short = brief["shortages"][0]
    assert short["name"].startswith("Candy Canes") and int(short["unitsShort"]) == 50, short
    truck = next(row for row in short["inboundSoon"]
                 if row.get("shipment") and "Cocoa Ridge" in row["supplier"])
    buyer = next(x for x in short["partSuppliers"] if x["supplierId"] != truck["supplierId"])
    as_of = call(APP + "/asof")["asOf"]
    buy = (dt.date.fromisoformat(as_of[:10]) + dt.timedelta(days=1)).isoformat() + " 08:00:00"
    c = {"asOf": as_of, "part": short["part"], "shipment": truck["shipment"],
         "supplier": buyer["supplierId"], "units": "50", "buyArrival": buy}
    b = receipt(truck["shipment"], short["part"], as_of)
    uri = SAM + "/templates/" + urllib.parse.quote(NAME, safe="")
    print("Registered test template:", call(SAM + "/templates", "POST", config()))
    # Verify the registered template can be read back before triggering the run.
    assert call(uri), "No evidence of a registered template"
    triggered = call(SAM + "/scenarioanalysis", "POST",
                     {"templateName": NAME, "contexts": [{"parameterName": k, "value": v} for k, v in c.items()]})
    u = uuid(triggered)
    assert u, f"Native start did not return a run id: {triggered}"
    run_url = SAM + "/scenarioanalysis/" + u
    print(f"Native start returned {u}")
    started = time.monotonic()
    elapsed = 0
    while elapsed < 100:
        status = call(run_url)
        phase = status.get("status", "").lower()
        if phase == "complete":
            break
        if phase in ("error", "failed", "resolved", "cancelled"):
            try:
                x = call(SAM + "/scenarioanalysistrace/" + u)
                print("SAM trace:", json.dumps(x)[-12000:])
            except (RuntimeError, ValueError) as exc:
                print("SAM trace unavailable:", exc)
            raise AssertionError(status)
        time.sleep(2)
        elapsed = time.monotonic() - started
    else:
        raise AssertionError(f"SAM failed to complete on time: {status}")
    rows = {row["transformationRuleName"]: row for row in status["report"]}
    assert set(rows) == set(LABELS), rows
    assert len({row["snapshotId"] for row in rows.values()}) == 3
    impact = {name: {p["impactName"]: float(p["impactResult"]) for p in row["impactResultItems"]}
              for name, row in rows.items()}
    print(json.dumps({"case": short["part"], "impact": impact, "snapshotIds": {key: row["snapshotId"] for key, row in rows.items()},
                      "durationToCompleteSec": round(elapsed, 2), "nativeRecommendationUID": status["recommendation"]}))
    assert all(set(values) == {ORDERS, COST} for values in impact.values()), impact
    assert impact[LABELS[0]][ORDERS] == b["ready"], (impact, b)
    assert impact[LABELS[0]][COST] == impact[LABELS[1]][COST] == 0 < impact[LABELS[2]][COST]
    assert impact[LABELS[1]][ORDERS] > impact[LABELS[0]][ORDERS], impact
    assert rows[LABELS[1]]["snapshotId"] == status["recommendation"], status
    # Snapshot mutation must not affect even the planning fields in the source warehouse.
    a = receipt(truck["shipment"], short["part"], as_of)
    assert a == b and a["estimate"] and a["orderLines"] > 0, (b, a)
    print("PASS Native SAM compared three independent snapshots; source shipment, stock and purchase/dispatch totals unchanged")
    # Only this temporary template is removed; database/snapshot disposal happens in CI.
    call(uri, "DELETE")
    out = os.environ.get("BASKETGUARD_SAM_RECEIPT")
    if out:
        sha = os.environ["GITHUB_SHA"]
        repo = os.environ["GITHUB_REPOSITORY"]
        run = os.environ["GITHUB_RUN_ID"]
        digest = os.environ["BASKETGUARD_SAM_IMAGE_DIGEST"]
        assert re.fullmatch(r"(?:containers\.intersystems\.com/)?intersystems/supplychainorchestrator-community@sha256:[a-f0-9]{64}", digest), digest
        assert re.fullmatch("[a-f0-9]{40}", sha)
        assert re.fullmatch("[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo)
        assert re.fullmatch("[0-9]+", run)
        sources = [
            Path("Dockerfile"), Path("docker-compose.yml"),
            Path("python/basketguard_action_chain_plan.py"), Path("python/basketguard_logic.py"),
            Path("examples/native-sam/Shortage.cls"), Path("examples/native-sam/Compare.cls"),
            Path("examples/native-sam/replay.py"),
            *(f for f in sorted(Path("data").rglob("*.csv")) if f.is_file() and not f.is_symlink()),
        ]
        digests = {f.as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in sources}
        keys = ("wait", "early", "buy")
        options = [
            {"key": key, "snapshotId": rows[name]["snapshotId"], "readyByDay": int(impact[name][ORDERS]),
             "purchaseCostUsd": f"{impact[name][COST]:.2f}"}
            for key, name in zip(keys, LABELS)
        ]
        assert all(int(impact[name][ORDERS]) == impact[name][ORDERS] for name in LABELS)
        proof = {
            "schemaVersion": 1,
            "sampleOnly": True,
            "sourceUnchanged": True,
            "forecast": {"partId": c["part"], "partName": short["name"], "asOf": c["asOf"],
                         "orderWindowDays": 14, "shelfLifeDays": 21, "buyArrival": c["buyArrival"], "buyUnits": int(c["units"]),
                         "existingShipment": c["shipment"], "alternateSupplierId": c["supplier"],
                         "countDefinition": "Open orders in the 14-day sample with this part that the allocation model can fully pack by the end of the sample date",
                         "earlyAssumption": "The existing truck's estimated arrival moves to the sample date only inside this snapshot",
                         "buyAssumption": "Order 50 missing units for next-day delivery, priced from prior native purchase lines"},
            "provenance": {"checkedOutCommit": sha, "run": f"https://github.com/{repo}/actions/runs/{run}",
                           "engine": "Native InterSystems SCO Scenario Analysis",
                           "containerTag": "supplychainorchestrator-community:2026.1-1.7.3", "containerDigest": digest,
                           "templateName": NAME, "nativeRunId": u, "nativeStart": status["startTime"],
                           "nativeEnd": status["endTime"], "observedWaitSeconds": round(elapsed, 2), "inputSha256": digests},
            "recommendation": next(o["key"] for o in options if o["snapshotId"] == status["recommendation"]),
            "options": options,
        }
        Path(out).write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n", encoding="utf8")
        print("BASKETGUARD_NATIVE_SAM_RECEIPT " + json.dumps(proof, sort_keys=True, separators=(",", ":")))
    return status


if __name__ == "__main__":
    main()
