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
    rows = q("SELECT uid, kind, task, crewHours, startAt, endAt, state FROM SC_Data.BGWorkOrder WHERE planDay = ? ORDER BY startAt, uid", str(asof)[:10]) if iris.cls("%Dictionary.CompiledClass")._ExistsId("SC.Data.BGWorkOrder") else []
    out["saved"] = [{"uid": r[0], "kind": r[1], "task": r[2], "crewHours": float(r[3] or 0), "startAt": str(r[4]), "endAt": str(r[5]), "state": r[6]} for r in rows]
    return json.dumps(out, default=str)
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
