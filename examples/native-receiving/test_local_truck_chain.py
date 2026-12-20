"""Run one local SCO chain on a clean container. Every notice, reply and count is synthetic."""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from test_local_receiving import A, T, inspect, invoke, payload, read, shell, waitfor, r as core

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from test_partner_production import FIXTURE, HOSTS, TEST_CLASS, iris, reply, run_cli

AS_OF = "2026-12-14 08:00:00"
REVISED = "2026-12-09 09:00:00"
ETA = "estimatedTimeOfArrival"
HEADER = ("uid", "supplierId", "carrierId", "originLocationId", "destinationLocationId", "status",
          "actualShipDate", ETA, "actualTimeOfArrival", "requestedTimeOfArrival", "committedTimeOfArrival",
          "notifyCarrier", "cancelledDateTime", "deliveredDateTime")
LINES = ("uid", "lineNumber", "purchaseOrderLineId", "purchaseOrderId",
         "purchaseOrderLineNumber", "productId", "quantityShipped", "unitOfMeasure")
NOTICE = "BG-CHAIN-COCOA-ETA"
NS = {"a": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
      "b": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"}


def query(columns, table, key, order=""):
    fields = ",".join(columns)
    command = (
        f'set s=##class(%SQL.Statement).%ExecDirect(,"SELECT {fields} FROM {table} '
        f'WHERE {key}=? {order}","{T}") while s.%Next() {{ write !,"BG-NATIVE:" '
        f'for i=1:1:{len(columns)} {{ write s.%GetData(i),"|" }} write ! }}'
    )
    return [dict(zip(columns, row.split("|")[:-1], strict=True)) for row in iris(command, "BG-NATIVE:")]


def native():
    trucks = query(HEADER, "SC_Data.SupplyShipment", "uid")
    assert len(trucks) == 1, "The selected truck is not uniquely identifiable"
    truck = trucks[0]
    for field in ("actualShipDate", ETA, "actualTimeOfArrival", "requestedTimeOfArrival", "committedTimeOfArrival"):
        if truck[field]:
            truck[field] = datetime.fromisoformat(truck[field]).strftime("%Y-%m-%d %H:%M:%S")
    lines = query(LINES, "SC_Data.SupplyShipmentLine", "supplyShipmentId", "ORDER BY lineNumber")
    for line in lines:
        qty = Decimal(line["quantityShipped"])
        assert qty > 0 and qty == qty.to_integral_value(), line
        line["quantityShipped"] = str(int(qty))
    return truck, lines


def sql_count(table):
    return iris(f'set s=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM {table}") '
                'if s.%Next() write !,"BG-COUNT:",s.%GetData(1),!', "BG-COUNT:")[0]


def assert_compile(path):
    assert iris(f'set sc=$system.OBJ.Load("{path}","ck") write !,"BG-COMPILE:",+sc,!', "BG-COMPILE:") == ["1"], path


def set_hosts(enable):
    val = 1 if enable else 0
    assert iris(f'set s=##class({TEST_CLASS}).ConfigureHosts({val}) write !,"BG-HOST:",+s,!', "BG-HOST:") == ["1"]


def write_notice(path, truck, lines):
    root = ET.parse(FIXTURE).getroot()
    link = "a:PartyIdentification/b:ID"
    d = "a:Shipment/a:Delivery/"
    e = d + "a:EstimatedDeliveryPeriod/"
    o = d + "a:Despatch/"
    shipped_date, shipped_time = truck["actualShipDate"].split(" ")
    values = {
        "b:ID": NOTICE, "b:IssueDate": truck[ETA][:10],
        "b:Note": "Synthetic BasketGuard CI fixture; not from or sent to a supplier.",
        "a:DespatchSupplierParty/a:Party/" + link: truck["supplierId"],
        "a:DeliveryCustomerParty/a:Party/" + link: "CRUNCHCO-DEMO",
        "a:Shipment/b:ID": truck["uid"],
        "a:Shipment/a:ShipmentStage/a:CarrierParty/" + link: truck["carrierId"],
        d + "a:DeliveryLocation/b:ID": truck["destinationLocationId"],
        e + "b:StartDate": REVISED[:10], e + "b:StartTime": REVISED[11:],
        o + "b:ActualDespatchDate": shipped_date, o + "b:ActualDespatchTime": shipped_time,
        o + "a:DespatchLocation/b:ID": truck["originLocationId"],
    }
    for k, v in values.items():
        assert v, f"Missing required existing notice field {k}"
        root.find(k, NS).text = v
    template = root.find("a:DespatchLine", NS)
    root.remove(template)
    for line in lines:
        assert line["unitOfMeasure"] == "Each"
        node = deepcopy(template)
        for k, v in {
            "b:ID": line["lineNumber"],
            "b:DeliveredQuantity": line["quantityShipped"],
            "a:OrderLineReference/b:LineID": line["purchaseOrderLineNumber"],
            "a:OrderLineReference/a:OrderReference/b:ID": line["purchaseOrderId"],
            "a:Item/a:BuyersItemIdentification/b:ID": line["productId"],
        }.items():
            node.find(k, NS).text = v
        root.append(node)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def ready_shortage(state):
    return next((x for x in state["open"] if x["kind"] == "shortage" and
                 x["analysis"]["status"] == "ready" and x["workflow"]["status"] == "waiting"), None)


def chase(card):
    return next(x for x in card["analysis"]["options"] if
                x["name"] == "Chase Cocoa Ridge Chocolatiers' late truck")


def selected_truck(option):
    choices = invoke("##class(BasketGuard.Decisions).CasesJSON")["cases"]
    case = next(x for x in choices if x["kind"] == "shortage")
    assert case["objectId"] == "PART001", "The shortage is not for Candy Canes"
    plan = next(x for x in case["options"] if str(x["number"]) == str(option["number"]))
    assert plan["name"] == option["name"]
    assert (plan["action"]["shipment"], plan["action"]["supplierId"], plan["action"]["arrives"]) == (T, "SUP-0003", "2026-12-14"), plan
    return plan


def record(body):
    return invoke("##class(BasketGuard.Receiving).ReceiveJSON", json.dumps(body, separators=(",", ":")))


def timeline(issue, shipment=T, notice="", state="verified"):
    cmd = [sys.executable, str(ROOT/"scripts/truck_timeline.py"), shipment, "--issue", issue]
    if notice:
        cmd += ["--ubl-key", notice]
    output = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=140)
    assert bool(output.returncode) == (state != "verified"), (output.returncode, output.stdout, output.stderr)
    value = json.loads(output.stdout)
    assert value["state"] == state, value
    return value


def main(check_outbox=None, scheduled_apply=None):
    assert os.environ.get("GITHUB_ACTIONS") == "true", "Run only in the disposable workflow"
    assert_compile("/opt/basketguard/tests/fixtures/partner/ProductionFacts.cls")
    assert_compile("/opt/basketguard/examples/native-receiving/ReceivingFault.cls")
    before_hosts = reply(f"set r=##class({TEST_CLASS}).Hosts()")
    assert all(x["name"] not in HOSTS for x in before_hosts), "Run only on a fresh disposable installation"
    assert iris('write !,"BG-SCOPE:",+$get(^BasketGuard("demo")),"|",+$get(^BasketGuard("cloudStart")),!', "BG-SCOPE:") == ["0|0"]
    iris('set ^BasketGuard("partnerIntakeEnabled")=1,^BasketGuard("partnerIntakeBuyer")="CRUNCHCO-DEMO",'
         '^BasketGuard("receivingEnabled")=1,^BasketGuard("supplierResponsesEnabled")=1')
    assert iris('write !,"BG-ASOF:",##class(BasketGuard.Util).AsOf(),!', "BG-ASOF:") == [AS_OF]
    initial = inspect()
    truck, manifest = native()
    assert truck["status"] == "Shipped" and truck[ETA] == "2026-12-08 09:00:00"
    assert not any(truck[k] for k in ("actualTimeOfArrival", "deliveredDateTime", "cancelledDateTime"))
    assert set((l["productId"],int(l["quantityShipped"])) for l in manifest) == {
        ("PART015",60), ("PART002",370), ("PART001",440)}
    assert initial["auditCount"] == 0 and not initial["lot"]
    counts = {table: sql_count("SC_Data." + table) for table in ("SupplyShipment", "SupplyShipmentLine", "PurchaseOrder", "PurchaseOrderLine")}
    original = waitfor(ready_shortage)
    before_issue = original["uid"]
    assert timeline(before_issue,state="unmatched")["state"] == "unmatched"
    for headers,codes in (({"Authorization":core.AUTH},(404,)),({},(401,403,404))):
        try:
            with urlopen(Request(core.BASE+A+"/truck-timeline",headers=headers),timeout=20):
                raise AssertionError("Local history must not have an HTTP route")
        except HTTPError as exc:
            assert exc.code in codes, exc.code
    account="BasketGuardTimelineReader"
    password="Z1!"+secrets.token_urlsafe(16)
    created=shell('zn "%SYS" set sc=##class(Security.Users).Create("'+account+'","%Developer","'+password+
                  '","Disposable timeline check","SC","","",0,1) write !,"BG-CREATE:",+sc,!')
    assert "BG-CREATE:1" in created, "Could not create disposable low-privilege account"
    try:
        target='##class(BasketGuard.TruckTimeline).Read("'+T+'","'+before_issue+'","")'
        limited=shell('new $roles set sc=$SYSTEM.Security.Login("'+account+'") '
                      'write !,"BG-ROLE:",+sc,"|",$username,"|",$listfind($listfromstring($roles),"%All"),! '
                      'if sc set r='+target+' write !,"BG-RESULT:",r.state,!')
        assert "BG-ROLE:1|"+account+"|0" in limited and ("BG-RESULT:blocked" in limited or "<PROTECT>" in limited)
    finally:
        deleted=shell('zn "%SYS" set sc=##class(Security.Users).Delete("'+account+'") write !,"BG-DELETE:",+sc,!')
        assert "BG-DELETE:1" in deleted, "Could not remove disposable low-privilege account"
    iris('set ^BasketGuard("demo")=1')
    try:
        assert timeline(before_issue,state="blocked")["state"] == "blocked"
    finally:
        iris('kill ^BasketGuard("demo")')
    before_option = selected_truck(chase(original))
    # Bind the supported chase to this exact truck before submitting any notice.
    set_hosts(True)
    try:
        assert run_cli("production-enable")["state"] == "enabled"
        with TemporaryDirectory() as tmp:
            doc = Path(tmp) / "synthetic-cocoa.xml"
            write_notice(doc, truck, manifest)
            original_doc = doc.read_bytes()
            doc_sha = sha256(original_doc).hexdigest()
            preview = run_cli("preview", doc)
            assert preview["mode"] == "update" and preview["proposed"]["uid"] == T
            assert native() == (truck, manifest)
            applied = (scheduled_apply(doc, preview) if scheduled_apply is not None
                       else run_cli("apply", doc, preview["confirmation"], production=True))
            assert applied["state"] == "applied" and applied["key"] == preview["key"], applied
        updated, same_lines = native()
        assert updated == {**truck, ETA:REVISED} and same_lines == manifest
        saved = run_cli("show", applied["key"])
        assert saved["documentSha256"] == doc_sha and saved["after"]["uid"] == T
        if scheduled_apply is None:
            assert "not sent" in applied["acknowledgment"] and "not a physical receipt" in applied["acknowledgment"]
        else:
            assert "no partner delivery or physical receipt" in applied["acknowledgment"]
        session = str(applied["session"])
        assert re.fullmatch("[0-9]+", session)
        trace = reply(f"set r=##class({TEST_CLASS}).Trace({session})")
        assert len(trace) == 2 and all(event["correlation"] == applied["correlation"] for event in trace)
        assert [event["bodyClass"] for event in trace] == [
            "BasketGuard.PartnerProduction.Request","BasketGuard.PartnerProduction.Reply"]
        print("PASS schema-valid synthetic Production route, ETA only, exact manifest unchanged", flush=True)

        current = waitfor(ready_shortage)
        option = chase(current)
        # Refresh: changed native data may legitimately replace the stale Issue.
        # A renewed Issue is acceptable only for the exact same SKU, option and truck.
        renewed_option = selected_truck(option)
        assert str(renewed_option["number"]) == str(before_option["number"])
        uid = current["uid"]
        road = A + "/decisions/" + uid
        read(road, "POST", {"option": str(option["number"]), "why": "Synthetic CI chase after exact local ETA amendment"}, 202)
        decision = waitfor(lambda state: next((x for x in state["done"] if x["issue"] == uid), None))
        assert decision["path"] == "workflow" and decision["truckResponse"]["shipment"] == T
        pre=timeline(uid,notice=applied["key"])
        assert pre["native"]["actualArrivalUTC"] is None and pre["receiving"]["state"]=="no-linked-receiving-audit"
        assert pre["supplierReply"]["state"]=="no-operator-reply" and pre["ubl"]["state"]=="applied"
        assert timeline(uid,shipment="BG-NONEXISTENT",state="unmatched")["state"]=="unmatched"
        assert timeline("BG-NONEXISTENT",state="unmatched")["state"]=="unmatched"
        assert timeline(uid,notice="0"*64)["ubl"]=={"state":"unmatched"}
        # Deliberately scoped negative fixture: a real stored audit key whose
        # receipt identifies a different existing native shipment. Never ingest it.
        other_ship="99571a54-2447-4517-bc51-04cd31d803c3"
        assert len(iris('set s=##class(%SQL.Statement).%ExecDirect(,"SELECT uid FROM SC_Data.SupplyShipment WHERE %EXACT(uid)=?","'+other_ship+'") if s.%Next() write !,"BG-OTHER:",s.%GetData(1),!',"BG-OTHER:"))==1
        other_key=sha256(b"timeline-other-shipment-test-only").hexdigest()
        other={"key":other_key,"state":"applied","proposed":{"uid":other_ship},
               "after":{"uid":other_ship,"estimatedTimeOfArrival":REVISED},"appliedAt":saved["appliedAt"]}
        escaped=json.dumps(other,separators=(",",":")).replace('"','""')
        audit_slot='^BasketGuard("partnerIntake","'+other_key+'")'
        iris('set '+audit_slot+'="'+escaped+'"')
        try:
            assert run_cli("show",other_key)==other and timeline(uid,notice=other_key)["ubl"]=={"state":"unmatched"}
        finally:
            iris('kill '+audit_slot)
        duplicates=iris('set d=##class(BasketGuard.Data.Decision).%New(),d.issueUid="'+uid+'" '
                        'set s=d.%Save() write !,"BG-DUP:",+s,"|",d.%Id(),!',"BG-DUP:")
        assert len(duplicates)==1 and re.fullmatch(r"1\|[0-9]+",duplicates[0])
        copied = duplicates[0].split("|",1)[1]
        try:
            assert timeline(uid,state="blocked")["state"]=="blocked"
        finally:
            assert iris('set s=##class(BasketGuard.Data.Decision).%DeleteId('+copied+') write !,"BG-DEL:",+s,!','BG-DEL:')==["1"]
        # Verify the exact recorded link, not a guessed continuation of a replaced Issue.
        replaced = read(road+"/undo","POST",{"why":"Synthetic timeline replacement verification"})
        replacement = replaced["reopenedIssue"]
        old_uid = uid
        old = timeline(old_uid)
        assert old["decision"]["state"]=="undone" and old["decision"]["replacementIssue"]==replacement
        assert timeline(replacement,state="unmatched")["state"]=="unmatched"
        current=waitfor(lambda st: next((c for c in st["open"] if c["uid"]==replacement and
                        c["analysis"]["status"]=="ready" and c["workflow"]["status"]=="waiting"),None))
        option=chase(current)
        selected_truck(option)
        uid=replacement
        road=A+"/decisions/"+uid
        read(road,"POST",{"option":str(option["number"]),"why":"Synthetic replacement chase"},202)
        waitfor(lambda st: next((d for d in st["done"] if d["issue"]==uid),None))
        chased, _ = native()
        assert chased[ETA] == REVISED and chased["requestedTimeOfArrival"] == AS_OF and not chased["actualTimeOfArrival"]
        body = payload(uid)
        assert record(body)["state"] == "blocked", "No local supplier confirmation yet"
        response = invoke("##class(BasketGuard.Decisions).RecordSupplierResponse",uid,"confirmed","2026-12-14T08:00:00Z",
                          "Synthetic CI operator-observed reply only",object_result=True)
        assert response.get("outcome") == "confirmed" and response.get("shipment") == T and not response.get("sample")
        reported=timeline(uid)
        assert reported["supplierReply"]["state"]=="operator-reported-confirmed"
        assert reported["native"]["actualArrivalUTC"] is None and reported["receiving"]["state"]=="no-linked-receiving-audit"
        before = inspect()
        assert before["truck"]["actualTimeOfArrival"] is None and before["auditCount"] == 0
        incomplete = {**body, "lines": body["lines"][1:]}
        for attempt in range(4):
            denied = record(incomplete)
            after_denial = inspect()
            changed = [field for field in sorted(before.keys() | after_denial.keys())
                       if before.get(field) != after_denial.get(field)]
            assert not changed, {"protectedSnapshotFieldsChanged": changed}
            if denied.get("state") != "busy":
                break
            # A known zero-wait lock refusal exits before the receipt transaction.
            # Retrying this negative fixture only verifies the actual manifest check.
            print("Receipt fixture: pre-transaction busy; full snapshot unchanged", flush=True)
            time.sleep(0.5)
        assert denied.get("state") == "blocked", {"partialManifestState": denied.get("state")}
        assert "Account for every native line" in denied.get("error", ""), "Missing manifest must be the refusal reason"
        received = record(body)
        assert received["state"] == "recorded", received
        receipt = received["receipt"]
        after = inspect()
        assert after["truck"] == {**before["truck"], "actualTimeOfArrival":body["actualUTC"]}
        assert after["manifest"] == before["manifest"] == initial["manifest"]
        assert after["auditCount"] == 1 and len(after["lot"]) == 1 and after["lot"][0]["quantity"] == 420
        assert after["stock"] == {**before["stock"], "PART001":490}
        assert all(after["inbound"][sku] == [x for x in before["inbound"][sku] if x[1] != T] for sku in after["inbound"])
        assert receipt["issueUid"] == uid and receipt["shipmentUid"] == T
        assert receipt["plan"]["PART001"] == {"eligibleStockBefore":70,"eligibleStockAfter":490,"removedInTransit":440,"thisTruckFutureInbound":0}
        assert not receipt["replacementCreated"] and all(x["remainingUndispatched"] == 0 for x in receipt["unchangedPOBalances"].values())
        view=timeline(uid,notice=applied["key"])
        good=next(line for line in view["receiving"]["lines"] if line["partId"]=="PART001")
        assert view["receiving"]["state"]=="local-receipt-recorded" and view["native"]["actualArrivalUTC"]==body["actualUTC"]
        assert (good["shipped"],good["observed"],good["accepted"],good["rejected"],good["short"])==(440,430,420,10,10)
        assert timeline(old_uid)["receiving"]=={"state":"receipt-audited-under-another-issue"}
        assert not any(banned in json.dumps(view) for banned in (applied["key"],receipt["receiptId"],"operator-observed reply","localReplyKey","documentSha256"))
        assert record(body) == {"state":"replayed","receipt":receipt}
        assert timeline(uid,notice=applied["key"])==view
        print("PASS local timeline: exact joins, missing/ambiguous identities, old Issue, partial/duplicate receipt and access boundary",flush=True)
        assert run_cli("undo",applied["key"],error=True)["state"] == "refused"
        assert read(road + "/undo", "POST", {"why":"Synthetic chain arrived; old chase cannot undo stock"}, 409).get("error")
        assert inspect() == after and run_cli("show",applied["key"]) == saved
        assert all(sql_count("SC_Data." + table) == count for table, count in counts.items())
        print("PASS native Workflow, local confirmation and receipt on one truck; zero double count, no new PO/shipment; both prior Undo paths refused",flush=True)
        output = {
            "scope":"Disposable native SCO synthetic sample; no actual supplier contact, message delivery, dock activity or replenishment",
            "jobRun":os.environ.get("GITHUB_RUN_ID"), "testedCommit":os.environ.get("GITHUB_SHA"), "asOf":AS_OF,
            "truck":T, "manifest":manifest, "issueBeforeEstimateRevision":before_issue, "issue":uid, "workflowOption":option["number"],
            "notice":{"id":NOTICE,"hash":doc_sha,"nativeSession":session,"correlation":applied["correlation"],
                      "oldETA":truck[ETA],"amendedETA":REVISED,"auditKey":applied["key"],"trace":trace},
            "receipt":receipt,"unchangedNativeTableCounts":counts,"bothEarlierUndosRefused":True,
            "crossCheck":"These IDs are independently joined in this test artifact, not persisted as a new product workflow record",
        }
        if check_outbox is not None:
            output["localReceiptAdvice"] = check_outbox(receipt, after, applied["key"], original_doc)
        if scheduled_apply is not None:
            output["scheduledInbound"] = applied["scheduledProof"]
        Path(os.environ["CHAIN_PROOF_OUTPUT"]).write_text(json.dumps(output,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    finally:
        assert run_cli("production-disable")["state"] == "disabled"
        set_hosts(False)
        assert reply(f"set r=##class({TEST_CLASS}).Hosts()") == before_hosts
        iris('kill ^BasketGuard("partnerIntakeEnabled"),^BasketGuard("partnerIntakeBuyer"),'
             '^BasketGuard("receivingEnabled"),^BasketGuard("supplierResponsesEnabled")')


if __name__ == "__main__":
    main()
