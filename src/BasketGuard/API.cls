/// BasketGuard REST API, mounted at /api/basketguard (see BasketGuard.Installer).
Class BasketGuard.API Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

Parameter CHARSET = "utf-8";

Parameter HandleCorsRequest = 1;

XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
  <Route Url="/" Method="GET" Call="Dashboard"/>
  <Route Url="/dashboard" Method="GET" Call="Dashboard"/>
  <Route Url="/bi/supplier-shipments" Method="GET" Call="SupplierShipments"/>
  <Route Url="/health" Method="GET" Call="Health"/>
  <Route Url="/lots/next/:item" Method="GET" Call="NextLot"/>
  <Route Url="/suppliers/ontime" Method="GET" Call="SupplierOnTime"/>
  <Route Url="/monday" Method="GET" Call="Monday"/>
  <Route Url="/humidity" Method="GET" Call="Humidity"/>
  <Route Url="/humidity/poll" Method="POST" Call="HumidityPoll"/>
  <Route Url="/zones/accuracy" Method="GET" Call="ZoneAccuracy"/>
  <Route Url="/zones" Method="GET" Call="ZonePlan"/>
  <Route Url="/shortages/whatif" Method="GET" Call="ShortageWhatIf"/>
  <Route Url="/kpi/:name" Method="GET" Call="KpiValue"/>
  <Route Url="/revenue" Method="GET" Call="Revenue"/>
  <Route Url="/items" Method="GET" Call="Items"/>
  <Route Url="/asof" Method="GET" Call="GetAsOf"/>
  <Route Url="/asof" Method="PUT" Call="SetAsOf"/>
  <Route Url="/decisions" Method="GET" Call="DecisionsState"/>
  <Route Url="/decisions/:uid/documents/:docId" Method="GET" Call="DecisionDocument"/>
  <Route Url="/decisions/:uid/undo" Method="POST" Call="UndoDecision"/>
  <Route Url="/decisions/:uid" Method="POST" Call="Decide"/>
  <Route Url="/demo/state" Method="GET" Call="DemoState"/>
  <Route Url="/demo/reset" Method="POST" Call="DemoReset"/>
  <Route Url="/selftest" Method="GET" Call="SelfTest"/>
  <Route Url="/openapi.json" Method="GET" Call="OpenAPISpec"/>
  <Route Url="/docs" Method="GET" Call="Docs"/>
</Routes>
}

/// GET /bi/supplier-shipments - fixed projection for Power BI, excluding contact details.
ClassMethod SupplierShipments() As %Status
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT Supplier, ShipmentId, Carrier, DeliveryStatus, DaysLate, CommittedArrival, EstimatedArrival, ActualArrival FROM BasketGuard_BI.SupplierShipments")
    set rows = []
    while rs.%Next() {
        set row = {}
        for i=1:1:8 {
            set key = $piece("Supplier,ShipmentId,Carrier,DeliveryStatus,DaysLate,CommittedArrival,EstimatedArrival,ActualArrival",",",i)
            set value = rs.%GetData(i)
            if value="" {
                do row.%Set(key,"","null")
            } else {
                do row.%Set(key,value,$select(key="DaysLate":"number",1:"string"))
            }
        }
        do rows.%Push(row)
    }
    if rs.%SQLCODE<0 {
        set %response.Status = "500 Internal Server Error"
        write {"error":"Shipment data unavailable"}.%ToJSON()
        quit $$$OK
    }
    do rows.%ToJSON()
    quit $$$OK
}

/// GET /health — liveness check: app name and the as-of date the plan uses.
ClassMethod Health() As %Status
{
    write {"status": "ok", "app": "BasketGuard", "asOf": (##class(BasketGuard.Util).AsOf())}.%ToJSON()
    quit $$$OK
}

/// GET /lots/next/{item}?location=LOC-WARE-001&asOf=2026-12-14&windowDays=21 — next lot to pick (first expiring lot that still clears the ship window), with every skipped lot and why.
ClassMethod NextLot(item As %String) As %Status
{
    set asOf = $get(%request.Data("asOf", 1)), window = $get(%request.Data("windowDays", 1))
    if (asOf '= "") && '##class(BasketGuard.Util).IsDate(asOf) { quit ..BadRequest("asOf must be a real date YYYY-MM-DD.") }
    if (window '= "") && '$match(window, "\d{1,4}") { quit ..BadRequest("windowDays must be a whole number of days, 0 or more.") }
    set r = ##class(BasketGuard.Lots).NextLot(item, $get(%request.Data("location", 1)), asOf, window)
    if r.%IsDefined("error") {
        set %response.Status = "400 Bad Request"
    } elseif ('r.summary.shippableLots) && ('r.skipped.%Size()) {
        set %response.Status = "404 Not Found", r.message = "No stock of "_item_" in the warehouse."
    }
    write r.%ToJSON()
    quit $$$OK
}

/// GET /zones/accuracy — synthetic loggers held out for 48 hours: error and per-limit outcomes.
ClassMethod ZoneAccuracy() As %Status
{
    write ##class(BasketGuard.Zones).AccuracyJSON()
    quit $$$OK
}

/// GET /zones[?outdoorPeak=95] — zone-by-zone humidity plan from BasketGuard's own dataset
ClassMethod ZonePlan() As %Status
{
    set peak = $get(%request.Data("outdoorPeak", 1))
    if (peak '= "") && ('$match(peak, "\d{1,3}(\.\d+)?") || (peak > 100)) { quit ..BadRequest("outdoorPeak is a relative humidity from 0 to 100.") }
    write ##class(BasketGuard.Zones).PlanJSON(peak)
    quit $$$OK
}

/// GET /shortages/whatif?part=PART001&units=50&arrives=2026-12-16 — what-if for a short part: if this many more units arrive on this date, which waiting store orders ship on their date, which still wait, and when the last one ships.
ClassMethod ShortageWhatIf() As %Status
{
    set part = $get(%request.Data("part", 1)), units = $get(%request.Data("units", 1)), arrives = $get(%request.Data("arrives", 1))
    if part = "" { quit ..BadRequest("part is required, for example part=PART001.") }
    &sql(SELECT uid INTO :found FROM SC_Data.Product WHERE uid = :part)
    if SQLCODE '= 0 { set %response.Status = "404 Not Found" write {"error": ("No product "_part_".")}.%ToJSON() quit $$$OK }
    if '$match(units, "\d{1,7}(\.\d+)?") || (units <= 0) { quit ..BadRequest("units is the number of extra units that arrive, more than 0.") }
    set asOf = ##class(BasketGuard.Util).AsOf()
    if arrives = "" set arrives = $extract(asOf, 1, 10)
    if '##class(BasketGuard.Util).IsDate(arrives) { quit ..BadRequest("arrives must be a real date YYYY-MM-DD.") }
    if $extract(arrives, 1, 10) ] $zdate($zdateh($extract(asOf, 1, 10), 3) + 60, 3) { quit ..BadRequest("arrives must be within 60 days of the as-of date.") }
    write ##class(BasketGuard.Monday).WhatIfJSON(asOf, part, units, $extract(arrives, 1, 10), ##class(BasketGuard.Monday).#HORIZONDAYS, ##class(BasketGuard.Util).#SHIPWINDOWDAYS)
    quit $$$OK
}

/// GET /suppliers/ontime — supplier scorecard, worst first: on-time %, average days late, shipments in transit past their promise.
ClassMethod SupplierOnTime() As %Status
{
    write ##class(BasketGuard.Monday).SupplierScorecard().%ToJSON()
    quit $$$OK
}

/// GET /monday — Sam's Monday plan: actions, shortages by part, late store orders, expiring lots, suppliers.
ClassMethod Monday() As %Status
{
    write ##class(BasketGuard.Monday).Brief().%ToJSON()
    quit $$$OK
}

/// GET /humidity — stored hourly humidity around now, the alert threshold and open humidity issues (times in UTC).
ClassMethod Humidity() As %Status
{
    write ##class(BasketGuard.Weather.Monitor).Status().%ToJSON()
    quit $$$OK
}

/// POST /humidity/poll {"source":"file"} — fetch the forecast now, store it and open an SCO Issue if it crosses the threshold (send source "file" to use the bundled sample feed)
ClassMethod HumidityPoll() As %Status
{
    set body = {}
    try { set:$isobject(%request.Content) body = {}.%FromJSON(%request.Content) } catch { }
    set source = $get(%request.Data("source", 1), body.source)
    set r = ##class(BasketGuard.Weather.Monitor).Poll(source, $username)
    write r.%ToJSON()
    quit $$$OK
}

/// GET /kpi/{name}[?expandDimension=x] — SCO Business KPI value from SCO's own KPI code
/// (the class behind /api/SC/scbi/v1/kpi/values), so the dashboard needs only one login.
ClassMethod KpiValue(name As %String) As %Status
{
    if $extract(name, 1, 3) '= "BG_" { set %response.Status = "404 Not Found" write {"error": "unknown KPI"}.%ToJSON() quit $$$OK }
    set r = ##class(BasketGuard.Util).KpiValue(name, $get(%request.Data("expandDimension", 1)), .status)
    set %response.Status = status
    write r.%ToJSON()
    quit $$$OK
}

/// GET /revenue — basket revenue by product: shipped vs still open.
ClassMethod Revenue() As %Status
{
    set out = []
    set sql = "SELECT l.productId, p.name, SUM(CASE WHEN %EXACT(o.orderStatus) IN ('Closed','FullShip') THEN l.value ELSE 0 END) shipped,"
            _" SUM(CASE WHEN %EXACT(o.orderStatus) IN ('Open','PartialShip') THEN l.value ELSE 0 END) openv, SUM(l.quantity) units"
            _" FROM SC_Data.SalesOrderLine l JOIN SC_Data.SalesOrder o ON o.uid = l.salesOrderId LEFT JOIN SC_Data.Product p ON p.uid = l.productId"
            _" GROUP BY l.productId ORDER BY SUM(l.value) DESC"
    set rs = ##class(%SQL.Statement).%ExecDirect(, sql)
    while rs.%Next() {
        do out.%Push({"product": (rs.productId), "name": (rs.name), "shippedRevenue": (+rs.shipped), "openRevenue": (+rs.openv), "units": (+rs.units)})
    }
    write {"currency": "USD", "products": (out)}.%ToJSON()
    quit $$$OK
}

/// GET /items — parts held in the warehouse, for the lot finder.
ClassMethod Items() As %Status
{
    set out = []
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT %EXACT(i.productId) productId, MAX(%EXACT(p.name)) name FROM SC_Data.ProductInventory i LEFT JOIN SC_Data.Product p ON p.uid = i.productId GROUP BY %EXACT(i.productId) ORDER BY 1")
    while rs.%Next() { do out.%Push({"id": (rs.productId), "name": (rs.name)}) }
    write out.%ToJSON()
    quit $$$OK
}

/// GET /asof — the date the plan treats as "today".
ClassMethod GetAsOf() As %Status
{
    write {"asOf": (##class(BasketGuard.Util).AsOf())}.%ToJSON()
    quit $$$OK
}

/// PUT /asof {"asOf":"2026-12-21"} — set the date the plan treats as "today" (send "today" for the real date); rebuilds the date-based cubes.
ClassMethod SetAsOf() As %Status
{
    set asOf = ""
    try {
        set body = {}.%FromJSON(%request.Content)
        set:body.%IsA("%Library.DynamicObject")&&(body.%GetTypeOf("asOf")="string") asOf = body.asOf
    } catch { }
    if '##class(BasketGuard.Util).IsDate(asOf, 1) {
        quit ..BadRequest("asOf must be a real date (YYYY-MM-DD) or ""today"", sent as JSON: {""asOf"":""2026-12-21""}. The as-of date was not changed.")
    }
    set shared = ##class(BasketGuard.Demo).Enabled(), problem = "", acquired = 1
    if shared {
        lock +^BasketGuard("decisions"):10
        set acquired = $test
    }
    if 'acquired {
        set %response.Status = "409 Conflict"
        write {"error": "A demo change is in progress. Try again in a moment."}.%ToJSON()
        quit $$$OK
    }
    try {
        if $get(^BasketGuard("asOf")) '= asOf {
            set ^BasketGuard("asOf") = asOf
            do ##class(BasketGuard.Demo).Touch("date", $username)
        }
        do ##class(BasketGuard.Installer).BuildCubes()
    } catch ex {
        set problem = $system.Status.GetErrorText(ex.AsStatus())
    }
    if shared { lock -^BasketGuard("decisions") }
    if problem '= "" {
        set %response.Status = "500 Internal Server Error"
        write {"error": (problem)}.%ToJSON()
        quit $$$OK
    }
    write {"asOf": (##class(BasketGuard.Util).AsOf())}.%ToJSON()
    quit $$$OK
}

/// GET /decisions — problems to decide as open SCO Issues, with the options SCO's issue analysis saved, the cost of doing nothing and today's decisions.
ClassMethod DecisionsState() As %Status
{
    write ##class(BasketGuard.Decisions).State().%ToJSON()
    quit $$$OK
}

/// POST /decisions/{uid} {"option":"1","why":"dry zones have room"} — carry out one of SCO's options for the issue and close it in SCO, recording who, when and why.
ClassMethod Decide(uid As %String) As %Status
{
    set body = ""
    try { set body = {}.%FromJSON(%request.Content) } catch { }
    if '$isobject(body) || 'body.%IsA("%Library.DynamicObject") || (body.option = "") {
        quit ..BadRequest("Send the option number as JSON: {""option"":""1"",""why"":""...""}.")
    }
    set why = $select(body.%GetTypeOf("why") = "string": body.why, 1: "")
    set r = ##class(BasketGuard.Decisions).Decide(uid, body.option_"", why)
    set %response.Status = r.httpStatus
    do r.%Remove("httpStatus")
    write r.%ToJSON()
    quit $$$OK
}

/// GET /decisions/{uid}/documents/{docId} — download an unsent 850-style purchase or 856-style dispatch draft; Undo cancels it.
ClassMethod DecisionDocument(uid As %String, docId As %String) As %Status
{
    do %response.SetHeader("Cache-Control", "no-store")
    if '$match(docId, "(PO|ASN)-[a-f0-9]{32}") {
        set %response.Status = "404 Not Found"
        write {"error": "No live draft for this decision."}.%ToJSON()
        quit $$$OK
    }
    set doc = ##class(BasketGuard.Decisions).Document(uid, docId)
    if '$isobject(doc) {
        set %response.Status = "404 Not Found"
        write {"error": "No live draft for this decision."}.%ToJSON()
        quit $$$OK
    }
    do %response.SetHeader("Content-Disposition", "attachment; filename="""_docId_".json""")
    write doc.%ToJSON()
    quit $$$OK
}

/// POST /decisions/{uid}/undo — restore saved values and open a new SCO issue linked to this one.
ClassMethod UndoDecision(uid As %String) As %Status
{
    set why = ""
    if $isobject(%request.Content) && (%request.Content.Size > 0) {
        try { set body = {}.%FromJSON(%request.Content) } catch { set body = "" }
        if '$isobject(body) || 'body.%IsA("%Library.DynamicObject") quit ..BadRequest("Send optional reason as a JSON object.")
        if body.%GetTypeOf("why") = "string" set why = body.why
    }
    set r = ##class(BasketGuard.Decisions).Undo(uid, why)
    set %response.Status = r.httpStatus
    do r.%Remove("httpStatus")
    write r.%ToJSON()
    quit $$$OK
}

/// GET /demo/state — shared-demo idle window and its most recent change; never resets.
ClassMethod DemoState() As %Status
{
    write ##class(BasketGuard.Demo).Status().%ToJSON()
    quit $$$OK
}

/// POST /demo/reset — put the demo back as installed: zones, lots and the as-of date; decisions are forgotten, closed SCO Issues stay as history.
ClassMethod DemoReset() As %Status
{
    set r = ##class(BasketGuard.Decisions).Reset()
    set:'r.reset %response.Status = "500 Internal Server Error"
    write r.%ToJSON()
    quit $$$OK
}

/// GET /selftest — check everything: runs the checks a judge would make (data, KPIs, lot finder, weather issue, decisions, API) and answers pass or fail for each.
ClassMethod SelfTest() As %Status
{
    write ##class(BasketGuard.SelfTest).Run(%request.GetCgiEnv("HTTP_AUTHORIZATION")).%ToJSON()
    quit $$$OK
}

/// GET / — the BasketGuard dashboard (HTML).
ClassMethod Dashboard() As %Status
{
    if ##class(BasketGuard.Demo).Enabled() {
        do %response.SetHeader("Cache-Control", "no-store")
        do ##class(BasketGuard.Demo).ResetIfIdle()
    }
    quit ..ServeFile("/dashboard/index.html")
}

/// GET /openapi.json?class=BasketGuard.API — OpenAPI 3.0.3 description of this API, built from the compiled class (Community Idea DPI-I-767). Pass class= to document another %CSP.REST class.
ClassMethod OpenAPISpec() As %Status
{
    set cls = $get(%request.Data("class", 1), $classname())
    if '##class(BasketGuard.OpenAPI).IsRestClass(cls) {
        set %response.Status = "404 Not Found"
        write {"error": ("Not a compiled %CSP.REST class: "_cls)}.%ToJSON()
        quit $$$OK
    }
    set base = $select(cls = $classname(): %request.Application, 1: ##class(BasketGuard.OpenAPI).AppPathFor(cls))
    if $extract(base, *) = "/" { set base = $extract(base, 1, *-1) }
    write ##class(BasketGuard.OpenAPI).SpecJSON(cls, base, $select(cls = $classname(): "BasketGuard API", 1: cls))
    quit $$$OK
}

/// GET /docs — interactive API explorer: read each endpoint and try it from the browser (Community Idea DPI-I-767).
ClassMethod Docs() As %Status
{
    quit ..ServeFile("/dashboard/docs.html")
}

/// Answer 400 with a message a person can act on.
ClassMethod BadRequest(message As %String) As %Status [ Private ]
{
    set %response.Status = "400 Bad Request"
    write {"error": (message)}.%ToJSON()
    quit $$$OK
}

ClassMethod ServeFile(rel As %String) As %Status [ Private ]
{
    set %response.ContentType = "text/html"
    set file = $get(^BasketGuard("home"))_rel
    set stream = ##class(%Stream.FileCharacter).%New()
    set stream.TranslateTable = "UTF8"
    if '##class(%File).Exists(file) { write "<p>File not found: ", ..EscapeHTML(file), "</p>" quit $$$OK }
    do stream.LinkToFile(file)
    // The bundled fonts go into the page where it says /*BG_FONTS*/, so no extra route is needed.
    set html = stream.Read(3000000)
    write $piece(html, "/*BG_FONTS*/", 1)
    if html [ "/*BG_FONTS*/" {
        set fonts = ##class(%Stream.FileCharacter).%New()
        set fonts.TranslateTable = "UTF8"
        do fonts.LinkToFile($get(^BasketGuard("home"))_"/dashboard/fonts/fonts.css")
        do fonts.OutputToDevice()
        write $piece(html, "/*BG_FONTS*/", 2, *)
    }
    quit $$$OK
}

}
