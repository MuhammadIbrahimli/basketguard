/// Public replay of the bundled fixture, or of a visitor's own UBL 2.1 DespatchAdvice
/// (base64 of its UTF-8 bytes) checked by the same strict intake profile.
Class BasketGuard.PartnerSample
{
ClassMethod Run(action As %String, proof As %String = "", payload As %String = "") As %DynamicObject
{
    lock +^BasketGuard("decisions"):10
    else  quit {"httpStatus":409, "error":"Another SCO decision is in progress."}
    set level = $tlevel
    try {
        tstart
        set saved = $get(^BasketGuard("partnerSample"))
        set r = {}.%FromJSON(..RunJSON(action, proof, saved, $namespace, payload))
        if r.%IsDefined("error") {
            trollback 1
        } else {
            if action = "apply" {
                set ^BasketGuard("partnerSample") = r.%ToJSON()
                do ##class(BasketGuard.Demo).Touch($select(payload = "": "sample partner despatch", 1: "own partner despatch"), $username)
            }
            if (action = "undo") || (action = "reset") {
                kill ^BasketGuard("partnerSample")
                if action = "undo" do ##class(BasketGuard.Demo).Touch("undo sample partner despatch", $username)
            }
            if r.%IsDefined("audit") do r.%Remove("audit")
            tcommit
        }
    } catch ex {
        while $tlevel > level { trollback 1 }
        set r = {"httpStatus":500, "error":"SCO could not complete the sample transaction; nothing was committed."}
    }
    lock -^BasketGuard("decisions")
    quit r
}

/// Called by the existing reset while holding the same application lock.
ClassMethod Reset() As %Status
{
    if '$data(^BasketGuard("partnerSample")) quit $$$OK
    set r = ..Run("reset")
    if r.%IsDefined("error") quit $$$ERROR($$$GeneralError, r.error)
    quit $$$OK
}

ClassMethod RunJSON(action As %String, proof As %String, saved As %String, ns As %String, payload As %String) As %String [ Language = python, Private ]
{
    import sys, iris, json, re, base64
    from pathlib import Path
    from hashlib import sha256
    home = iris.gref("^BasketGuard")["home"]
    path = home + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_partner_intake as intake
    role = "CRUNCHCO-DEMO"
    asof = "2026-12-14 08:00:00"
    window = int(iris.cls("BasketGuard.Util")._GetParameter("SHIPWINDOWDAYS"))
    q = lambda s,*a: [tuple(r) for r in iris.sql.exec(s,*a)]
    run = lambda s,*a: iris.sql.exec(s,*a)
    own = bool(payload)
    def summary(result):
        names = ("document", "asOf", "changed", "missedBefore", "missedAfter", "orders", "mode")
        pos = list(dict.fromkeys(l["purchaseOrderId"] for l in result["lines"]))
        return dict({k: result[k] for k in names}, shipment=result["proposed"]["uid"],
                    estimatedArrival=result["proposed"]["estimatedTimeOfArrival"],
                    quantity=sum(int(l["quantityShipped"]) for l in result["lines"]),
                    purchaseOrder=", ".join(pos), sample=not own, own=own)
    try:
        if action == "state":
            return saved or json.dumps(dict(active=False, sample=True))
        prev = json.loads(saved) if saved else None
        if action in ("undo","reset"):
            if prev:
                with intake.guard_native(run):
                    intake.undo(q, run, prev["audit"])
            return json.dumps(dict(active=False, sample=True, restored=bool(prev)))
        if prev:
            raise ValueError("This warehouse already recorded a despatch. Undo it first.")
        if own:
            if len(payload) > (intake.MAX_XML + 2) * 4 // 3 + 4:
                raise ValueError("Documents up to 12,000 bytes are accepted.")
            try:
                raw = base64.b64decode(payload, validate=True)
            except ValueError:
                raise ValueError("The document could not be read.")
            if raw.startswith(b"\xef\xbb\xbf"):
                raw = raw[3:]
            raw = raw.replace(b"\r\n", b"\n").strip()
        else:
            raw = (Path(home) / "data/own/sample-partner-despatch.xml").read_bytes().replace(b"\r\n", b"\n")
            if sha256(raw).hexdigest() != "af30116422aa8b4c9bc058509ccca6e7f9f067700d98d0f66ad8b3a3fb0e161f":
                raise ValueError("The allowlisted sample did not match the schema-validated fixture.")
        p = intake.parse(raw)
        fresh = lambda r: own or r["mode"] == "create"
        if action == "preview":
            _, r, _ = intake.preview(q, p, role, asof, window)
            if not fresh(r):
                raise ValueError("The sample requires a fresh shipment, not an update.")
            return json.dumps(dict(summary(r), active=False, confirmation=intake.digest([ns, r["confirmation"]])))
        if action == "apply":
            if not re.fullmatch(r"[a-f0-9]{64}", proof):
                raise ValueError("Preview the sample before applying it.")
            with intake.guard_native(run):
                _, r, _ = intake.preview(q, p, role, asof, window)
                if not fresh(r) or intake.digest([ns, r["confirmation"]]) != proof:
                    raise ValueError("The sample preview is no longer current in this warehouse. Preview again.")
                saved = intake.apply(q, run, p, role, asof, window, r["confirmation"])
            return json.dumps(dict(summary(saved), active=True, audit=saved))
        raise ValueError("Unknown sample action.")
    except ValueError as exc:
        return json.dumps(dict(httpStatus=409, error=str(exc)))
}

/// The bundled fixture as text, so a visitor can start from it and edit it.
ClassMethod SampleXML() As %String [ Language = python ]
{
    import iris
    from pathlib import Path
    home = iris.gref("^BasketGuard")["home"]
    return (Path(home) / "data/own/sample-partner-despatch.xml").read_text(encoding="utf-8")
}
}
