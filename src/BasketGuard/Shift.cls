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
        if (record and record["state"] == "planned" and record["kind"] == task["kind"] and record["task"] == label
                and record["crewHours"] == task["hours"]
                and instant(record["startAt"]) == instant(task["startUtc"])
                and instant(record["endAt"]) == instant(task["endUtc"])):
            task["workOrder"] = record["uid"]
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

/// Save today's part of the plan as BGWorkOrder records (replacing any saved for the same day).
ClassMethod Save(crew As %Integer = 6, hours As %Numeric = 8) As %DynamicObject
{
    set plan = ..Plan(crew, hours), day = $extract(plan.asOf, 1, 10)
    set removed = ..Remove(day), n = 0, err = ""
    set it = plan.today.%GetIterator()
    while it.%GetNext(, .t) {
        set n = n + 1
        set body = {"uid": ("WO-"_day_"-"_$translate($justify(n, 3), " ", "0")), "kind": (t.kind), "task": ($extract(t.task_$select(t.lot'="": " (lot "_t.lot_")", 1: ""), 1, 256)),
                    "crewHours": (+t.hours), "startAt": (t.startUtc), "endAt": (t.endUtc), "deadlineAt": (t.deadlineUtc), "protectsUsd": (+t.protects), "state": "planned", "planDay": (day)}
        set err = ##class(BasketGuard.DataApi).Call("Create", "BGWorkOrder", "", body.%ToJSON())
        quit:err'=""
    }
    if err '= "" quit {"httpStatus": 500, "error": (err)}
    do ##class(BasketGuard.Demo).Touch("shift", "")
    quit {"httpStatus": 200, "saved": (n), "replaced": (removed), "crew": (plan.crew), "hoursPerPerson": (plan.hoursPerPerson),
          "message": (n_" work orders saved in SCO (custom object BGWorkOrder) for "_plan.crew_" people, "_plan.shiftStart_" to "_plan.shiftEnd_".")}
}

/// Remove the saved work orders of a day ("" = the as-of day, "*" = every day). Returns how many were removed.
ClassMethod Remove(day As %String = "") As %Integer
{
    set:day="" day = $extract(##class(BasketGuard.Util).AsOf(), 1, 10)
    quit:'##class(%Dictionary.CompiledClass).%ExistsId("SC.Data.BGWorkOrder") 0
    set n = 0, rs = $select(day = "*": ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.BGWorkOrder"),
                            1: ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.BGWorkOrder WHERE planDay = ?", day))
    while rs.%Next() {
        if ##class(BasketGuard.DataApi).Call("Delete", "BGWorkOrder", rs.uid) = "" set n = n + 1
    }
    quit n
}

}
