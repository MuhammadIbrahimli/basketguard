"""One synthetic Cocoa truck; uses the actual IRIS schedule, not a direct apply."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import test_outbox as outbox
from test_staged_despatch_inbox import local, read as read_inbox, schedule, stage

chain = outbox.chain


def scheduled_apply(document, preview):
    expected_key = preview["key"]
    before = chain.native()
    assert preview["proposed"]["uid"] == before[0]["uid"] == chain.T
    assert local("Configure(1)")["state"] == "enabled"
    task_id = None
    try:
        queued = stage(document, preview["confirmation"])
        assert queued["state"] == "queued", "The synthetic notice did not enter the queue"
        assert queued["shipment"] == chain.T and queued["nativeReceipt"] == expected_key
        assert queued["id"] == queued["correlation"] and chain.native() == before
        assert stage(document, preview["confirmation"])["state"] == "refused"
        task_id = schedule(True)
        begin = time.monotonic()
        while time.monotonic() - begin < 150:
            done = read_inbox(queued["id"])
            if done["state"] not in ("queued", "dispatching"):
                break
            time.sleep(2)
        else:
            raise AssertionError("Native schedule did not process the Cocoa notice")
        assert done["state"] == "applied", "The scheduled synthetic notice was not applied"
        assert done["correlation"] == queued["id"] and done["shipment"] == chain.T
        assert done["nativeReceipt"] == expected_key and done["approvedBy"] == queued["approvedBy"]
        assert done["acknowledgment"] == "Local inbox only; no partner delivery or physical receipt."
        assert stage(document, preview["confirmation"])["state"] == "refused"
        return {"state": done["state"], "key": done["nativeReceipt"], "session": done["session"],
                "correlation": done["correlation"], "acknowledgment": done["acknowledgment"],
                "scheduledProof": {"localTaskId": task_id, "record": done}}
    finally:
        if task_id is not None:
            assert schedule(False) == task_id
        assert local("Configure(0)")["state"] == "disabled"


def safe_summary(evidence):
    """Explicit allowlist; never publish the full transient proof or document bytes."""
    queued = evidence["scheduledInbound"]["record"]
    notice = evidence["notice"]
    receipt = evidence["receipt"]
    outgoing = evidence["localReceiptAdvice"]
    draft = outgoing["receiptAdvice"]
    assert queued["shipment"] == receipt["shipmentUid"] == draft["shipmentUid"] == evidence["truck"] == chain.T
    assert queued["nativeReceipt"] == notice["auditKey"] == draft["despatchKey"]
    assert str(queued["session"]) == str(notice["nativeSession"]) and queued["correlation"] == notice["correlation"]
    assert queued["estimatedBefore"] == notice["oldETA"] and queued["estimatedAfter"] == notice["amendedETA"]
    assert draft["receiptDigest"] == receipt["inputDigest"] and draft["issueUid"] == receipt["issueUid"] == evidence["issue"]
    return {
        "scope": "Synthetic disposable warehouse. No external communication or real dock receipt.",
        "run": evidence["jobRun"], "checkout": evidence["testedCommit"], "asOf": evidence["asOf"],
        "truck": evidence["truck"],
        "inbound": {"nativeTask": evidence["scheduledInbound"]["localTaskId"],
                    "session": notice["nativeSession"], "correlation": notice["correlation"],
                    "before": notice["oldETA"], "after": notice["amendedETA"],
                    "traceClasses": [e["bodyClass"] for e in notice["trace"]]},
        "workflow": {"issue": evidence["issue"], "option": evidence["workflowOption"]},
        "receiving": {"sampleActualUTC": receipt["actualUTC"], "lines": [
            {k: line[k] for k in ("partId","shipped","observed","accepted","rejected","short")}
            for line in receipt["lines"]]},
        "outbox": {"schema": outgoing["schema"], "session": draft["traceSession"],
                   "correlation": draft["correlation"], "delivery": draft["delivery"],
                   "stableSingleDraft": outgoing["singleStableDraft"],
                   "traceClasses": [e["class"] for e in outgoing["trace"]]},
        "bothEarlierUndosRefused": evidence["bothEarlierUndosRefused"],
        "sourceBinding": "Local audit and original bytes matched across independent exact native records.",
    }


if __name__ == "__main__":
    target = Path(os.environ["CHAIN_PROOF_OUTPUT"])
    with TemporaryDirectory() as directory:
        private = Path(directory) / "private-chain.json"
        os.environ["CHAIN_PROOF_OUTPUT"] = str(private)
        chain.main(check_outbox=outbox.verify, scheduled_apply=scheduled_apply)
        summary = safe_summary(json.loads(private.read_text()))
    target.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
