/// Unit tests for the date and status rules every other part of BasketGuard builds on.
/// Run them with scripts/unit_tests.sh, or with IPM: zpm "basketguard test".
Class BasketGuard.Test.Util Extends %UnitTest.TestCase
{

Property SavedAsOf As %String;

Method OnBeforeAllTests() As %Status
{
    set ..SavedAsOf = $get(^BasketGuard("asOf"))
    set ^BasketGuard("asOf") = "2026-12-14"
    quit $$$OK
}

Method OnAfterAllTests() As %Status
{
    if ..SavedAsOf = "" { kill ^BasketGuard("asOf") } else { set ^BasketGuard("asOf") = ..SavedAsOf }
    quit $$$OK
}

Method TestIsDate()
{
    do $$$AssertTrue(##class(BasketGuard.Util).IsDate("2026-12-14"), "a plain date is a date")
    do $$$AssertTrue(##class(BasketGuard.Util).IsDate("2026-12-14 08:00:00"), "a date with a time is a date")
    do $$$AssertNotTrue(##class(BasketGuard.Util).IsDate("2026-02-30"), "February 30 is refused")
    do $$$AssertNotTrue(##class(BasketGuard.Util).IsDate("2026-13-01"), "month 13 is refused")
    do $$$AssertNotTrue(##class(BasketGuard.Util).IsDate("2026-12-14 24:00:00"), "hour 24 is refused")
    do $$$AssertNotTrue(##class(BasketGuard.Util).IsDate("banana"), "text is refused")
    do $$$AssertNotTrue(##class(BasketGuard.Util).IsDate("today"), "'today' is refused unless allowed")
    do $$$AssertTrue(##class(BasketGuard.Util).IsDate("Today", 1), "'today' is accepted when allowed, in any case")
}

Method TestAsOf()
{
    do $$$AssertEquals(##class(BasketGuard.Util).AsOf(), "2026-12-14 08:00:00", "a stored date means 08:00 that day")
    set ^BasketGuard("asOf") = "not a date"
    do $$$AssertEquals(##class(BasketGuard.Util).AsOf(), ##class(BasketGuard.Util).#DEFAULTASOF, "a broken stored value falls back to the contest Monday")
    set ^BasketGuard("asOf") = "2026-12-14"
}

Method TestDaysBetween()
{
    do $$$AssertEquals(##class(BasketGuard.Util).DaysBetween("2026-12-14 00:00:00", "2026-12-15 12:00:00"), 1.5)
    do $$$AssertEquals(##class(BasketGuard.Util).DaysBetween("2026-12-15 12:00:00", "2026-12-14 00:00:00"), -1.5)
    do $$$AssertEquals(##class(BasketGuard.Util).DaysBetween("2026-12-31 00:00:00", "2027-01-01 00:00:00"), 1, "across the new year")
    do $$$AssertEquals(##class(BasketGuard.Util).DaysBetween("", "2026-12-14 00:00:00"), "", "empty input gives empty")
    do $$$AssertEquals(##class(BasketGuard.Util).DaysBetween("garbage", "2026-12-14 00:00:00"), "", "bad input gives empty, no error")
}

Method TestDeliveryStatus()
{
    do $$$AssertEquals(##class(BasketGuard.Util).DeliveryStatus("", "2026-12-10 08:00:00"), "InTransit")
    do $$$AssertEquals(##class(BasketGuard.Util).DeliveryStatus("2026-12-10 23:59:00", "2026-12-10 08:00:00"), "OnTime", "later the same day is still on time")
    do $$$AssertEquals(##class(BasketGuard.Util).DeliveryStatus("2026-12-11 00:01:00", "2026-12-10 08:00:00"), "Late")
    do $$$AssertEquals(##class(BasketGuard.Util).DeliveryStatus("2026-12-09 08:00:00", "2026-12-10 08:00:00"), "OnTime", "early is on time")
    do $$$AssertEquals(##class(BasketGuard.Util).DeliveryStatus("2026-12-10 08:00:00", ""), "NoPromise")
}

Method TestDaysLate()
{
    do $$$AssertEquals(##class(BasketGuard.Util).DaysLate("2026-12-12 08:00:00", "2026-12-10 08:00:00"), 2)
    do $$$AssertEquals(##class(BasketGuard.Util).DaysLate("2026-12-10 20:00:00", "2026-12-10 08:00:00"), 1, "part of a day late counts as a day")
    do $$$AssertEquals(##class(BasketGuard.Util).DaysLate("2026-12-09 08:00:00", "2026-12-10 08:00:00"), 0, "early is never negative")
    do $$$AssertEquals(##class(BasketGuard.Util).DaysLate("", "2026-12-10 08:00:00"), 0, "not delivered yet")
}

/// The 21-day ship window: the rule Task 2 is about.
Method TestFreshnessWindow()
{
    do $$$AssertEquals(##class(BasketGuard.Util).Freshness("2026-12-14 08:00:00"), "Expired", "expiring right now is expired")
    do $$$AssertEquals(##class(BasketGuard.Util).Freshness("2026-12-01 00:00:00"), "Expired")
    do $$$AssertEquals(##class(BasketGuard.Util).Freshness("2027-01-03 23:59:00"), "TooSoonToShip", "20 calendar days left cannot ship")
    do $$$AssertEquals(##class(BasketGuard.Util).Freshness("2027-01-04 00:00:00"), "Good", "21 calendar days can ship, whatever the hour")
    do $$$AssertEquals(##class(BasketGuard.Util).Freshness("2026-12-14 23:00:00"), "Expired", "expiring later on the as-of day is expired, as the lot API says")
    do $$$AssertEquals(##class(BasketGuard.Util).Freshness(""), "NoExpiry")
    do $$$AssertTrue(##class(BasketGuard.Util).IsShippable("2027-06-01 00:00:00"))
    do $$$AssertTrue(##class(BasketGuard.Util).IsShippable(""), "no expiry date can ship")
    do $$$AssertNotTrue(##class(BasketGuard.Util).IsShippable("2026-12-20 00:00:00"))
}

Method TestOrderStatus()
{
    do $$$AssertEquals(##class(BasketGuard.Util).OrderStatus("CLOSED", "2026-12-01", ""), "Shipped")
    do $$$AssertEquals(##class(BasketGuard.Util).OrderStatus("fullship", "2026-12-01", ""), "Shipped", "status in any case")
    do $$$AssertEquals(##class(BasketGuard.Util).OrderStatus("OPEN", "2026-12-13 10:00:00", ""), "LateToShip")
    do $$$AssertEquals(##class(BasketGuard.Util).OrderStatus("OPEN", "2026-12-14 23:00:00", ""), "DueThisWeek", "due today is not late yet")
    do $$$AssertEquals(##class(BasketGuard.Util).OrderStatus("OPEN", "2026-12-21 00:00:00", ""), "DueThisWeek", "seven days out is this week")
    do $$$AssertEquals(##class(BasketGuard.Util).OrderStatus("OPEN", "2026-12-22 00:00:00", ""), "OnTrack")
    do $$$AssertEquals(##class(BasketGuard.Util).OrderStatus("OPEN", "", "2026-12-13 00:00:00"), "LateToShip", "falls back to the requested date")
    do $$$AssertEquals(##class(BasketGuard.Util).OrderStatus("OPEN", "", ""), "OnTrack", "no dates at all")
}

}
