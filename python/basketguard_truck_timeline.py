"""Project one exact local SCO truck and its audited decision, without writes."""
import json
from datetime import datetime, timezone
from basketguard_receiving import clean_ship, manifest, parse, RECEIPT_FIELDS

STAMP = "%Y-%m-%dT%H:%M:%SZ"


def utc(value):
    if value in ("", None):
        return None
    raw = str(value)
    if len(raw) < 19:
        raise ValueError("Invalid audit timestamp")
    at = datetime.fromisoformat(raw.replace("Z","+00:00"))
    if at.tzinfo is not None:
        at = at.astimezone(timezone.utc)
    return at.strftime(STAMP)


def exact(q, table, key, fields, uid):
    # First predicate can use the existing index; second one verifies case-exact identity.
    return q(f"SELECT TOP 2 {fields} FROM {table} WHERE {key}=? AND %EXACT({key})=?", uid, uid)


def unmatched():
    return {"state": "unmatched", "detail": "No audited chase links those exact shipment and Issue IDs."}


def project(q, receipt_read, notice_read, ship, issue, notice_key=""):
    issues = exact(q,"SC_Data.Issue","uid","uid,status",issue)
    decisions = exact(q,"BasketGuard_Data.Decision","issueUid",
                      "issueUid,kind,decidedAt,undoneAt,reopenedIssue,path,done",issue)
    if len(issues) > 1 or len(decisions) > 1:
        raise ValueError("Ambiguous audited Issue")
    if not issues or not decisions:
        return unmatched()
    did,kind,decided,undone,reopened,path,raw = decisions[0]
    if did != issue or issues[0][0] != issue or kind != "shortage":
        return unmatched()
    done = json.loads(raw)
    chase = done.get("truckChase") or {}
    if chase.get("uid") != ship:
        return unmatched()
    truck = clean_ship(q,ship)
    if truck["uid"] != ship:
        raise ValueError("Native shipment identity changed")
    dispatched = manifest(q,ship)
    if not truck["actualShipDate"]:
        raise ValueError("No native despatch time for the audited shipment")
    if not undone and issues[0][1] != "closed":
        raise ValueError("Audited chase is not closed")
    if reopened == issue or (reopened and not undone):
        raise ValueError("Invalid replacement link in the decision audit")
    response = done.get("truckResponse")
    if response is not None:
        if response.get("shipment") != ship or response.get("outcome") not in ("confirmed","refused"):
            raise ValueError("The supplier response does not match the selected truck")
        response = {"state": "operator-reported-"+response["outcome"], "recordedAtUTC": utc(response["recordedAt"]),
                    "estimatedArrivalAfterUTC": utc(response.get("estimatedAfter")),
                    "syntheticSample": bool(response.get("sample"))}
    receiving = {"state": "no-linked-receiving-audit"}
    raw_receipt = receipt_read()
    if raw_receipt:
        audit = json.loads(raw_receipt)
        if audit["shipmentUid"] != ship:
            raise ValueError("The local receipt does not match the shipment")
        if audit["issueUid"] != issue:
            receiving = {"state": "receipt-audited-under-another-issue"}
        else:
            if undone or not truck["actualTimeOfArrival"] or utc(audit["actualUTC"]) != utc(truck["actualTimeOfArrival"]):
                raise ValueError("Local receipt does not match the native arrival and decision")
            recorded = parse(json.dumps({k:audit[k] for k in RECEIPT_FIELDS}))
            lines = recorded["lines"]
            manifest_keys = ("lineUid","partId","poLineUid","shipped")
            if [{k:r[k] for k in manifest_keys} for r in lines] != [{k:r[k] for k in manifest_keys} for r in dispatched]:
                raise ValueError("The audited quantities do not match the current native manifest")
            qty = ("lineUid","partId","shipped","observed","accepted","rejected","short")
            receiving = {"state": "local-receipt-recorded", "actualArrivalUTC": utc(audit["actualUTC"]),
                         "recordedAtUTC": utc(audit["recordedAtUTC"]), "lines": [{k:r[k] for k in qty} for r in lines]}
    ubl = {"state": "not-supplied"}
    if notice_key:
        raw_notice = notice_read()
        ubl = {"state": "unmatched"}
        if raw_notice:
            audit = json.loads(raw_notice)
            if (audit.get("key")==notice_key and audit.get("state") in ("applied","undone")
                    and audit.get("proposed",{}).get("uid")==ship and audit.get("after",{}).get("uid")==ship):
                ubl = {"state": audit["state"], "link": "same shipment only, not linked to this Issue or receipt",
                       "appliedAtUTC": utc(audit["appliedAt"]), "undoneAtUTC": utc(audit.get("undoneAt")),
                       "estimateBeforeNative": (audit.get("before") or {}).get("estimatedTimeOfArrival"),
                       "estimateAfterNative": audit["after"].get("estimatedTimeOfArrival")}
    native = {out:utc(truck[raw]) for out,raw in (
        ("despatchedAtUTC","actualShipDate"),("requestedArrivalUTC","requestedTimeOfArrival"),
        ("estimatedArrivalUTC","estimatedTimeOfArrival"),("committedArrivalUTC","committedTimeOfArrival"),
        ("actualArrivalUTC","actualTimeOfArrival"))}
    native.update(status=truck["status"],manifest=[
        {k:r[k] for k in ("lineUid","partId","shipped","uom")} for r in dispatched])
    return {"state":"verified", "shipment":ship, "issue":issue, "native":native,
            "decision":{"state":"undone" if undone else "recorded","issueStatus":issues[0][1],"path":path,
                        "recordedAtUTC":utc(decided),"requestedArrivalUTC":utc(chase["requestedTimeOfArrival"]),
                        "undoneAtUTC":utc(undone),"replacementIssue":reopened or None},
            "supplierReply":response or {"state":"no-operator-reply"},
            "receiving":receiving, "ubl":ubl,
            "scope":"Local read only. Requests and estimates are not receipts; no partner contact or delivery is inferred."}
