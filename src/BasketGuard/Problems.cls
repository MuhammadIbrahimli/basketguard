/// SCO raises BasketGuard's issues itself. Each problem Sam has to decide (a short part, damp
/// air, spoiling stock) is a record of the SCO custom object BGProblem, written through SCO's
/// Data Model API. Three issue KPIs (BG_ShortPartIssue, BG_DampAirIssue, BG_SpoilingStockIssue)
/// list the open problems of their kind from cube BGProblems, and SCO's own UpdateKpiIssues
/// (the code behind POST /api/SC/scbi/v1/kpiissues) raises one Issue per listed problem, with
/// triggerType "KPI", and closes it when the problem leaves the list. BasketGuard then adds its
/// wording (category, title, severity, urgency) to SCO's issue through the Issue API.
Class BasketGuard.Problems
{

/// The issue KPI for a kind of problem.
ClassMethod Kpi(kind As %String) As %String
{
    quit $case(kind, "shortage": "BG_ShortPartIssue", "zone": "BG_DampAirIssue", "expiry": "BG_SpoilingStockIssue", : "")
}

/// Is the SCO path ready (custom object, cube and KPIs installed)?
ClassMethod Ready() As %Boolean
{
    quit ##class(%Dictionary.CompiledClass).%ExistsId("SC.Data.BGProblem") && ##class(%Dictionary.CompiledClass).%ExistsId("BasketGuard.Cube.Problems")
}

/// Record a new open problem and let SCO raise its issue through the problem's issue KPI.
/// uid is BasketGuard's id for the problem (BG-SHT-..., BG-HUM-...). body holds the Issue fields
/// BasketGuard adds afterwards (issueCategory, description, severity, ...). Returns the uid of
/// the issue SCO raised. If the KPI path is not installed or fails, BasketGuard creates the
/// issue itself through the Issue API (uid = the problem's uid) and says so in issueData.
ClassMethod Raise(kind As %String, uid As %String, objectType As %String, objectId As %String, body As %DynamicObject, ByRef err As %String) As %String
{
    set err = "", issueUid = ""
    if ..Ready() {
        set prob = {"uid": (uid), "kind": (kind), "state": "open", "objectType": (objectType), "objectId": (objectId),
                    "title": ($extract(body.description, 1, 256)), "atStake": (+body.atStake), "reopenedFrom": (body.reopenedFrom)}
        set err = ##class(BasketGuard.DataApi).Call("Create", "BGProblem", "", prob.%ToJSON())
        if err = "" set err = ..Sync(kind)
        if err = "" {
            &sql(SELECT TOP 1 uid INTO :issueUid FROM SC_Data.Issue WHERE impactedObjectType = 'BGProblem' AND impactedObjectId = :uid ORDER BY ID DESC)
            if SQLCODE '= 0 set issueUid = "", err = "SCO's KPI "_..Kpi(kind)_" raised no issue for problem "_uid
        }
        if issueUid '= "" {
            do body.%Remove("uid"), body.%Remove("impactedObjectType"), body.%Remove("impactedObjectId"),
               body.%Remove("triggerType"), body.%Remove("triggerObjectId"), body.%Remove("atStake"), body.%Remove("reopenedFrom")
            set sc = ##class(BasketGuard.IssueApi).Update(issueUid, body)
            if $$$ISERR(sc) set err = $system.Status.GetErrorText(sc)
            quit issueUid
        }
    }
    // Fallback: the issue straight through SCO's Issue API, as before the KPI path existed.
    set body.uid = uid, body.impactedObjectType = objectType, body.impactedObjectId = objectId
    do body.%Remove("atStake"), body.%Remove("reopenedFrom")
    set sc = ##class(BasketGuard.IssueApi).Create(body)
    if $$$ISERR(sc) { set err = $system.Status.GetErrorText(sc) quit "" }
    quit uid
}

/// Rebuild the problems cube and run SCO's UpdateKpiIssues for the kind's KPI: SCO raises an
/// issue for each new open problem and closes the issues of problems that are no longer open.
ClassMethod Sync(kind As %String) As %String
{
    set kpi = ..Kpi(kind)
    quit:kpi="" "No issue KPI for "_kind
    set sc = ##class(%DeepSee.Utils).%BuildCube("BGProblems", 0, 0)
    quit:$$$ISERR(sc) $system.Status.GetErrorText(sc)
    new %response
    set %response = ##class(%CSP.Response).%New()
    set io = $io, null = "/dev/null", err = ""
    open null:("W"):2
    set quiet = $test
    use:quiet null
    try {
        set r = ##class(SC.Core.API.KPI.IssueApiImpl).UpdateKpiIssues({"kpi": (kpi)})
        if '$isobject(r) { set text = r, r = {} try { set r = {}.%FromJSON(text) } catch { set r = {"Status": "Error", "Message": (text)} } }
        if (r.Status = "Error") || (+%response.Status >= 400) set err = "SCO UpdateKpiIssues "_kpi_": "_$select(r.Message '= "": r.Message, 1: "HTTP "_%response.Status)
        set ^BasketGuard("kpiIssues", kpi) = r.%ToJSON()
    } catch ex {
        set err = "SCO UpdateKpiIssues "_kpi_": "_ex.DisplayString()
    }
    if quiet { use io  close null }
    quit err
}

/// The problem record behind an issue SCO raised, or "".
ClassMethod Problem(issue As SC.Data.Issue) As %String
{
    quit:'$isobject(issue) ""
    quit:issue.impactedObjectType'="BGProblem" ""
    quit issue.impactedObjectId
}

/// The SCO object (Product or Location uid) an issue is about, through its problem if SCO's
/// KPI raised it.
ClassMethod ObjectId(issue As SC.Data.Issue) As %String
{
    set p = ..Problem(issue)
    quit:p="" issue.impactedObjectId
    // Dynamic SQL: SC_Data.BGProblem exists only once the installer has created the custom object.
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT objectId FROM SC_Data.BGProblem WHERE uid = ?", p)
    quit $select(rs.%Next(): rs.objectId, 1: "")
}

/// Mark the problem behind an issue decided (Sam chose an option) or gone (the data no longer
/// shows it). For gone, SCO's KPI run then closes the issue itself; the result says whether it did.
ClassMethod SetState(issue As SC.Data.Issue, state As %String, kind As %String = "") As %String
{
    set p = ..Problem(issue)
    quit:p="" "not a KPI issue"
    set err = ##class(BasketGuard.DataApi).Call("Update", "BGProblem", p, {"state": (state)}.%ToJSON())
    if (err = "") && (state = "gone") && (kind '= "") set err = ..Sync(kind)
    quit err
}

/// Open problems of a kind and object, newest first, as a $list of problem uids.
ClassMethod OpenFor(kind As %String, objectId As %String) As %List
{
    set out = ""
    quit:'..Ready() out
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.BGProblem WHERE kind = ? AND objectId = ? AND state = 'open' ORDER BY ID DESC", kind, objectId)
    while rs.%Next() { set out = out_$listbuild(rs.uid) }
    quit out
}

}
