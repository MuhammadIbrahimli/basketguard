"""Live-demo image only: four visitors at once on the three separate SCO warehouses.

Run against the Developer Cloud image (see the cloud-warehouses CI job):
    python3 tests/test_warehouses.py http://localhost:52773
"""
import http.cookiejar
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:52773").rstrip("/")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def visitor():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), NoRedirect)


def call(op, path, method="GET", body=None):
    req = urllib.request.Request(BASE + path, method=method, headers={"Content-Type": "application/json"},
                                 data=None if body is None else json.dumps(body).encode())
    try:
        r = op.open(req, timeout=120)
        return r.status, r.headers.get("Location"), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location"), e.read().decode()


fails = 0


def check(name, ok, info=""):
    global fails
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  " + str(info)))
    fails += not ok


def decision_state(op, app):
    code, _, body = call(op, app + "/decisions")
    if code != 200:
        raise RuntimeError(f"{app}/decisions returned {code}: {body[:300]}")
    return json.loads(body)


def decide(op, app, kind, reason, option="1"):
    """Choose an option (1 by default) on the open issue of this kind and wait for SCO's workflow to finish it."""
    for _ in range(60):
        state = decision_state(op, app)
        issues = [i for i in state.get("open", []) if i.get("kind") == kind]
        if issues and issues[0].get("workflow", {}).get("status") == "waiting":
            break
        time.sleep(3)
    else:
        return None, "the issue never reached the Workflow Inbox"
    uid = issues[0]["uid"]
    if app == "/api/basketguard" and os.environ.get("BG_TEST_LEGACY_WORKFLOW_FLAG") == "bgc":
        # Reproduce the contradictory old timeout marker on a genuinely linked
        # Inbox task. CI container only; normal HTTP tests never access IRIS this way.
        aid = int(issues[0]["analysis"]["analysisId"])
        if not re.fullmatch(r"[A-Za-z0-9_-]+", uid):
            raise RuntimeError("Unexpected native issue UID")
        command = f'''set uid="{uid}", aid={aid}, sc=0
set r=##class(%SQL.Statement).%ExecDirect(,"SELECT ID FROM SC_Data.Issue WHERE uid = ?",uid)
if r.%Next() {{ set i=##class(SC.Data.Issue).%OpenId(r.ID), a=##class(BasketGuard.Decisions).LatestAnalysis(i), sc=(a.%Id()=aid) }}
if sc set saved=$get(^BasketGuard("workflowLinked",uid,aid)), id=a.workflowId
if sc kill ^BasketGuard("workflowLinked",uid,aid)
if sc set right=##class(BasketGuard.Workflow).HasLinkedTask(uid,a), wrongIssue=##class(BasketGuard.Workflow).HasLinkedTask(uid_"-not-this-issue",a)
if sc set a.workflowId=999999999, wrongTask=##class(BasketGuard.Workflow).HasLinkedTask(uid,a), a.workflowId=id
if sc,(saved'="") set ^BasketGuard("workflowLinked",uid,aid)=saved
if sc set old=##class(BasketGuard.Decisions).FinalizeWorkflow(uid,aid+100000,"1","superuser","CI intentionally stale")
if sc set sc=right&&'wrongIssue&&'wrongTask&&($system.Status.GetErrorText(old)["A newer SCO analysis replaced")
if sc set ^BasketGuard("workflowUnavailable",aid)=1
if sc write !,"LEGACY MARKER AND NEGATIVE LINK CHECKS PASSED",!
halt
'''
        result = subprocess.run(["docker", "exec", "-i", "bgc", "iris", "session", "IRIS", "-U", "SC"],
                                input=command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True, timeout=30)
        if "LEGACY MARKER AND NEGATIVE LINK CHECKS PASSED" not in result.stdout:
            raise RuntimeError("Disposable native link checks failed: " + result.stdout[-1800:])
        wrong_code, _, wrong_body = call(op, app + "/decisions/" + uid, "POST", {"option": "999", "why": "Invalid CI fixture"})
        check("an invalid or stale choice cannot create a native decision receipt",
              wrong_code == 400 and not any(d.get("issue") == uid for d in decision_state(op, app).get("done", [])),
              (wrong_code, wrong_body))
    code, _, body = call(op, app + "/decisions/" + uid, "POST", {"option": option, "why": reason})
    if code != 202:
        return None, f"expected native acceptance (202), got {code}: {body[:300]}"
    # A slow CI runner can take a few minutes when SCO is still analysing the other cards.
    for _ in range(120):
        state = decision_state(op, app)
        receipt = next((d for d in state.get("done", []) if d.get("issue") == uid), None)
        issue = next((i for i in state.get("open", []) if i.get("uid") == uid), {})
        if issue.get("workflow", {}).get("status") == "error":
            return None, (code, body[:300], "Workflow entered a terminal failure: " + str(issue.get("workflow"))[:300])
        if receipt is not None:
            if receipt.get("path") != "workflow" or receipt.get("why") != reason or not receipt.get("changes"):
                return None, f"expected native workflow receipt with submitted reason and changes: {str(receipt)[:400]}"
            return uid, receipt.get("path")
        time.sleep(3)
    issue = next((i for i in decision_state(op, app).get("open", []) if i.get("uid") == uid), {})
    return None, (code, body[:300], "workflow now: " + str(issue.get("workflow"))[:300])


A, B, C, D, E = visitor(), visitor(), visitor(), visitor(), visitor()
code, loc, html = call(A, "/api/basketguard/")
check("A opens the first warehouse", code == 200, (code, loc))
denied, _, _ = call(A, "/api/basketguard/shift/WO-2026-12-14-001/confirm-call", "POST",
                    {"performed": True, "proof": "untrusted", "note": "not accepted"})
check("public warehouse cannot record a supplier call", denied == 403, denied)
check("first HTML has a labeled saved brief and publicly readable proof",
      'id="briefSnapshot"' in html and "Saved contest example" in html and "Not current warehouse state" in html and
      "SCO decision and Undo test evidence" in html and "native-decision-proof.md" in html)

reason_a, reason_b, reason_c = "warehouse test A", "warehouse test B", "warehouse test C"
uid_a, info = decide(A, "/api/basketguard", "shortage", reason_a)
check("A decides through SCO workflow in the first warehouse", uid_a is not None, info)
code, loc, _ = call(A, "/api/basketguard/")
check("A stays in its warehouse", code == 200, (code, loc))
code, loc, _ = call(B, "/api/basketguard/")
check("B is sent to a free copy", code == 302 and loc == "/api/basketguard-2/", (code, loc))
state = json.loads(call(B, "/api/basketguard-2/demo/state")[2])
check("copy 2 is free and says which copy it is", not state.get("blocked") and state.get("warehouse") == {"number": 2, "of": 3}, state)
check("copy 2 starts without A's decision", not decision_state(B, "/api/basketguard-2").get("done"))
# B buys the missing units (option 2): a purchase writes a native PO and its UBL draft; the chase in option 1 writes no document.
uid_b, info = decide(B, "/api/basketguard-2", "shortage", reason_b, option="2")
check("B decides through SCO workflow in copy 2", uid_b is not None, info)
done_a = [(d["issue"], d["why"]) for d in decision_state(A, "/api/basketguard").get("done", [])]
check("A's warehouse has only A's decision", done_a == [(uid_a, reason_a)], done_a)
code, loc, _ = call(B, "/api/basketguard/")
check("B back at the front door goes to its own copy", code == 302 and loc == "/api/basketguard-2/", (code, loc))
code, loc, _ = call(E, "/api/basketguard/decisions")
check("a read on a copy in use is sent to a free copy, not refused", code == 307 and loc == "/api/basketguard-3/decisions", (code, loc))
code, loc, _ = call(E, "/api/basketguard/selftest")
check("the self-test read is sent to a free copy too", code == 307 and loc == "/api/basketguard-3/selftest", (code, loc))
code, loc, _ = call(C, "/api/basketguard/")
check("C is sent to copy 3", code == 302 and loc == "/api/basketguard-3/", (code, loc))
check("copy 3 starts without the other decisions", not decision_state(C, "/api/basketguard-3").get("done"))
uid_c, info = decide(C, "/api/basketguard-3", "expiry", reason_c)
check("C decides through SCO workflow in copy 3", uid_c is not None, info)
code, loc, html = call(D, "/api/basketguard/")
check("D, with every copy in use, gets the read-only example without visiting another warehouse",
      code == 200 and 'id="briefSnapshot"' in html and reason_a not in html, (code, loc))
state = json.loads(call(D, "/api/basketguard/demo/state")[2])
check("D sees when a copy frees up and no free copy", state.get("blocked") and state.get("freeUrl") == "" and state.get("secondsRemaining", 0) > 0, state)
code, _, _ = call(D, "/api/basketguard-2/decisions")
check("D cannot read B's warehouse", code == 423, code)

if uid_b:
    receipt = next((d for d in decision_state(B, "/api/basketguard-2").get("done", []) if d.get("issue") == uid_b), {})
    choices = [d for d in receipt.get("documents", []) if d.get("hasUBL")]
    check("B's decision has a native-linked UBL draft", bool(choices), receipt.get("documents"))
    doc_path = None
    if choices:
        doc_path = "/api/basketguard-2/decisions/" + uid_b + "/documents/" + choices[0]["id"]
        status_json, _, body_json = call(B, doc_path)
        status_xml, _, body_xml = call(B, doc_path + "?format=ubl")
        check("B can download its own JSON and UBL draft in the cloud", status_json == 200 and status_xml == 200
              and "not sent" in body_json and body_xml.startswith("<?xml"), (status_json, status_xml, body_xml[:300]))
        check("D cannot download B's UBL draft", call(D, doc_path + "?format=ubl")[0] == 423)
    status, _, body = call(B, "/api/basketguard-2/decisions/" + uid_b + "/undo", "POST", {})
    undo = json.loads(body) if status == 200 else {}
    check("B's Undo reopens a distinct linked issue in copy 2",
          status == 200 and undo.get("undone") and bool(undo.get("reopenedIssue"))
          and undo.get("reopenedIssue") != uid_b, (status, body[:300]))
    if doc_path:
        status_doc, _, doc_body = call(B, doc_path + "?format=ubl")
        check("B cannot download a revoked UBL draft after Undo", status_doc == 404, (status_doc, doc_body[:300]))
    done_b = decision_state(B, "/api/basketguard-2").get("done", [])
    check("copy 2 records the undo on B's own receipt",
          any(r.get("issue") == uid_b and r.get("why") == reason_b and r.get("undoneAt") for r in done_b), done_b)
for op, app, expected in ((A, "/api/basketguard", reason_a), (C, "/api/basketguard-3", reason_c)):
    receipts = [(r.get("why"), bool(r.get("undoneAt"))) for r in decision_state(op, app).get("done", [])]
    check(f"{app} keeps its own decision unchanged after B's Undo", receipts == [(expected, False)], receipts)

notice = "/demo/inbound-notice"
primary = "/api/basketguard"
secondary = "/api/basketguard-2"
check("D cannot read or apply B's inbound sample",
      call(D, secondary + notice)[0] == 423 and call(D, secondary + notice, "POST")[0] == 423)
check("B uses the explicitly selected sample date in copy 2",
      call(B, secondary + "/asof", "PUT", {"asOf": "2026-12-15"})[0] == 200)
status, _, body = call(B, secondary + notice, "POST")
sample = json.loads(body)
check("B can apply the sample in copy 2", status == 200 and sample.get("ordersReadyLater") == 74, (status, body[:300]))
check("primary and copy 3 do not see B's sample receipt",
      not json.loads(call(A, primary + notice)[2]).get("active") and
      not json.loads(call(C, "/api/basketguard-3" + notice)[2]).get("active"))
demo_sample = "/demo/partner-sample"
state, _, body = call(B, secondary + demo_sample + "/preview")
packet = json.loads(body)
check("B can preview the second sample without making it active", state == 200 and not packet.get("active") and
      not json.loads(call(B, secondary + demo_sample)[2]).get("active"), packet)
proof = packet.get("confirmation", "missing")
check("public preview fingerprints cannot cross slots", call(A, primary + demo_sample + "/apply/" + proof, "POST")[0] == 409)
check("D cannot preview or apply B's sample",
      call(D, secondary + demo_sample + "/preview")[0] == 423 and
      call(D, secondary + demo_sample + "/apply/" + proof, "POST")[0] == 423)
code, _, body = call(B, secondary + demo_sample + "/apply/" + proof, "POST")
check("confirmed sample updates only the selected warehouse", code == 200 and json.loads(body).get("active") and
      not json.loads(call(A, primary + demo_sample)[2]).get("active") and
      not json.loads(call(C, "/api/basketguard-3" + demo_sample)[2]).get("active"), (code, body[:200]))
reset_code, _, reset_body = call(B, secondary + "/demo/reset", "POST")
state_code, _, state_body = call(B, secondary + notice)
partner_state_code, _, partner_state_body = call(B, secondary + demo_sample)
check("Reset clears B's own sample", reset_code == 200 and json.loads(reset_body).get("reset")
      and json.loads(reset_body).get("weatherSource") in ("open-meteo", "open-meteo-replay", "sample-file")
      and state_code == 200 and not json.loads(state_body).get("active")
      and partner_state_code == 200 and not json.loads(partner_state_body).get("active"),
      (reset_code, reset_body[:600], state_code, state_body[:600]))

# The fictional reply is isolated and tied to the already recorded exact chase.
if uid_a:
    response_path = primary + "/decisions/" + uid_a + "/sample-truck-response/"
    s = decision_state(A, primary)["done"][0]["truckResponse"]
    check("same truck awaits response, with request separate from estimate",
          s.get("state") == "awaiting" and s.get("sampleAvailable") and
          s.get("requested") == "2026-12-14T08:00:00Z" and s.get("estimatedAfter") == "2026-12-08T09:00:00Z",
           {k:v for k,v in s.items() if k != "sampleProof"})
    truck_path = primary + "/sco/supplyshipments/" + s["shipment"]
    native = json.loads(call(A, truck_path)[2])
    sample_key = s.get("sampleProof", "")
    check("receipt contains a dedicated exact-case sample key", len(sample_key) == 32)
    confirm_path = response_path + "confirmed"
    check("other visitor cannot submit a reply to the first warehouse",
          call(D, confirm_path, "POST", {"proof": sample_key})[0] == 423)
    check("fixture rejects a caller-supplied ETA before changing the same truck",
          call(A, confirm_path, "POST", {"proof": sample_key, "eta": "2030-01-01"})[0] == 400)
    third = "/api/basketguard-3"
    uid_third, third_info = decide(C, third, "shortage", "separate exact-truck test in third warehouse")
    check("third warehouse records its own chase of the same seed truck", bool(uid_third), third_info)
    if uid_third:
        receipt_third = next((r for r in decision_state(C, third)["done"] if r["issue"] == uid_third), {})
        other_key = receipt_third.get("truckResponse", {}).get("sampleProof", "")
        third_path = third + "/decisions/" + uid_third + "/sample-truck-response/confirmed"
        check("two active warehouses sharing the same seed truck get different receipt keys",
              len(other_key) == 32 and other_key != sample_key)
        check("two genuine keys cannot be used against the other warehouse's own chase",
              call(A, confirm_path, "POST", {"proof": other_key})[0] == 409 and
              call(C, third_path, "POST", {"proof": sample_key})[0] == 409)
        native_third = third + "/sco/supplyshipments/" + s["shipment"]
        third_before = json.loads(call(C, native_third)[2])
        refused_path = third_path.rsplit("/", 1)[0] + "/refused"
        no_code, _, no_raw = call(C, refused_path, "POST", {"proof": other_key})
        no = json.loads(no_raw)
        check("real refusal receipt on the third copy leaves every native shipment field unchanged",
              no_code == 200 and no.get("issue") == uid_third and no.get("outcome") == "refused" and
              no.get("modeledOrdersEarlier") == no.get("modeledOrdersLater") == 0 and
              json.loads(call(C, native_third)[2]) == third_before, (no_code, no))
    unknown_path = primary + "/decisions/BG-NOT-A-RECORDED-ISSUE/sample-truck-response/confirmed"
    other = call(A, unknown_path, "POST", {"proof": sample_key})
    check("fixed response cannot target a different unknown Issue", other[0] == 404, other)
    status, _, raw = call(A, confirm_path, "POST", {"proof": sample_key})
    response = json.loads(raw)
    after = json.loads(call(A, truck_path)[2])
    fields = ("requestedTimeOfArrival", "committedTimeOfArrival", "actualTimeOfArrival")
    check("mock confirmation updates only estimated ETA on the same truck and Issue",
          status == 200 and response.get("sample") is True and response.get("issue") == uid_a and
          response.get("shipment") == s["shipment"] and response.get("noContactFromApp") is True and
          response.get("modeledOrdersEarlier", 0) > 0 and
          after.get("estimatedTimeOfArrival") == "2026-12-14T08:00:00Z" and
          all(after.get(k) == native.get(k) for k in fields), (status, response, after))
    check("replayed or conflicting response cannot write again",
          call(A, response_path + "refused", "POST", {"proof": sample_key})[0] == 409)
    status, _, raw = call(A, primary + "/decisions/" + uid_a + "/undo", "POST", {})
    reversed_truck = json.loads(call(A, truck_path)[2])
    receipt = next((r for r in decision_state(A, primary)["done"] if r.get("issue") == uid_a), {})
    check("Undo restores native request and ETA and keeps the prior reply auditable",
          status == 200 and json.loads(raw).get("reopenedIssue") not in (None, "", uid_a) and
          reversed_truck.get("requestedTimeOfArrival") == "2026-12-10T09:00:00Z" and
          reversed_truck.get("estimatedTimeOfArrival") == native.get("estimatedTimeOfArrival") and
          bool(receipt.get("truckResponse", {}).get("undone")), (status, raw[:500], reversed_truck))

# SCO's master task runs in the copies one at a time. When they ran in the same minute, SCO closed
# open issues as "no longer valid" by itself and raised empty KPI issues a few minutes later.
for who, app in ((A, primary), (B, secondary), (C, "/api/basketguard-3")):
    code, _, body = call(who, app + "/sco/issues")
    issues = json.loads(body) if code == 200 else []
    stray = [i.get("uid") for i in issues
             if (i.get("triggerType") == "KPI" and not i.get("impactedObjectId"))
             or (i.get("resolutionUser") == "SYSTEM" and i.get("resolutionType") == "noLongerValid")]
    check(app + ": SCO closed no open issue by itself and raised no empty one", code == 200 and not stray, (code, stray[:5]))

print(f"\n{fails} FAILED" if fails else "\nAll warehouse checks passed.")
sys.exit(1 if fails else 0)
