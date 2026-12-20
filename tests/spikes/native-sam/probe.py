"""CI-only. Start and read native SAM; never resolve. Bound to a disposable localhost warehouse."""
import base64
import datetime as dt
import json
import os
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
APP_OPENER = None
IRI_COMMAND = ["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"]
SET_ASOF = True


def call(path, method="GET", body=None):
    headers = {"Content-Type": "application/json"}
    is_app_cloud = APP_OPENER is not None and path.startswith(APP + "/")
    if not is_app_cloud:
        headers["Authorization"] = AUTH
    req = urllib.request.Request(BASE + path, method=method,
        data=None if body is None else json.dumps(body).encode(), headers=headers)
    try:
        with (APP_OPENER.open if is_app_cloud else urllib.request.urlopen)(req, timeout=30) as response:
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
    if SET_ASOF:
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
    return status


if __name__ == "__main__":
    main()
