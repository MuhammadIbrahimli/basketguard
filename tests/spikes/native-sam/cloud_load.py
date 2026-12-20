"""CI only: keep all three cloud warehouses readable while SAM runs in SC."""
import base64
import concurrent.futures
import datetime as dt
import http.cookiejar
import json
import re
import secrets
import subprocess
import threading
import time
import urllib.request
from collections import Counter

import probe

BASE = "http://127.0.0.1:52773"
PATHS = ("/api/basketguard", "/api/basketguard-2", "/api/basketguard-3")
CONTAINER = "bg-sam-cloud"


def iris(namespace, code):
    return subprocess.run(["docker", "exec", "-i", CONTAINER, "iris", "session", "IRIS", "-U", namespace],
                          input=code + "\nhalt\n", text=True, capture_output=True, check=True, timeout=45).stdout


def stamp():
    return dt.datetime.now(dt.timezone.utc).timestamp()


def native_time(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def fetch(opener, path):
    with opener.open(BASE + path, timeout=10) as r:
        kind = r.headers.get_content_type()
        raw = r.read()
        return json.loads(raw) if kind == "application/json" else raw


def open_visitors():
    visitors = []
    for i, app in enumerate(PATHS, 1):
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        assert b"BasketGuard" in fetch(op, app + "/")
        state = fetch(op, app + "/demo/state")
        assert state["warehouse"] == {"number": i, "of": 3} and not state.get("blocked", False), state
        visitors.append(op)
    return visitors


def main():
    secret = secrets.token_hex(24)
    assert re.fullmatch("[0-9a-f]{48}", secret)
    account = "BasketGuardSAMProofCI"
    out = iris("%SYS", 'set sc=##class(Security.Users).Create("' + account +
        '","%All","' + secret + '","Disposable local SAM comparison","SC","","",0,1) write !,"LOCAL_SAM_USER:",sc,!')
    assert "LOCAL_SAM_USER:1" in out, "Could not create the disposable runner-only account"
    stop = threading.Event()
    samples = []
    workers = []
    try:
        visitors = open_visitors()
        probe.BASE = BASE
        probe.AUTH = "Basic " + base64.b64encode((account + ":" + secret).encode()).decode()
        probe.APP_OPENER = visitors[0]
        probe.IRI_COMMAND = ["docker", "exec", "-i", CONTAINER, "iris", "session", "IRIS", "-U", "SC"]
        probe.SET_ASOF = False

        def monitor(op, app):
            while not stop.is_set():
                begin = stamp()
                try:
                    data = fetch(op, app + "/lots/next/PART003")
                    if data.get("found") is not True or not data.get("nextLot"):
                        raise AssertionError(data)
                    samples.append((app, begin, stamp(), True))
                except Exception:
                    samples.append((app, begin, stamp(), False))
                stop.wait(0.2)

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            try:
                workers = [executor.submit(monitor, op, app) for op, app in zip(visitors, PATHS)]
                result = probe.main()
            finally:
                stop.set()
                for worker in workers:
                    worker.result(timeout=12)

        start, end = native_time(result["startTime"]), native_time(result["endTime"])
        overlap = [row for row in samples if row[1] <= end and row[2] >= start]
        counts = Counter(row[0] for row in overlap if row[3])
        max_seconds = max((row[2]-row[1] for row in overlap), default=0)
        print("SAM 3 WAREHOUSES:", json.dumps({"overlapGETs": counts, "maximumLatencySeconds": round(max_seconds, 3),
                              "nativeIntervalSeconds": round(end-start, 3), "status": result["status"]}))
        assert set(counts) == set(PATHS) and all(row[3] for row in overlap), f"Read overlap insufficient: {overlap}"
        assert max_seconds <= 5, f"Too slow: {max_seconds}"
        for i, (app, visitor) in enumerate(zip(PATHS, visitors), 1):
            state = fetch(visitor, app + "/demo/state")
            assert state["warehouse"] == {"number": i, "of": 3} and not state.get("blocked", False), state
        print("PASS All three occupied local seats served actual FEFO data during native SAM.")
    finally:
        # Only this disposable container; ordinary cloud write/Undo tests start with no leases.
        iris("SC", 'for ns="SC","SC2","SC3" { kill ^|ns|BasketGuard("demoLease") }')
        iris("%SYS", 'do ##class(Security.Users).Delete("' + account + '")')


if __name__ == "__main__":
    main()
