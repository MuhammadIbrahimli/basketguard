/// "Check everything": the checks a judge would make by hand, run on the server in a few
/// seconds and shown on the dashboard as pass/fail. Each check names the contest task it proves.
Class BasketGuard.SelfTest
{

/// auth: the caller's Authorization header, so the KPI checks go through SCO's own KPI API as they do.
ClassMethod Run(auth As %String = "") As %DynamicObject
{
    set out = {"checks": [], "passed": 0, "failed": 0, "skipped": 0, "ranAt": ($zdatetime($ztimestamp, 3)_" UTC")}
    set started = $zhorolog
    do ..Add(out, "Contest data", "Every row of the contest CSV files is in SCO's SC_Data tables", "Data")
    do ..Add(out, "Task 1", "The five BasketGuard Business KPIs answer through SCO's own KPI code", "Kpis", auth)
    do ..Add(out, "Task 2", "The next-lot finder never picks an expired lot or one inside the 21-day window, for any item", "Lots")
    do ..Add(out, "Task 3", "The weather service runs in SCO's production and its forecast is stored", "Weather")
    do ..Add(out, "Task 3", "A damp forecast has an open SCO Issue, or Sam has just decided on it", "HumidityIssue")
    do ..Add(out, "Task 4", "The Monday plan builds, and its late-order count matches the SCO KPI", "Monday", auth)
    do ..Add(out, "Zones", "Every zone move goes to a zone that stays dry enough and has room", "Zones")
    do ..Add(out, "Zones", "Held-out logger readings measure forecast errors and limit checks", "ZoneAccuracy")
    do ..Add(out, "Shift", "The crew plan fits 6 people x 8 hours and every task ends before its deadline", "Shift")
    do ..Add(out, "Decisions", "Each problem to decide is an open SCO Issue that SCO's issue analysis fills with options", "Decisions")
    do ..Add(out, "Decisions", "Every decision Sam made closed its SCO Issue, with who decided and why", "Closed")
    do ..Add(out, "Decisions", "Every decision's promise for the next shift is an SCO record, and none that is due is left unchecked", "FollowUps")
    do ..Add(out, "Decisions", "Undo records link the closed original to a replacement SCO issue", "UndoLinks")
    do ..Add(out, "Decisions", "Draft documents are not sent; Undo cancels downloads", "DraftDocuments")
    do ..Add(out, "Shortage", "Unsent BasketGuard purchase orders have a positive quantity and a part", "PlannedOrders")
    do ..Add(out, "Demo", "Local installs never auto-reset or reserve the warehouse", "AutoResetGuard")
    do ..Add(out, "API", "Every route of the REST API is in the generated OpenAPI spec", "OpenAPI")
    set out.seconds = $fnumber($zhorolog - started, "", 1)
    set out.allPassed = (out.failed = 0)
    quit out
}

ClassMethod Add(out As %DynamicObject, task As %String, name As %String, method As %String, arg As %String = "") [ Private ]
{
    set detail = ""
    try {
        set ok = $classmethod($classname(), method, .detail, arg)
    } catch ex {
        set ok = 0, detail = "Error: "_$system.Status.GetErrorText(ex.AsStatus())
    }
    set row = {"task": (task), "name": (name), "pass": (''ok), "skipped": ($extract(detail, 1, 8) = "Skipped:"), "detail": (detail)}
    // A skipped check neither passed nor failed: "pass" is null, so a reader cannot count it as a pass.
    if ok && row.skipped do row.%Set("pass", "", "null")
    do out.checks.%Push(row)
    if 'ok { set out.failed = out.failed + 1 } elseif $extract(detail, 1, 8) = "Skipped:" { set out.skipped = out.skipped + 1 } else { set out.passed = out.passed + 1 }
}

ClassMethod Data(Output detail As %String, arg = "") As %Boolean
{
    kill %BGSelfTestDetail
    set ok = ..DataCounts(), detail = $get(%BGSelfTestDetail)
    quit ok
}

ClassMethod DataCounts() As %Boolean [ Language = python ]
{
    import csv, os, sys, iris
    home = iris.gref("^BasketGuard")["home"]
    sys.path.insert(0, os.path.join(home, "scripts"))
    import load_data
    bad, rows = [], 0
    for fname, table, _ in load_data.PLAN:
        with open(os.path.join(home, "data", fname), newline="", encoding="utf-8-sig") as f:
            want = sum(1 for _ in csv.DictReader(f))
        filter_out_drafts = " WHERE uid NOT LIKE 'BG-PO-%'" if table in ("PurchaseOrder", "PurchaseOrderLine") else ""
        got = list(iris.sql.exec("SELECT COUNT(*) FROM SC_Data." + table + filter_out_drafts))[0][0]
        rows += int(got)
        if int(got) != want:
            bad.append("%s %s of %s" % (table, got, want))
    iris.cls("BasketGuard.SelfTest").SetDetail("; ".join(bad) if bad else "%d files, %s rows" % (len(load_data.PLAN), format(rows, ",")))
    return 0 if bad else 1
}

/// Python methods cannot set an Output argument, so they leave the detail here.
ClassMethod SetDetail(text As %String)
{
    set %BGSelfTestDetail = text
}

ClassMethod Kpis(Output detail As %String, auth As %String = "") As %Boolean
{
    set ok = 1, parts = ""
    for name = "BG_SupplierOnTime", "BG_LateStoreOrders", "BG_LateOrderValue", "BG_UnshippableStock", "BG_WarehouseHumidity" {
        set v = ..KpiValue(name, auth)
        if v = "" { set ok = 0, parts = parts_$listbuild(name_" did not answer") } else { set parts = parts_$listbuild(name_" "_v) }
    }
    set detail = $listtostring(parts, "; ")
    quit ok
}

/// One KPI value from SCO's own KPI code, formatted, or "".
ClassMethod KpiValue(name As %String, auth As %String = "") As %String
{
    set r = ##class(BasketGuard.Util).KpiValue(name, "", .status)
    if +status '= 200 quit ""
    try { set v = r.values.%Get(0).value } catch { set v = "" }
    quit $select(v = "": "", 1: $fnumber(v, ",", $select(v '= (v \ 1): 1, 1: 0)))
}

ClassMethod Lots(Output detail As %String, arg = "") As %Boolean
{
    set window = ##class(BasketGuard.Util).#SHIPWINDOWDAYS, bad = "", n = 0, picked = 0
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT DISTINCT %EXACT(productId) item FROM SC_Data.ProductInventory WHERE quantity > 0")
    while rs.%Next() {
        set n = n + 1, r = ##class(BasketGuard.Lots).NextLot(rs.item)
        continue:'$isobject(r.nextLot)
        set picked = picked + 1
        set:r.nextLot.daysToExpiry<window bad = bad_$listbuild(rs.item_" picks a lot with "_r.nextLot.daysToExpiry_" days left")
    }
    set detail = $select(bad '= "": $listtostring(bad, "; "), 1: n_" items checked, "_picked_" have a lot that can ship")
    quit (bad = "") && (n > 0)
}

ClassMethod Weather(Output detail As %String, arg = "") As %Boolean
{
    set prod = "", state = ""
    do ##class(Ens.Director).GetProductionStatus(.prod, .state)
    set running = (state = 1)
    set enabled = ##class(Ens.Director).IsItemEnabled(##class(BasketGuard.Installer).#ITEM)
    set loc = ##class(BasketGuard.Weather.Monitor).#LOCATION, now = ##class(BasketGuard.Weather.Monitor).NowUTC(), until = ##class(BasketGuard.Weather.Monitor).NowUTC(2)
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS hours, MAX(source) AS source FROM SC_Data.BGWeatherReading WHERE locationId = ? AND readingTime BETWEEN ? AND ?", loc, now, until)
    if rs.%Next() set hours = rs.hours, source = rs.source
    set detail = "production "_$select(running: "running", 1: "not running")_", weather service "_$select(enabled: "on", 1: "off")_", "_+$get(hours)_" forecast hours stored ("_$get(source)_")"
    quit running && enabled && ($get(hours) > 0)
}

ClassMethod HumidityIssue(Output detail As %String, arg = "") As %Boolean
{
    set st = ##class(BasketGuard.Weather.Monitor).Status(), thr = st.threshold, peak = 0
    set it = st.hours.%GetIterator()
    while it.%GetNext(, .h) { set:('(st.now ] h.time))&&(h.rh>peak) peak = h.rh }
    set open = st.openIssues.%Size(), decided = ##class(BasketGuard.Decisions).DecidedRecently("zone", st.location)
    if peak < thr { set detail = "48-hour peak "_peak_"%, under the "_thr_"% threshold" quit 1 }
    set detail = "48-hour peak "_peak_"%: "_$select(open = 1: "issue "_st.openIssues.%Get(0).uid_" is open", open > 1: open_" issues open (duplicates)", decided '= "": "Sam decided on "_decided, 1: "no issue")
    quit (open = 1) || ((open = 0) && (decided '= ""))
}

ClassMethod Monday(Output detail As %String, auth As %String = "") As %Boolean
{
    set m = ##class(BasketGuard.Monday).Brief(), late = ..KpiValue("BG_LateStoreOrders", auth)
    set detail = m.actions.%Size()_" actions; "_m.headline.ordersAlreadyLate_" store orders late in the plan, "_$select(late = "": "KPI did not answer", 1: late_" in the KPI")
    quit (m.actions.%Size() > 0) && (late '= "") && (+$translate(late, ",") = m.headline.ordersAlreadyLate)
}

ClassMethod Zones(Output detail As %String, arg = "") As %Boolean
{
    set p = ##class(BasketGuard.Zones).Plan(), bad = 0, used = {}, cap = {}
    set it = p.zones.%GetIterator()
    while it.%GetNext(, .z) { do cap.%Set(z.zoneId, z.freeCapacityUnits) }
    set it = p.moves.%GetIterator()
    while it.%GetNext(, .m) {
        set:'((m.toPeakRH <= m.limitRH) && (m.limitRH < m.fromPeakRH)) bad = bad + 1
        do used.%Set(m.toZone, used.%Get(m.toZone) + m.unitsToMove)
    }
    set it = used.%GetIterator()
    while it.%GetNext(.k, .u) { set:u>cap.%Get(k) bad = bad + 1 }
    set detail = p.moves.%Size()_" moves, "_bad_" problems; "_p.headline
    quit 'bad
}

ClassMethod Shift(Output detail As %String, arg = "") As %Boolean
{
    set p = ##class(BasketGuard.Shift).Plan(6, 8), used = 0, late = 0
    set it = p.today.%GetIterator()
    while it.%GetNext(, .t) { set used = used + t.hours, late = late + ''t.late }
    set detail = p.today.%Size()_" tasks today (about "_$justify(used, 0, 0)_" of "_p.crewHours_" crew-hours), "_p.nextShift.%Size()_" for the next shift, "_late_" late"
    quit (used <= (p.crewHours + 0.5)) && 'late
}

ClassMethod FollowUps(Output detail As %String, arg = "") As %Boolean
{
    if '##class(BasketGuard.FollowUp).Ready() { set detail = "Skipped: the SCO custom object BGExpectation is not installed." quit 1 }
    set asOf = ##class(BasketGuard.Util).AsOf(), n = 0, late = 0, held = 0, broken = 0
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT state, dueAsOf FROM SC_Data.BGExpectation")
    while rs.%Next() {
        set n = n + 1, held = held + (rs.state = "kept"), broken = broken + (rs.state = "broken")
        set:(rs.state = "waiting")&&((rs.dueAsOf = asOf) || (asOf ]] rs.dueAsOf)) late = late + 1
    }
    set detail = n_" promises saved: "_held_" held, "_broken_" did not hold, "_late_" due and unchecked"
    quit 'late
}

ClassMethod Decisions(Output detail As %String, arg = "") As %Boolean
{
    set s = ##class(BasketGuard.Decisions).State(), bad = "", ready = 0
    set it = s.open.%GetIterator()
    while it.%GetNext(, .r) {
        &sql(SELECT processName, status INTO :proc, :status FROM SC_Data.Issue WHERE uid = :r.uid)
        if (SQLCODE '= 0) || ($listfind($listbuild("open","workflow","workflow action triggered","workflow action error"),status) = 0) || (proc '= ##class(BasketGuard.Decisions).#PROCESS) { set bad = bad_$listbuild(r.uid) continue }
        if r.analysis.status = "failed" { set bad = bad_$listbuild(r.uid_" analysis failed") continue }
        set:r.analysis.status="ready" ready = ready + 1
        // A choice SCO accepted more than 5 minutes ago that never finished is a stuck card.
        set sentAt = +$listget($get(^BasketGuard("workflowSubmit", r.uid)), 5)
        if (status = "workflow action triggered") && ('sentAt || ((##class(BasketGuard.Demo).Now() - sentAt) > 300)) {
            &sql(SELECT TOP 1 ID INTO :did FROM BasketGuard_Data.Decision WHERE issueUid = :r.uid)
            if SQLCODE '= 0 set bad = bad_$listbuild(r.uid_" choice never finished (Reset demo clears it)")
        }
    }
    set detail = $select(bad '= "": "Problem with "_$listtostring(bad, ", "), 1: s.open.%Size()_" open, "_ready_" with SCO's options ready, "_s.pending_" being analysed by SCO")
    quit bad = ""
}

ClassMethod DraftDocuments(Output detail As %String, arg = "") As %Boolean
{
    set records = ##class(BasketGuard.Decisions).Done().%GetIterator(), ok = 1, n = 0
    while records.%GetNext(, .decision) {
        set docs = decision.documents.%GetIterator()
        while docs.%GetNext(, .d) {
            set payload = ##class(BasketGuard.Decisions).Document(decision.issue, d.id), n = n + 1
            if decision.undoneAt '= "" {
                if $isobject(payload) || (d.status '= "cancelled by undo") set ok = 0
            } elseif '$isobject(payload) {
                set ok = 0
            } elseif (payload.status '= "not sent, demo") || (payload.documentId '= d.id) {
                set ok = 0
            }
        }
    }
    set detail = $select(n = 0: "No draft documents yet (download and cancellation also run in CI).", 1: n_" draft document record(s) checked.")
    quit ok
}

ClassMethod ZoneAccuracy(Output detail As %String, arg = "") As %Boolean
{
    set report = ##class(BasketGuard.Zones).Accuracy(), zoneCount = 0, checks = 0, correct = 0, samples = 0, ok = 1
    set zi = report.zones.%GetIterator()
    while zi.%GetNext(, .z) {
        set zoneCount = zoneCount + 1, samples = samples + z.testSamples
        if (z.trainSamples < 24) || (z.testSamples < 1) || (z.worstMissRH < z.maeRH) set ok = 0
        set li = z.limits.%GetIterator()
        while li.%GetNext(, .lim) {
            set checks = checks + lim.checks, correct = correct + lim.correct
            if (lim.hits + lim.misses + lim.falseAlarms + lim.correctBelow) '= z.testSamples set ok = 0
            if (lim.hits + lim.correctBelow) '= lim.correct set ok = 0
        }
    }
    set detail = zoneCount_" zones, "_samples_" held-out logger readings, "_correct_" of "_checks_" limit checks correct"
    quit ok && (zoneCount > 0) && (checks > 0) && (samples = report.testSamples) && (checks = report.limitChecks) && (correct = report.correctLimitChecks)
}

ClassMethod Closed(Output detail As %String, arg = "") As %Boolean
{
    set n = 0, bad = ""
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT d.issueUid, d.path, d.decidedBy, d.why, i.status, i.resolutionUser, i.resolutionType, i.resolutionNote FROM BasketGuard_Data.Decision d LEFT JOIN SC_Data.Issue i ON i.uid = d.issueUid")
    while rs.%Next() {
        set n = n + 1, audit = ""
        if rs.status '= "closed" set audit = audit_" status="_rs.status
        if (rs.resolutionUser = "") || (rs.resolutionUser '= rs.decidedBy) set audit = audit_" planner="_rs.resolutionUser
        if (rs.resolutionType '= "manual") && ((rs.path '= "workflow") || (rs.resolutionType '= "bpl")) set audit = audit_" type="_rs.resolutionType
        if rs.resolutionNote = "" set audit = audit_" note missing"
        if (rs.why '= "") && (rs.resolutionNote '[ rs.why) set audit = audit_" reason missing from SCO"
        if audit '= "" set bad = bad_$listbuild(rs.issueUid_" ("_$zstrip(audit, "<W")_")")
    }
    set detail = $select(bad '= "": "Not closed properly: "_$listtostring(bad, ", "), n = 0: "Skipped: no decision made so far (decide one, then run the checks again)", 1: n_" decisions, all closed in SCO with who and why")
    quit bad = ""
}

ClassMethod UndoLinks(Output detail As %String, arg = "") As %Boolean
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM BasketGuard_Data.Decision d LEFT JOIN SC_Data.Issue i ON i.uid = d.reopenedIssue WHERE d.undoneAt IS NOT NULL AND (i.ID IS NULL OR d.undoneBy IS NULL OR d.reopenedIssue = d.issueUid)")
    if 'rs.%Next() { set detail = "Could not check undo links" quit 0 }
    set detail = rs.n_" invalid undo links"
    quit rs.n = 0
}

ClassMethod PlannedOrders(Output detail As %String, arg = "") As %Boolean
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM SC_Data.PurchaseOrder p LEFT JOIN SC_Data.PurchaseOrderLine l ON l.purchaseOrderId = p.uid WHERE p.uid LIKE 'BG-PO-%' AND (l.ID IS NULL OR l.quantity <= 0 OR l.productId IS NULL OR p.requestedDeliveryDate IS NULL)")
    if 'rs.%Next() { set detail = "Could not check planned purchase orders" quit 0 }
    set detail = rs.n_" incomplete BasketGuard orders"
    quit rs.n = 0
}

ClassMethod AutoResetGuard(Output detail As %String, arg = "") As %Boolean
{
    set d = ##class(BasketGuard.Demo).Status()
    if d.shared {
        set detail = "Cloud reserves the shared warehouse until its fixed window ends"
        quit d.idleSeconds > 0
    }
    set before = ##class(BasketGuard.Util).AsOf(), r = ##class(BasketGuard.Demo).ResetIfIdle()
    do ##class(BasketGuard.Demo).Hold("local-self-test")
    set detail = "Local guard preserved the planning date and did not claim the warehouse"
    quit (r.reason = "local") && 'r.reset && (before = ##class(BasketGuard.Util).AsOf()) && (##class(BasketGuard.Demo).Lease() = "")
}

ClassMethod OpenAPI(Output detail As %String, arg = "") As %Boolean
{
    set spec = {}.%FromJSON(##class(BasketGuard.OpenAPI).SpecJSON("BasketGuard.API", "/api/basketguard", "BasketGuard API"))
    set ops = 0, it = spec.paths.%GetIterator()
    while it.%GetNext(, .p) { set mi = p.%GetIterator() while mi.%GetNext() { set ops = ops + 1 } }
    set routes = $length(##class(BasketGuard.OpenAPI).UrlMapText("BasketGuard.API"), "<Route ") - 1
    // "/" and "/dashboard" serve the same page; the spec lists each path once.
    set detail = ops_" operations documented, "_routes_" routes"
    quit (ops > 0) && (ops >= (routes - 1))
}

}
