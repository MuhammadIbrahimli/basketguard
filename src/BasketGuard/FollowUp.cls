/// Follow-up checks (python/basketguard_followup.py). Each decision that promises something
/// for the next shift (the chased truck arrives, the moved stock is dry, the pulled lots are off
/// the pick face) is saved as a record of the SCO custom object BGExpectation through SCO's Data
/// Model API. When the plan date reaches the next shift, BasketGuard checks it. If it did not
/// hold, SCO raises a follow-up issue through the problem's own issue KPI, with fresh options.
Class BasketGuard.FollowUp
{

ClassMethod Ready() As %Boolean
{
    quit ##class(%Dictionary.CompiledClass).%ExistsId("SC.Data.BGExpectation")
}

/// What an option promises, judged on the data before it is carried out; "" when it promises nothing.
ClassMethod PromiseJSON(kind As %String, actionJSON As %String, objectId As %String) As %String [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_followup as bf
    util = iris.cls("BasketGuard.Util")
    asof, window = util.AsOf(), int(util._GetParameter("SHIPWINDOWDAYS"))
    brief = json.loads(iris.cls("BasketGuard.Monday").BriefJSON(asof, 14, window)) if kind == "shortage" else {}
    plan = json.loads(iris.cls("BasketGuard.Zones").PlanJSON("")) if kind == "zone" else {}
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    r = bf.promise(q, kind, json.loads(actionJSON or "{}"), objectId, brief, plan, asof, window)
    return json.dumps(r) if r else ""
}

/// Save the promise of the decision on issueUid. Never fails the decision: a problem is kept in ^BasketGuard("followUpError").
ClassMethod Expect(issueUid As %String, kind As %String, objectId As %String, promiseJSON As %String) As %String
{
    quit:(promiseJSON = "")||'..Ready() ""
    set err = ""
    try {
        set p = {}.%FromJSON(promiseJSON), uid = $extract("CHK-"_issueUid, 1, 64)
        do ##class(BasketGuard.DataApi).Call("Delete", "BGExpectation", uid)
        set body = {"uid": (uid), "decisionIssue": (issueUid), "kind": (kind), "objectId": (objectId), "promise": ($extract(p.promise, 1, 512)),
                    "scope": ($extract(p.scope, 1, 4000)), "dueAsOf": (p.dueAsOf), "state": "waiting"}
        set err = ##class(BasketGuard.DataApi).Call("Create", "BGExpectation", "", body.%ToJSON())
    } catch ex {
        set err = $system.Status.GetErrorText(ex.AsStatus())
    }
    set:err'="" ^BasketGuard("followUpError") = $zdatetime($ztimestamp, 3)_" "_err
    quit err
}

/// Results of the waiting checks whose time has come, as JSON: [{uid, kind, kept, detail}].
ClassMethod CheckJSON(asOf As %String) As %String [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_followup as bf
    util = iris.cls("BasketGuard.Util")
    window = int(util._GetParameter("SHIPWINDOWDAYS"))
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    rows = q("SELECT uid, kind, scope FROM SC_Data.BGExpectation WHERE state = 'waiting' AND dueAsOf <= ?", str(asOf))
    kinds = {r[1] for r in rows}
    brief = json.loads(iris.cls("BasketGuard.Monday").BriefJSON(asOf, 14, window)) if "shortage" in kinds else {}
    plan = json.loads(iris.cls("BasketGuard.Zones").PlanJSON("")) if "zone" in kinds else {}
    out = []
    for uid, kind, scope in rows:
        kept, detail = bf.check(q, kind, scope or "", brief, plan, asOf, window)
        out.append({"uid": uid, "kind": kind, "kept": kept, "detail": detail})
    return json.dumps(out)
}

/// Check every promise that is due at the current plan date. A broken promise whose problem is
/// still among cases gets a follow-up issue, raised by SCO through the kind's issue KPI.
/// Called by Decisions.State under the decisions lock. Returns how many were checked.
ClassMethod CheckDue(cases As %DynamicObject) As %Integer
{
    quit:'..Ready() 0
    set asOf = cases.asOf
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT TOP 1 uid FROM SC_Data.BGExpectation WHERE state = 'waiting' AND dueAsOf <= ?", asOf)
    quit:'rs.%Next() 0
    set n = 0, results = {}.%FromJSON(..CheckJSON(asOf)), it = results.%GetIterator()
    while it.%GetNext(, .r) {
        set n = n + 1, upd = {"state": ($select(r.kept: "kept", 1: "broken")), "detail": ($extract(r.detail, 1, 512)), "checkedAsOf": (asOf)}
        if 'r.kept {
            set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT decisionIssue, objectId FROM SC_Data.BGExpectation WHERE uid = ?", r.uid)
            do rs.%Next()
            set c = "", ci = cases.cases.%GetIterator()
            while ci.%GetNext(, .x) { if (x.kind = r.kind) && (x.objectId = rs.objectId) set c = x }
            if $isobject(c) set upd.followUpIssue = ..RaiseFollowUp(r.uid, rs.decisionIssue, c, r.detail)
        }
        set err = ##class(BasketGuard.DataApi).Call("Update", "BGExpectation", r.uid, upd.%ToJSON())
        set:err'="" ^BasketGuard("followUpError") = $zdatetime($ztimestamp, 3)_" "_err
    }
    do:n ##class(BasketGuard.Demo).Touch("check", "")
    quit n
}

/// SCO raises the follow-up issue: a new BGProblem of the same kind, listed by the kind's issue KPI.
ClassMethod RaiseFollowUp(checkUid As %String, decisionIssue As %String, c As %DynamicObject, detail As %String) As %String
{
    set prefix = "BG-"_$case(c.kind, "zone": "HUM", "shortage": "SHT", : "EXP")
    set newUid = prefix_"-"_$translate($zdatetime($ztimestamp, 8, 1), ": ", "")_"-F"_$increment(^BasketGuard("followUpSequence"))
    set body = {"issueCategory": (c.category), "source": "BasketGuard", "triggerType": "externalEvent", "triggerObjectId": "BasketGuard.FollowUp",
                "severity": ($select(c.atStake >= 10000: 1, 1: 2)), "urgency": 1, "processName": (##class(BasketGuard.Decisions).#PROCESS),
                "description": ($extract("Follow-up: the last decision did not hold. "_detail, 1, 128)),
                "issueData": ($extract({"reopenedFrom": (decisionIssue), "followUpOf": (checkUid), "check": (detail)}.%ToJSON(), 1, 512)),
                "reopenedFrom": (decisionIssue), "atStake": (c.atStake)}
    set uid = ##class(BasketGuard.Problems).Raise(c.kind, newUid, c.objectType, c.objectId, body, .err)
    set:err'="" ^BasketGuard("followUpError") = $zdatetime($ztimestamp, 3)_" "_err
    quit uid
}

/// The check of a decision, for Done today: {promise, dueAsOf, state, detail, followUpIssue}, or "".
ClassMethod For(issueUid As %String) As %DynamicObject
{
    quit:'..Ready() ""
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid, promise, dueAsOf, state, detail, followUpIssue FROM SC_Data.BGExpectation WHERE decisionIssue = ?", issueUid)
    quit:'rs.%Next() ""
    quit {"uid": (rs.uid), "promise": (rs.promise), "dueAsOf": (rs.dueAsOf), "state": (rs.state), "detail": (rs.detail), "followUpIssue": (rs.followUpIssue)}
}

/// The follow-up note of an issue SCO raised for a broken promise, or "".
ClassMethod Note(issue As SC.Data.Issue) As %String
{
    quit:issue.issueData'["""followUpOf""" ""
    set check = ""
    try { set check = {}.%FromJSON(issue.issueData).check } catch { }
    quit check
}

/// Undo of the decision on issueUid: its promise no longer stands.
ClassMethod Undone(issueUid As %String)
{
    quit:'..Ready()
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.BGExpectation WHERE decisionIssue = ? AND state = 'waiting'", issueUid)
    while rs.%Next() { do ##class(BasketGuard.DataApi).Call("Update", "BGExpectation", rs.uid, {"state": "undone"}.%ToJSON()) }
}

/// Remove every saved check (Reset demo).
ClassMethod Remove() As %Integer
{
    quit:'..Ready() 0
    set n = 0, rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.BGExpectation")
    while rs.%Next() { set:##class(BasketGuard.DataApi).Call("Delete", "BGExpectation", rs.uid)="" n = n + 1 }
    quit n
}

}
