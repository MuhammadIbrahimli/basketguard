"""Disposable verification of an actual IRIS scheduled task and local SCO Production."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from test_partner_production import ROOT, FIXTURE, SCHEMA, TEST_CLASS, facts, iris, reply, run_cli

BOX = "##class(BasketGuard.PartnerProduction.Inbox)."
ACTOR = "superuser"
# This is the documented built-in disposable Compose account, never a live credential.
LOGIN = 'set auth=$SYSTEM.Security.Login("superuser","SYS") '
TASK = "BG_CI_Staged_Despatch"


def local(tail):
    return reply(LOGIN + 'set r=$select(auth:' + BOX + tail + ',1:{"state":"test-login-failed"})')


def stage(file, proof):
    args = [sys.executable, str(ROOT / "scripts/staged_despatch.py"), "stage", "--schema", str(SCHEMA),
            "--confirm", proof, "--terminal-command"]
    p = subprocess.run(args, input=file.read_bytes(), capture_output=True, cwd=ROOT, timeout=30)
    if p.returncode:
        return {"state":"cli-refused", "error":p.stderr.decode().strip()}
    command = p.stdout.decode().strip()
    match = re.fullmatch(r'set r=(##class\(BasketGuard\.PartnerProduction\.Inbox\)\.Stage\("[A-Za-z0-9+/=]+","[a-f0-9]{64}"\)) write !,r\.%ToJSON\(\),!', command)
    assert match, "The checked terminal command was not the staged operation"
    return reply(LOGIN + 'set r=$select(auth:' + match[1] + ',1:{"state":"test-login-failed"})')


def schedule(on):
    if on:
        commands = [
            'zn "%SYS"',
            f'set t=##class(%SYS.Task).%New(),t.Name="{TASK}",t.Description="Disposable staged inbox test"',
            f'set t.NameSpace="SC",t.RunAsUser="{ACTOR}",t.TaskClass="BasketGuard.PartnerProduction.InboxTask"',
            'set t.TimePeriod=0,t.TimePeriodEvery=1,t.StartDate=+$horolog,t.DailyFrequency=1',
            'set t.DailyFrequencyTime=0,t.DailyIncrement=1,t.DailyStartTime=0,t.DailyEndTime=86399',
            'set sc=t.%Save() write !,"BG-SCHEDULE:",$system.Status.IsOK(sc),"|",t.%Id(),! do:$system.Status.IsError(sc) $system.Status.DisplayError(sc)',
        ]
    else:
        commands = ['zn "%SYS"',f'set id=##class(%SYS.Task).FindId("{TASK}")',
                    'set sc=1 if id\'="" set sc=##class(%SYS.Task).%DeleteId(id)',
                    'write !,"BG-SCHEDULE:",$system.Status.IsOK(sc),"|",id,!']
    got = iris("\n".join(commands), "BG-SCHEDULE:")
    assert len(got) == 1 and re.fullmatch(r"1\|[0-9]+", got[0]), got
    return got[0].split("|")[1]


def read(id):
    assert re.fullmatch(r"[A-Fa-f0-9{}-]{36,38}", id)
    return local(f'Read("{id}")')


def latest_asof(day):
    return iris(f'set ^BasketGuard("asOf")="2026-12-{day} 08:00:00"')


def main():
    assert os.environ.get("GITHUB_ACTIONS") == "true", "Disposable CI only"
    assert iris('set sc=$system.OBJ.Load("/opt/basketguard/tests/fixtures/partner/ProductionFacts.cls","ck") write !,"BG-COMPILE:",+sc,!',"BG-COMPILE:")==["1"]
    assert local("Tick()")["state"] == "disabled"
    assert local("Configure(1)")["state"] == "refused"
    baseline = facts()
    assert len(baseline) == 1
    iris('set ^BasketGuard("partnerIntakeEnabled")=1,^BasketGuard("partnerIntakeBuyer")="CRUNCHCO-DEMO"')
    latest_asof(15)
    assert iris(f'set s=##class({TEST_CLASS}).ConfigureHosts(1) write !,"BG-HOSTS:",+s,!',"BG-HOSTS:")==["1"]
    assert run_cli("production-enable")["state"] == "enabled"
    assert 'enabled' == local("Configure(1)")["state"]
    assert re.fullmatch(r"1", iris(LOGIN+'write !,"BG-LOGIN:",auth,!',"BG-LOGIN:")[0])
    assert reply('new $roles set $roles="%Developer" set r='+BOX+'Tick()',
                 allow_permission_refusal=True)["state"] in ("disabled","refused")
    iris('set ^BasketGuard("cloudStart")=1')
    try:
        assert local("Tick()")["state"] == "disabled" and local("Configure(1)")["state"]=="refused"
    finally:
        iris('kill ^BasketGuard("cloudStart")')
    iris('set ^BasketGuard("demo")=1')
    try:
        assert local("Tick()")["state"] == "disabled" and local("Configure(1)")["state"]=="refused"
    finally:
        iris('kill ^BasketGuard("demo")')

    initial = run_cli("preview", FIXTURE)
    token = initial["confirmation"]
    assert "2026-12-15" in str(initial["before"]["estimatedTimeOfArrival"])
    payload = base64.b64encode(FIXTURE.read_bytes()).decode()
    direct=reply(LOGIN+f'set r=##class(BasketGuard.PartnerProduction.Service).ApplyQueued("{payload}","{token}","00000000-0000-0000-0000-000000000000")')
    assert direct["state"] == "refused", direct

    with tempfile.TemporaryDirectory() as tmp:
        invalid = Path(tmp) / "invalid.xml"
        invalid.write_text(FIXTURE.read_text().replace("UBLVersionID", "NonUBLTag"))
        assert stage(invalid,token)["state"] == "cli-refused" and facts() == baseline
        wrong = Path(tmp) / "wrong.xml"
        wrong.write_text(FIXTURE.read_text().replace("PART004", "PART001"))
        assert stage(wrong,token)["state"] == "refused" and facts() == baseline
        assert stage(FIXTURE,"0"*64)["state"] == "refused" and facts() == baseline

        queued = stage(FIXTURE, token)
        assert queued["state"]=="queued" and queued["nativeReceipt"]==initial["key"],queued
        id=queued["id"]
        assert id==queued["correlation"] and queued["approvedBy"].casefold()==ACTOR.casefold(), queued
        assert not any(k in queued for k in ("payload","proof","confirmation"))
        assert stage(FIXTURE,token)["state"]=="refused" and facts()==baseline
        assert read(id) == queued
        assert reply('set r='+BOX+f'Read("{id}")')["state"]=="refused"

        # The timer runs by itself; we never call Tick/RunNow for the accepted notice.
        task_id=schedule(True)
        start=time.monotonic()
        try:
            while time.monotonic()-start < 150:
                now=read(id)
                if now["state"] not in ("queued","dispatching"):
                    break
                time.sleep(2)
            else:
                raise AssertionError("IRIS Task Manager never processed the inbox")
            assert now["state"]=="applied" and now["correlation"]==id,now
            session=str(now["session"])
            assert re.fullmatch(r"[0-9]+",session),now
            trace=reply(f'set r=##class({TEST_CLASS}).Trace({session})')
            assert len(trace)==2 and all(x["correlation"]==id for x in trace),trace
            assert [x["bodyClass"] for x in trace]==["BasketGuard.PartnerProduction.Request","BasketGuard.PartnerProduction.Reply"]
            assert trace[-1]["outcome"]=="applied"
            native=run_cli("show",initial["key"])
            assert native["appliedBy"]==queued["approvedBy"] and native["after"]["uid"]==initial["proposed"]["uid"]
            a,b=baseline[0].split("|"),facts()[0].split("|")
            assert b[2].startswith("2026-12-22") and a[:2]+a[3:]==b[:2]+b[3:]
            assert read(id)==now and stage(FIXTURE,token)["state"]=="refused"
            assert iris('write !,"BG-PAYLOAD:",$data(^BasketGuard("partnerInboxPayload")),!',"BG-PAYLOAD:")==["0"]
        finally:
            assert schedule(False)==task_id
        print("PASS actual native schedule ran on its own, same authenticated operator/correlation and exact ETA-only mutation")
        print("BASKETGUARD_STAGED_INBOX_PROOF",json.dumps({"scope":"disposable schedule only, synthetic notice","receipt":now,
              "trace":trace,"sameOtherNativeFields":True,"jobId":task_id,"elapsedSeconds":round(time.monotonic()-start,2)},sort_keys=True))

        stale = Path(tmp) / "stale.xml"
        stale.write_text(FIXTURE.read_text().replace("BG-OP-ETA-20261215","BG-STAGED-STALE").replace("2026-12-22","2026-12-23"))
        stale_preview=run_cli("preview",stale)
        staged=stage(stale,stale_preview["confirmation"])
        assert staged["state"]=="queued",staged
        latest_asof(16)
        prior=facts()
        assert local("Tick()")["state"]=="refused" and facts()==prior
        assert read(staged["id"])["state"]=="refused" and local("Tick()")["state"]=="idle"

        latest_asof(15)
        staged=stage(stale,run_cli("preview",stale)["confirmation"])
        assert staged["state"]=="queued",staged
        # Recreate the persisted post-consumption marker of an interrupted worker.
        gid=staged["id"]
        assert re.fullmatch(r"[A-Fa-f0-9{}-]{36,38}",gid)
        iris(f'set m={{}}.%FromJSON($get(^BasketGuard("partnerInboxReceipt","{gid}"))),m.state="dispatching" '
             f'set ^BasketGuard("partnerInboxReceipt","{gid}")=m.%ToJSON() kill ^BasketGuard("partnerInboxPayload")')
        assert local("Tick()")["state"]=="review" and facts()==prior
        assert read(gid)["correlation"]==gid and local("Tick()")["state"]=="idle"

        staged=stage(stale,run_cli("preview",stale)["confirmation"])
        assert staged["state"]=="queued",staged
        assert local("Configure(0)")["state"]=="disabled" and read(staged["id"])["state"]=="cancelled"
        assert local("Configure(1)")["state"]=="enabled" and local("Tick()")["state"]=="idle" and facts()==prior

        staged=stage(stale,run_cli("preview",stale)["confirmation"])
        assert staged["state"]=="queued",staged
        iris('set x=$get(^BasketGuard("partnerInboxPayload")) '
             'set ^BasketGuard("partnerInboxPayload")=$listbuild($listget(x,1),$listget(x,2),$listget(x,3)-3600,$listget(x,4),$listget(x,5))')
        assert run_cli("production-disable")["state"]=="disabled"
        assert local("Tick()")["state"]=="expired" and facts()==prior
        assert read(staged["id"])["state"]=="expired"
        assert iris('write !,"BG-PAYLOAD:",$data(^BasketGuard("partnerInboxPayload")),!',"BG-PAYLOAD:")==["0"]
        assert run_cli("production-enable")["state"]=="enabled"
        print("PASS stale approval, interrupted dispatch and disable/re-enable did not retry or change native data")
    assert local("Configure(0)")["state"]=="disabled"
    assert run_cli("production-disable")["state"]=="disabled"
    assert iris(f'set s=##class({TEST_CLASS}).ConfigureHosts(0) write !,"BG-HOSTS:",+s,!',"BG-HOSTS:")==["1"]


if __name__ == "__main__":
    main()
