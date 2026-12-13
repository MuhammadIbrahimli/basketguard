/// Task 2: the next lot to pick for an item.
/// The warehouse packs the oldest good stock first, but a lot that is expired or
/// expires within the ship window (21 days) cannot go to stores.
Class BasketGuard.Lots
{

/// Returns the in-stock lot of <var>item</var> that expires next and can still ship.
/// <var>asOf</var> defaults to BasketGuard.Util.AsOf(); <var>windowDays</var> to 21.
ClassMethod NextLot(item As %String, location As %String = "", asOf As %String = "", windowDays As %Integer = "") As %DynamicObject
{
    if asOf = "" set asOf = ##class(BasketGuard.Util).AsOf()
    if $length(asOf) = 10 set asOf = asOf_" 00:00:00"
    if windowDays = "" set windowDays = ##class(BasketGuard.Util).#SHIPWINDOWDAYS
    set result = {"item": (item), "itemName": (##class(BasketGuard.Util).ProductName(item)), "asOf": (asOf), "shipWindowDays": (windowDays)}
    set skipped = [], next = "", expired = 0, tooSoon = 0, usableUnits = 0, usableLots = 0
    set sql = "SELECT uid, lotNumber, siteLocationId, quantity, quantityUom, expirationDate FROM SC_Data.ProductInventory"
            _" WHERE productId = ? AND quantity > 0"_$select(location '= "": " AND siteLocationId = ?", 1: "")
            _" ORDER BY CASE WHEN expirationDate IS NULL THEN 1 ELSE 0 END, expirationDate, uid"
    set rs = $select(location '= "": ##class(%SQL.Statement).%ExecDirect(, sql, item, location), 1: ##class(%SQL.Statement).%ExecDirect(, sql, item))
    if rs.%SQLCODE < 0 quit {"error": (rs.%Message)}
    while rs.%Next() {
        set exp = rs.expirationDate
        set days = $select(exp = "": "", 1: ##class(BasketGuard.Util).DaysBetween(asOf, exp))
        set lot = {"lot": (rs.lotNumber), "inventoryId": (rs.uid), "location": (rs.siteLocationId),
                   "quantity": (+rs.quantity), "uom": (rs.quantityUom), "expirationDate": (exp),
                   "daysToExpiry": ($select(days = "": "", 1: $normalize(days, 1)))}
        if (exp '= "") && (days <= 0) {
            set expired = expired + 1, lot.reason = "expired"
            do skipped.%Push(lot)
        } elseif (exp '= "") && (days < windowDays) {
            set tooSoon = tooSoon + 1, lot.reason = "expires within "_windowDays_" days"
            do skipped.%Push(lot)
        } else {
            set usableLots = usableLots + 1, usableUnits = usableUnits + rs.quantity
            if next = "" set next = lot
        }
    }
    set result.nextLot = $select(next = "": "", 1: next)
    do:next="" result.%Set("nextLot", "", "null")
    do result.%Set("found", (next '= ""), "boolean")
    set result.skipped = skipped
    set result.summary = {"expiredLots": (expired), "tooSoonLots": (tooSoon), "shippableLots": (usableLots), "shippableUnits": (usableUnits)}
    if next = "" {
        set result.message = "No shippable lot of "_item_". Every lot in stock is expired or expires within "_windowDays_" days."
    } else {
        set result.message = "Pick lot "_next.lot_" ("_next.quantity_" "_next.uom_", expires "_$extract(next.expirationDate, 1, 10)_")."
    }
    quit result
}

}
