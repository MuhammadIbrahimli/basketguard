/// Replay one schema-checked, bundled UBL 2.1 DespatchAdvice against the contest warehouse.
Class BasketGuard.InboundNotice
{
ClassMethod State() As %DynamicObject
{
    set saved = $get(^BasketGuard("inboundNotice"))
    if saved = "" quit {"active": false, "sample": true, "scenarioDate": "2026-12-15"}
    quit {}.%FromJSON(saved)
}

ClassMethod Act(mode As %String) As %DynamicObject
{
    lock +^BasketGuard("decisions"):10
    else  quit {"httpStatus":409, "error":"Another decision is being saved. Try again."}
    set started = $tlevel
    try {
        tstart
        set saved = $get(^BasketGuard("inboundNotice"))
        if ((mode = "apply") && (saved '= "")) || ((mode = "undo") && (saved = "")) {
            set out = ..State(), out.repeated = 1
        } else {
            set out = {}.%FromJSON(..ActJSON(mode, saved))
            if out.%IsDefined("error") {
                set out.httpStatus = 409
            } else {
                if mode = "apply" {
                    set ^BasketGuard("inboundNotice") = out.%ToJSON()
                } else {
                    kill ^BasketGuard("inboundNotice")
                }
                do ##class(BasketGuard.Demo).Touch("sample inbound notice "_mode, $username)
            }
        }
        if out.%IsDefined("error") {
            trollback 1
        } else {
            tcommit
        }
    } catch ex {
        while $tlevel > started { trollback 1 }
        set out = {"httpStatus":500, "error":"The sample was not saved. No change was applied."}
    }
    lock -^BasketGuard("decisions")
    quit out
}

/// Called by demo reset after reversing later shortage decisions that may touch the ETA.
ClassMethod Reset() As %Status
{
    set saved = $get(^BasketGuard("inboundNotice"))
    if saved = "" quit $$$OK
    set out = {}.%FromJSON(..ActJSON("undo", saved))
    if out.%IsDefined("error") quit $$$ERROR($$$GeneralError, out.error)
    kill ^BasketGuard("inboundNotice")
    quit $$$OK
}

ClassMethod ActJSON(mode As %String, saved As %String) As %String [ Language = python, Private ]
{
    import sys, json, iris
    home = iris.gref("^BasketGuard")["home"]
    path = home + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_inbound_notice as notice
    q = lambda sql,*a: [tuple(r) for r in iris.sql.exec(sql,*a)]
    run = lambda sql,*a: iris.sql.exec(sql,*a)
    util = iris.cls("BasketGuard.Util")
    try:
        p = notice.packet(home)
        if mode == "undo":
            notice.reverse(q, run, p, json.loads(saved))
            return json.dumps(dict(active=False, restored=True, scenarioDate=notice.SCENARIO[:10]))
        if mode == "apply":
            if notice.day(notice.dt(util.AsOf())) != notice.SCENARIO[:10]:
                raise ValueError("Set As of to December 15, 2026 before applying this sample.")
            out = notice.apply(q, run, p, int(util._GetParameter("SHIPWINDOWDAYS")))
            return json.dumps(out)
        raise ValueError("Unknown sample action.")
    except ValueError as exc:
        return json.dumps(dict(error=str(exc)))
}
}
