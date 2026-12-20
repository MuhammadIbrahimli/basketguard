/// Monday shift plan: the recommended decisions fitted into the crew Sam has today and the clock
/// (python/basketguard_shift.py). Sam can save the plan as work orders, records of the SCO custom
/// object BGWorkOrder written through SCO's Data Model API, and remove them again.
Class BasketGuard.Shift
{

/// The plan for a crew of crew people working hours hours each, as JSON.
ClassMethod PlanJSON(crew As %Integer = 6, hours As %Numeric = 8) As %String [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_decisions as bd
    import basketguard_shift as bs
    util = iris.cls("BasketGuard.Util")
    asof, window = util.AsOf(), int(util._GetParameter("SHIPWINDOWDAYS"))
    brief = json.loads(iris.cls("BasketGuard.Monday").BriefJSON(asof, 14, window))
    plan = json.loads(iris.cls("BasketGuard.Zones").PlanJSON(""))
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    cases = bd.cases(q, brief, plan, asof, window)["cases"]
    out = bs.plan_shift(q, brief, plan, cases, asof, window, crew, hours)
    # Link a proposed task to the exact current case, without opening an issue or running analysis from this endpoint.
    refs = {c["kind"]: json.loads(iris.cls("BasketGuard.Shift").NativeTaskJSON(c["kind"], c["category"], c["objectId"])) for c in cases}
    for task in out["today"] + out["nextShift"]:
        task["native"] = refs.get(task["kind"], {})
    rows = q("SELECT uid, kind, task, crewHours, startAt, endAt, state FROM SC_Data.BGWorkOrder WHERE planDay = ? ORDER BY startAt, uid", str(asof)[:10]) if iris.cls("%Dictionary.CompiledClass")._ExistsId("SC.Data.BGWorkOrder") else []
    out["saved"] = [{"uid": r[0], "kind": r[1], "task": r[2], "crewHours": float(r[3] or 0), "startAt": str(r[4]), "endAt": str(r[5]), "state": r[6]} for r in rows]
    # Match the actual saved work order, not simply another record with the same kind or position.
    from datetime import datetime, timezone
    def instant(value):
        try:
            t = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)
        except (AttributeError, ValueError):
            return None
    saved = {r["uid"]: r for r in out["saved"]}
    for i, task in enumerate(out["today"], 1):
        record = saved.get(f"WO-{str(asof)[:10]}-{i:03d}")
        label = (task["task"] + (f' (lot {task["lot"]})' if task.get("lot") else ""))[:256]
        if (record and record["state"] in ("planned", "done") and record["kind"] == task["kind"] and record["task"] == label
                and record["crewHours"] == task["hours"]
                and instant(record["startAt"]) == instant(task["startUtc"])
                and instant(record["endAt"]) == instant(task["endUtc"])):
            task["workOrder"] = record["uid"]
            task["workOrderState"] = record["state"]
    out["confirmation"] = json.loads(iris.cls("BasketGuard.Shift").ConfirmationJSON(str(asof)[:10]))
    return json.dumps(out, default=str)
}

/// Read references for this exact case. Never opens an issue or submits Workflow.
ClassMethod NativeTaskJSON(kind As %String, category As %String, objectId As %String) As %String
{
    set id = ##class(BasketGuard.Decisions).OpenIssueId(kind, category, objectId)
    if id = "" quit "{}"
    set issue = ##class(SC.Data.Issue).%OpenId(id)
    if '$isobject(issue) quit "{}"
    set a = ##class(BasketGuard.Decisions).LatestAnalysis(issue)
    set workflow = ##class(BasketGuard.Workflow).Status(issue, a)
    set ref = {"issue": (issue.uid), "workflow": (workflow.status)}
    quit ref.%ToJSON()
}

ClassMethod Plan(crew As %Integer = 6, hours As %Numeric = 8) As %DynamicObject
{
    quit {}.%FromJSON(..PlanJSON(crew, hours))
}

/// Save today's part of the plan as BGWorkOrder records, replacing only a schedule with no completed work.
ClassMethod Save(crew As %Integer = 6, hours As %Numeric = 8) As %DynamicObject
{
    lock +^BasketGuard("decisions"):10
    else  quit {"httpStatus": 409, "error": "A warehouse update is already in progress. Reload and try again."}
    set transaction = $tlevel
    try {
        tstart
        set r = ..SaveLocked(crew, hours)
        tcommit
    } catch ex {
        while $tlevel > transaction { trollback 1 }
        set r = {"httpStatus": 500, "error": "Could not save the schedule. Nothing was changed."}
    }
    lock -^BasketGuard("decisions")
    quit r
}

ClassMethod SaveLocked(crew As %Integer, hours As %Numeric) As %DynamicObject [ Private ]
{
    set plan = ..Plan(crew, hours), day = $extract(plan.asOf, 1, 10)
    // UIDs identify positions, not stable tasks across plans. Do not replace a day
    // once a native row is done. Confirmation and Save hold the same decision lock.
    // BGWorkOrder is generated during install; defer resolving the table until Save.
    set completed = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS finished FROM SC_Data.BGWorkOrder WHERE planDay = ? AND state = 'done'", day)
    if '$isobject(completed) { $$$ThrowOnError($$$ERROR($$$GeneralError, "Could not verify completed work orders.")) }
    if 'completed.%Next() { $$$ThrowOnError($$$ERROR($$$GeneralError, "Could not verify completed work orders.")) }
    if completed.finished > 0 quit {"httpStatus": 409, "error": "This saved shift includes completed work. Nothing was replaced. You can still preview a new crew plan."}
    set removed = ..RemoveLocked(day), n = 0, err = ""
    set ^BasketGuard("shiftGeneration") = $get(^BasketGuard("shiftGeneration")) + 1
    set it = plan.today.%GetIterator()
    while it.%GetNext(, .t) {
        set n = n + 1
        set body = {"uid": ("WO-"_day_"-"_$translate($justify(n, 3), " ", "0")), "kind": (t.kind), "task": ($extract(t.task_$select(t.lot'="": " (lot "_t.lot_")", 1: ""), 1, 256)),
                    "crewHours": (+t.hours), "startAt": (t.startUtc), "endAt": (t.endUtc), "deadlineAt": (t.deadlineUtc), "protectsUsd": (+t.protects), "state": "planned", "planDay": (day)}
        set err = ##class(BasketGuard.DataApi).Call("Create", "BGWorkOrder", "", body.%ToJSON())
        quit:err'=""
    }
    $$$ThrowOnError($select(err = "": $$$OK, 1: $$$ERROR($$$GeneralError, err)))
    do ##class(BasketGuard.Demo).Touch("shift", "")
    quit {"httpStatus": 200, "saved": (n), "replaced": (removed), "crew": (plan.crew), "hoursPerPerson": (plan.hoursPerPerson),
          "message": (n_" work orders saved in SCO (custom object BGWorkOrder) for "_plan.crew_" people, "_plan.shiftStart_" to "_plan.shiftEnd_".")}
}

/// Remove the saved work orders of a day ("" = the as-of day, "*" = every day). Returns how many were removed.
ClassMethod Remove(day As %String = "") As %Integer
{
    lock +^BasketGuard("decisions"):10
    else  quit -1
    set transaction = $tlevel
    try {
        tstart
        set n = ..RemoveLocked(day)
        tcommit
    } catch ex {
        while $tlevel > transaction { trollback 1 }
        lock -^BasketGuard("decisions")
        throw ex
    }
    lock -^BasketGuard("decisions")
    quit n
}

ClassMethod RemoveLocked(day As %String) As %Integer [ Private ]
{
    set:day="" day = $extract(##class(BasketGuard.Util).AsOf(), 1, 10)
    quit:'##class(%Dictionary.CompiledClass).%ExistsId("SC.Data.BGWorkOrder") 0
    set n = 0, rs = $select(day = "*": ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.BGWorkOrder"),
                            1: ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.BGWorkOrder WHERE planDay = ?", day))
    while rs.%Next() {
        set err = ##class(BasketGuard.DataApi).Call("Delete", "BGWorkOrder", rs.uid)
        $$$ThrowOnError($select(err = "": $$$OK, 1: $$$ERROR($$$GeneralError, err)))
        set n = n + 1
    }
    quit n
}


/// Operator acknowledgments are local only, with the same authenticated role as private intake.
ClassMethod CanConfirm() As %Boolean
{
    quit '##class(BasketGuard.Demo).Enabled() && '$data(^BasketGuard("cloudStart")) && ($username '= "") && ($zconvert($username, "U") '= "UNKNOWNUSER") && $listfind($listfromstring($roles), "%All")
}

/// Only the exact saved schedule row for a supplier call, not a lot, move, PO, or receipt.
ClassMethod CallOrders(day As %String, uid As %String = "") As %SQL.StatementResult [ Private ]
{
    set sql = "SELECT ID,uid,task,state,startAt,endAt,crewHours,deadlineAt,protectsUsd FROM SC_Data.BGWorkOrder WHERE planDay = ? AND kind = 'shortage' AND state = 'planned' AND task LIKE 'Call %'"
    quit $select(uid = "": ##class(%SQL.Statement).%ExecDirect(, sql_" ORDER BY startAt, ID", day),
                 1: ##class(%SQL.Statement).%ExecDirect(, sql_" AND %EXACT(uid) = ?", day, uid))
}

ClassMethod CallProof(r As %SQL.StatementResult) As %String [ Private ]
{
    // Canonical UTF-8 text, never an implementation-specific binary SQL value list.
    set row = {"generation": (+$get(^BasketGuard("shiftGeneration"))), "rowId": (r.ID_""), "uid": (r.uid_""), "task": (r.task_""),
               "start": (r.startAt_""), "end": (r.endAt_""), "deadline": (r.deadlineAt_""), "hours": (+r.crewHours), "estimated": (+r.protectsUsd)}
    quit $system.Encryption.ToHex($system.Encryption.SHAHash(256, $zconvert(row.%ToJSON(), "O", "UTF8")))
}

ClassMethod ConfirmationJSON(day As %String) As %String
{
    set out = {"enabled": false, "eligible": [], "history": []}
    if '..CanConfirm() || '##class(%Dictionary.CompiledClass).%ExistsId("SC.Data.BGWorkOrder") quit out.%ToJSON()
    set out.enabled = 1, rs = ..CallOrders(day)
    while rs.%Next() {
        do out.eligible.%Push({"uid": (rs.uid), "task": (rs.task), "proof": (..CallProof(rs))})
    }
    set id = ""
    for n = 1:1:20 {
        set id = $order(^BasketGuard("shiftCallAudit", day, id), -1, entry)
        quit:id=""
        do out.history.%Push({}.%FromJSON(entry))
    }
    quit out.%ToJSON()
}

ClassMethod ConfirmCall(uid As %String, proof As %String, note As %String) As %DynamicObject
{
    if '..CanConfirm() quit {"httpStatus": 403, "error": "Only an authenticated local operator can record a call."}
    if (proof = "") || ($length(proof) > 1400) || ($length(note) > 200) || ($zstrip(note, "<>W") = "") {
        quit {"httpStatus": 400, "error": "Review the saved work order and include a short call note."}
    }
    lock +^BasketGuard("decisions"):10
    else  quit {"httpStatus": 409, "error": "A warehouse update is in progress. Reload the schedule."}
    set transaction = $tlevel
    try {
        tstart
        set r = ..ConfirmLocked(uid, proof, $zstrip(note, "<>W"))
        tcommit
    } catch {
        while $tlevel > transaction { trollback 1 }
        set r = {"httpStatus": 500, "error": "The call was not recorded. Nothing was changed."}
    }
    lock -^BasketGuard("decisions")
    quit r
}

ClassMethod ConfirmLocked(uid As %String, proof As %String, note As %String) As %DynamicObject [ Private ]
{
    set day = $extract(##class(BasketGuard.Util).AsOf(), 1, 10), row = ..CallOrders(day), found = 0
    while row.%Next() {
        if row.uid = uid { set found = 1 quit }
    }
    if 'found quit {"httpStatus": 409, "error": "This saved call is not planned now. It may have been recorded, removed or replaced."}
    if ..CallProof(row) '= proof quit {"httpStatus": 409, "error": "This work order changed. Review the current schedule before recording the call."}
    set id = row.ID, task = row.task, uid = row.uid
    set err = ##class(BasketGuard.DataApi).Call("Update", "BGWorkOrder", uid, "{""state"":""done""}")
    $$$ThrowOnError($select(err = "": $$$OK, 1: $$$ERROR($$$GeneralError, err)))
    set check = ##class(%SQL.Statement).%ExecDirect(, "SELECT state FROM SC_Data.BGWorkOrder WHERE ID = ? AND %EXACT(uid) = ?", id, uid)
    if 'check.%Next() || (check.state '= "done") {
        $$$ThrowOnError($$$ERROR($$$GeneralError, "Native work order update cannot be verified."))
    }
    set audit = {"uid": (uid), "task": (task), "state": "done", "confirmedBy": ($username),
                 "confirmedAtUtc": ($translate($zdatetime($ztimestamp, 3, 1), " ", "T")_"Z"),
                 "note": (note), "effect": "Operator reported the call. No contact, ETA, receipt, stock or SCO Issue was changed."}
    set ^BasketGuard("shiftCallAudit", day, id) = audit.%ToJSON()
    quit {"httpStatus": 200, "confirmation": (audit)}
}

}
