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


def decide(op, app, kind):
    """Choose option 1 on the open issue of this kind and wait for SCO's workflow to finish it."""
    for _ in range(60):
        state = json.loads(call(op, app + "/decisions")[2])
        issues = [i for i in state.get("open", []) if i.get("kind") == kind]
        if issues and issues[0].get("workflow", {}).get("status") == "waiting":
            break
        time.sleep(3)
    else:
        return None, "the issue never reached the Workflow Inbox"
    uid = issues[0]["uid"]
    code, _, body = call(op, app + "/decisions/" + uid, "POST", {"option": "1", "why": "warehouse test"})
    for _ in range(60):
        state = json.loads(call(op, app + "/decisions")[2])
        if any(d.get("issue") == uid for d in state.get("done", [])):
            return uid, code
        time.sleep(3)
    return None, (code, body[:300])


A, B, C, D = visitor(), visitor(), visitor(), visitor()
code, loc, _ = call(A, "/api/basketguard/")
check("A opens the first warehouse", code == 200, (code, loc))
uid_a, info = decide(A, "/api/basketguard", "shortage")
check("A decides through SCO workflow in the first warehouse", uid_a is not None, info)
code, loc, _ = call(A, "/api/basketguard/")
check("A stays in its warehouse", code == 200, (code, loc))
code, loc, _ = call(B, "/api/basketguard/")
check("B is sent to a free copy", code == 302 and loc == "/api/basketguard-2/", (code, loc))
state = json.loads(call(B, "/api/basketguard-2/demo/state")[2])
check("copy 2 is free and says which copy it is", not state.get("blocked") and state.get("warehouse") == {"number": 2, "of": 3}, state)
uid_b, info = decide(B, "/api/basketguard-2", "shortage")
check("B decides through SCO workflow in copy 2", uid_b is not None, info)
done_a = [d["issue"] for d in json.loads(call(A, "/api/basketguard/decisions")[2])["done"]]
check("A's warehouse has only A's decision", done_a == [uid_a], done_a)
code, loc, _ = call(B, "/api/basketguard/")
check("B back at the front door goes to its own copy", code == 302 and loc == "/api/basketguard-2/", (code, loc))
code, loc, _ = call(C, "/api/basketguard/")
check("C is sent to copy 3", code == 302 and loc == "/api/basketguard-3/", (code, loc))
uid_c, info = decide(C, "/api/basketguard-3", "expiry")
check("C decides through SCO workflow in copy 3", uid_c is not None, info)
code, loc, _ = call(D, "/api/basketguard/")
check("D, with every copy in use, stays on the page", code == 200, (code, loc))
state = json.loads(call(D, "/api/basketguard/demo/state")[2])
check("D sees when a copy frees up and no free copy", state.get("blocked") and state.get("freeUrl") == "" and state.get("secondsRemaining", 0) > 0, state)
code, _, _ = call(D, "/api/basketguard-2/decisions")
check("D cannot read B's warehouse", code == 423, code)

print(f"\n{fails} FAILED" if fails else "\nAll warehouse checks passed.")
sys.exit(1 if fails else 0)
