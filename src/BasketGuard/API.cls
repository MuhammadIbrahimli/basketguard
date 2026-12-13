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
  <Route Url="/health" Method="GET" Call="Health"/>
  <Route Url="/lots/next/:item" Method="GET" Call="NextLot"/>
  <Route Url="/suppliers/ontime" Method="GET" Call="SupplierOnTime"/>
  <Route Url="/monday" Method="GET" Call="Monday"/>
  <Route Url="/humidity" Method="GET" Call="Humidity"/>
  <Route Url="/humidity/poll" Method="POST" Call="HumidityPoll"/>
  <Route Url="/zones" Method="GET" Call="ZonePlan"/>
  <Route Url="/kpi/:name" Method="GET" Call="KpiValue"/>
  <Route Url="/revenue" Method="GET" Call="Revenue"/>
  <Route Url="/items" Method="GET" Call="Items"/>
  <Route Url="/asof" Method="GET" Call="GetAsOf"/>
  <Route Url="/asof" Method="PUT" Call="SetAsOf"/>
</Routes>
}

ClassMethod Health() As %Status
{
    write {"status": "ok", "app": "BasketGuard", "asOf": (##class(BasketGuard.Util).AsOf())}.%ToJSON()
    quit $$$OK
}

/// GET /lots/next/{item}?location=LOC-WARE-001&asOf=2026-12-14&windowDays=21
ClassMethod NextLot(item As %String) As %Status
{
    set r = ##class(BasketGuard.Lots).NextLot(item, $get(%request.Data("location", 1)), $get(%request.Data("asOf", 1)), $get(%request.Data("windowDays", 1)))
    if r.%IsDefined("error") {
        set %response.Status = "400 Bad Request"
    } elseif ('r.summary.shippableLots) && ('r.skipped.%Size()) {
        set %response.Status = "404 Not Found", r.message = "No stock of "_item_" in the warehouse."
    }
    write r.%ToJSON()
    quit $$$OK
}

/// GET /zones[?outdoorPeak=95] — zone-by-zone humidity plan from BasketGuard's own dataset
ClassMethod ZonePlan() As %Status
{
    write ##class(BasketGuard.Zones).PlanJSON($get(%request.Data("outdoorPeak", 1)))
    quit $$$OK
}

ClassMethod SupplierOnTime() As %Status
{
    write ##class(BasketGuard.Monday).SupplierScorecard().%ToJSON()
    quit $$$OK
}

ClassMethod Monday() As %Status
{
    write ##class(BasketGuard.Monday).Brief().%ToJSON()
    quit $$$OK
}

ClassMethod Humidity() As %Status
{
    write ##class(BasketGuard.Weather.Monitor).Status().%ToJSON()
    quit $$$OK
}

/// POST /humidity/poll  — fetch now (body may be {"source":"file"} to use the bundled sample feed)
ClassMethod HumidityPoll() As %Status
{
    set body = {}
    try { set:$isobject(%request.Content) body = {}.%FromJSON(%request.Content) } catch { }
    set source = $get(%request.Data("source", 1), body.source)
    set r = ##class(BasketGuard.Weather.Monitor).Poll(source)
    write r.%ToJSON()
    quit $$$OK
}

/// GET /kpi/{name}[?expandDimension=x] — SCO Business KPI value, read through SCO's own KPI API
/// so the dashboard needs only one login.
ClassMethod KpiValue(name As %String) As %Status
{
    if $extract(name, 1, 3) '= "BG_" { set %response.Status = "404 Not Found" write {"error": "unknown KPI"}.%ToJSON() quit $$$OK }
    // Pass the call through to SCO's own KPI REST API with the caller's credentials.
    set req = ##class(%Net.HttpRequest).%New()
    set req.Server = $get(^BasketGuard("gateway"), "webgateway"), req.Port = $get(^BasketGuard("gatewayPort"), 80), req.Timeout = 30
    do req.SetHeader("Authorization", %request.GetCgiEnv("HTTP_AUTHORIZATION"))
    set expand = $get(%request.Data("expandDimension", 1))
    set url = "/api/"_$namespace_"/scbi/v1/kpi/values/"_name_$select(expand '= "": "?expandDimension="_$zconvert(expand, "O", "URL"), 1: "")
    set sc = req.Get(url)
    if $$$ISERR(sc) { set %response.Status = "502 Bad Gateway" write {"error": ($system.Status.GetErrorText(sc))}.%ToJSON() quit $$$OK }
    set %response.Status = req.HttpResponse.StatusCode
    do req.HttpResponse.Data.OutputToDevice()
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

ClassMethod GetAsOf() As %Status
{
    write {"asOf": (##class(BasketGuard.Util).AsOf())}.%ToJSON()
    quit $$$OK
}

/// PUT /asof {"asOf":"2026-12-21"} or {"asOf":"today"}; rebuilds the date-based cubes.
ClassMethod SetAsOf() As %Status
{
    set body = {}.%FromJSON(%request.Content)
    set ^BasketGuard("asOf") = body.asOf
    do ##class(BasketGuard.Installer).BuildCubes()
    write {"asOf": (##class(BasketGuard.Util).AsOf())}.%ToJSON()
    quit $$$OK
}

ClassMethod Dashboard() As %Status
{
    set %response.ContentType = "text/html"
    set file = $get(^BasketGuard("home"))_"/dashboard/index.html"
    set stream = ##class(%Stream.FileCharacter).%New()
    set stream.TranslateTable = "UTF8"
    if '##class(%File).Exists(file) { write "<p>Dashboard file not found: ", ..EscapeHTML(file), "</p>" quit $$$OK }
    do stream.LinkToFile(file)
    do stream.OutputToDevice()
    quit $$$OK
}

}
