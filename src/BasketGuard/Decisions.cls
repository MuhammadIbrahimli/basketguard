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
    from basketguard_supplier_lead import annotate
    # Enrich the presentation boundary without changing the native planner or case receipt.
    annotate(out["cases"], q)
    out["asOf"] = asof
    return json.dumps(out, default=str)
}

ClassMethod Cases() As %DynamicObject
{
    quit {}.%FromJSON(..CasesJSON())
}

/// Carry out one option. Returns what was done, as JSON.
ClassMethod ApplyJSON(kind As %String, actionJSON As %String, part As %String = "") As %String [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_decisions as bd
    from basketguard_journal import Journal
    action = json.loads(actionJSON)
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    run = lambda sql, *args: iris.sql.exec(sql, *args)
    journal = Journal(q, run)
    util = iris.cls("BasketGuard.Util")
    if kind == "zone":
        plan = json.loads(iris.cls("BasketGuard.Zones").PlanJSON(""))
        done = bd.apply_moves(q, journal, plan, action.get("moves"))
        done["summary"] = ("Updated the modeled dry-zone allocation for %s units (%s modeled value). Physical movement not confirmed." % (format(done["units"], ","), bd.usd(done["value"]))
                           if done["units"] else "Modeled zone allocation unchanged. Physical movement not confirmed.")
    elif kind == "expiry":
        lots = bd.expiry_lots(q, util.AsOf(), int(util._GetParameter("SHIPWINDOWDAYS")))
        done = bd.apply_expiry(journal, lots, action)
        parts = []
        if done["pulledLots"]:
            parts.append("Pulled %d expired lots (%s units) off the pick face" % (done["pulledLots"], format(int(done["pulledUnits"]), ",")))
        if done["localLots"]:
            parts.append("marked %d lots (%s units) for local sales" % (done["localLots"], format(int(done["localUnits"]), ",")))
        done["summary"] = ("; ".join(parts) + ".") if parts else "Lots left in the racks."
        done["summary"] = done["summary"][0].upper() + done["summary"][1:]
    elif kind == "shortage":
        from basketguard_supply_actions import apply
        from basketguard_action_chain_plan import snapshot
        from basketguard_outbound import plan
        asof, window = util.AsOf(), int(util._GetParameter("SHIPWINDOWDAYS"))
        # A chased truck only records the requested date: dispatches wait for the supplier's confirmation.
        writes_supply = action.get("type") == "buy" or (action.get("type") == "expedite" and not action.get("shipment"))
        before = snapshot(q, asof, window) if writes_supply else None
        done = apply(q, journal, action, part, asof)
        if done.get("awaitsConfirmation") and len(journal.entries) == 1:
            from basketguard_truck_response import capture
            done["truckChase"] = capture(q, journal.entries[0]["id"], done["supplierOrder"], part)
            if done["truckChase"]:
                from secrets import token_hex
                done["truckResponseKey"] = token_hex(16)
        if writes_supply:
            planned = plan(q, journal, before, snapshot(q, asof, window), part, asof)
            from basketguard_documents import record, record_purchase
            if action["type"] == "buy":
                record_purchase(journal, done["supplierOrder"])
            for draft in planned:
                record(journal, "advanceShipNotice", draft["shipment"], draft)
            if planned:
                done["summary"] += " Planned %d store dispatch(es) in SCO; nothing sent." % len(planned)
    else:
        done = {"summary": "Nothing to do."}
    done["changes"] = journal.entries
    return json.dumps(done, default=str)
}

/// The journal is server-owned and restored inside Undo/Reset's IRIS transaction.
ClassMethod RestoreJSON(changes As %String, supplyOnly As %Boolean = 0) [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketguard_journal import Journal
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    changes = json.loads(changes)
    if supplyOnly:
        changes = [e for e in changes if e["table"] in ("SC_Data.PurchaseOrder", "SC_Data.PurchaseOrderLine", "SC_Data.SupplyShipment", "SC_Data.SalesShipment", "SC_Data.SalesShipmentLine")]
    Journal(q, lambda sql, *args: iris.sql.exec(sql, *args)).undo(changes)
}

ClassMethod ReadJournal(d As BasketGuard.Data.Decision) As %String [ Private ]
{
    if '$isobject(d.journal) quit ""
    do d.journal.Rewind()
    set json = ""
    while 'd.journal.AtEnd { set json = json_d.journal.Read(32000) }
    quit json
}

ClassMethod FieldChanges(json As %String) As %DynamicArray [ Private ]
{
    set rows = []
    if json = "" quit rows
    set entries = [].%FromJSON(json).%GetIterator()
    while entries.%GetNext(, .e) {
        set vals = e.new.%GetIterator()
        while vals.%GetNext(.field, .value) {
            set row = {"table": (e.table), "id": (e.id), "field": (field)}
            if e.old.%IsDefined(field) { do row.%Set("old", e.old.%Get(field), e.old.%GetTypeOf(field)) }
            else  { do row.%Set("old", "", "null") }
            do row.%Set("new", value, e.new.%GetTypeOf(field))
            do rows.%Push(row)
        }
    }
    quit rows
}

/// Project active/cancelled document IDs from the same durable receipt, never from the client.
ClassMethod DocumentList(json As %String, cancelled As %Boolean = 0) As %DynamicArray [ Private ]
{
    set out = []
    if json = "" quit out
    set entries = [].%FromJSON(json).%GetIterator()
    while entries.%GetNext(, .e) {
        if e.op = "document" {
            set status = $select(cancelled: "cancelled by undo", 1: "not sent, demo")
            set payload = e.payload, hasUBL = 0
            if $isobject(payload) set hasUBL = payload.%IsDefined("ublXml")
            do out.%Push({"id": (e.id), "type": (e.new.type), "status": (status), "hasUBL": (hasUBL)})
        }
    }
    quit out
}

ClassMethod Document(uid As %String, docId As %String) As %DynamicObject
{
    &sql(SELECT TOP 1 ID INTO :id FROM BasketGuard_Data.Decision WHERE issueUid = :uid AND undoneAt IS NULL ORDER BY ID DESC)
    if SQLCODE '= 0 quit ""
    set d = ##class(BasketGuard.Data.Decision).%OpenId(id), json = ..ReadJournal(d)
    if json = "" quit ""
    set entries = [].%FromJSON(json).%GetIterator(), out = ""
    while entries.%GetNext(, .e) {
        if (e.op = "document") && (e.id = docId) { set out = e.payload quit }
    }
    quit out
}

/// Called by BasketGuard.BP.DecisionAnalysis inside SCO's issue analysis job.
ClassMethod FillAnalysis(context As SC.Core.BP.IssueContext, issueUid As %String, analysisId As %Integer) As %Status
{
    set context.issueId = issueUid
    // The run that SCO's analysis job queued is the issue's latest analysis: take it from the
    // public Issue class, so the options land on the run SCO shows, not on a new empty one.
    set analysis = $select($isobject(context.issue): context.issue.getLatestAnalysis(0), 1: "")
    if '$isobject(analysis) || (analysis.%Id() '= analysisId) quit $$$ERROR($$$GeneralError, "Analysis "_analysisId_" is not the latest run of issue "_issueUid)
    set context.analysis = analysis
    // Mark this before publishing a completed analysis with selectable scenarios.
    if ##class(BasketGuard.Workflow).Enabled() do ##class(BasketGuard.Workflow).Require(issueUid)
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
        set s.costImpact = o.costImpact, s.timeImpact = $select(o.%GetTypeOf("timeImpact") = "null": "", 1: o.timeImpact), s.feasibility = o.feasibility, s.recommended = o.recommended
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
        if (c.kind = kind) && ((kind '= "shortage") || (c.objectId = ##class(BasketGuard.Problems).ObjectId(issue))) quit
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
ClassMethod State(browserSupplierResponse As %Boolean = 0) As %DynamicObject
{
    set cases = ..Cases(), open = [], pending = 0, seen = "", nothing = 0, protect = 0, lead = "", leadRank = 9, byRank = 0
    lock +^BasketGuard("decisions"):10
    else  quit {"asOf": (cases.asOf), "open": [], "pending": 1, "done": [], "headline": "SCO is saving a decision. Refresh in a moment."}
    try {
        // Promises of earlier decisions that are due at this plan date; a broken one comes back as a follow-up issue.
        do ##class(BasketGuard.FollowUp).CheckDue(cases)
        set it = cases.cases.%GetIterator()
        while it.%GetNext(, .c) {
            set issue = ..OpenIssueFor(c)
            if '$isobject(issue) continue
            set a = ..LatestAnalysis(issue)
            if (issue.source = "BasketGuard") && ((issue.status = "workflow") || (issue.status = "workflow action error")) && $isobject(a) && (a.supportingData '= c.fingerprint) && '$data(^BasketGuard("workflowSubmit", issue.uid)) {
                if ..Retire(issue, c.kind, "The input data changed. A new issue will be analysed.", "The old options are no longer current. BasketGuard requested new SCO analysis.") {
                    set issue = ..OpenIssueFor(c)
                    if '$isobject(issue) continue
                    set a = ..LatestAnalysis(issue)
                }
            }
            set seen = seen_$listbuild(issue.uid)
            // Ask SCO for (another) analysis when there is none, the numbers changed, or a run failed.
            // At most one ask per issue a minute: on a slow server repeated asks queue duplicate runs,
            // and SCO then fails the duplicates with "Issue Analysis is not in Created state".
            set stale = '$isobject(a) || ((a.status = "completed" || (a.status = "failed")) && (a.supportingData '= c.fingerprint))
            set retry = $isobject(a) && (a.status = "failed") && (a.runSequence < 3)
            if (stale || retry) && ((##class(BasketGuard.Demo).Now() - $get(^BasketGuard("analysisAsked", issue.uid))) > 60) {
                set ^BasketGuard("analysisAsked", issue.uid) = ##class(BasketGuard.Demo).Now()
                do ..Sco("RunIssueAnalysis", issue.uid)
                set a = ..LatestAnalysis(issue)
            }
            set last = c.options.%Get(c.options.%Size() - 1), best = last
            set oi = c.options.%GetIterator()
            while oi.%GetNext(, .o) { set:o.recommended best = o }
            set nothing = nothing + last.costImpact, protect = protect + (last.costImpact - best.costImpact), hours = $get(hours) + best.timeImpact
            // The first line is one decision: the short part (real store orders) first, then damp air, then spoiling stock.
            set rank = $case(c.kind, "shortage": 1, "zone": 2, : 3)
            if (c.lead '= "") && ((lead = "") || (rank < leadRank)) set lead = c.lead, leadRank = rank
            set row = {"uid": (issue.uid), "kind": (c.kind), "title": (c.title), "atStake": (c.atStake), "severity": (issue.severity),
                       "urgency": (issue.urgency), "opened": (issue.recordCreatedTime), "raisedBy": ($select(issue.triggerType = "KPI": issue.triggerObjectId, 1: "")), "problem": (##class(BasketGuard.Problems).Problem(issue)), "followUp": (##class(BasketGuard.FollowUp).Note(issue)), "analysis": (..AnalysisJSON(a, c)), "workflow": (##class(BasketGuard.Workflow).Status(issue,a))}
            // A choice SCO could not carry out shows its reason instead of "carrying out" forever.
            if (row.workflow.status = "pending") && $data(^BasketGuard("workflowSubmit", issue.uid)) && ($get(^BasketGuard("workflowDiagnostic", issue.uid)) '= "") {
                set row.workflow = {"status": "error", "message": ("SCO could not carry out this choice: "_$piece(^BasketGuard("workflowDiagnostic", issue.uid), ": ", 2, *)_" Nothing was changed. Reset demo to start again.")}
            }
            // A run that failed for good is not waited on, so the page stops polling.
            if (row.analysis.status '= "failed") && ((row.analysis.status '= "ready") || (row.workflow.status = "pending")) set pending = pending + 1
            // Cards come in the headline's order, so the first card is the decision the headline names.
            set byRank(rank, $increment(byRank)) = row
        }
        set r = "" for { set r = $order(byRank(r)) quit:r=""  set k = "" for { set k = $order(byRank(r, k), 1, row) quit:k=""  do open.%Push(row) } }
        // Issues BasketGuard opened earlier whose problem is gone (a delivery came, a date changed).
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.Issue WHERE source = 'BasketGuard' AND status IN ('open','workflow') AND issueCategory IN ('BG-Shortage','BG-Expiry')")
        while rs.%Next() {
            continue:$listfind(seen, rs.uid)
            continue:$data(^BasketGuard("workflowSubmit", rs.uid))
            set guid = rs.uid
            &sql(SELECT ID INTO :gid FROM SC_Data.Issue WHERE uid = :guid)
            continue:SQLCODE'=0
            set gone = ##class(SC.Data.Issue).%OpenId(gid)
            do ..Retire(gone, ..KindOf(gone.issueCategory), "The data changed; no decision remains.", "The data changed and BasketGuard finds nothing left to decide.")
        }
    } catch ex {
        lock -^BasketGuard("decisions")
        throw ex
    }
    lock -^BasketGuard("decisions")
    do ..RescueAcceptedChoices()
    do ..ReconcileWorkflowNotes()
    set n = open.%Size()
    set headline = $select(n = 0: "Nothing waits for a decision right now.",
        lead = "": n_" problem"_$select(n = 1: "", 1: "s")_" wait for a decision below.",
        n = 1: lead,
        1: lead_" "_(n - 1)_" more problem"_$select(n = 2: "", 1: "s")_" below.")
    // No summed "savings" figure: each option carries its own dollars and says what they are.
    quit {"asOf": (cases.asOf), "currency": "USD", "headline": (headline),
          "estimateNote": "Dollar figures are estimates per option, not measured savings: a shortage option's figure is money spent, a damp-air option's is stock still at risk, a spoiling-stock option's is stock lost (it assumes local outlets pay back about 50% of cost for lots inside the ship window). The damp-air plan uses sample (synthetic) zone logger data.",
          "recommendedHours": (+$fnumber(+$get(hours), "", 0)), "open": (open), "pending": (pending),
          "pendingMeans": "open issues whose SCO analysis or Workflow step is still running; the others are ready for Sam",
          "readyForSam": (open.%Size() - pending), "done": (..Done(browserSupplierResponse)), "lastFailure": (..LastFailure()),
          "how": "Each problem is an SCO Issue. The planner chooses one native scenario. The card shows whether SCO Workflow or the direct closing API handled the choice."}
}

/// The open SCO issue for a case; opens one when there is none.
ClassMethod OpenIssueFor(c As %DynamicObject) As SC.Data.Issue
{
    set cat = c.category, obj = c.objectId
    set id = ..OpenIssueId(c.kind, cat, obj), body = {}, found = (id '= "")
    if found {
        set issue = ##class(SC.Data.Issue).%OpenId(id)
        if issue.status '= "open" quit issue
        set uid = issue.uid, reopened = (issue.triggerObjectId = "BasketGuard.Undo") || (issue.issueData [ """reopenedFrom""")
        if issue.processName '= ..#PROCESS set body.processName = ..#PROCESS
    } else {
        if ..DecidedRecently(c.kind, obj) '= "" quit ""
        set uid = "BG-"_$case(c.kind, "zone": "HUM", "shortage": "SHT", : "EXP")_"-"_$translate($zdatetime($ztimestamp, 8, 1), ": ", "")_"-"_$increment(^BasketGuard("issueSequence"))
        set body = {"issueCategory": (cat), "source": "BasketGuard", "triggerType": "externalEvent", "triggerObjectId": "BasketGuard.Decisions",
                    "severity": ($select(c.atStake >= 10000: 1, 1: 2)), "urgency": ($select(c.kind = "expiry": 2, 1: 1)), "processName": (..#PROCESS)}
        set reopened = 0
    }
    // A humidity issue keeps the weather monitor's text; the others follow the case.
    if (c.kind = "zone") && 'found set body.description = $extract(c.title, 1, 128)
    if (c.kind '= "zone") && 'reopened {
        set body.description = $extract(c.title, 1, 128)
        set body.issueData = $extract({"atStake": (c.atStake), "currency": "USD", "recommendation": (c.recommendation)}.%ToJSON(), 1, 512)
    }
    // Every write goes through SCO's Issue API (BasketGuard.IssueApi).
    if found {
        if body.%Size() {
            if $$$ISERR(##class(BasketGuard.IssueApi).Update(uid, body)) quit ""
            do issue.%Reload()
        }
        quit issue
    }
    // SCO raises the issue: a BGProblem record, then SCO's issue KPI for the kind (BasketGuard.Problems).
    set body.atStake = c.atStake
    set uid = ##class(BasketGuard.Problems).Raise(c.kind, uid, c.objectType, obj, body, .err)
    if err '= "" set ^BasketGuard("lastRaiseError") = $zdatetime($ztimestamp, 3)_" "_err
    quit:uid="" ""
    &sql(SELECT ID INTO :id FROM SC_Data.Issue WHERE uid = :uid)
    quit $select(SQLCODE = 0: ##class(SC.Data.Issue).%OpenId(id), 1: "")
}

/// ID of the open (or in-workflow) SCO issue for a kind of problem and object, or "": an issue
/// SCO raised through the kind's issue KPI for an open BGProblem, or an older issue BasketGuard
/// created directly with this category and object.
ClassMethod OpenIssueId(kind As %String, category As %String, objectId As %String) As %String
{
    set targets = $listbuild(objectId)_##class(BasketGuard.Problems).OpenFor(kind, objectId), best = ""
    for i = 1:1:$listlength(targets) {
        set t = $list(targets, i)
        &sql(SELECT TOP 1 ID INTO :id FROM SC_Data.Issue WHERE impactedObjectId = :t AND (issueCategory = :category OR impactedObjectType = 'BGProblem') AND status IN ('open','workflow','workflow action triggered','workflow action error') ORDER BY ID DESC)
        if (SQLCODE = 0) && (id > best) set best = id
    }
    quit best
}

ClassMethod LatestAnalysis(issue As SC.Data.Issue) As %Persistent
{
    quit issue.getLatestAnalysis(0)
}

/// SCO's analysis as the dashboard shows it: the options are read back from SCO's scenarios.
ClassMethod AnalysisJSON(a, c As %DynamicObject) As %DynamicObject
{
    if '$isobject(a) quit ..Pending({"status": "requested", "message": "Asking SCO to analyse this issue."}, c)
    if (a.status '= "completed") && (a.status '= "workflow") && (a.status '= "failed") quit ..Pending({"status": "analysing", "run": (a.runSequence), "message": "SCO is analysing this issue; its queue picks up new work every 5 seconds, and one analysis takes about a minute."}, c)
    if (a.status = "failed") && (a.runSequence < 3) quit ..Pending({"status": "analysing", "run": (a.runSequence), "message": "SCO's analysis run failed; BasketGuard asked SCO to run it again."}, c)
    if a.status = "failed" quit {"status": "failed", "run": (a.runSequence), "message": ("SCO's analysis failed three times: "_a.statusMessage)}
    if a.supportingData '= c.fingerprint quit ..Pending({"status": "analysing", "run": (a.runSequence), "message": "The numbers changed; SCO is analysing the issue again."}, c)
    set opts = []
    for i = 1:1:a.scenarios.Count() {
        set s = a.scenarios.GetAt(i)
        set view = {"number": (s.optionNumber), "name": (s.optionName), "description": (s.description), "costImpact": (+s.costImpact),
                    "timeImpact": ($select(s.timeImpact = "": "", 1: +s.timeImpact)), "recommended": (''s.recommended)}
        // Existing native scenarios can predate the display fix. The case fingerprint
        // above verifies the same options; take missing lead-time evidence from that case.
        set source = c.options.%GetIterator()
        while source.%GetNext(, .o) {
            if o.number = s.optionNumber { do ..UnknownLeadTime(view, o) quit }
        }
        do opts.%Push(view)
    }
    quit {"status": "ready", "run": (a.runSequence), "analysisId": (a.%Id()), "rootCause": (a.rootCauseAnalysis), "impact": (a.impactAnalysis),
          "recommendation": (a.recommendation), "options": (opts), "analysedAt": (a.lastUpdatedTime)}
}

/// While SCO's analysis runs, the dashboard already shows the options BasketGuard handed to SCO
/// ("preview": SCO has not stored them yet, so they cannot be chosen). They are the same options
/// SCO's analysis stores, because SCO's analysis service reads them from the same case.
ClassMethod Pending(out As %DynamicObject, c As %DynamicObject) As %DynamicObject
{
    set opts = []
    set it = c.options.%GetIterator()
    while it.%GetNext(, .o) {
        set view = {"number": (o.number), "name": (o.name), "description": (o.description), "costImpact": (+o.costImpact),
                    "timeImpact": ($select(o.timeImpact = "": "", 1: +o.timeImpact)), "recommended": (''o.recommended)}
        do ..UnknownLeadTime(view, o)
        do opts.%Push(view)
    }
    set out.preview = 1, out.rootCause = $extract(c.root, 1, 512), out.options = opts
    quit out
}

ClassMethod UnknownLeadTime(view As %DynamicObject, option As %DynamicObject) [ Private ]
{
    if option.deadlineFeasibility '= "unverified" quit
    do view.%Set("timeImpact", "", "null")
    set view.description = option.description, view.deadlineFeasibility = "unverified"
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
    if out.%IsDefined("submitWorkflow") quit ##class(BasketGuard.Workflow).Complete(uid, optionNumber, out.why)
    quit out
}

ClassMethod DecideLocked(uid As %String, optionNumber As %String, why As %String, user As %String, workflow As %Boolean = 0, analysisId As %Integer = 0) As %DynamicObject [ Private ]
{
    &sql(SELECT ID INTO :id FROM SC_Data.Issue WHERE uid = :uid)
    if SQLCODE '= 0 quit {"httpStatus": 404, "error": ("No SCO issue "_uid_".")}
    set issue = ##class(SC.Data.Issue).%OpenId(id)
    // The native Inbox may finish closing the issue before it delivers the response.
    // Only its trusted callback may finish the effect, and never for a retired analysis.
    set nativeCompleted = workflow && ((issue.status = "workflow action triggered") || ((issue.status = "closed") && (issue.resolutionType '= "noLongerValid")))
    if (issue.status '= "open") && (issue.status '= "workflow") && 'nativeCompleted {
        quit {"httpStatus": 409, "error": ("Issue "_uid_" is already "_issue.status_".")}
    }
    &sql(SELECT TOP 1 ID INTO :decisionId FROM BasketGuard_Data.Decision WHERE issueUid = :uid)
    if SQLCODE = 0 quit {"httpStatus": 409, "error": "This issue already has a saved decision."}
    set c = ..CaseFor(issue)
    if '$isobject(c) quit {"httpStatus": 409, "error": "Nothing is left to decide on this issue: the data changed. Reload the page."}
    set a = ..LatestAnalysis(issue)
    if '$isobject(a) || ((a.status '= "completed") && (a.status '= "workflow") && 'workflow) quit {"httpStatus": 409, "error": "SCO has not finished analysing this issue yet. Try again in half a minute."}
    if a.supportingData '= c.fingerprint {
        if issue.status = "open" do ..Sco("RunIssueAnalysis", uid)
        quit {"httpStatus": 409, "error": "The numbers changed since SCO analysed this issue. The old choice was not applied."}
    }
    set (opt, scen) = ""
    set it = c.options.%GetIterator()
    while it.%GetNext(, .o) { if o.number = optionNumber set opt = o quit }
    for i = 1:1:a.scenarios.Count() { set:a.scenarios.GetAt(i).optionNumber=optionNumber scen = a.scenarios.GetAt(i) }
    if '$isobject(opt) || '$isobject(scen) quit {"httpStatus": 400, "error": ("Option "_optionNumber_" is not one of SCO's options for "_uid_".")}
    set nothing = 0, it = c.options.%GetIterator()
    while it.%GetNext(, .o) { set:o.costImpact>nothing nothing = o.costImpact }
    if workflow {
        if a.%Id() '= analysisId quit {"httpStatus": 409, "error": "A newer SCO analysis replaced this task."}
        if '##class(BasketGuard.Workflow).HasLinkedTask(uid, a) quit {"httpStatus": 409, "error": "That Inbox task never linked to the SCO issue and cannot change stock."}
        quit ..RecordDecision(uid, c, a, opt, nothing, why, user, "workflow")
    }
    if issue.status = "workflow" {
        if '##class(BasketGuard.Workflow).HasLinkedTask(uid, a) quit {"httpStatus": 409, "error": "The planner task is still being linked to this SCO issue."}
        if $data(^BasketGuard("workflowSubmit", uid)) quit {"httpStatus": 409, "error": "SCO is already handling this choice."}
        set why = $extract($zstrip(why, "<>W"), 1, 400)
        set ^BasketGuard("workflowSubmit", uid) = $listbuild(a.%Id(), optionNumber, user, why, ##class(BasketGuard.Demo).Now())
        kill ^BasketGuard("workflowDiagnostic", uid)
        quit {"submitWorkflow": true, "why": (why)}
    }
    set gate = ##class(BasketGuard.Workflow).WithoutTask(issue, a)
    if gate.status '= "fallback" quit {"httpStatus": 409, "error": (gate.message)}
    quit ..RecordDecision(uid, c, a, opt, nothing, why, user, "fallback")
}

ClassMethod FinalizeWorkflow(uid As %String, aid As %Integer, choice As %String, actor As %String, reason As %String = "") As %Status
{
    // The REST implementation dispatches the task response before finishing its issue update.
    // Never run the effect before that submission can be identified, and never call submit twice.
    set submitted = $get(^BasketGuard("workflowSubmit", uid)), why = reason, sc = $$$OK, issueState = ""
    if submitted '= "" {
        if ($listget(submitted, 1) '= aid) || ($listget(submitted, 2) '= choice) {
            quit ..WorkflowFailure(uid, $$$ERROR($$$GeneralError, "The workflow answer did not match the submitted SCO analysis (expected analysis "_$listget(submitted, 1)_", choice "_$listget(submitted, 2)_"; received "_aid_", "_choice_")."))
        }
        set actor = $listget(submitted, 3), why = $listget(submitted, 4)
        for i = 1:1:30 {
            &sql(SELECT status INTO :issueState FROM SC_Data.Issue WHERE uid = :uid)
            if issueState = "workflow action triggered" quit
            hang .2
        }
        if issueState '= "workflow action triggered" quit ..WorkflowFailure(uid, $$$ERROR($$$GeneralError, "SCO did not confirm the submitted workflow transition. Current status: "_issueState))
    }
    if actor = "" quit ..WorkflowFailure(uid, $$$ERROR($$$GeneralError, "SCO did not supply the signed-in planner's name."))
    // A busy dashboard can hold the decision lock for a few seconds on a small server.
    // Wait, and if it never frees, mark the SCO task failed so the card never hangs on "carrying out".
    lock +^BasketGuard("decisions"):120
    if '$test {
        set sc = ..WorkflowFailure(uid, $$$ERROR($$$GeneralError, "Another decision was being saved for two minutes; nothing was changed."))
        if submitted '= "" do ##class(SC.Core.Util.IssueUtil).WorkflowActionStatus(uid, 0)
        kill ^BasketGuard("workflowSubmit", uid)
        quit sc
    }
    try {
        set r = ..DecideLocked(uid, choice, why, actor, 1, aid)
        if r.httpStatus '= 200 set sc = $$$ERROR($$$GeneralError, r.error)
    } catch ex {
        set sc = ex.AsStatus()
    }
    if $$$ISERR(sc) {
        set sc = ..WorkflowFailure(uid, sc)
        if submitted '= "" do ##class(SC.Core.Util.IssueUtil).WorkflowActionStatus(uid, 0)
    }
    kill ^BasketGuard("workflowSubmit", uid)
    lock -^BasketGuard("decisions")
    // Workflow can write its own note after the BPL yields. Repair the reason
    // from the authenticated receipt without submitting or applying the task again.
    if $$$ISOK(sc) {
        try { job ..AuditWorker()::1 } catch { }
    }
    quit sc
}

/// At most one short-lived job per namespace. Covers choices made only in the Inbox.
ClassMethod AuditWorker()
{
    lock +^BasketGuard("workflowAuditWorker"):0
    else  quit
    for pass = 1:1:8 {
        hang 15
        do ..ReconcileWorkflowNotes()
    }
    lock -^BasketGuard("workflowAuditWorker")
}

/// Keep a later SCO Workflow note, but preserve the planner's actual submitted why.
/// Touch only our closed issues whose resolution user still matches our receipt.
/// SCO accepted a choice (the issue is "workflow action triggered") but its workflow callback
/// has not arrived after 90 seconds: on a busy server the production can queue it for a long time.
/// Carry out the accepted choice once through the same path the callback uses. A saved decision
/// blocks any second run, so a late callback changes nothing.
ClassMethod RescueAcceptedChoices()
{
    set uid = ""
    for {
        set uid = $order(^BasketGuard("workflowSubmit", uid), 1, sent)
        quit:uid=""
        continue:((##class(BasketGuard.Demo).Now() - $listget(sent, 5)) < 90)
        set state = "" &sql(SELECT status INTO :state FROM SC_Data.Issue WHERE uid = :uid)
        continue:state'="workflow action triggered"
        lock +^BasketGuard("decisions"):1
        continue:'$test
        try {
            set sent = $get(^BasketGuard("workflowSubmit", uid)), decided = ""
            &sql(SELECT TOP 1 ID INTO :decided FROM BasketGuard_Data.Decision WHERE issueUid = :uid)
            if (sent '= "") && (decided = "") {
                set ^BasketGuard("workflowRescued", uid) = ##class(BasketGuard.Demo).Now()
                do ..FinalizeWorkflow(uid, $listget(sent, 1), $listget(sent, 2), $listget(sent, 3), $listget(sent, 4))
            }
        } catch { }
        lock -^BasketGuard("decisions")
    }
}

ClassMethod ReconcileWorkflowNotes()
{
    lock +^BasketGuard("decisions"):0
    else  quit
    try {
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT TOP 40 i.ID AS iid,d.decidedBy AS planner,d.why AS reason FROM BasketGuard_Data.Decision d JOIN SC_Data.Issue i ON i.uid=d.issueUid WHERE d.path='workflow' AND d.why IS NOT NULL AND i.status='closed' AND i.source='BasketGuard' AND d.decidedAt >= ? ORDER BY d.decidedAt DESC,d.ID DESC", ..UTCAgo(86400))
        while rs.%Next() {
            set issue = ##class(SC.Data.Issue).%OpenId(rs.iid)
            continue:'$isobject(issue)
            continue:(issue.status'="closed")||(issue.resolutionUser'=rs.planner)||(rs.reason="")
            continue:issue.resolutionNote[rs.reason
            set suffix = " Why: "_rs.reason
            do ##class(BasketGuard.IssueApi).Update(issue.uid, {"resolutionNote": ($extract(issue.resolutionNote,1,512-$length(suffix))_suffix)})
        }
    } catch { }
    lock -^BasketGuard("decisions")
}

/// The private console can explain a failure after the API has returned 202.
ClassMethod WorkflowFailure(uid As %String, sc As %Status) As %Status [ Private ]
{
    set text = $extract($system.Status.GetErrorText(sc), 1, 900)
    set ^BasketGuard("workflowDiagnostic", uid) = text
    // The dashboard shows the last failure for a few minutes, so a choice never vanishes silently.
    // Only for a choice someone made here: a task SCO cancels (reset, new analysis) is not a failure.
    if $data(^BasketGuard("workflowSubmit", uid)) set ^BasketGuard("workflowLastError") = $listbuild(uid, text, ##class(BasketGuard.Demo).Now())
    quit sc
}

/// Apply data, audit it and (for the direct path) close and stamp the same SCO issue.
/// Do not close first: an invalid/stale supplier action must leave the issue unchanged.
ClassMethod RecordDecision(uid, c, a, opt, nothing, why, user, path) As %DynamicObject [ Private ]
{
    set transaction = $tlevel
    // What this option promises for the next shift, judged before it changes anything.
    set promise = ""
    try { set promise = ##class(BasketGuard.FollowUp).PromiseJSON(c.kind, opt.action.%ToJSON(), c.objectId) } catch { }
    tstart
    try {
        set done = {}.%FromJSON(..ApplyJSON(c.kind, opt.action.%ToJSON(), c.objectId))
        set json = done.changes.%ToJSON()
        do done.%Remove("changes")
        if path = "fallback" {
            set r = ..Sco("CloseIssue", uid)
            if r.Status '= "Success" {
                $$$ThrowOnError($$$ERROR($$$GeneralError, "SCO did not close the issue: "_r.Message))
            }
        }
        set optionNumber = opt.number
        set a.actionTaken = $extract("Option "_optionNumber_": "_opt.name, 1, 128)
        // SCO restricts this field to enum values; the actor and reason belong on the Issue and receipt.
        set a.resolution = $select(path = "workflow": "workflowAction", 1: "automaticAction")
        $$$ThrowOnError(a.%Save())
        set why = $extract($zstrip(why, "<>W"), 1, 400)
        set note = "Option "_optionNumber_": "_opt.name_". "_$select(why '= "": "Why: "_why_". ", 1: "")_done.summary
        if path = "workflow" {
            set nowStatus = "", nativeId = ""
            &sql(SELECT ID, status INTO :nativeId, :nowStatus FROM SC_Data.Issue WHERE uid = :uid)
            set beforeStatus = nowStatus
            if (nowStatus = "workflow") || (nowStatus = "open") {
                // The Inbox already delivered the authenticated TaskResponse, so do not
                // resubmit it. Start the native workflow action transition inside this
                // transaction, then let SCO's WorkflowActionStatus complete it.
                $$$ThrowOnError(##class(BasketGuard.IssueApi).Update(uid, {"status": "workflow action triggered"}))
                set nowStatus = "workflow action triggered"
            }
            if nowStatus = "workflow action triggered" {
                $$$ThrowOnError(##class(SC.Core.Util.IssueUtil).WorkflowActionStatus(uid, $$$OK))
            }
            &sql(SELECT status INTO :nowStatus FROM SC_Data.Issue WHERE uid = :uid)
            if nowStatus '= "closed" { $$$ThrowOnError($$$ERROR($$$GeneralError, "SCO closure was not confirmed ("_beforeStatus_" -> "_nowStatus_").")) }
        }
        $$$ThrowOnError(..Stamp(uid, "manual", note, user))
        // The problem behind a KPI-raised issue is decided, so the issue KPI no longer lists it.
        &sql(SELECT ID INTO :did FROM SC_Data.Issue WHERE uid = :uid)
        if SQLCODE = 0 do ##class(BasketGuard.Problems).SetState(##class(SC.Data.Issue).%OpenId(did), "decided")
        set d = ##class(BasketGuard.Data.Decision).%New()
        set d.issueUid = uid, d.kind = c.kind, d.objectId = c.objectId, d.title = $extract(c.title, 1, 256), d.optionNumber = optionNumber, d.optionName = $extract(opt.name, 1, 128)
        set d.decidedBy = $extract(user, 1, 64), d.decidedAt = $zdatetime($ztimestamp, 3), d.why = why, d.path = path
        set d.costAfter = opt.costImpact, d.valueProtected = nothing - opt.costImpact
        set storage = done.%ToJSON(), d.done = $select($length(storage) < 4000: storage, 1: {"summary": (done.summary)}.%ToJSON())
        set d.journal = ##class(%Stream.GlobalCharacter).%New()
        $$$ThrowOnError(d.journal.Write(json))
        $$$ThrowOnError(d.%Save())
        do ##class(BasketGuard.FollowUp).Expect(uid, c.kind, c.objectId, promise)
        set fields = ..FieldChanges(json)
        set out = {"httpStatus": 200, "issue": (uid), "closedBySco": true, "path": (path),
                   "option": (optionNumber), "optionName": (opt.name), "decidedBy": (d.decidedBy),
                   "decidedAt": (d.decidedAt), "why": (d.why), "costAfter": (+opt.costImpact),
                   "valueProtected": (+d.valueProtected), "done": (done), "changes": (fields), "documents": (..DocumentList(json)),
                   "check": (##class(BasketGuard.FollowUp).For(uid))}
        do ##class(BasketGuard.Demo).Touch("decision", user)
        tcommit
    } catch ex {
        while $tlevel > transaction { trollback 1 }
        throw ex
    }
    quit out
}

/// Who, why and what was done, on the SCO issue (SCO's closeissue sets the status only).
/// type is one of SCO's resolution types: manual (Sam chose), bpl or noLongerValid.
ClassMethod Stamp(uid As %String, type As %String, note As %String, user As %String) As %Status
{
    &sql(SELECT ID INTO :id FROM SC_Data.Issue WHERE uid = :uid)
    if SQLCODE '= 0 quit $$$ERROR($$$GeneralError, "No issue "_uid)
    set issue = ##class(SC.Data.Issue).%OpenId(id)
    set body = {"resolutionType": ($extract(type, 1, 50)), "resolutionNote": ($extract(note, 1, 512)), "resolutionUser": ($extract(user, 1, 64))}
    if issue.closeTime = "" set body.closeTime = ##class(BasketGuard.IssueApi).Time()
    quit ##class(BasketGuard.IssueApi).Update(uid, body)
}

/// Call SCO's issue API (the code behind /api/SC/scbi/v1/runissueanalysis and /closeissue).
ClassMethod Sco(method As %String, uid As %String, body As %DynamicObject = "") As %DynamicObject
{
    new %response
    set %response = ##class(%CSP.Response).%New()
    try {
        if '$isobject(body) set body = {}
        set r = $classmethod("scbiAPI.impl", method, uid, body)
        set:'$isobject(r) r = $select($extract(r) = "{": {}.%FromJSON(r), 1: {"Status": "Error", "Message": (r)})
    } catch ex {
        set r = {"Status": "Error", "Message": ($system.Status.GetErrorText(ex.AsStatus()))}
    }
    quit r
}

/// Decisions in the last 24 hours, newest first.
/// The newest choice SCO could not carry out in the last 15 minutes, with SCO's or BasketGuard's reason; "" when none.
ClassMethod LastFailure() As %DynamicObject
{
    set last = $get(^BasketGuard("workflowLastError"))
    if last = "" quit ""
    if (##class(BasketGuard.Demo).Now() - $listget(last, 3)) > 900 quit ""
    set uid = $listget(last, 1)
    &sql(SELECT TOP 1 ID INTO :id FROM BasketGuard_Data.Decision WHERE issueUid = :uid)
    if SQLCODE = 0 quit ""
    set text = $piece($listget(last, 2), ": ", 2, *)
    quit {"issue": (uid), "message": ($select(text '= "": text, 1: $listget(last, 2))), "secondsAgo": (##class(BasketGuard.Demo).Now() - $listget(last, 3))}
}

ClassMethod Done(browserSupplierResponse As %Boolean = 0) As %DynamicArray
{
    set out = [], since = ..UTCAgo(86400)
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT ID FROM BasketGuard_Data.Decision WHERE decidedAt >= ? ORDER BY decidedAt DESC, ID DESC", since)
    while rs.%Next() {
        set d = ##class(BasketGuard.Data.Decision).%OpenId(rs.ID), done = {}
        try { set done = {}.%FromJSON(d.done) } catch { }
        // Old receipts also recorded model changes, not a verified lot placement.
        set summary = done.summary
        if (d.kind = "zone") && ($extract(summary,1,6) = "Moved ") {
            set summary = "Updated the modeled dry-zone allocation for "_(+done.units)_" units ($"_$fnumber(+done.value,"",2)_" modeled value). Physical movement not confirmed."
        }
        set json = ..ReadJournal(d)
        do out.%Push({"issue": (d.issueUid), "kind": (d.kind), "title": (d.title), "option": (d.optionNumber), "optionName": (d.optionName),
                      "decidedBy": (d.decidedBy), "decidedAt": (d.decidedAt), "why": (d.why), "costAfter": (+d.costAfter),
                      "valueProtected": (+d.valueProtected), "summary": (summary), "path": (d.path), "lateCallback": ($data(^BasketGuard("workflowRescued", d.issueUid)) > 0),
                      "undoneAt": (d.undoneAt), "undoneBy": (d.undoneBy), "reopenedIssue": (d.reopenedIssue),
                      "canUndo": ((json '= "") && (d.undoneAt = "")), "changes": (..FieldChanges(json)),
                      "documents": (..DocumentList(json, d.undoneAt '= "")), "check": (##class(BasketGuard.FollowUp).For(d.issueUid)),
                      "truckResponse": (..TruckResponseView(d, done, browserSupplierResponse))})
    }
    quit out
}

/// Disabled by default; only an authenticated local IRIS operator may enable/use this workflow.
ClassMethod SupplierResponseAllowed() As %Boolean
{
    quit '$get(^BasketGuard("demo")) && '$data(^BasketGuard("cloudStart")) && $get(^BasketGuard("supplierResponsesEnabled")) && ($username '= "") && ($zconvert($username, "U") '= "UNKNOWNUSER") && $listfind($listfromstring($roles), "%All")
}

/// Existing privileged local IRIS terminal entry. It resolves the exact shipment from the native decision; it is not the browser entry.
ClassMethod RecordSupplierResponse(uid As %String, outcome As %String, etaUTC As %String = "", reference As %String = "") As %DynamicObject
{
    quit ..RecordAuthorizedSupplierResponse(uid, outcome, etaUTC, reference, "", "")
}

/// Local browser entry: unlike the privileged terminal method, exact posted receipt bindings are mandatory.
ClassMethod RecordBrowserSupplierResponse(uid As %String, outcome As %String, etaUTC As %String, reference As %String, proof As %String, shipment As %String) As %DynamicObject
{
    if '$match(proof, "[a-f0-9]{32}") || '$match(shipment, "[a-zA-Z0-9-]{1,128}") {
        quit {"httpStatus": 403, "error": "Open the exact truck and decision receipt in the local dashboard first."}
    }
    quit ..RecordAuthorizedSupplierResponse(uid, outcome, etaUTC, reference, proof, shipment)
}

ClassMethod RecordAuthorizedSupplierResponse(uid, outcome, etaUTC, reference, proof, shipment) As %DynamicObject [ Private ]
{
    if '..SupplierResponseAllowed() {
        quit {"httpStatus": 403, "error": "An explicitly enabled, authenticated local SCO operator is required."}
    }
    set reference = $zstrip(reference, "<>W")
    if (reference = "") || ($length(reference) > 120) quit {"httpStatus": 400, "error": "Supply a short reference to the response you personally verified."}
    quit ..RecordTruckResponse(uid, outcome, etaUTC, reference, 0, proof, shipment)
}

ClassMethod RecordSampleTruckResponse(uid As %String, outcome As %String, proof As %String) As %DynamicObject
{
    if '##class(BasketGuard.Demo).Enabled() quit {"httpStatus": 403, "error": "This fixed sample is only available in the isolated demo."}
    quit ..RecordTruckResponse(uid, outcome, "", "", 1, proof)
}

ClassMethod TruckResponseView(d, done As %DynamicObject, browserSupplierResponse As %Boolean = 0) As %DynamicObject [ Private ]
{
    if '$isobject(done.truckChase) quit {}
    if $isobject(done.truckResponse) {
        set view = {}.%FromJSON(done.truckResponse.%ToJSON())
        do view.%Remove("observed")
        do view.%Remove("reference")
        do view.%Remove("recordedBy")
        set view.undone = (d.undoneAt '= "")
        quit view
    }
    set chase = done.truckChase
    set canSample = ##class(BasketGuard.Demo).Enabled() && (d.undoneAt = "") && '(..UTCAgo(86400) ] d.decidedAt)
    set canSample = canSample && (chase.uid = "d9882c88-e199-4d8b-a7c6-42243814230c") && (d.objectId = "PART001")
    set canSample = canSample && (##class(BasketGuard.Util).AsOf() = "2026-12-14 08:00:00") && $match(done.truckResponseKey, "[a-f0-9]{32}")
    set view = {"state":"awaiting", "shipment": (chase.uid), "requested": (chase.requestedTimeOfArrival),
                "estimatedAfter": (chase.estimatedTimeOfArrival), "committed": (chase.committedTimeOfArrival),
                "actual": (chase.actualTimeOfArrival), "undone": (d.undoneAt '= ""),
                "sampleAvailable": (canSample), "sampleProof": ($select(canSample: done.truckResponseKey, 1: ""))}
    if browserSupplierResponse && ..SupplierResponseAllowed() && (d.undoneAt = "") && '(..UTCAgo(86400) ] d.decidedAt) && $match(done.truckResponseKey, "[a-f0-9]{32}") {
        set view.localReplyKey = done.truckResponseKey
    }
    quit view
}

ClassMethod RecordTruckResponse(uid As %String, outcome As %String, etaUTC As %String, reference As %String, sample As %Boolean, proof As %String, shipment As %String = "") As %DynamicObject [ Private ]
{
    lock +^BasketGuard("decisions"):10
    else  quit {"httpStatus":409, "error":"Another decision is being saved. Try again."}
    set level = $tlevel
    try {
        tstart
        set out = ..RecordTruckResponseLocked(uid, outcome, etaUTC, reference, sample, proof, shipment)
        if out.%IsDefined("error") {
            trollback 1
        } else {
            tcommit
        }
    } catch ex {
        while $tlevel > level { trollback 1 }
        set out = {"httpStatus":409, "error":"SCO could not verify the exact truck and response. Nothing was committed."}
    }
    lock -^BasketGuard("decisions")
    quit out
}

ClassMethod RecordTruckResponseLocked(uid, outcome, etaUTC, reference, sample, proof, shipment) As %DynamicObject [ Private ]
{
    &sql(SELECT TOP 1 ID INTO :id FROM BasketGuard_Data.Decision WHERE %EXACT(issueUid) = :uid ORDER BY ID DESC)
    if SQLCODE '= 0 quit {"httpStatus":404, "error":"No completed decision for this Issue."}
    set d = ##class(BasketGuard.Data.Decision).%OpenId(id), json = ..ReadJournal(d)
    if d.issueUid '= uid quit {"httpStatus":404, "error":"No completed decision for this Issue."}
    if (d.undoneAt '= "") || (d.kind '= "shortage") || (json = "") || (..UTCAgo(86400) ] d.decidedAt) {
        quit {"httpStatus":409, "error":"Only the first response to an active truck chase from the last 24 hours can be saved."}
    }
    set issueKey = uid
    &sql(SELECT uid, status INTO :checkedUid, :status FROM SC_Data.Issue WHERE %EXACT(uid) = :issueKey)
    if (SQLCODE '= 0) || (checkedUid '= uid) || (status '= "closed") quit {"httpStatus":409, "error":"SCO has not confirmed the originating closed Issue."}
    set done = {}.%FromJSON(d.done)
    if '$isobject(done.truckChase) || $isobject(done.truckResponse) {
        quit {"httpStatus":409, "error":"The decision is not a verified truck chase, or its response is already recorded."}
    }
    if sample && ('$match(proof, "[a-f0-9]{32}") || (proof '= done.truckResponseKey)) {
        quit {"httpStatus":409, "error":"This replay does not match the exact decision receipt in this demo warehouse."}
    }
    if 'sample && ((proof '= "") || (shipment '= "")) {
        if '$match(proof, "[a-f0-9]{32}") || (proof '= done.truckResponseKey) || (shipment = "") || (shipment '= done.truckChase.uid) {
            quit {"httpStatus":409, "error":"The reply does not match the exact truck and decision. Reload the receipt."}
        }
    }
    set receipt = {}.%FromJSON(..TruckResponseJSON(uid, json, done.truckChase.%ToJSON(), d.objectId, outcome, etaUTC, sample))
    if receipt.%IsDefined("error") quit receipt
    set journal = [].%FromJSON(json), it = receipt.changes.%GetIterator()
    while it.%GetNext(, .entry) { do journal.%Push(entry) }
    do receipt.%Remove("changes")
    set receipt.state = "recorded", receipt.recordedAt = $zdatetime($ztimestamp, 3)
    set receipt.recordedBy = $select(sample: "demo visitor", 1: $username), receipt.reference = reference
    set done.truckResponse = receipt, d.done = done.%ToJSON()
    set d.journal = ##class(%Stream.GlobalCharacter).%New()
    $$$ThrowOnError(d.journal.Write(journal.%ToJSON()))
    $$$ThrowOnError(d.%Save())
    do ##class(BasketGuard.Demo).Touch("truck response", receipt.recordedBy)
    set out = ..TruckResponseView(d, done), out.httpStatus = 200
    quit out
}

ClassMethod TruckResponseJSON(uid As %String, json As %String, chase As %String, part As %String, outcome As %String, etaUTC As %String, sample As %Boolean) As %String [ Language = python, Private ]
{
    import sys, json as j, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketguard_truck_response import apply
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    run = lambda sql, *args: iris.sql.exec(sql, *args)
    util = iris.cls("BasketGuard.Util")
    try:
        return j.dumps(apply(q, run, uid, j.loads(json), j.loads(chase), part, str(util.AsOf()),
                             int(util._GetParameter("SHIPWINDOWDAYS")), outcome, etaUTC, sample), default=str)
    except ValueError as exc:
        return j.dumps({"httpStatus": 409, "error": str(exc)})
}

ClassMethod GuardTruckUndo(done As %String, json As %String, part As %String) [ Language = python, Private ]
{
    import sys, json as j, iris
    if not done:
        return
    d = j.loads(done)
    if not d.get("truckResponse"):
        return
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketguard_truck_response import assert_reverse
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    run = lambda sql, *args: iris.sql.exec(sql, *args)
    assert_reverse(q, run, j.loads(json), d["truckChase"], part, d["truckResponse"])
}

ClassMethod Undo(uid As %String, why As %String = "", user As %String = {$username}) As %DynamicObject
{
    if $get(^BasketGuard("demo")) && ((user = "UnknownUser") || (user = "")) set user = "demo visitor"
    lock +^BasketGuard("decisions"):10
    else  quit {"httpStatus": 409, "error": "Another decision is being saved. Try again in a moment."}
    set transaction = $tlevel
    try {
        set out = ..UndoLocked(uid, why, user)
    } catch ex {
        while $tlevel > transaction { trollback 1 }
        set out = {"httpStatus": 409, "error": ($system.Status.GetErrorText(ex.AsStatus()))}
    }
    lock -^BasketGuard("decisions")
    quit out
}

ClassMethod UndoLocked(uid, why, user) As %DynamicObject [ Private ]
{
    &sql(SELECT TOP 1 ID INTO :id FROM BasketGuard_Data.Decision WHERE issueUid = :uid ORDER BY ID DESC)
    if SQLCODE '= 0 quit {"httpStatus": 404, "error": "No decision for that issue."}
    set d = ##class(BasketGuard.Data.Decision).%OpenId(id), json = ..ReadJournal(d)
    if (d.undoneAt '= "") || (json = "") || (..UTCAgo(86400) ] d.decidedAt) {
        quit {"httpStatus": 409, "error": "Only a decision made in the last 24 hours with saved before-values can be undone once."}
    }
    &sql(SELECT ID INTO :iid FROM SC_Data.Issue WHERE uid = :uid)
    if SQLCODE '= 0 quit {"httpStatus": 409, "error": "The original SCO issue is missing."}
    set old = ##class(SC.Data.Issue).%OpenId(iid)
    if old.status '= "closed" quit {"httpStatus": 409, "error": "Wait for SCO to finish closing the original issue."}
    tstart
    do ..GuardTruckUndo(d.done, json, d.objectId)
    do ..RestoreJSON(json)
    // The published Issue API has no reopen operation. Preserve the closed record.
    // Keep the kind's own prefix so a reopened issue reads like any other on Sam's screen.
    set prefix = $case(old.issueCategory, "Humidity": "BG-HUM", "BG-Shortage": "BG-SHT", "BG-Expiry": "BG-EXP", : "BG-ISS")
    set newUid = prefix_"-"_$translate($zdatetime($ztimestamp, 8, 1), ": ", "")_"-R"_$increment(^BasketGuard("undoSequence"))
    // One "Reopened after undo of ..." prefix, not one per undo.
    set text = old.description
    if $extract(text, 1, 23) = "Reopened after undo of " set text = $piece(text, ": ", 2, *)
    set body = {"issueCategory": (old.issueCategory),
        "source": "BasketGuard", "triggerType": "externalEvent", "triggerObjectId": "BasketGuard.Undo",
        "severity": (old.severity), "urgency": (old.urgency), "processName": (..#PROCESS),
        "description": ($extract("Reopened after undo of "_uid_": "_text, 1, 128)),
        "issueData": ($extract({"reopenedFrom": (uid)}.%ToJSON(), 1, 512)), "reopenedFrom": (uid)}
    set d.undoneBy = $extract(user, 1, 64), d.undoneAt = $zdatetime($ztimestamp, 3), d.undoReason = $extract($zstrip(why, "<>W"), 1, 512)
    $$$ThrowOnError(d.%Save())
    do ##class(BasketGuard.FollowUp).Undone(uid)
    do ##class(BasketGuard.Demo).Touch("undo", user)
    tcommit
    // SCO raises the reopened issue through the kind's issue KPI, on a new BGProblem record.
    set kind = ..KindOf(old.issueCategory), objType = old.impactedObjectType, objId = ##class(BasketGuard.Problems).ObjectId(old)
    if ##class(BasketGuard.Problems).Problem(old) '= "" {
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT objectType FROM SC_Data.BGProblem WHERE uid = ?", old.impactedObjectId)
        set:rs.%Next() objType = rs.objectType
    }
    set body.atStake = d.valueProtected + d.costAfter
    set issue = {"uid": (##class(BasketGuard.Problems).Raise(kind, newUid, objType, objId, body, .err))}
    if issue.uid = "" quit {"httpStatus": 500, "undone": true, "issue": (uid), "error": ("The changes were undone, but SCO raised no new issue: "_err)}
    set d.reopenedIssue = issue.uid
    do d.%Save()
    set r = ..Sco("RunIssueAnalysis", issue.uid)
    quit {"httpStatus": 200, "undone": true, "issue": (uid), "reopenedIssue": (issue.uid),
          "undoneBy": (d.undoneBy), "undoneAt": (d.undoneAt), "analysisRequested": (r.Status = "Success"),
          "documents": (..DocumentList(json, 1))}
}

/// The uid of the issue Sam decided on in the last QUIETHOURS hours for this kind of
/// problem and object, or "".
ClassMethod DecidedRecently(kind As %String, objectId As %String) As %String
{
    set since = ..UTCAgo(..#QUIETHOURS * 3600)
    &sql(SELECT TOP 1 issueUid INTO :uid FROM BasketGuard_Data.Decision WHERE kind = :kind AND objectId = :objectId AND decidedAt >= :since AND undoneAt IS NULL ORDER BY decidedAt DESC)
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

/// Retire an issue whose problem is gone or out of date. For an issue SCO raised through an issue
/// KPI, BasketGuard marks the problem gone and SCO's own KPI run closes the issue; any other issue
/// (or one the KPI run left open) is closed with SCO's CloseIssue. Then the resolution is stamped.
ClassMethod Retire(issue As SC.Data.Issue, kind As %String, comment As %String, note As %String) As %Boolean
{
    quit:'$isobject(issue) 0
    set uid = issue.uid
    if ##class(BasketGuard.Problems).Problem(issue) '= "" {
        do ##class(BasketGuard.Problems).SetState(issue, "gone", kind)
        do issue.%Reload()
    }
    if issue.status '= "closed" {
        set r = ..Sco("CloseIssue", uid, {"comment": (comment)})
        quit:r.Status'="Success" 0
    }
    do ..Stamp(uid, "noLongerValid", note, "BasketGuard")
    quit 1
}

/// A choice SCO accepted but whose effect never ran (or failed) has no BasketGuard decision.
/// Reset retires that SCO issue so a fresh one is analysed, instead of a card that waits forever.
ClassMethod RetireStuck() [ Private ]
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT i.uid AS uid FROM SC_Data.Issue i WHERE i.source = 'BasketGuard' AND i.status IN ('workflow action triggered','workflow action error') AND NOT EXISTS (SELECT 1 FROM BasketGuard_Data.Decision d WHERE d.issueUid = i.uid)")
    while rs.%Next() {
        set uid = rs.uid, sentAt = +$listget($get(^BasketGuard("workflowSubmit", uid)), 5)
        // A choice sent in the last two minutes may still be finishing.
        continue:sentAt&&((##class(BasketGuard.Demo).Now() - sentAt) < 120)
        kill ^BasketGuard("workflowSubmit", uid)
        set r = ..Sco("CloseIssue", uid, {"comment": "Demo reset: the earlier choice never finished, so BasketGuard asks SCO for a fresh analysis."})
        if r.Status '= "Success" {
            // Older SCO builds refuse to close a task in this state; close the record directly.
            do ##class(BasketGuard.IssueApi).Update(uid, {"status": "closed"})
        }
        do ..Stamp(uid, "noLongerValid", "Demo reset: the earlier choice never finished. A new issue will be analysed.", "BasketGuard")
        &sql(SELECT ID INTO :sid FROM SC_Data.Issue WHERE uid = :uid)
        if SQLCODE = 0 do ##class(BasketGuard.Problems).SetState(##class(SC.Data.Issue).%OpenId(sid), "gone")
    }
}

/// POST /demo/reset: put the demo back as it was installed (zones, lots, as-of date) and
/// forget the decisions. Closed SCO issues stay closed, as history.
ClassMethod Reset() As %DynamicObject
{
    lock +^BasketGuard("decisions"):10
    else  quit {"reset": false, "error": "Another decision is being saved. Try again."}
    set transaction = $tlevel
    try {
        do ..RetireStuck()
        tstart
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT ID FROM BasketGuard_Data.Decision WHERE kind = 'shortage' AND undoneAt IS NULL ORDER BY ID DESC")
        while rs.%Next() {
            set d = ##class(BasketGuard.Data.Decision).%OpenId(rs.ID), json = ..ReadJournal(d)
            if json '= "" {
                do ..GuardTruckUndo(d.done, json, d.objectId)
                do ..RestoreJSON(json, 1)
            }
        }
        $$$ThrowOnError(##class(BasketGuard.InboundNotice).Reset())
        $$$ThrowOnError(##class(BasketGuard.PartnerSample).Reset())
        $$$ThrowOnError(##class(BasketGuard.Zones).Load(^BasketGuard("home")))
        // Put pulled lots back through SCO's Data Model API, like every other BasketGuard write.
        set lots = 0, rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.ProductInventory WHERE status IN ('BG-Pulled', 'BG-LocalSale')")
        while rs.%Next() {
            set err = ##class(BasketGuard.DataApi).Call("Update", "ProductInventory", rs.uid, "{""status"":null}")
            $$$ThrowOnError($select(err = "": $$$OK, 1: $$$ERROR($$$GeneralError, err)))
            set lots = lots + 1
        }
        &sql(DELETE FROM BasketGuard_Data.Decision)
        set workOrders = ##class(BasketGuard.Shift).Remove("*")
        set checks = ##class(BasketGuard.FollowUp).Remove()
        kill ^BasketGuard("workflowLastError"), ^BasketGuard("analysisAsked"), ^BasketGuard("workflowRescued")
        set ^BasketGuard("asOf") = ##class(BasketGuard.Util).#DEFAULTASOF
        tcommit
        $$$ThrowOnError(##class(BasketGuard.Installer).BuildCubes())
        set poll = ##class(BasketGuard.Weather.Monitor).Poll("cached")
        do ##class(BasketGuard.Demo).MarkClean()
        set out = {"reset": true, "asOf": (##class(BasketGuard.Util).AsOf()), "lotsRestored": (lots), "weather": (poll.action), "weatherSource": (poll.source)}
    } catch ex {
        while $tlevel > transaction { trollback 1 }
        set out = {"reset": false, "error": ($system.Status.GetErrorText(ex.AsStatus()))}
    }
    lock -^BasketGuard("decisions")
    quit out
}

}
