"""Actual packaged local SCO Production intake, on the pinned disposable install."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/partner_intake.py"
FIXTURE = ROOT / "tests/fixtures/partner/revise-eta.xml"
SCHEMA = Path(os.environ["BASKETGUARD_UBL_SCHEMA"])
SHIP = "99571a54-2447-4517-bc51-04cd31d803c3"
HOSTS = ["BG Local Partner Despatch Intake", "BG Local Partner Despatch Receiver"]
TEST_CLASS = "BasketGuard.Tests.PartnerProductionFacts"


def iris(command, prefix="", allow_permission_refusal=False):
    p = subprocess.run(["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"],
                       cwd=ROOT, text=True, encoding="utf-8", errors="replace", capture_output=True,
                       input=command + '\nwrite !,"BG-PRODUCTION-TEST-END",!\nhalt\n', timeout=120, check=True)
    assert "BG-PRODUCTION-TEST-END" in p.stdout, "IRIS test command did not finish"
    errors = re.findall(r"(?m)^<[^>]+>", p.stdout)
    if errors:
        if allow_permission_refusal and all(e == "<PROTECT>" for e in errors):
            return ["IRIS-PROTECT"]
        raise AssertionError(("IRIS test command raised", errors))
    return [line[len(prefix):] for line in p.stdout.splitlines() if line.startswith(prefix)]


def reply(command, allow_permission_refusal=False):
    rows = iris(command + ' write !,"BG-REPLY:",r.%ToJSON(),!', "BG-REPLY:", allow_permission_refusal)
    if rows == ["IRIS-PROTECT"]:
        return {"state": "refused"}
    assert len(rows) == 1, "IRIS did not return one result"
    return json.loads(rows[0])


def run_cli(action, arg=None, proof=None, production=False, error=False):
    args = [sys.executable, str(CLI), action]
    if arg is not None:
        args.append(str(arg))
    if action in ("apply", "preview"):
        args += ["--schema", str(SCHEMA)]
    if proof:
        args += ["--confirm", proof]
    if production:
        args.append("--production")
    p = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=145)
    assert bool(p.returncode) == error, (action, production, p.returncode)
    if p.stdout.strip():
        return json.loads(p.stdout)
    return {"error": p.stderr.strip()}


def facts():
    return iris('set s=##class(%SQL.Statement).%ExecDirect(,"SELECT s.uid,s.status,s.estimatedTimeOfArrival,s.actualTimeOfArrival,'
                's.requestedTimeOfArrival,s.committedTimeOfArrival,s.notifyCarrier,l.purchaseOrderLineId,l.quantityShipped FROM '
                'SC_Data.SupplyShipment s JOIN SC_Data.SupplyShipmentLine l ON l.supplyShipmentId=s.uid WHERE s.uid=?","'
                + SHIP + '") while s.%Next() { write "NATIVE:" for i=1:1:9 { write s.%GetData(i),"|" } write ! }',
                "NATIVE:")


def assert_no_hosts():
    hosts = reply(f"set r=##class({TEST_CLASS}).Hosts()")
    assert all(item["name"] not in HOSTS for item in hosts), hosts
    return hosts


def main():
    source = "/opt/basketguard/tests/fixtures/partner/ProductionFacts.cls"
    assert iris(f'set s=$system.OBJ.Load("{source}","ck-d") write !,"COMPILE:",+s,!', "COMPILE:") == ["1"]
    baseline = assert_no_hosts()
    expected_actor = iris('write !,"ACTOR:",$username,!', "ACTOR:")[0]
    before = facts()
    assert len(before) == 1 and "2026-12-15" in before[0]
    assert run_cli("production-enable", error=True)["state"] == "refused"
    iris('set ^BasketGuard("partnerIntakeEnabled")=1,^BasketGuard("partnerIntakeBuyer")="CRUNCHCO-DEMO",^BasketGuard("asOf")="2026-12-15 08:00:00"')
    code = 'set r=##class(BasketGuard.PartnerProduction.Service).Configure(1)'
    weak = reply('new $roles set $roles="%Developer" '+code, allow_permission_refusal=True)
    assert weak["state"] == "refused" and assert_no_hosts() == baseline
    preview = run_cli("preview", FIXTURE)
    token = preview["confirmation"]
    assert run_cli("apply", FIXTURE, token, production=True, error=True)["state"] == "refused"
    iris('set ^BasketGuard("demo")=1')
    try:
        assert run_cli("production-enable", error=True)["state"] == "refused"
        assert assert_no_hosts() == baseline and facts() == before
    finally:
        iris('kill ^BasketGuard("demo")')

    assert iris(f'set s=##class({TEST_CLASS}).Collision(1) write !,"COLLIDE:",+s,!', "COLLIDE:") == ["1"]
    try:
        collided = reply(f"set r=##class({TEST_CLASS}).Hosts()")
        assert any(i["name"] in HOSTS and i["class"] == "BasketGuard.Weather.Service" for i in collided)
        assert run_cli("production-enable", error=True)["state"] == "refused"
        assert run_cli("production-disable")["state"] == "disabled"
        assert reply(f"set r=##class({TEST_CLASS}).Hosts()") == collided
    finally:
        assert iris(f'set s=##class({TEST_CLASS}).Collision(0) write !,"COLLIDE:",+s,!', "COLLIDE:") == ["1"]
    assert assert_no_hosts() == baseline
    assert run_cli("production-enable", error=True)["state"] == "refused"
    print("PASS local Production is off by default and preserves foreign hosts; cloud/limited operator refused", flush=True)

    def setup_hosts(enable):
        value = 1 if enable else 0
        assert iris(f'set s=##class({TEST_CLASS}).ConfigureHosts({value}) write !,"FIXTURE:",+s,!', "FIXTURE:") == ["1"]

    setup_hosts(True)
    assert run_cli("production-enable")["state"] == "enabled"
    assert run_cli("production-enable")["state"] == "enabled"

    # A SCO admin can change or stop the native configuration independently of our flag.
    # Disabling must still revoke it, without modifying the broken config or reviving
    # activation when the previous host definition is restored.
    setup_hosts(False)
    assert assert_no_hosts() == baseline
    assert run_cli("apply", FIXTURE, token, production=True, error=True)["state"] == "refused"
    assert facts() == before
    assert run_cli("production-disable")["state"] == "disabled"
    setup_hosts(True)
    assert run_cli("apply", FIXTURE, token, production=True, error=True)["state"] == "refused"
    assert facts() == before
    assert run_cli("production-enable")["state"] == "enabled"
    print("PASS disabling while host config is missing keeps routing off after that config is restored", flush=True)
    registered = reply(f"set r=##class({TEST_CLASS}).Hosts()")
    assert sorted(i["name"] for i in registered if i["name"] in HOSTS) == HOSTS
    assert [i for i in registered if i["name"] not in HOSTS] == baseline
    try:
        with tempfile.TemporaryDirectory() as tmp:
            malformed = Path(tmp) / "invalid.xml"
            malformed.write_text(FIXTURE.read_text().replace("UBLVersionID", "NonUBLTag"))
            assert "OASIS UBL" in run_cli("apply", malformed, token, production=True, error=True)["error"]
            assert run_cli("apply", FIXTURE, "0"*64, production=True, error=True)["state"] == "refused"
            assert facts() == before
            result = run_cli("apply", FIXTURE, token, production=True)
            session = str(result.get("session"))
            assert result["state"] == "applied" and result["key"] == preview["key"]
            assert re.fullmatch(r"[0-9]+", session), result
            assert "not sent" in result["acknowledgment"] and "not a physical receipt" in result["acknowledgment"]
            receipt = run_cli("show", result["key"])
            assert receipt["appliedBy"] == expected_actor and receipt["state"] == "applied"
            after = facts()
            a, b = before[0].split("|"), after[0].split("|")
            assert len(after) == 1 and "2026-12-22" in b[2] and a[:2]+a[3:] == b[:2]+b[3:]
            trace = reply(f"set r=##class({TEST_CLASS}).Trace({session})")
            assert len(trace) == 2 and all(r.get("correlation") == result["correlation"] for r in trace)
            rq, rs = trace
            assert rq["source"] == HOSTS[0] and rq["target"] == HOSTS[1]
            assert rq["bodyClass"] == "BasketGuard.PartnerProduction.Request" and rs["bodyClass"] == "BasketGuard.PartnerProduction.Reply"
            assert rs["outcome"] == "applied" and str(rs["session"]) == session
            assert run_cli("apply", FIXTURE, token, production=True, error=True)["state"] == "refused"
            conflict = Path(tmp) / "different.xml"
            conflict.write_text(FIXTURE.read_text().replace("2026-12-22", "2026-12-23"))
            assert "different content" in run_cli("apply", conflict, token, production=True, error=True)["error"]
            corr = result["correlation"]
            assert re.fullmatch(r"[A-Fa-f0-9{}-]+", corr)
            denied = reply(f'set r=##class({TEST_CLASS}).Replay("{corr}")')
            assert denied["state"] == "not-dispatched" and facts() == after and run_cli("show", result["key"]) == receipt
            undone = run_cli("undo", result["key"])
            assert undone["state"] == "undone" and facts() == before
            assert run_cli("apply", FIXTURE, token, production=True, error=True)["state"] == "refused"
            print("PASS actual CLI Production route: native journal request/reply, same operator, ETA-only update, invalid/conflict/replay refusal and exact native Undo", flush=True)
            receipt_out = {"session":session,"syntheticShipment":SHIP,"oldEstimatedArrival":a[2],"newEstimatedArrival":b[2],
                           "localOnly":True,"sentToPartner":False,"physicalReceipt":False,"visualTrace":trace}
            Path(os.environ["PRODUCTION_PROOF_OUTPUT"]).write_text(json.dumps(receipt_out, indent=2)+"\n")
    finally:
        assert run_cli("production-disable")["state"] == "disabled"
        assert reply(f"set r=##class({TEST_CLASS}).Hosts()") == registered
        assert run_cli("production-disable")["state"] == "disabled"
        setup_hosts(False)
        assert assert_no_hosts() == baseline
        iris('kill ^BasketGuard("partnerIntakeEnabled"),^BasketGuard("partnerIntakeBuyer") set ^BasketGuard("asOf")="2026-12-14 08:00:00"')
    print("PASS disabling leaves local SCO host definitions unchanged; disposable admin fixture restores its original config", flush=True)


if __name__ == "__main__":
    main()
