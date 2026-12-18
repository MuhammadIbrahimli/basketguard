"""Live-demo image only: four visitors at once on the three separate SCO warehouses.

Run against the Developer Cloud image (see the cloud-warehouses CI job):
    python3 tests/test_warehouses.py http://localhost:52773
"""
import http.cookiejar
import json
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


def decide(op, app, kind, reason):
    """Choose option 1 on the open issue of this kind and wait for SCO's workflow to finish it."""
    for _ in range(60):
        state = decision_state(op, app)
        issues = [i for i in state.get("open", []) if i.get("kind") == kind]
        if issues and issues[0].get("workflow", {}).get("status") == "waiting":
            break
        time.sleep(3)
    else:
        return None, "the issue never reached the Workflow Inbox"
    uid = issues[0]["uid"]
    code, _, body = call(op, app + "/decisions/" + uid, "POST", {"option": "1", "why": reason})
    if code != 202:
        return None, f"expected native acceptance (202), got {code}: {body[:300]}"
    for _ in range(60):
        state = decision_state(op, app)
        receipt = next((d for d in state.get("done", []) if d.get("issue") == uid), None)
        if receipt is not None:
            if receipt.get("path") != "workflow" or receipt.get("why") != reason or not receipt.get("changes"):
                return None, f"expected native workflow receipt with submitted reason and changes: {str(receipt)[:400]}"
            return uid, receipt.get("path")
        time.sleep(3)
    return None, (code, body[:300])


A, B, C, D = visitor(), visitor(), visitor(), visitor()
code, loc, _ = call(A, "/api/basketguard/")
check("A opens the first warehouse", code == 200, (code, loc))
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
uid_b, info = decide(B, "/api/basketguard-2", "shortage", reason_b)
check("B decides through SCO workflow in copy 2", uid_b is not None, info)
done_a = [(d["issue"], d["why"]) for d in decision_state(A, "/api/basketguard").get("done", [])]
check("A's warehouse has only A's decision", done_a == [(uid_a, reason_a)], done_a)
code, loc, _ = call(B, "/api/basketguard/")
check("B back at the front door goes to its own copy", code == 302 and loc == "/api/basketguard-2/", (code, loc))
code, loc, _ = call(C, "/api/basketguard/")
check("C is sent to copy 3", code == 302 and loc == "/api/basketguard-3/", (code, loc))
check("copy 3 starts without the other decisions", not decision_state(C, "/api/basketguard-3").get("done"))
uid_c, info = decide(C, "/api/basketguard-3", "expiry", reason_c)
check("C decides through SCO workflow in copy 3", uid_c is not None, info)
code, loc, _ = call(D, "/api/basketguard/")
check("D, with every copy in use, stays on the page", code == 200, (code, loc))
state = json.loads(call(D, "/api/basketguard/demo/state")[2])
check("D sees when a copy frees up and no free copy", state.get("blocked") and state.get("freeUrl") == "" and state.get("secondsRemaining", 0) > 0, state)
code, _, _ = call(D, "/api/basketguard-2/decisions")
check("D cannot read B's warehouse", code == 423, code)

if uid_b:
    status, _, body = call(B, "/api/basketguard-2/decisions/" + uid_b + "/undo", "POST", {})
    undo = json.loads(body) if status == 200 else {}
    check("B's Undo reopens a distinct linked issue in copy 2",
          status == 200 and undo.get("undone") and bool(undo.get("reopenedIssue"))
          and undo.get("reopenedIssue") != uid_b, (status, body[:300]))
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
check("Reset clears B's own sample", call(B, secondary + "/demo/reset", "POST")[0] == 200 and
      not json.loads(call(B, secondary + notice)[2]).get("active") and not json.loads(call(B, secondary + demo_sample)[2]).get("active"))

print(f"\n{fails} FAILED" if fails else "\nAll warehouse checks passed.")
sys.exit(1 if fails else 0)
