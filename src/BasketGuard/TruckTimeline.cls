/// Local staff view of one explicitly selected, audited SCO truck. No REST/SQL route.
Class BasketGuard.TruckTimeline
{
ClassMethod Allowed() As %Boolean [ Private ]
{
    quit ($namespace="SC") && '##class(BasketGuard.Demo).Enabled() && '$data(^BasketGuard("cloudStart")) && ($username'="") && ($zconvert($username,"U")'="UNKNOWNUSER") && $listfind($listfromstring($roles),"%All")
}

ClassMethod Read(shipment As %String, issue As %String, notice As %String = "") As %DynamicObject
{
    if '..Allowed() quit {"state":"blocked","error":"An authenticated local SCO administrator is required."}
    if ($tlevel'=0)||('$match(shipment,"[A-Za-z0-9_.:-]{1,128}"))||('$match(issue,"[A-Za-z0-9_.:-]{1,128}"))||((notice'="")&&('$match(notice,"[a-f0-9]{64}"))) {
        quit {"state":"blocked","error":"Use exact shipment and Issue IDs and, optionally, an exact UBL receipt key."}
    }
    lock +^BasketGuard("decisions"):2
    else  quit {"state":"busy","error":"A warehouse operation is in progress; try again."}
    try {
        set result={}.%FromJSON(..ProjectJSON(shipment,issue,notice))
    } catch ex {
        set result={"state":"blocked","error":"The selected records could not be verified together."}
    }
    lock -^BasketGuard("decisions")
    quit result
}

/// Read the exact indexed immutable receipt only; never returns this raw artifact from Read.
ClassMethod ReceiptJSON(shipment As %String) As %String [ Private ]
{
    if '..Allowed() quit ""
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT TOP 2 ID FROM BasketGuard_Data.ReceivingReceipt WHERE shipmentUid=? AND %EXACT(shipmentUid)=?",shipment,shipment)
    if rs.%SQLCODE<0 throw ##class(%Exception.General).%New("Could not inspect the local receipt")
    quit:'rs.%Next() ""
    set id=rs.ID
    if rs.%Next() throw ##class(%Exception.General).%New("More than one receipt for the selected shipment")
    set row=##class(BasketGuard.Data.ReceivingReceipt).%OpenId(id)
    if '$isobject(row) throw ##class(%Exception.General).%New("Could not open the local receipt")
    if row.artifact.Size>28000 throw ##class(%Exception.General).%New("Local receipt exceeds audit bound")
    do row.artifact.Rewind()
    set artifact={}.%FromJSON(row.artifact.Read(32000))
    if (row.shipmentUid'=shipment)||(artifact.shipmentUid'=shipment)||(artifact.issueUid'=row.issueUid)||(artifact.receiptId'=row.receiptUid)||(artifact.inputDigest'=row.inputDigest) {
        throw ##class(%Exception.General).%New("Local receipt identities do not match")
    }
    quit artifact.%ToJSON()
}

ClassMethod ProjectJSON(shipment As %String, issue As %String, notice As %String) As %String [ Private, Language = python ]
{
    import json, sys, iris
    path=iris.gref("^BasketGuard")["home"]+"/python"
    if path not in sys.path:
        sys.path.insert(0,path)
    from basketguard_truck_timeline import project
    q=lambda sql,*args:[tuple(row) for row in iris.sql.exec(sql,*args)]
    read=lambda: project(q,
                         lambda: iris.cls("BasketGuard.TruckTimeline").ReceiptJSON(shipment),
                         lambda: iris.cls("BasketGuard.PartnerIntake").LoadAudit(notice),
                         shipment,issue,notice)
    first=read()
    if first!=read():
        return json.dumps({"state":"busy","error":"The selected records changed during the read; try again."})
    return json.dumps(first,separators=(",",":"))
}
}
