/// Shared helpers for BasketGuard.
/// "As of" date: the contest snapshot is Friday 2026-12-11, so by default BasketGuard
/// looks at the warehouse as Sam would on Monday morning, 2026-12-14.
/// Change it with: set ^BasketGuard("asOf")="2026-12-21"   (or "today")
Class BasketGuard.Util
{

Parameter DEFAULTASOF = "2026-12-14 08:00:00";

/// Minimum days a lot must still have before expiry to be shippable (3 weeks).
Parameter SHIPWINDOWDAYS = 21;

/// A KPI value from SCO's own KPI class, the same code GET /api/SC/scbi/v1/kpi/values/{name}
/// runs, called in-process so no second login or HTTP round trip is needed.
/// Returns the JSON answer and sets httpStatus (200, 404, ...).
ClassMethod KpiValue(name As %String, expandDimension As %String = "", Output httpStatus As %String) As %DynamicObject
{
    new %response, %request
    set %response = ##class(%CSP.Response).%New(), %request = ##class(%CSP.Request).%New()
    set:expandDimension'="" %request.Data("expandDimension", 1) = expandDimension
    // SCO 1.7.3's GetKpiValue writes a dump of %request to the current device: send that to
    // /dev/null so it does not end up in our JSON answer.
    set io = $io, null = "/dev/null"
    try {
        open null:"WS":2
        use null
        set r = ##class(SC.Core.API.KPI.KpiApiImpl).GetKpiValue(name)
        use io close null
        if '$isobject(r) set r = $select($extract(r) = "{": {}.%FromJSON(r), 1: {"error": (r)})
        set httpStatus = $select(%response.Status '= "": %response.Status, 1: "200 OK")
    } catch ex {
        use io close null
        set r = {"error": (ex.DisplayString())}, httpStatus = "500 Internal Server Error"
    }
    quit r
}

/// The "as of" moment as an ODBC timestamp.
ClassMethod AsOf() As %String
{
    set v = $get(^BasketGuard("asOf"), ..#DEFAULTASOF)
    // a value that is not a date (set by hand) must not break the plan
    set:'..IsDate(v, 1) v = ..#DEFAULTASOF
    if $zconvert(v, "L") = "today" quit $zdatetime($horolog, 3)
    if $length(v) = 10 set v = v_" 08:00:00"
    quit v
}

/// 1 when v is a real calendar date "YYYY-MM-DD", optionally followed by " HH:MM:SS";
/// with allowToday, the word "today" is accepted too.
ClassMethod IsDate(v As %String, allowToday As %Boolean = 0) As %Boolean
{
    if allowToday && ($zconvert(v, "L") = "today") quit 1
    if '$match(v, "\d{4}-\d{2}-\d{2}( ([01]\d|2[0-3]):[0-5]\d:[0-5]\d)?") quit 0
    quit $zdateh($extract(v, 1, 10), 3, , , , , , , "") '= ""
}

/// Fractional days from timestamp a to timestamp b (b - a). Empty input gives "".
ClassMethod DaysBetween(a As %String, b As %String) As %Numeric
{
    if (a = "") || (b = "") quit ""
    set r = ""
    try {
        set ha = $zdatetimeh(a, 3), hb = $zdatetimeh(b, 3)
        set r = ($piece(hb, ",", 1) - $piece(ha, ",", 1)) + (($piece(hb, ",", 2) - $piece(ha, ",", 2)) / 86400)
    } catch { set r = "" }
    quit r
}

/// Delivery status of a supply shipment against the supplier's committed arrival time.
/// A shipment is on time when it arrived no later than the end of the committed day.
ClassMethod DeliveryStatus(actual As %String, committed As %String) As %String
{
    if actual = "" quit "InTransit"
    if committed = "" quit "NoPromise"
    quit $select($extract(actual, 1, 10) ] $extract(committed, 1, 10): "Late", 1: "OnTime")
}

/// Shipment status for the Power BI report: like DeliveryStatus, but a shipment that has not
/// arrived and is past its committed day (as of the as-of date) is "Overdue".
ClassMethod ShipmentStatus(actual As %String, committed As %String) As %String [ SqlName = ShipmentStatus, SqlProc ]
{
    set s = ..DeliveryStatus(actual, committed)
    if (s = "InTransit") && (committed '= "") && ($extract(..AsOf(), 1, 10) ] $extract(committed, 1, 10)) quit "Overdue"
    quit s
}

/// Whole days late for the Power BI report: for a delivered shipment as DaysLate, for an
/// overdue one the days from the committed time to the as-of date.
ClassMethod ShipmentDaysLate(actual As %String, committed As %String) As %Integer [ SqlName = ShipmentDaysLate, SqlProc ]
{
    if actual '= "" quit ..DaysLate(actual, committed)
    if ..ShipmentStatus(actual, committed) '= "Overdue" quit 0
    quit ..DaysLate(..AsOf(), committed)
}

/// Whole days late (0 when on time or not delivered).
ClassMethod DaysLate(actual As %String, committed As %String) As %Integer
{
    if (actual = "") || (committed = "") quit 0
    set d = ..DaysBetween(committed, actual)
    quit $select(d > 0: $normalize(d + .4999, 0), 1: 0)
}

/// Value of the baskets on a store order that have not shipped yet.
ClassMethod OpenValue(orderId As %String, status As %String = "") As %Numeric [ SqlName = OpenValue, SqlProc ]
{
    set s = $zconvert(status, "U")
    if (s = "CLOSED") || (s = "FULLSHIP") quit 0
    set total = 0
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT l.quantity, l.value, (SELECT SUM(quantityShipped) FROM SC_Data.SalesShipmentLine sl WHERE sl.salesOrderLineId = l.uid) shipped FROM SC_Data.SalesOrderLine l WHERE l.salesOrderId = ?", orderId)
    while rs.%Next() {
        set left = rs.quantity - rs.shipped
        set:(left > 0)&&(rs.quantity > 0) total = total + (rs.value / rs.quantity * left)
    }
    quit total
}

ClassMethod SupplierName(id As %String) As %String
{
    quit:id="" "Unknown"
    &sql(SELECT name INTO :name FROM SC_Data.Supplier WHERE uid = :id)
    quit $select(SQLCODE = 0: name, 1: id)
}

ClassMethod ProductName(id As %String) As %String
{
    quit:id="" "Unknown"
    &sql(SELECT name INTO :name FROM SC_Data.Product WHERE uid = :id)
    quit $select(SQLCODE = 0: name, 1: id)
}

/// Freshness bucket of a lot as of AsOf(): Expired, TooSoonToShip (< 21 days), Good, NoExpiry.
/// Whole calendar days, the same rule as the lot API, the plan and the zone plan.
ClassMethod Freshness(expiration As %String) As %String
{
    if expiration = "" quit "NoExpiry"
    set d = ..DaysBetween($extract(..AsOf(), 1, 10)_" 00:00:00", $extract(expiration, 1, 10)_" 00:00:00")
    quit $select(d <= 0: "Expired", d < ..#SHIPWINDOWDAYS: "TooSoonToShip", 1: "Good")
}

/// 1 when the lot can still ship, else 0.
ClassMethod IsShippable(expiration As %String) As %Integer
{
    set f = ..Freshness(expiration)
    quit (f = "Good") || (f = "NoExpiry")
}

/// Service status of a sales order as of AsOf():
/// Shipped, LateToShip (open past its committed ship date), DueThisWeek, OnTrack.
ClassMethod OrderStatus(status As %String, committedShip As %String, requestedShip As %String, orderId As %String = "") As %String [ SqlName = OrderStatus, SqlProc ]
{
    set s = $zconvert(status, "U")
    if (s = "CLOSED") || (s = "FULLSHIP") quit "Shipped"
    if (orderId '= "") && (..OpenValue(orderId, status) <= 0) quit "Shipped"
    set due = $select(committedShip '= "": committedShip, 1: requestedShip)
    if due = "" quit "OnTrack"
    // compare whole days: an order due today is not late yet
    set d = ..DaysBetween($extract(..AsOf(), 1, 10)_" 00:00:00", $extract(due, 1, 10)_" 00:00:00")
    quit $select(d < 0: "LateToShip", d <= 7: "DueThisWeek", 1: "OnTrack")
}

}
