/// Disposable native SAM feasibility for the existing expiry Issue, not live execution.
Class BasketGuardSpike.SAM.Expiry
{
ClassMethod Change(asOf As %String, shipWindow As %String, local As %Boolean, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %Status
{
    try {
        set day=$zdateh($extract(asOf,1,10),3), days=+shipWindow
        if days'=21 throw ##class(%Exception.General).%New("Unsupported window")
        set q=snapshot.Query("SELECT uid,expirationDate,status FROM SC_Data.ProductInventory WHERE quantity>0 AND expirationDate IS NOT NULL",[])
        if q.%SQLCODE<0 throw ##class(%Exception.General).%New(q.%Message)
        set changes=[]
        while q.%Next() {
            set uid=q.%GetData(1), offset=$zdateh($extract(q.%GetData(2),1,10),3)-day, state=q.%GetData(3)
            if ((offset<=0)&&(state'="BG-Pulled")) do changes.%Push([(uid),"BG-Pulled"]) continue
            if local&&(offset>0)&&(offset<days)&&(state'="BG-Pulled")&&(state'="BG-LocalSale") do changes.%Push([(uid),"BG-LocalSale"])
        }
        if changes.%Size()>200 throw ##class(%Exception.General).%New("Test case too large")
        for n=0:1:changes.%Size()-1 {
            set item=changes.%Get(n), uid=item.%Get(0), next=item.%Get(1)
            set out=snapshot.Query("UPDATE SC_Data.ProductInventory SET status=? WHERE uid=?",[(next),(uid)])
            if out.%SQLCODE<0 throw ##class(%Exception.General).%New(out.%Message)
            if out.%ROWCOUNT'=1 throw ##class(%Exception.General).%New("Unexpected native row count")
        }
    } catch ex {
        set failed=$system.Status.GetErrorText(ex.AsStatus())
    }
    if $data(failed) quit $$$ERROR($$$GeneralError,failed)
    quit $$$OK
}

ClassMethod PullAndRoute(asOf As %String, shipWindow As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %Status
{
    quit ..Change(asOf,shipWindow,1,snapshot)
}

ClassMethod PullExpired(asOf As %String, shipWindow As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %Status
{
    quit ..Change(asOf,shipWindow,0,snapshot)
}

ClassMethod Leave(asOf As %String, shipWindow As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %Status
{
    quit $$$OK
}

ClassMethod VerifyLocation(location As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %Boolean
{
    set rows=snapshot.Query("SELECT uid FROM SC_Data.Location WHERE uid=?",[(location)])
    quit (rows.%SQLCODE=0)&&rows.%Next()
}

ClassMethod CountStates(asOf As %String, shipWindow As %String, state As %String, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %Integer
{
    set day=$zdateh($extract(asOf,1,10),3), n=0
    set q=snapshot.Query("SELECT expirationDate FROM SC_Data.ProductInventory WHERE quantity>0 AND expirationDate IS NOT NULL AND status=?",[(state)])
    if q.%SQLCODE<0 throw ##class(%Exception.General).%New(q.%Message)
    while q.%Next() {
        set offset=$zdateh($extract(q.%GetData(1),1,10),3)-day
        if state="BG-Pulled" { set:offset<=0 n=n+1 } else { set:(offset>0)&&(offset<+shipWindow) n=n+1 }
    }
    quit n
}

ClassMethod ExpiredPulled(asOf As %String, shipWindow As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %String
{
    quit ..CountStates(asOf,shipWindow,"BG-Pulled",snapshot)
}

ClassMethod NearExpiryRouted(asOf As %String, shipWindow As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %String
{
    quit ..CountStates(asOf,shipWindow,"BG-LocalSale",snapshot)
}

ClassMethod ActiveCaseJSON() As %String
{
    set out={}, id=##class(BasketGuard.Decisions).OpenIssueId("expiry","BG-Expiry","LOC-WARE-001")
    quit:id="" out.%ToJSON()
    set issue=##class(SC.Data.Issue).%OpenId(id)
    quit:'$isobject(issue) out.%ToJSON()
    set out.uid=issue.uid, out.status=issue.status
    set a=##class(BasketGuard.Decisions).LatestAnalysis(issue)
    if $isobject(a) set out.caseKey=a.supportingData
    quit out.%ToJSON()
}

ClassMethod SourceLots() As %String [ Language = python ]
{
    import sys,iris,json
    path=iris.gref("^BasketGuard")["home"]+"/python"
    if path not in sys.path:
        sys.path.insert(0,path)
    from basketguard_decisions import expiry_lots
    q=lambda sql,*params: [tuple(row) for row in iris.sql.exec(sql,*params)]
    util=iris.cls("BasketGuard.Util")
    date=str(util.AsOf())
    window=int(util._GetParameter("SHIPWINDOWDAYS"))
    lots=expiry_lots(q,date,window)
    return json.dumps({"asOf":date,"shipWindow":window,"lots":sorted(lots,key=lambda row:row["uid"])},default=str,separators=(",",":"))
}
}
