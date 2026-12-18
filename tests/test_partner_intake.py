"""Pinned SCO integration via the same local admin CLI documented for operators."""
import base64
from pathlib import Path
import json
import os
import secrets
import subprocess
from queue import Queue, Empty
from threading import Thread
import sys
import tempfile
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures/partner"
CLI = ROOT / "scripts/partner_intake.py"
SCHEMA = os.environ["BASKETGUARD_UBL_SCHEMA"]
REVISED = "99571a54-2447-4517-bc51-04cd31d803c3"
CREATED = "BG-INBOUND-FROM-PARTNER-001"
BASE = "http://localhost:" + os.environ.get("BASKETGUARD_PORT", "42773") + "/api/basketguard"


def iris(command, allow_platform_refusal=False):
    p = subprocess.run(["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"],
                       cwd=ROOT, text=True, input=command + '\nwrite !,"BG_TEST_DONE",!\nhalt\n',
                       capture_output=True, check=True, timeout=90)
    assert "BG_TEST_DONE" in p.stdout and ("<" not in p.stdout or (allow_platform_refusal and "<PROTECT>" in p.stdout)), p.stdout + p.stderr
    return p.stdout


def facts(ship):
    code = ('set st=##class(%SQL.Statement).%ExecDirect(,"SELECT s.uid,s.status,s.estimatedTimeOfArrival,'
            's.actualTimeOfArrival,s.requestedTimeOfArrival,s.committedTimeOfArrival,s.notifyCarrier,l.purchaseOrderLineId,'
            'l.quantityShipped FROM SC_Data.SupplyShipment s JOIN SC_Data.SupplyShipmentLine l ON l.supplyShipmentId=s.uid WHERE s.uid=?","'
            + ship + '") while st.%Next() { write "NATIVE:" for i=1:1:9 { write st.%GetData(i),"|" } write ! }')
    return [line[line.index("NATIVE:")+7:].split("|") for line in iris(code).splitlines() if line.startswith("NATIVE:")]


def set_eta(ts):
    iris('set r=##class(%SQL.Statement).%ExecDirect(,"UPDATE SC_Data.SupplyShipment SET estimatedTimeOfArrival = ? WHERE uid = ?", "' + ts + '","' + REVISED + '")')


def contend_and_refuse(fixture, proof):
    test = subprocess.Popen(["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"],
                            cwd=ROOT, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT)
    try:
        cmd = '''set l=##class(%SQL.Statement).%ExecDirect(,"LOCK TABLE SC_Data.SupplyShipmentLine IN EXCLUSIVE MODE WAIT 2") write !,"LOCKREADY:",l.%SQLCODE,! hang 8
set u=##class(%SQL.Statement).%ExecDirect(,"UNLOCK TABLE SC_Data.SupplyShipmentLine IN EXCLUSIVE MODE IMMEDIATE")
halt
'''
        test.stdin.write(cmd)
        test.stdin.close()
        seen = Queue()
        def wait_ready():
            for line in test.stdout:
                if "LOCKREADY:" in line and line.strip().startswith("LOCKREADY:"):
                    seen.put(line.strip())
        reader = Thread(target=wait_ready, daemon=True)
        reader.start()
        try:
            ready = seen.get(timeout=10)
        except Empty as exc:
            raise AssertionError("Competing native connection did not establish its lock") from exc
        assert ready == "LOCKREADY:0", ready
        refused(cli("apply", fixture, True, proof), "nothing was committed")
    finally:
        try:
            test.wait(timeout=15)
        except subprocess.TimeoutExpired:
            test.kill()
            test.wait()


def cli(action, arg, allow_failure=False, proof=None):
    args = [sys.executable, str(CLI), action, str(arg)]
    if action in ("preview", "apply"):
        args += ["--schema", SCHEMA]
    if proof:
        args += ["--confirm", proof]
    proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=140)
    output = proc.stdout.strip() or proc.stderr.strip()
    try:
        parsed = json.loads(output)
    except json.JSONDecodeError:
        parsed = {"error": output}
    assert bool(proc.returncode) == allow_failure, (args, parsed)
    return parsed


def altered(tmp, original, file, old, new):
    text = original.read_text()
    assert old in text
    target = tmp / file
    target.write_text(text.replace(old, new, 1))
    return target


def refused(result, text):
    assert text.lower() in result.get("error", "").lower(), result


def web_no_upload(fixture):
    auth = "Basic " + base64.b64encode(os.environ.get("IRIS_AUTH", "superuser:SYS").encode()).decode()
    for path, expected in (("/demo/inbound-notice", 400), ("/partner-intake", 404)):
        req = urllib.request.Request(BASE + path, data=fixture.read_bytes(), method="POST",
                                     headers={"Authorization": auth, "Content-Type": "application/xml"})
        try:
            with urllib.request.urlopen(req, timeout=30) as reply:
                raise AssertionError(f"unexpected HTTP {reply.status} for {path}")
        except urllib.error.HTTPError as exc:
            assert exc.code == expected, (path, exc.code, exc.read())


revise, create = FIX / "revise-eta.xml", FIX / "new-despatch.xml"
web_no_upload(revise)
print("PASS public app has no partner upload or arbitrary sample payload")
refused(cli("preview", revise, allow_failure=True), "disabled")
iris('set ^BasketGuard("partnerIntakeEnabled")=1,^BasketGuard("partnerIntakeBuyer")="CRUNCHCO-DEMO",^BasketGuard("asOf")="2026-12-15 08:00:00"')
try:
    account = "BasketGuardIntakeReader"
    password = "Z1!" + secrets.token_urlsafe(16)
    created = iris('zn "%SYS" set sc=##class(Security.Users).Create("' + account +
                   '","%Developer","' + password + '","Disposable intake check","SC","","",0,1) write !,"CREATED:",sc,!')
    assert "CREATED:1" in created, "Could not provision the test-only reader."
    try:
        who = iris('new $roles set sc=$SYSTEM.Security.Login("' + account +
                   '") write !,"LIMITED:",sc,"|",$username,"|",$listfind($listfromstring($roles),"%All"),! ' +
                   'if sc set r=##class(BasketGuard.PartnerIntake).Run("show","") write !,"REFUSED:",r.error,!',
                   allow_platform_refusal=True)
        assert "LIMITED:1|" + account + "|0" in who, who
        assert "authenticated local IRIS operator" in who or "<PROTECT>" in who, who
        print("PASS authenticated reader cannot invoke privileged intake")
    finally:
        iri = iris('zn "%SYS" set sc=##class(Security.Users).Delete("' + account + '") write !,"REMOVED:",sc,!')
        assert "REMOVED:1" in iri, iri
    iris('set ^BasketGuard("demo")=1')
    refused(cli("preview", revise, allow_failure=True), "disabled")
finally:
    iris('kill ^BasketGuard("demo")')
before = facts(REVISED)
assert len(before) == 1 and before[0][2].startswith("2026-12-15"), before
try:
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        wrong_buyer = altered(tmp, revise, "wrong-buyer.xml", "CRUNCHCO-DEMO", "OTHER-BUYER")
        refused(cli("preview", wrong_buyer, allow_failure=True), "buyer")
        wrong_part = altered(tmp, revise, "wrong-part.xml", "PART004", "PART005")
        refused(cli("preview", wrong_part, allow_failure=True), "does not match")
        invalid = altered(tmp, revise, "invalid.xml", "unitCode=\"C62\"", "unitCode=\"unknown\"")
        refused(cli("preview", invalid, allow_failure=True), "invalid value")
        wrong_xml = altered(tmp, revise, "not-ubl.xml", "<cbc:UBLVersionID>2.1</cbc:UBLVersionID>", "<cbc:NoSuchTag/>")
        refused(cli("preview", wrong_xml, allow_failure=True), "OASIS UBL")
        conflicting = altered(tmp, revise, "different.xml", "2026-12-22", "2026-12-23")
        wrong_origin = altered(tmp, create, "wrong-origin.xml", "<cac:DespatchLocation><cbc:ID>SUP-0002", "<cac:DespatchLocation><cbc:ID>SUP-0003")
        refused(cli("preview", wrong_origin, allow_failure=True), "own native location")
        cap = altered(tmp, create, "over-ship.xml", ">60</cbc:DeliveredQuantity>", ">999</cbc:DeliveredQuantity>")
        refused(cli("preview", cap, allow_failure=True), "unshipped purchase quantity")
        plan = cli("preview", revise)
        assert facts(REVISED) == before and plan["state"] == "preview" and plan["mode"] == "update", plan
        assert plan["before"]["estimatedTimeOfArrival"].startswith("2026-12-15") and plan["proposed"]["estimatedTimeOfArrival"].startswith("2026-12-22"), plan
        assert plan["changed"] == 74 and plan["missedBefore"] == plan["missedAfter"] and len(plan["orders"]) == 74, plan
        assert all(r["store"] and r["before"] == "2026-12-15" and r["after"] == "2026-12-16" for r in plan["orders"]), plan
        try:
            set_eta("2026-12-16 09:00:00")
            refused(cli("apply", revise, True, plan["confirmation"]), "preview again")
            assert facts(REVISED)[0][2].startswith("2026-12-16")
        finally:
            set_eta("2026-12-15 09:00:00")
        r = cli("apply", revise, proof=plan["confirmation"])
        assert r["state"] == "applied" and r["appliedBy"] and cli("show", r["key"]) == r, r
        after = facts(REVISED)
        assert after[0][2].startswith("2026-12-22") and after[0][:2] + after[0][3:] == before[0][:2] + before[0][3:], after
        refused(cli("apply", revise, True, plan["confirmation"]), "already has a receipt")
        refused(cli("preview", conflicting, True), "different content")
        try:
            set_eta("2026-12-23 09:00:00")
            refused(cli("undo", r["key"], True), "did not overwrite")
            assert facts(REVISED)[0][2].startswith("2026-12-23")
        finally:
            set_eta("2026-12-22 09:00:00")
        undo = cli("undo", r["key"])
        assert undo["state"] == "undone" and undo["undoneBy"] and facts(REVISED) == before, undo
        assert cli("show", r["key"]) == undo
        refused(cli("undo", r["key"], True), "already undone")
        print("PASS operator ETA apply/preview/stale/duplicates/exact native Undo/durable receipt")
        iris('set ^BasketGuard("asOf")="2026-12-14 08:00:00"')
        plan = cli("preview", create)
        assert plan["state"] == "preview" and plan["mode"] == "create" and not facts(CREATED), plan
        assert plan["changed"] >= 27 and sum(x["before"] > x["after"] for x in plan["orders"] if x["before"] and x["after"]) == 27, plan
        contend_and_refuse(create, plan["confirmation"])
        assert not facts(CREATED), facts(CREATED)
        refused(cli("show", plan["key"], True), "no receipt")
        print("PASS competing native line lock refuses without writing the header, lines or audit")
        r = cli("apply", create, proof=plan["confirmation"])
        assert r["state"] == "applied" and len(r["journal"]) == 2, r
        created = facts(CREATED)
        assert len(created) == 1 and created[0][1] == "Shipped" and created[0][2].startswith("2026-12-14"), created
        assert not any(created[0][3:6]) and created[0][6] == "0" and created[0][7].endswith("-30") and float(created[0][8]) == 60, created
        print("PASS local CREATE of genuine linked native shipment; forecast:", r["changed"], r["missedBefore"], r["missedAfter"])
        u = cli("undo", r["key"])
        assert u["state"] == "undone" and not facts(CREATED) and cli("show", r["key"]) == u, u
        print("PASS create Undo removes both native shipment and linked lines, keeps durable receipt")
finally:
    iris('kill ^BasketGuard("partnerIntakeEnabled"),^BasketGuard("partnerIntakeBuyer") set ^BasketGuard("asOf")="2026-12-14 08:00:00"')
