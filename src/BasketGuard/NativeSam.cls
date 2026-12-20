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
ClassMethod ActiveIssue(part As %String, caseKey As %String) As %String
{
    set id = ##class(BasketGuard.Decisions).OpenIssueId("shortage", "BG-Shortage", part)
    quit:id="" ""
    set issue = ##class(SC.Data.Issue).%OpenId(id)
    quit:'$isobject(issue) ""
    quit:(issue.status'="open")&&(issue.status'="workflow") ""
    set analysis = ##class(BasketGuard.Decisions).LatestAnalysis(issue)
    quit:'$isobject(analysis) ""
    quit:(analysis.status'="completed")&&(analysis.status'="workflow") ""
    quit:analysis.supportingData'=caseKey ""
    quit issue.uid
}
}
