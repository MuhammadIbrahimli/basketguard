"""One actual native product receiving acceptance run, using explicitly synthetic dock observations."""
from concurrent.futures import ThreadPoolExecutor
import json
import queue
import secrets
import threading
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"native-sam"))
import replay as r

T="d9882c88-e199-4d8b-a7c6-42243814230c"
REC="LAB-DEC14-CANDY"
A=r.APP

def read(path, method="GET", data=None, expected=200):
    req=urllib.request.Request(r.BASE+path,headers={"Authorization":r.AUTH,"Content-Type":"application/json"},
             method=method,data=None if data is None else json.dumps(data).encode())
    try:
        with urllib.request.urlopen(req,timeout=30) as res:
            status,raw=res.status,res.read()
    except urllib.error.HTTPError as ex:
        status,raw=ex.code,ex.read()
    j=json.loads(raw)
    assert status==expected,(status,path,j)
    return j

def shell(text, capture=False):
    p=subprocess.run(r.IRI_COMMAND,input=text+'\nwrite !,"NATIVE-RECEIVING-END",!\nhalt\n',
                      text=True,capture_output=True,check=True,timeout=80)
    assert "NATIVE-RECEIVING-END" in p.stdout,p.stdout[-3800:]
    if capture:
        rows=[line.split("RECEIVING:",1)[1] for line in p.stdout.splitlines() if "RECEIVING:{" in line]
        assert len(rows)==1,p.stdout[-4200:]
        return json.loads(rows[0])
    return p.stdout

def invoke(method, *args, prefix="", object_result=False):
    quote=lambda s:'"'+s.replace('"','""')+'"'
    call=method+"("+",".join(map(quote,args))+")"+(".%ToJSON()" if object_result else "")
    return shell(prefix+'write !,"RECEIVING:",'+call+",!",True)

def waitfor(p):
    until=time.monotonic()+150
    while time.monotonic()<until:
        row=p(read(A+"/decisions"))
        if row: return row
        time.sleep(2)
    raise AssertionError("Native issue/decision was not ready")

def inspect():
    return invoke("##class(BasketGuardSpike.ReceivingFault).State",T,REC)

def payload(issue):
    base="2f68421d-1b40-48d9-ad24-8b4606521a6e"
    def line(i,sku,q,obs,ok,rej,short,lot="",exp="",why_rej="",why_short=""):
        return {"lineUid":T+"-"+str(i),"partId":sku,"poLineUid":base+"-"+str(i),"shipped":q,"observed":obs,
                "accepted":ok,"rejected":rej,"short":short,"lot":lot,"expiryUTC":exp,
                "rejectionReason":why_rej,"shortReason":why_short}
    return {"receiptId":REC,"issueUid":issue,"shipmentUid":T,"actualUTC":"2026-12-14T08:00:00Z","lines":[
        line(10,"PART015",60,60,0,60,0,why_rej="Synthetic fixture: condition failed."),
        line(20,"PART002",370,0,0,0,370,why_short="Synthetic fixture: this line was not observed."),
        line(30,"PART001",440,430,420,10,10,"LAB-CANDY-DEC14-001","2027-01-18T00:00:00Z",
             "Synthetic fixture: 10 damaged units.", "Synthetic fixture: 10 units not observed.")]}

def main():
    method="##class(BasketGuard.Receiving).ReceiveJSON"
    assert "disabled" in invoke(method,"{}")["error"]
    shell('set ^BasketGuard("receivingEnabled")=1,^BasketGuard("supplierResponsesEnabled")=1')
    account="BasketGuardReceivingReader"
    pwd="Z1!"+secrets.token_urlsafe(16)
    create=shell('zn "%SYS" set sc=##class(Security.Users).Create("'+account+'","%Developer","'+pwd+'","Disposable receiving check","SC","","",0,1) write !,"CREATED:",sc,!')
    assert "CREATED:1" in create
    try:
        role=shell('new $roles set sc=$SYSTEM.Security.Login("'+account+'") write !,"LIMITED:",sc,"|",$username,"|",$listfind($listfromstring($roles),"%All"),! '
                   'if sc write !,"READER:",##class(BasketGuard.Receiving).ReceiveJSON("{}"),!')
        assert "LIMITED:1|"+account+"|0" in role,role
        assert "disabled" in role or "<PROTECT>" in role,role
    finally:
        deleted=shell('zn "%SYS" set sc=##class(Security.Users).Delete("'+account+'") write !,"REMOVED:",sc,!')
        assert "REMOVED:1" in deleted
    for flag in ("demo","cloudStart"):
        assert "disabled" in invoke(method,"{}",prefix='set ^BasketGuard("'+flag+'")=1\n')["error"]
        shell('kill ^BasketGuard("'+flag+'")')
    assert all("receiv" not in path.lower() for path in read(A+"/openapi.json")["paths"])
    print("PASS no HTTP receiving route; default-off, non-%All, demo and cloud blocked")
    initial=inspect()
    assert initial["truck"]["actualTimeOfArrival"] is None and initial["auditCount"]==0
    assert [(x["partId"],x["shipped"]) for x in initial["manifest"]]==[("PART015",60),("PART002",370),("PART001",440)]
    issue=waitfor(lambda s:next((c for c in s["open"] if c["kind"]=="shortage" and c["analysis"]["status"]=="ready" and c["workflow"]["status"]=="waiting"),None))
    uid=issue["uid"]
    body=payload(uid)
    receive=lambda value:invoke(method,json.dumps(value,separators=(",",":")))
    assert receive(body)["state"]=="blocked"     # Native Issue is still open and no reply exists.
    option=next(o for o in issue["analysis"]["options"] if o["name"]=="Chase Cocoa Ridge Chocolatiers' late truck")
    road=A+"/decisions/"+uid
    read(road,"POST",{"option":str(option["number"]),"why":"Disposable proof for the selected truck"},202)
    prior=waitfor(lambda s:next((c for c in s["done"] if c["issue"]==uid),None))
    assert prior["truckResponse"]["shipment"]==T and prior["path"]=="workflow"
    assert receive(body)["state"]=="blocked"     # Closed is insufficient without exact confirmed reply.
    reply=invoke("##class(BasketGuard.Decisions).RecordSupplierResponse",uid,"confirmed","2026-12-14T08:00:00Z","Synthetic operator-observed reply only",object_result=True)
    assert reply.get("outcome")=="confirmed" and reply.get("shipment")==T and not reply.get("sample"),reply
    before=inspect()
    assert before["auditCount"]==0 and not before["lot"]
    invalid=[{**body,"shipmentUid":"wrong-truck"},{**body,"actualUTC":"2026-12-15T08:00:00Z"},
             {**body,"lines":[body["lines"][-1]]},
             {**body,"lines":[*body["lines"][:-1],{**body["lines"][-1],"expiryUTC":"2026-12-31T08:00:00Z"}]},
             {**body,"lines":[*body["lines"][:-1],{**body["lines"][-1],"rejectionReason":""}]},
             {**body,"lines":[*body["lines"][:-1],{**body["lines"][-1],"poLineUid":"wrong-order-line"}]}]
    for fixture in invalid:
        assert receive(fixture)["state"]=="blocked"
    assert inspect()==before
    print("PASS missing line, false truck/PO, date, expired eligibility and incomplete evidence rejected before write")
    runner = subprocess.Popen(r.IRI_COMMAND, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    signals = queue.Queue()
    reader = threading.Thread(target=lambda:[signals.put(s) for s in runner.stdout], daemon=True)
    reader.start()
    runner.stdin.write("do ##class(BasketGuardSpike.ReceivingFault).HoldInventory()\nhalt\n")
    runner.stdin.close()
    while True:
        line = signals.get(timeout=15)
        if "NATIVE-INVENTORY-EXCLUSIVE" in line:
            break
    decoy_uid = "BG-CI-SAME-WAREHOUSE-LOT"
    decoy = {"uid":decoy_uid,"productId":"PART001","siteLocationId":"LOC-WARE-001","lotNumber":"LAB-CANDY-DEC14-001",
             "quantity":1,"quantityUom":"Each","expirationDate":"2027-01-18T00:00:00Z"}
    decoy_json = json.dumps(decoy,separators=(",",":")).replace('"','""')
    writer_cmd = 'set err=##class(BasketGuard.DataApi).Call("Create","ProductInventory","","'+decoy_json+'") write !,"RECEIVING:",{"error":(err)}.%ToJSON(),!'
    with ThreadPoolExecutor(max_workers=1) as pool:
        write_job = pool.submit(shell,writer_cmd,True)
        moment = time.monotonic()
        got = receive(body)
        assert got["state"]=="blocked" and time.monotonic()-moment<8,got
        assert runner.poll() is None, "Fixture must still be holding the actual native table lock"
        assert not write_job.done() or write_job.result()["error"], "Raw native Data API unexpectedly bypassed the inventory lock"
        runner.wait(timeout=25)
        result=write_job.result(timeout=35)
    if result["error"]:
        assert not shell(writer_cmd,True)["error"],result
    try:
        assert receive(body)["state"]=="blocked", "A separately committed duplicate-label native lot must be rejected"
    finally:
        delerr=shell('set err=##class(BasketGuard.DataApi).Call("Delete","ProductInventory","'+decoy_uid+'","") write !,"RECEIVING:",{"error":(err)}.%ToJSON(),!',True)
        assert not delerr["error"],delerr
    assert inspect()==before
    print("PASS bounded native inventory contention, native Data API did not bypass lock, existing business lot refused")

    forced=invoke("##class(BasketGuardSpike.ReceivingFault).Forced",json.dumps(body,separators=(",",":")))
    assert forced["state"]=="blocked" and "FORCED_NATIVE_FAILURE" in forced["error"],forced
    assert inspect()==before
    print("PASS actual and first native accepted lot rolled back after forced invalid second native insert")
    applied=receive(body)
    assert applied["state"]=="recorded",applied
    proof=applied["receipt"]
    after=inspect()
    assert after["truck"]=={**before["truck"],"actualTimeOfArrival":body["actualUTC"]}
    assert after["manifest"]==before["manifest"] and after["auditCount"]==1 and len(after["lot"])==1 and after["lot"][0]["quantity"]==420
    assert after["stock"]=={**before["stock"],"PART001":490}
    assert all(after["inbound"][sku]==[x for x in before["inbound"][sku] if x[1]!=T] for sku in after["inbound"])
    assert proof["status"]=="not sent / local reconciliation" and not proof["replacementCreated"]
    assert all(x["remainingUndispatched"]==0 for x in proof["unchangedPOBalances"].values())
    assert proof["plan"]["PART001"]=={"eligibleStockBefore":70,"eligibleStockAfter":490,"removedInTransit":440,"thisTruckFutureInbound":0}
    assert receive({**body,"lines":list(reversed(body["lines"]))})=={"state":"replayed","receipt":proof}
    assert receive({**body,"receiptId":"DIFFERENT-RECEIPT"})["state"]=="blocked"
    assert read(road+"/undo","POST",{"why":"Cannot undo a physically arrived fixture truck"},409).get("error")
    assert inspect()==after
    print("PASS accepted 420 once, 10 rejected and 10 short; native history unchanged, audit immutable, no immediate replenishment; chase Undo refused")
    print("BASKETGUARD_LOCAL_RECEIVING_EVIDENCE",json.dumps({"scope":"disposable synthetic operator test","receipt":proof},sort_keys=True))

if __name__=="__main__":
    main()
