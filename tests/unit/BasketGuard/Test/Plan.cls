/// Unit tests for the zone plan and the priced decision options (Tasks 3 and 4).
Class BasketGuard.Test.Plan Extends %UnitTest.TestCase
{

/// Every zone model is learned from enough readings and fits; every move goes from a zone above
/// the item's limit to one below it; no zone receives more than its free capacity.
Method TestZonePlanIsPhysicallyPossible()
{
    set p = ##class(BasketGuard.Zones).Plan(95)
    do $$$AssertTrue(p.zones.%Size() >= 4, p.zones.%Size()_" zones with a learned model")
    set it = p.zones.%GetIterator(), zone = "", bad = ""
    while it.%GetNext(, .z) {
        set zone(z.zoneId) = z.freeCapacityUnits
        if (z.r2 < 0) || (z.r2 > 1) || (z.readings < 24) set bad = bad_" "_z.zoneId_":model"
    }
    set it = p.moves.%GetIterator(), into = ""
    while it.%GetNext(, .m) {
        if m.fromPeakRH '> m.limitRH set bad = bad_" "_m.productId_":not-at-risk"
        if m.toPeakRH '< m.limitRH set bad = bad_" "_m.productId_":target-too-damp"
        if m.unitsToMove > m.units set bad = bad_" "_m.productId_":too-many"
        set into(m.toZone) = $get(into(m.toZone)) + m.unitsToMove
    }
    set z = ""
    for { set z = $order(into(z)) quit:z=""  if into(z) > $get(zone(z)) set bad = bad_" "_z_":over-capacity" }
    do $$$AssertEquals(bad, "", "every move is possible")
    do $$$AssertTrue(p.moves.%Size() > 0, "a 95% outside peak puts stock at risk")
}

Method TestDryWeatherMovesNothing()
{
    set p = ##class(BasketGuard.Zones).Plan(20)
    do $$$AssertEquals(p.moves.%Size(), 0, "at 20% outside nothing is above its limit")
    do $$$AssertEquals(+p.valueAtRisk, 0)
}

/// Every problem gets two or three options, exactly one is recommended, and the recommended
/// one never leaves more dollars at risk than doing nothing.
Method TestDecisionOptionsArePriced()
{
    set c = ##class(BasketGuard.Decisions).Cases()
    do $$$AssertTrue(c.cases.%Size() > 0, c.cases.%Size()_" open problems")
    set it = c.cases.%GetIterator(), bad = ""
    while it.%GetNext(, .k) {
        set n = k.options.%Size(), rec = 0, recCost = "", maxCost = 0
        if (n < 2) || (n > 3) set bad = bad_" "_k.kind_":"_n_"-options"
        set o = k.options.%GetIterator()
        while o.%GetNext(, .opt) {
            if opt.costImpact < 0 set bad = bad_" "_k.kind_":negative"
            set:opt.costImpact>maxCost maxCost = opt.costImpact
            if opt.recommended set rec = rec + 1, recCost = opt.costImpact
        }
        if rec '= 1 set bad = bad_" "_k.kind_":"_rec_"-recommended"
        if recCost > maxCost set bad = bad_" "_k.kind_":recommended-costs-more"
    }
    do $$$AssertEquals(bad, "", "every problem has priced options and one recommendation")
    do $$$AssertTrue(c.costOfDoingNothing > 0, "doing nothing has a price: $"_c.costOfDoingNothing)
}

}
