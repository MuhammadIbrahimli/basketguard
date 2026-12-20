"""Runs only a fixed synthetic physical-arrival receipt in CI's disposable local warehouse."""
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request

import replay as r
TRUCK="d9882c88-e199-4d8b-a7c6-42243814230c"
PART="PART001"

APP=r.APP
CLS="##class(BasketGuardSpike.ReceiptLab)."

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def http(path,method="GET",data=None,extra=None,expected=(200,)):
    hdr={"Authorization":r.AUTH,"Content-Type":"application/json"}
    hdr.update(extra or {})
    req=urllib.request.Request(r.BASE+path,data=None if data is None else json.dumps(data).encode(),headers=hdr,method=method)
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=45) as result:
            code,raw=result.status,result.read()
    except urllib.error.HTTPError as ex:
        code,raw=ex.code,ex.read()
    val=json.loads(raw)
    assert code in expected,(code,path,val)
    return val

def shell(command,as_json=False):
    p=subprocess.run(r.IRI_COMMAND,input=command+'\nwrite !,"RECEIVING-LAB-END",!\nhalt\n',
                     text=True,capture_output=True,check=True,timeout=80)
    assert "RECEIVING-LAB-END" in p.stdout,p.stdout[-3000:]
    if as_json:
        lines=[line.split("RECEIVING:",1)[1] for line in p.stdout.splitlines() if "RECEIVING:{" in line]
        assert len(lines)==1,p.stdout[-4000:]
        return json.loads(lines[0])

def inspect():
    return shell('write !,"RECEIVING:",'+CLS+'Inspect(),!',True)

def plan():
    return http(APP+"/monday")

def wait_state(fn):
    until=time.monotonic()+150
    while time.monotonic()<until:
        val=fn(http(APP+"/decisions",extra={"Sec-Fetch-Site":"same-origin"}))
        if val:
            return val
        time.sleep(2)
    raise ValueError("Native workflow did not settle before the proof budget")

def record(issue, payload, forced=0):
    assert re.fullmatch(r"[0-9A-Fa-f-]{36}",issue)
    payload=json.dumps(payload,separators=(",",":")).replace('"','""')
    text='write !,"RECEIVING:",'+CLS+'Apply("'+issue+'","'+payload+'",'+str(forced)+'),!'
    return shell(text,True)

def main():
    before=inspect()
    print("NATIVE RECEIVING INSTALLED SCHEMA",json.dumps(before["schema"],sort_keys=True))
    assert before["truck"]["uid"]==TRUCK and not before["truck"]["actualTimeOfArrival"]
    print("EXACT NATIVE TRUCK",json.dumps(before["truck"],sort_keys=True))
    print("EXACT NATIVE MANIFEST",json.dumps(before["manifest"],sort_keys=True))
    expected=[(TRUCK+"-10","PART015",60),(TRUCK+"-20","PART002",370),(TRUCK+"-30",PART,440)]
    assert [(x["line"],x["part"],x["shipped"]) for x in before["manifest"]]==expected, "Manifest differs or native line lacks an explicit fixture"
    line=TRUCK+"-30"
    assert not before["lots"]
    case=wait_state(lambda state:next((x for x in state["open"] if x["kind"]=="shortage" and
            x["analysis"]["status"]=="ready" and x["workflow"]["status"]=="waiting"), None))
    assert "Candy Canes" in case["title"],case["title"]
    choice=next(x for x in case["analysis"]["options"] if x["name"]=="Chase Cocoa Ridge Chocolatiers' late truck")
    issue=case["uid"]
    route=APP+"/decisions/"+issue
    http(route,"POST",{"option":str(choice["number"]),"why":"Disposable exact Cocoa Ridge receipt proof"},expected=(202,))
    shell('set ^BasketGuard("supplierResponsesEnabled")=1,^BasketGuardReceiptLab("disposable")=1')
    observed=wait_state(lambda state:next((x for x in state["done"] if x["issue"]==issue),None))
    assert observed["path"]=="workflow" and observed["truckResponse"]["shipment"]==TRUCK
    key=observed["truckResponse"]["localReplyKey"]
    browser={"Origin":r.BASE,"Sec-Fetch-Site":"same-origin","Sec-Fetch-Mode":"same-origin","X-BasketGuard-Reply":key}
    reply=http(route+"/supplier-response/confirmed","POST",{"shipment":TRUCK,
         "etaUTC":"2026-12-14T08:00:00Z","reference":"Fixture operator confirmation, no supplier contacted"},extra=browser)
    assert reply["outcome"]=="confirmed" and reply["shipment"]==TRUCK and not reply["actual"]
    source=inspect()
    assert source["truck"]["requestedTimeOfArrival"]=="2026-12-14T08:00:00Z"
    payload={"shipment":TRUCK,"receiptId":"BG-LAB-DEC14-CANDY","actual":"2026-12-14T08:00:00Z","scope":"synthetic receiving fixture",
             "lines":[
                 {"line":TRUCK+"-10","accepted":0,"rejected":60,"short":0,"lot":"","expiry":""},
                 {"line":TRUCK+"-20","accepted":0,"rejected":0,"short":370,"lot":"","expiry":""},
                 {"line":line,"accepted":420,"rejected":10,"short":10,"lot":"LAB-CANDY-DEC14-001","expiry":"2027-01-18T00:00:00Z"}]}
    def unchanged():
        now=inspect()
        assert now["truck"]==source["truck"] and now["manifest"]==source["manifest"] and not now["lots"],now
    assert record(issue,{**payload,"lines":[payload["lines"][-1]]})["state"]=="blocked"
    unchanged()
    print("PASS untold line refused before native write")
    bad=record(issue,payload,1)
    assert bad["state"]=="blocked" and "forced bad native line rejected after writes" in bad["error"],bad
    unchanged()
    print("PASS forced bad native line rolled back initial actual arrival and accepted inventory")
    accepted=record(issue,payload)
    assert accepted["state"]=="committed-fixture",accepted
    receipt=accepted["receipt"]
    candy=next(x for x in receipt["lines"] if x["part"]==PART)
    assert receipt["noOutboundSubmission"] is True and candy["short"]==10 and candy["observedAtDock"]==430
    after=inspect()
    assert after["truck"]["actualTimeOfArrival"]==payload["actual"] and after["truck"]=={**source["truck"],"actualTimeOfArrival":payload["actual"]}
    assert after["manifest"]==source["manifest"] and len(after["lots"])==1 and after["lots"][0]["quantity"]==420
    assert receipt["after"]["stock"][PART]-receipt["before"]["stock"][PART]==420
    print("PASS actual arrival + 420 native accepted units + 10 rejected + 10 short, 430 at dock; no duplicate forecast or outbound")
    repeat=record(issue,payload)
    assert repeat=={"state":"replayed","receipt":receipt}
    assert record(issue,{**payload,"receiptId":"BG-LAB-ANOTHER-RECEIPT"})["state"]=="blocked"
    assert inspect()==after
    # Remove only the lab receipt index briefly: even without that audit row, a native
    # already-arrived truck must fail closed and not mint a second inventory lot.
    shell('set ^BasketGuardReceiptLab("temp")=^BasketGuardReceiptLab("receipt","'+TRUCK+'") kill ^BasketGuardReceiptLab("receipt","'+TRUCK+'")')
    try:
        assert record(issue,payload)["state"]=="blocked"
        assert inspect()==after
    finally:
        shell('set ^BasketGuardReceiptLab("receipt","'+TRUCK+'")=^BasketGuardReceiptLab("temp") kill ^BasketGuardReceiptLab("temp")')
    print("PASS identical receipt idempotent, conflicting receipt rejected, native prior arrival cannot be re-received")
    blocked=http(route+"/undo","POST",{"why":"A physically arrived fixture truck cannot be unchased"},expected=(409,))
    assert "Nothing changed" in blocked.get("error","") or "Undo did not overwrite" in blocked.get("error",""),blocked
    assert inspect()==after
    print("PASS existing native chase Undo refused after fixture arrival")
    print("BASKETGUARD_NATIVE_RECEIVING_FIXTURE "+json.dumps({"source":"synthetic operator fixture; no real receipt or outbound",
          "evidence":{"run":os.environ["GITHUB_RUN_ID"],"commit":os.environ["GITHUB_SHA"]},"receipt":receipt},sort_keys=True))

if __name__=="__main__":
    main()
