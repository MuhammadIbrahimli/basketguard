/// Explicitly enabled, local IRIS terminal interface for authenticated operators.
/// This class is not mapped to a CSP route and refuses to run in any cloud demo namespace.
Class BasketGuard.PartnerIntake
{
ClassMethod Run(action As %String, payload As %String = "", proof As %String = "") As %DynamicObject
{
    if '..Authenticated() {
        quit {"state":"refused", "error":"An authenticated local IRIS operator is required."}
    }
    if ##class(BasketGuard.Demo).Enabled() || '$get(^BasketGuard("partnerIntakeEnabled")) {
        quit {"state":"refused", "error":"Local operator intake is disabled in this namespace."}
    }
    set buyer = $get(^BasketGuard("partnerIntakeBuyer"))
    if buyer = "" quit {"state":"refused", "error":"Configure the exact buyer ID for this local namespace first."}
    lock +^BasketGuard("decisions"):10
    else  quit {"state":"refused", "error":"Another SCO decision is in progress."}
    set level = $tlevel
    try {
        tstart
        set result = {}.%FromJSON(..ApplyJSON(action, payload, proof, buyer, $username))
        if result.%IsDefined("error") {
            trollback 1
        } else {
            tcommit
        }
    } catch ex {
        while $tlevel > level { trollback 1 }
        set result = {"state":"refused", "error":"Native SCO transaction refused. Nothing was committed."}
    }
    lock -^BasketGuard("decisions")
    quit result
}

ClassMethod Authenticated() As %Boolean [ Private ]
{
    quit ($username '= "") && ($zconvert($username, "U") '= "UNKNOWNUSER") && $listfind($listfromstring($roles), "%All")
}

ClassMethod LoadAudit(key As %String) As %String
{
    if '##class(BasketGuard.Demo).Enabled() && $get(^BasketGuard("partnerIntakeEnabled")) && ..Authenticated() {
        quit $get(^BasketGuard("partnerIntake", key))
    }
    quit ""
}

ClassMethod ApplyJSON(action As %String, payload As %String, proof As %String, buyer As %String, actor As %String) As %String [ Language = python, Private ]
{
    import sys, json, iris, base64, re
    from datetime import datetime, timezone
    bg = iris.gref("^BasketGuard")
    path = bg["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_partner_intake as intake
    q = lambda s,*a: [tuple(r) for r in iris.sql.exec(s,*a)]
    run = lambda s,*a: iris.sql.exec(s,*a)
    util = iris.cls("BasketGuard.Util")
    asof = util.AsOf()
    window = int(util._GetParameter("SHIPWINDOWDAYS"))
    timestamp = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        if action in ("preview", "apply"):
            if len(payload) > (intake.MAX_XML*4//3+4):
                raise ValueError("Notice exceeds the operator intake size limit.")
            p = intake.parse(base64.b64decode(payload, validate=True))
            key = intake.document_key(p)
            saved = iris.cls("BasketGuard.PartnerIntake").LoadAudit(key)
            if saved:
                prior = json.loads(saved)
                if prior["documentSha256"] != p["sha"]:
                    raise ValueError("The supplier already used this document ID with different content.")
                raise ValueError("This notice already has a receipt: " + key + " (" + prior["state"] + ").")
            if action == "preview":
                _, result, _ = intake.preview(q, p, buyer, asof, window)
                return json.dumps(dict(result, state="preview", key=key))
            if not re.fullmatch(r"[a-f0-9]{64}", proof):
                raise ValueError("A valid confirmation fingerprint from preview is required.")
            with intake.guard_native(run):
                receipt = intake.apply(q, run, p, buyer, asof, window, proof)
            receipt.update(appliedBy=actor, appliedAt=timestamp())
            output = json.dumps(receipt)
            bg["partnerIntake", key] = output
            return output
        if action in ("show", "undo"):
            if not re.fullmatch(r"[a-f0-9]{64}", payload):
                raise ValueError("An exact receipt key is required.")
            saved = iris.cls("BasketGuard.PartnerIntake").LoadAudit(payload)
            if not saved:
                raise ValueError("No receipt in this warehouse.")
            receipt = json.loads(saved)
            if action == "show":
                return saved
            if receipt["state"] == "undone":
                raise ValueError("This receipt is already undone.")
            with intake.guard_native(run):
                intake.undo(q, run, receipt)
            receipt.update(state="undone", undoneBy=actor, undoneAt=timestamp())
            output = json.dumps(receipt)
            bg["partnerIntake", payload] = output
            return output
        raise ValueError("Unknown local intake action.")
    except ValueError as exc:
        return json.dumps(dict(state="refused", error=str(exc)))
}
}
