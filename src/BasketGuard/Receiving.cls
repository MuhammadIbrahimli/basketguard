/// Local operator receipt reconciliation. Disabled unless explicitly enabled; never routed over HTTP.
Class BasketGuard.Receiving
{
ClassMethod Allowed() As %Boolean
{
    quit '$get(^BasketGuard("demo")) && '$data(^BasketGuard("cloudStart")) && $get(^BasketGuard("receivingEnabled")) && ($username'="") && ($zconvert($username,"U")'="UNKNOWNUSER") && $listfind($listfromstring($roles),"%All")
}

/// Read an operator-selected local file; native reconsideration remains entirely offline.
ClassMethod ReceiveFile(path As %String) As %String
{
    if '..Allowed() quit {"state":"blocked","error":"Receiving is disabled or requires an authenticated local %All operator."}.%ToJSON()
    try {
        set body=..ReadLocalFile(path)
    } catch ex {
        set body=""
    }
    if body="" quit {"state":"blocked","error":"Read an explicit local UTF-8 JSON file up to 12000 bytes."}.%ToJSON()
    quit ..ReceiveJSON(body)
}

ClassMethod ReadLocalFile(path As %String) As %String [ Private, Language = python ]
{
    from pathlib import Path
    p=Path(path)
    if not p.is_absolute() or path.startswith("//") or "://" in path or not p.is_file():
        return ""
    with p.open("rb") as file:
        payload=file.read(12001)
    if not payload or len(payload)>12000:
        return ""
    return payload.decode("utf-8")
}

/// Native terminal entry, not a REST or SQL procedure. Identity is from the IRIS session.
ClassMethod ReceiveJSON(body As %String) As %String
{
    if '..Allowed() quit {"state":"blocked","error":"Receiving is disabled or requires an authenticated local %All operator."}.%ToJSON()
    if ($length(body)<2)||($length(body)>12000) quit {"state":"blocked","error":"Receipt JSON is missing or exceeds 12000 characters."}.%ToJSON()
    if $tlevel quit {"state":"blocked","error":"Run outside another IRIS transaction."}.%ToJSON()
    lock +^BasketGuard("decisions"):0
    else  quit {"state":"busy","error":"Another warehouse decision is being saved; try again."}.%ToJSON()
    set level=$tlevel
    try {
        tstart
        set out=..Execute(body,$username,$zdatetime($ztimestamp,3))
        tcommit
    } catch ex {
        while $tlevel>level { trollback 1 }
        set out={"state":"blocked","error":($extract($system.Status.GetErrorText(ex.AsStatus()),1,450))}.%ToJSON()
    }
    lock -^BasketGuard("decisions")
    quit out
}

ClassMethod Execute(body As %String, user As %String, when As %String) As %String [ Private, Language = python ]
{
    import sys,iris
    path=iris.gref("^BasketGuard")["home"]+"/python"
    if path not in sys.path:
        sys.path.insert(0,path)
    from basketguard_receiving import execute
    return execute(iris,body,user,when)
}

ClassMethod Find(shipment As %String, receipt As %String) As %String [ Private ]
{
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT ID,shipmentUid FROM BasketGuard_Data.ReceivingReceipt WHERE %EXACT(shipmentUid)=? OR %EXACT(receiptUid)=?",shipment,receipt)
    if rs.%SQLCODE<0 throw ##class(%Exception.General).%New(rs.%Message)
    quit:'rs.%Next() ""
    set id=rs.ID
    if rs.%Next() throw ##class(%Exception.General).%New("Receipt identifier conflicts with another shipment")
    set item=##class(BasketGuard.Data.ReceivingReceipt).%OpenId(id)
    if item.shipmentUid'=shipment throw ##class(%Exception.General).%New("Receipt identifier already belongs to another shipment")
    do item.artifact.Rewind()
    quit item.artifact.Read(32000)
}

ClassMethod Append(shipment As %String, receipt As %String, issue As %String, digest As %String, user As %String, when As %String, text As %String) [ Private ]
{
    set item=##class(BasketGuard.Data.ReceivingReceipt).%New()
    set item.shipmentUid=shipment,item.receiptUid=receipt,item.issueUid=issue,item.inputDigest=digest,item.recordedBy=user,item.recordedAt=when
    set item.artifact=##class(%Stream.GlobalCharacter).%New()
    do item.artifact.Write(text)
    $$$ThrowOnError(item.%Save())
}
