/// Task 2: the next lot to pick for an item.
/// The warehouse packs the oldest good stock first, but a lot that is expired or
/// expires within the ship window (21 days) cannot go to stores.
Class BasketGuard.Lots
{

/// The contest snapshot day, Friday 2026-12-11. Kept for reference: the API's default "today"
/// is the app's own as-of date (the same Monday the dashboard and the plan use).
Parameter TASKDATE = "2026-12-11";

/// Returns the in-stock lot of <var>item</var> that expires next and can still ship.
/// <var>asOf</var> defaults to the app's as-of date (GET /asof); <var>windowDays</var> to 21. Days count whole calendar
/// days: a lot that expires on the as-of day or earlier is expired, and a lot with fewer than
/// <var>windowDays</var> days left expires inside the ship window and cannot go to stores.
/// A current BasketGuard pull or local-sale decision also makes the lot ineligible, regardless of the plan date.
ClassMethod NextLot(item As %String, location As %String = "", asOf As %String = "", windowDays As %Integer = "") As %DynamicObject
{
    if asOf = "" set asOf = ##class(BasketGuard.Util).AsOf()
    set asOf = $extract(asOf, 1, 10), today = $zdateh(asOf, 3)
    if windowDays = "" set windowDays = ##class(BasketGuard.Util).#SHIPWINDOWDAYS
    set result = {"item": (item), "itemName": (##class(BasketGuard.Util).ProductName(item)), "asOf": (asOf), "shipWindowDays": (windowDays),
                  "shipRule": ("Whole calendar days from the as-of date to the expiry date. A lot with "_windowDays_" or more days left can ship (exactly "_windowDays_" ships); fewer than "_windowDays_" cannot, and 0 days means it expires today. lastShipDate is the last day a lot still has "_windowDays_" days left.")}
    set result.lotIs = "The contest dataset has no lot numbers: each stock row (productInventory.csv id) is one lot, so lot is that id. pickZones is per item, because SCO keeps one location per site."
    set skipped = [], shippable = [], next = "", expired = 0, tooSoon = 0, disposed = 0, usableUnits = 0, usableLots = 0
    set sql = "SELECT uid, lotNumber, siteLocationId, quantity, quantityUom, expirationDate, status FROM SC_Data.ProductInventory"
            _" WHERE productId = ? AND quantity > 0"_$select(location '= "": " AND siteLocationId = ?", 1: "")
            _" ORDER BY CASE WHEN expirationDate IS NULL THEN 1 ELSE 0 END, expirationDate, uid"
    set rs = $select(location '= "": ##class(%SQL.Statement).%ExecDirect(, sql, item, location), 1: ##class(%SQL.Statement).%ExecDirect(, sql, item))
    if rs.%SQLCODE < 0 quit {"error": (rs.%Message)}
    while rs.%Next() {
        set exp = rs.expirationDate
        set days = $select(exp = "": "", 1: $zdateh($extract(exp, 1, 10), 3) - today)
        set lot = {"lot": (rs.lotNumber), "inventoryId": (rs.uid), "location": (rs.siteLocationId),
                   "quantity": (+rs.quantity), "uom": (rs.quantityUom), "expirationDate": (exp),
                   "daysToExpiry": (days)}
        // The last calendar day the lot may still leave for a store: it then has exactly windowDays days left.
        if (exp '= "") && (days >= windowDays) set lot.lastShipDate = $zdate($zdateh($extract(exp, 1, 10), 3) - windowDays, 3)
        if (rs.status = "BG-Pulled") || (rs.status = "BG-LocalSale") {
            set disposed = disposed + 1
            set lot.reason = $select(rs.status = "BG-Pulled": "Already pulled from the store pick face", 1: "Already assigned to local sales, not to stores")
            do skipped.%Push(lot)
        } elseif (exp '= "") && (days <= 0) {
            set expired = expired + 1, lot.reason = $select(days = 0: "expires today ("_$extract(exp, 12, 16)_"), so it cannot ship", 1: "expired")
            do skipped.%Push(lot)
        } elseif (exp '= "") && (days < windowDays) {
            set tooSoon = tooSoon + 1, lot.reason = "expires within "_windowDays_" days"
            do skipped.%Push(lot)
        } else {
            set usableLots = usableLots + 1, usableUnits = usableUnits + rs.quantity
            do shippable.%Push(lot)
            if next = "" set next = lot
        }
    }
    set result.nextLot = $select(next = "": "", 1: next)
    do:next="" result.%Set("nextLot", "", "null")
    do result.%Set("found", (next '= ""), "boolean")
    set result.skipped = skipped
    // Every lot that can ship, first to expire first; nextLot is the first of them.
    set result.shippable = shippable
    set result.pickZones = ..Zones(item)
    set result.summary = {"expiredLots": (expired), "tooSoonLots": (tooSoon), "disposedLots": (disposed), "shippableLots": (usableLots), "shippableUnits": (usableUnits)}
    if next = "" {
        set result.message = "No shippable lot of "_item_". "_$select(disposed: "Some lots were pulled or assigned to local sales; those cannot return to store picking just by changing the date.", 1: "Every lot in stock is expired or expires within "_windowDays_" days.")
    } else {
        set where = ""
        for i = 0:1:result.pickZones.%Size() - 1 { set z = result.pickZones.%Get(i), where = where_$select(where = "": "", 1: ", ")_z.name_" ("_z.sharePct_"%)" }
        set result.message = "Pick lot "_next.lot_" ("_next.quantity_" "_next.uom_", expires "_$extract(next.expirationDate, 1, 10)_", ships until "_next.lastShipDate_")."_$select(where = "": "", 1: " The item is stored in "_where_".")
    }
    quit result
}

/// Where the item sits in the warehouse, from the SCO custom objects BGZoneSlot and BGZone
/// (sample slotting data, data/own/zoneSlotting.csv). SCO's inventory has one location per site,
/// so the zone share is per item, not per lot.
ClassMethod Zones(item As %String) As %DynamicArray
{
    set out = []
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT s.zoneId, z.name, s.shareOfStockPpm FROM SC_Data.BGZoneSlot s LEFT JOIN SC_Data.BGZone z ON z.uid = s.zoneId WHERE s.productId = ? ORDER BY s.shareOfStockPpm DESC", item)
    if rs.%SQLCODE < 0 quit out
    while rs.%Next() {
        do out.%Push({"zoneId": (rs.zoneId), "name": ($select(rs.name = "": rs.zoneId, 1: rs.name)), "sharePct": (+$fnumber(rs.shareOfStockPpm / 10000, "", 0))})
    }
    quit out
}

}
