/// Read-only, bounded comparison with published disposable native SCO runs.
Class BasketGuard.NativeSam
{
ClassMethod ProbeJSON() As %String [ Language = python ]
{
    import sys, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketguard_sam_case import probe
    return probe(iris)
}

ClassMethod StatusJSON() As %String [ Language = python ]
{
    import sys, iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketguard_sam_case import status
    return status(iris)
}
}
