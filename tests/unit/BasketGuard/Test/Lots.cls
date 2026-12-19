/// Unit tests for Task 2, the next-lot rule, against the contest data in SC_Data.ProductInventory.
Class BasketGuard.Test.Lots Extends %UnitTest.TestCase
{

Parameter ASOF = "2026-12-14 08:00:00";

/// For every item in stock: the chosen lot can ship, every skipped lot says why and expires
/// before the chosen one, and the counts add up.
Method TestEveryItemFollowsTheWindow()
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT DISTINCT %EXACT(productId) item FROM SC_Data.ProductInventory WHERE quantity > 0")
    set items = 0, found = 0, bad = ""
    while rs.%Next() {
        set items = items + 1
        set r = ##class(BasketGuard.Lots).NextLot(rs.item, "", ..#ASOF)
        set next = r.nextLot
        if r.found {
            set found = found + 1
            if (next.daysToExpiry '= "") && (next.daysToExpiry < r.shipWindowDays) set bad = bad_" "_rs.item_":inside-window"
        }
        set it = r.skipped.%GetIterator()
        while it.%GetNext(, .s) {
            if s.reason = "" set bad = bad_" "_rs.item_":no-reason"
            if r.found && (s.expirationDate ]] next.expirationDate) set bad = bad_" "_rs.item_":order"
        }
        if r.summary.expiredLots + r.summary.tooSoonLots '= r.skipped.%Size() set bad = bad_" "_rs.item_":counts"
    }
    do $$$AssertTrue(items >= 10, "the contest data has stock for "_items_" items")
    do $$$AssertTrue(found > 0, found_" items have a lot to pick")
    do $$$AssertEquals(bad, "", "no item breaks the rule")
}

Method TestWindowIsAParameter()
{
    set r21 = ##class(BasketGuard.Lots).NextLot("PART003", "", ..#ASOF)
    set r0 = ##class(BasketGuard.Lots).NextLot("PART003", "", ..#ASOF, 0)
    do $$$AssertEquals(r0.summary.tooSoonLots, 0, "with no window only expired lots are skipped")
    do $$$AssertEquals(r0.summary.expiredLots, r21.summary.expiredLots, "the expired lots do not depend on the window")
    do $$$AssertTrue(r0.summary.shippableUnits >= r21.summary.shippableUnits, "a shorter window never leaves less to ship")
}

Method TestFarFutureSkipsEverything()
{
    set r = ##class(BasketGuard.Lots).NextLot("PART003", "", "2099-01-01 00:00:00")
    do $$$AssertNotTrue(r.found, "in 2099 every lot has expired")
    do $$$AssertEquals(r.summary.shippableLots, 0)
    do $$$AssertTrue(r.message [ "No shippable lot", r.message)
}

Method TestUnknownItem()
{
    set r = ##class(BasketGuard.Lots).NextLot("NO-SUCH-ITEM", "", ..#ASOF)
    do $$$AssertNotTrue(r.found)
    do $$$AssertEquals(r.skipped.%Size(), 0)
}

/// Task 2 is set on the contest day: the default "today" is 2026-12-11 and days are whole days.
Method TestContestDayAndWholeDays()
{
    set r = ##class(BasketGuard.Lots).NextLot("PART003")
    do $$$AssertEquals(r.asOf, $extract(##class(BasketGuard.Util).AsOf(), 1, 10), "the API counts from the app's as-of date by default")
    set whole = 1, it = r.skipped.%GetIterator()
    while it.%GetNext(, .s) { if (s.daysToExpiry '= "") && (s.daysToExpiry '= (s.daysToExpiry \ 1)) set whole = 0 }
    if $isobject(r.nextLot) && (r.nextLot.daysToExpiry '= "") && (r.nextLot.daysToExpiry '= (r.nextLot.daysToExpiry \ 1)) set whole = 0
    do $$$AssertTrue(whole, "days to expiry are whole calendar days")
    set r = ##class(BasketGuard.Lots).NextLot("PART003", "", "2026-12-14 08:00:00")
    do $$$AssertEquals(r.asOf, "2026-12-14", "a passed date is used as the day")
}

}
