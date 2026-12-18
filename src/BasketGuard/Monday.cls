/// The Monday-morning brief: what Sam should do first this week.
/// Links late suppliers and unshippable stock through the basket bill of materials
/// to the store orders (and revenue) they put at risk.
Class BasketGuard.Monday
{

/// Horizon for "this week and next" demand.
Parameter HORIZONDAYS = 14;

ClassMethod Brief() As %DynamicObject
{
    quit {}.%FromJSON(..BriefJSON(##class(BasketGuard.Util).AsOf(), ..#HORIZONDAYS, ##class(BasketGuard.Util).#SHIPWINDOWDAYS))
}

ClassMethod SupplierScorecard() As %DynamicObject
{
    quit {}.%FromJSON(..ScorecardJSON(##class(BasketGuard.Util).AsOf()))
}

ClassMethod ScorecardJSON(asOf As %String) As %String [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_logic as bl
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    return json.dumps(bl.scorecard(q, asOf), default=str)
}

ClassMethod BriefJSON(asOf As %String, horizonDays As %Integer, windowDays As %Integer) As %String [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_logic as bl
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    return json.dumps(bl.brief(q, asOf, int(horizonDays), int(windowDays)), default=str)
}

/// What-if for a short part: if <var>units</var> more arrive on <var>arrives</var>, which waiting store orders ship on time.
ClassMethod WhatIfJSON(asOf As %String, part As %String, units As %Numeric, arrives As %String, horizonDays As %Integer, windowDays As %Integer) As %String [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_logic as bl
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    return json.dumps(bl.whatif(q, asOf, part, float(units), arrives, int(horizonDays), int(windowDays)), default=str)
}

/// Christmas Eve countdown for the store orders that asked for delivery by Dec 24.
ClassMethod ChristmasJSON(asOf As %String, windowDays As %Integer) As %String [ Language = python ]
{
    import sys, json, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    import basketguard_logic as bl
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    return json.dumps(bl.christmas(q, asOf, int(windowDays)), default=str)
}

}
