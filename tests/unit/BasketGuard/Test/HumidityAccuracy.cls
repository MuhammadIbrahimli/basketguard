/// Tiny chronological fixture: one hit, miss, false alarm and correct below.
Class BasketGuard.Test.HumidityAccuracy Extends %UnitTest.TestCase
{

ClassMethod Fixture() As %String [ Language = python ]
{
    import json, sys, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketguard_humidity_accuracy import backtest
    rows = [
        ("Z", "2026-10-01 00:00:00", 0, 10),
        ("Z", "2026-10-01 01:00:00", 10, 20),
        ("Z", "2026-10-01 02:00:00", 20, 30),
        ("Z", "2026-10-04 00:00:00", 30, 40),
        ("Z", "2026-10-04 01:00:00", 20, 25),
        ("Z", "2026-10-05 00:00:00", 10, 35),
        ("Z", "2026-10-05 01:00:00", 35, 55),
        ("Z", "2026-10-06 00:00:00", 5, 10),
    ]
    return json.dumps(backtest([("Z", "Test zone")], list(reversed(rows)), [
        ("Z", 27, "Cookies"), ("Z", 27, "Other stock")
    ], min_train=2))
}

Method TestLast48HoursDoNotLeakIntoFit()
{
    set p = {}.%FromJSON(..Fixture()), z = p.zones.%Get(0), l = z.limits.%Get(0)
    do $$$AssertEquals(z.trainSamples, 4, "48-hour boundary stays in training")
    do $$$AssertEquals(z.testSamples, 4, "only the last 48 hours are evaluated")
    do $$$AssertEquals(z.testStartExclusive, "2026-10-04 00:00:00")
    do $$$AssertEquals(z.maeRH, 8.75)
    do $$$AssertEquals(z.worstMissRH, 15)
    do $$$AssertEquals(z.confidence, "low")
    do $$$AssertEquals(z.limits.%Size(), 1, "the same limit is not counted twice")
    do $$$AssertEquals(l.hits, 1)
    do $$$AssertEquals(l.misses, 1)
    do $$$AssertEquals(l.falseAlarms, 1)
    do $$$AssertEquals(l.correctBelow, 1)
    do $$$AssertEquals(l.correct, 2)
    do $$$AssertEquals(l.accuracyPct, 50)
}

}
