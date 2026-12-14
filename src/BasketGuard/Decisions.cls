/// Sam's decisions, kept in SCO.
///
/// Each "do this first" problem (damp air over the zones, the most valuable short part,
/// lots that cannot go to stores) gets one open SCO Issue whose processName is
/// BasketGuard.BP.DecisionAnalysis. SCO's own issue analysis (scbi runissueanalysis) runs that
/// process, which saves 2-3 options with their dollar cost as SCO ActionScenarios. Sam picks
/// one on the dashboard: BasketGuard carries it out, SCO closes the issue (scbi closeissue),
/// and the issue keeps who decided, when and why.
Class BasketGuard.Decisions
{

Parameter PROCESS = "BasketGuard.BP.DecisionAnalysis";

Parameter LOCATION = "LOC-WARE-001";

/// After Sam decides on a problem, BasketGuard does not open a new issue for the same
/// problem (same kind, same location or part) for this many hours.
Parameter QUIETHOURS = 12;

/// The current problems and their options, from the Monday plan and the zone plan.
ClassMethod CasesJSON() As %String [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_decisions as bd
    util = iris.cls("BasketGuard.Util")
    asof, window = util.AsOf(), int(util._GetParameter("SHIPWINDOWDAYS"))
    brief = json.loads(iris.cls("BasketGuard.Monday").BriefJSON(asof, 14, window))
    plan = json.loads(iris.cls("BasketGuard.Zones").PlanJSON(""))
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    out = bd.cases(q, brief, plan, asof, window)
    out["asOf"] = asof
    return json.dumps(out, default=str)
}

ClassMethod Cases() As %DynamicObject
{
    quit {}.%FromJSON(..CasesJSON())
}

/// Carry out one option. Returns what was done, as JSON.
ClassMethod ApplyJSON(kind As %String, actionJSON As %String) As %String [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_decisions as bd
    action = json.loads(actionJSON)
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    run = lambda sql, *args: iris.sql.exec(sql, *args)
    util = iris.cls("BasketGuard.Util")
    if kind == "zone":
        plan = json.loads(iris.cls("BasketGuard.Zones").PlanJSON(""))
        done = bd.apply_moves(q, run, plan, action.get("moves"))
        done["summary"] = ("Moved %s units (%s of stock) to dry zones." % (format(done["units"], ","), bd.usd(done["value"]))
                           if done["units"] else "Stock left where it is.")
    elif kind == "expiry":
        lots = bd.expiry_lots(q, util.AsOf(), int(util._GetParameter("SHIPWINDOWDAYS")))
        done = bd.apply_expiry(run, lots, action)
        parts = []
        if done["pulledLots"]:
            parts.append("Pulled %d expired lots (%s units) off the pick face" % (done["pulledLots"], format(int(done["pulledUnits"]), ",")))
        if done["localLots"]:
            parts.append("sent %d lots (%s units) to local sales" % (done["localLots"], format(int(done["localUnits"]), ",")))
        done["summary"] = ("; ".join(parts) + ".") if parts else "Lots left in the racks."
        done["summary"] = done["summary"][0].upper() + done["summary"][1:]
    elif kind == "shortage":
        t = action.get("type")
        done = {"summary": {"expedite": "Expedite request for %s noted; the message to send is in the option." % action.get("supplier"),
                            "buy": "Extra purchase of %s units from %s noted for purchasing." % (format(int(action.get("units") or 0), ","), action.get("supplier")),
                            "wait": "Waiting for the regular deliveries."}.get(t, "Noted.")}
    else:
        done = {"summary": "Nothing to do."}
    return json.dumps(done, default=str)
}

/// Called by BasketGuard.BP.DecisionAnalysis inside SCO's issue analysis job.
ClassMethod FillAnalysis(context As SC.Core.BP.IssueContext, issueUid As %String, analysisId As %Integer) As %Status
{
    set context.issueId = issueUid
    set analysis = ##class(SC.Core.Data.Internal.IssueAnalysis).%OpenId(analysisId)
    if '$isobject(analysis) quit $$$ERROR($$$GeneralError, "Analysis "_analysisId_" not found")
    set context.analysis = analysis
    set case = ..CaseFor(context.issue)
    if '$isobject(case) {
        set analysis.rootCauseAnalysis = "BasketGuard finds nothing left to decide for this issue: the data changed since it was opened."
        set analysis.recommendation = "Close the issue."
        set analysis.supportingData = "none"
        quit analysis.%Save()
    }
    set it = case.options.%GetIterator()
    while it.%GetNext(, .o) {
        do context.createNewScenario()
        set s = context.newScenario
        set s.optionNumber = o.number, s.optionName = $extract(o.name, 1, 64), s.description = $extract(o.description, 1, 512)
        set s.costImpact = o.costImpact, s.timeImpact = o.timeImpact, s.feasibility = o.feasibility, s.recommended = o.recommended
        set s.supportingData = $extract({"action": (o.action), "currency": "USD", "timeUnit": "hours"}.%ToJSON(), 1, 512)
        do context.addScenarioToAnalysis()
    }
    set analysis.rootCauseAnalysis = $extract(case.root, 1, 512)
    set analysis.impactAnalysis = $extract(case.impact, 1, 512)
    set analysis.recommendation = $extract(case.recommendation, 1, 128)
    set analysis.supportingData = case.fingerprint
    // SCO copies the analysis's severity and urgency onto the issue: keep the issue's own.
    set issue = context.issue
    if $isobject(issue) set analysis.severity = issue.severity, analysis.urgency = issue.urgency
    set sc = context.saveAnalysisToIssue()
    quit $$$ADDSC(sc, analysis.%Save())
}

/// The case (problem with options) an issue stands for, or "" when it is gone.
ClassMethod CaseFor(issue As SC.Data.Issue, cases As %DynamicObject = "") As %DynamicObject
{
    if '$isobject(issue) quit ""
    set:'$isobject(cases) cases = ..Cases()
    set kind = ..KindOf(issue.issueCategory), it = cases.cases.%GetIterator()
    while it.%GetNext(, .c) {
        if (c.kind = kind) && ((kind '= "shortage") || (c.objectId = issue.impactedObjectId)) quit
        set c = ""
    }
    quit $get(c)
}

ClassMethod KindOf(category As %String) As %String
{
    quit $case(category, "Humidity": "zone", "BG-Shortage": "shortage", "BG-Expiry": "expiry", : "")
}

/// GET /decisions: open SCO issues with SCO's options, the cost of doing nothing and what
/// was decided today. Opens issues and asks SCO for a fresh analysis where needed.
ClassMethod State() As %DynamicObject
{
    set cases = ..Cases(), open = [], pending = 0, seen = "", nothing = 0, protect = 0, lead = ""
    lock +^BasketGuard("decisions"):10
    try {
        set it = cases.cases.%GetIterator()
        while it.%GetNext(, .c) {
            set issue = ..OpenIssueFor(c)
            if '$isobject(issue) continue
            set seen = seen_$listbuild(issue.uid)
            set a = ..LatestAnalysis(issue)
            if '$isobject(a) || ((a.status = "completed" || (a.status = "failed")) && (a.supportingData '= c.fingerprint)) {
                do ..Sco("RunIssueAnalysis", issue.uid)
                set a = ..LatestAnalysis(issue)
            }
            set last = c.options.%Get(c.options.%Size() - 1), best = last
            set oi = c.options.%GetIterator()
            while oi.%GetNext(, .o) { set:o.recommended best = o }
            set nothing = nothing + last.costImpact, protect = protect + (last.costImpact - best.costImpact)
            set:c.kind="zone" lead = $extract(c.recommendation, 1, *-1)_": it protects "_..Usd(last.costImpact - best.costImpact)_" of stock."
            set row = {"uid": (issue.uid), "kind": (c.kind), "title": (c.title), "atStake": (c.atStake), "severity": (issue.severity),
                       "urgency": (issue.urgency), "opened": (issue.recordCreatedTime), "analysis": (..AnalysisJSON(a, c))}
            set:row.analysis.status'="ready" pending = pending + 1
            do open.%Push(row)
        }
        // Issues BasketGuard opened earlier whose problem is gone (a delivery came, a date changed).
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.Issue WHERE status = 'open' AND issueCategory IN ('BG-Shortage','BG-Expiry')")
        while rs.%Next() {
            continue:$listfind(seen, rs.uid)
            do ..Sco("CloseIssue", rs.uid)
            do ..Stamp(rs.uid, "noLongerValid", "The data changed and BasketGuard finds nothing left to decide.", "BasketGuard")
        }
    } catch ex {
        lock -^BasketGuard("decisions")
        throw ex
    }
    lock -^BasketGuard("decisions")
    set n = open.%Size()
    set headline = $select(n = 0: "Nothing waits for a decision right now.",
        1: lead_$select(lead '= "": " ", 1: "")_"Doing nothing on "_$select(n = 1: "this problem", 1: "these "_n_" problems")_" would cost "_..Usd(nothing)_"; the recommended options save "_..Usd(protect)_".")
    quit {"asOf": (cases.asOf), "currency": "USD", "headline": (headline), "costOfDoingNothing": (nothing), "recommendedSaves": (protect),
          "open": (open), "pending": (pending), "done": (..Done()),
          "how": "Each problem is an SCO Issue. SCO's issue analysis runs BasketGuard.BP.DecisionAnalysis, which saves the options as SCO scenarios; picking one carries it out and closes the issue through SCO's closeissue API."}
}

/// The open SCO issue for a case; opens one when there is none.
ClassMethod OpenIssueFor(c As %DynamicObject) As SC.Data.Issue
{
    set cat = c.category, obj = c.objectId
    &sql(SELECT TOP 1 ID INTO :id FROM SC_Data.Issue WHERE issueCategory = :cat AND impactedObjectId = :obj AND status = 'open' ORDER BY ID DESC)
    if SQLCODE = 0 {
        set issue = ##class(SC.Data.Issue).%OpenId(id)
    } else {
        if ..DecidedRecently(c.kind, obj) '= "" quit ""
        set issue = ##class(SC.Data.Issue).%New()
        set issue.uid = "BG-"_$case(c.kind, "zone": "HUM", "shortage": "SHT", : "EXP")_"-"_$translate($zdatetime($ztimestamp, 8, 1), ": ", "")
        set issue.issueCategory = cat, issue.impactedObjectType = c.objectType, issue.impactedObjectId = obj
        set issue.triggerType = "externalEvent", issue.triggerObjectId = "BasketGuard.Decisions", issue.source = "BasketGuard", issue.status = "open"
        set issue.severity = $select(c.atStake >= 10000: 1, 1: 2), issue.urgency = $select(c.kind = "expiry": 2, 1: 1)
    }
    if issue.processName '= ..#PROCESS set issue.processName = ..#PROCESS
    // A humidity issue keeps the weather monitor's text; the others follow the case.
    if c.kind '= "zone" {
        set issue.description = $extract(c.title, 1, 128)
        set issue.issueData = $extract({"atStake": (c.atStake), "currency": "USD", "recommendation": (c.recommendation)}.%ToJSON(), 1, 512)
    }
    set sc = issue.%Save()
    quit $select($$$ISOK(sc): issue, 1: "")
}

ClassMethod LatestAnalysis(issue As SC.Data.Issue) As SC.Core.Data.Internal.IssueAnalysis
{
    set iid = issue.%Id()
    &sql(SELECT TOP 1 ID INTO :aid FROM SC_Core_Data_Internal.IssueAnalysis WHERE issueId = :iid ORDER BY runSequence DESC, ID DESC)
    quit $select(SQLCODE = 0: ##class(SC.Core.Data.Internal.IssueAnalysis).%OpenId(aid), 1: "")
}

/// SCO's analysis as the dashboard shows it: the options are read back from SCO's scenarios.
ClassMethod AnalysisJSON(a, c As %DynamicObject) As %DynamicObject
{
    if '$isobject(a) quit {"status": "requested", "message": "Asking SCO to analyse this issue."}
    if (a.status '= "completed") && (a.status '= "failed") quit {"status": "analysing", "run": (a.runSequence), "message": "SCO is analysing this issue; its queue picks up new work every 30 seconds."}
    if a.status = "failed" quit {"status": "failed", "run": (a.runSequence), "message": (a.statusMessage)}
    if a.supportingData '= c.fingerprint quit {"status": "analysing", "run": (a.runSequence), "message": "The numbers changed; SCO is analysing the issue again."}
    set opts = []
    for i = 1:1:a.scenarios.Count() {
        set s = a.scenarios.GetAt(i)
        do opts.%Push({"number": (s.optionNumber), "name": (s.optionName), "description": (s.description), "costImpact": (+s.costImpact),
                       "timeImpact": ($select(s.timeImpact = "": "", 1: +s.timeImpact)), "recommended": (''s.recommended)})
    }
    quit {"status": "ready", "run": (a.runSequence), "analysisId": (a.%Id()), "rootCause": (a.rootCauseAnalysis), "impact": (a.impactAnalysis),
          "recommendation": (a.recommendation), "options": (opts), "analysedAt": (a.lastUpdatedTime)}
}

/// POST /decisions/{uid} {"option":"1","why":"..."}: carry out the option and close the issue in SCO.
ClassMethod Decide(uid As %String, optionNumber As %String, why As %String = "", user As %String = {$username}) As %DynamicObject
{
    if $get(^BasketGuard("demo")) && ((user = "UnknownUser") || (user = "")) set user = "demo visitor"
    lock +^BasketGuard("decisions"):10
    else  quit {"httpStatus": 409, "error": "Another decision is being saved. Try again in a moment."}
    try {
        set out = ..DecideLocked(uid, optionNumber, why, user)
    } catch ex {
        set out = {"httpStatus": 500, "error": ($system.Status.GetErrorText(ex.AsStatus()))}
    }
    lock -^BasketGuard("decisions")
    quit out
}

ClassMethod DecideLocked(uid As %String, optionNumber As %String, why As %String, user As %String) As %DynamicObject [ Private ]
{
    &sql(SELECT ID INTO :id FROM SC_Data.Issue WHERE uid = :uid)
    if SQLCODE '= 0 quit {"httpStatus": 404, "error": ("No SCO issue "_uid_".")}
    set issue = ##class(SC.Data.Issue).%OpenId(id)
    if issue.status '= "open" quit {"httpStatus": 409, "error": ("Issue "_uid_" is already "_issue.status_".")}
    set c = ..CaseFor(issue)
    if '$isobject(c) quit {"httpStatus": 409, "error": "Nothing is left to decide on this issue: the data changed. Reload the page."}
    set a = ..LatestAnalysis(issue)
    if '$isobject(a) || (a.status '= "completed") quit {"httpStatus": 409, "error": "SCO has not finished analysing this issue yet. Try again in half a minute."}
    if a.supportingData '= c.fingerprint {
        do ..Sco("RunIssueAnalysis", uid)
        quit {"httpStatus": 409, "error": "The numbers changed since SCO analysed this issue, so SCO is analysing it again. Reload in half a minute."}
    }
    set (opt, scen) = ""
    set it = c.options.%GetIterator()
    while it.%GetNext(, .o) { if o.number = optionNumber set opt = o quit }
    for i = 1:1:a.scenarios.Count() { set:a.scenarios.GetAt(i).optionNumber=optionNumber scen = a.scenarios.GetAt(i) }
    if '$isobject(opt) || '$isobject(scen) quit {"httpStatus": 400, "error": ("Option "_optionNumber_" is not one of SCO's options for "_uid_".")}
    set nothing = 0, it = c.options.%GetIterator()
    while it.%GetNext(, .o) { set:o.costImpact>nothing nothing = o.costImpact }
    // 1. SCO closes the issue through its own API. If it refuses, nothing has changed yet.
    set r = ..Sco("CloseIssue", uid)
    if r.Status '= "Success" quit {"httpStatus": 502, "error": ("SCO did not close the issue: "_r.Message)}
    // 2. Carry out the option.
    set done = {}.%FromJSON(..ApplyJSON(c.kind, opt.action.%ToJSON()))
    // 3. The record: on SCO's analysis and issue, and in BasketGuard's own log.
    set a.actionTaken = $extract("Option "_optionNumber_": "_opt.name, 1, 128), a.resolution = $extract("Chosen by "_user, 1, 50)
    do a.%Save()
    set why = $zstrip(why, "<>W")
    $$$ThrowOnError(..Stamp(uid, "manual", "Option "_optionNumber_": "_opt.name_". "_$select(why '= "": "Why: "_why_$select(".!?"[$extract(why, *): " ", 1: ". "), 1: "")_done.summary, user))
    set d = ##class(BasketGuard.Data.Decision).%New()
    set d.issueUid = uid, d.kind = c.kind, d.objectId = c.objectId, d.title = $extract(c.title, 1, 256), d.optionNumber = optionNumber, d.optionName = $extract(opt.name, 1, 128)
    set d.decidedBy = user, d.decidedAt = $zdatetime($ztimestamp, 3), d.why = $extract(why, 1, 512)
    set d.costAfter = opt.costImpact, d.valueProtected = nothing - opt.costImpact, d.done = $extract(done.%ToJSON(), 1, 4000)
    $$$ThrowOnError(d.%Save())
    quit {"httpStatus": 200, "issue": (uid), "closedBySco": true, "option": (optionNumber), "optionName": (opt.name), "decidedBy": (user),
          "decidedAt": (d.decidedAt), "why": (d.why), "costAfter": (+opt.costImpact), "valueProtected": (+d.valueProtected), "done": (done)}
}

/// Who, why and what was done, on the SCO issue (SCO's closeissue sets the status only).
/// type is one of SCO's resolution types: manual (Sam chose), bpl or noLongerValid.
ClassMethod Stamp(uid As %String, type As %String, note As %String, user As %String) As %Status
{
    &sql(SELECT ID INTO :id FROM SC_Data.Issue WHERE uid = :uid)
    if SQLCODE '= 0 quit $$$ERROR($$$GeneralError, "No issue "_uid)
    set issue = ##class(SC.Data.Issue).%OpenId(id)
    set issue.resolutionType = $extract(type, 1, 50), issue.resolutionNote = $extract(note, 1, 512), issue.resolutionUser = $extract(user, 1, 64)
    set:issue.closeTime="" issue.closeTime = $zdatetime($ztimestamp, 3)
    quit issue.%Save()
}

/// Call SCO's issue API (the code behind /api/SC/scbi/v1/runissueanalysis and /closeissue).
ClassMethod Sco(method As %String, uid As %String) As %DynamicObject
{
    new %response
    set %response = ##class(%CSP.Response).%New()
    try {
        set r = $classmethod("scbiAPI.impl", method, uid, {})
        set:'$isobject(r) r = $select($extract(r) = "{": {}.%FromJSON(r), 1: {"Status": "Error", "Message": (r)})
    } catch ex {
        set r = {"Status": "Error", "Message": ($system.Status.GetErrorText(ex.AsStatus()))}
    }
    quit r
}

/// Decisions in the last 24 hours, newest first.
ClassMethod Done() As %DynamicArray
{
    set out = [], since = ..UTCAgo(86400)
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT issueUid, kind, title, optionNumber, optionName, decidedBy, decidedAt, why, costAfter, valueProtected, done FROM BasketGuard_Data.Decision WHERE decidedAt >= ? ORDER BY decidedAt DESC, ID DESC", since)
    while rs.%Next() {
        set done = {}
        try { set done = {}.%FromJSON(rs.done) } catch { }
        do out.%Push({"issue": (rs.issueUid), "kind": (rs.kind), "title": (rs.title), "option": (rs.optionNumber), "optionName": (rs.optionName),
                      "decidedBy": (rs.decidedBy), "decidedAt": (rs.decidedAt), "why": (rs.why), "costAfter": (+rs.costAfter),
                      "valueProtected": (+rs.valueProtected), "summary": (done.summary)})
    }
    quit out
}

/// The uid of the issue Sam decided on in the last QUIETHOURS hours for this kind of
/// problem and object, or "".
ClassMethod DecidedRecently(kind As %String, objectId As %String) As %String
{
    set since = ..UTCAgo(..#QUIETHOURS * 3600)
    &sql(SELECT TOP 1 issueUid INTO :uid FROM BasketGuard_Data.Decision WHERE kind = :kind AND objectId = :objectId AND decidedAt >= :since ORDER BY decidedAt DESC)
    quit $select(SQLCODE = 0: uid, 1: "")
}

/// Dollars as Sam reads them: $12,345.
ClassMethod Usd(x As %Numeric) As %String
{
    quit "$"_$fnumber($normalize(x, 0), ",")
}

/// UTC timestamp (ODBC) the given number of seconds ago.
ClassMethod UTCAgo(seconds As %Integer) As %String
{
    set d = +$ztimestamp, t = $piece($ztimestamp, ",", 2) \ 1 - seconds
    while t < 0 { set d = d - 1, t = t + 86400 }
    quit $zdatetime(d_","_t, 3)
}

/// POST /demo/reset: put the demo back as it was installed (zones, lots, as-of date) and
/// forget the decisions. Closed SCO issues stay closed, as history.
ClassMethod Reset() As %DynamicObject
{
    lock +^BasketGuard("decisions"):10
    try {
        $$$ThrowOnError(##class(BasketGuard.Zones).Load(^BasketGuard("home")))
        &sql(UPDATE SC_Data.ProductInventory SET status = NULL WHERE status IN ('BG-Pulled', 'BG-LocalSale'))
        set lots = $select(SQLCODE = 0: %ROWCOUNT, 1: 0)
        &sql(DELETE FROM BasketGuard_Data.Decision)
        set ^BasketGuard("asOf") = ##class(BasketGuard.Util).#DEFAULTASOF
        $$$ThrowOnError(##class(BasketGuard.Installer).BuildCubes())
        set poll = ##class(BasketGuard.Weather.Monitor).Poll()
        set out = {"reset": true, "asOf": (##class(BasketGuard.Util).AsOf()), "lotsRestored": (lots), "weather": (poll.action)}
    } catch ex {
        set out = {"reset": false, "error": ($system.Status.GetErrorText(ex.AsStatus()))}
    }
    lock -^BasketGuard("decisions")
    quit out
}

}
