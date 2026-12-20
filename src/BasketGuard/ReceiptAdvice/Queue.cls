/// Deliberately opted-in local-only outbox. This terminal command never sends to a partner.
Class BasketGuard.ReceiptAdvice.Queue
{
Parameter PRODUCTION = "SC.Core.BP.SCDefaultProduction";
Parameter SERVICE = "BG Local ReceiptAdvice Request";
Parameter OUTBOX = "BG Local ReceiptAdvice Outbox";

ClassMethod LocalAdmin() As %Boolean [ Private ]
{
    quit ($namespace="SC") && '$get(^BasketGuard("demo")) && '$data(^BasketGuard("cloudStart")) && ($username'="") && ($zconvert($username,"U")'="UNKNOWNUSER") && $listfind($listfromstring($roles),"%All")
}

ClassMethod Ready() As %Boolean [ Private ]
{
    if '..LocalAdmin() || '$get(^BasketGuard("receiptAdviceEnabled")) quit 0
    if '$get(^BasketGuard("receivingEnabled")) || '$get(^BasketGuard("partnerIntakeEnabled")) quit 0
    quit ..ExactHosts()
}

ClassMethod ExactHosts() As %Boolean [ Private ]
{
    if ##class(Ens.Director).GetActiveProductionName() '= ..#PRODUCTION quit 0
    if ##class(Ens.Director).ProductionNeedsUpdate(.reason,1) quit 0
    set prod=##class(Ens.Config.Production).%OpenId(..#PRODUCTION)
    if '$isobject(prod) quit 0
    set (services,outboxes,invalid)=0
    for i=1:1:prod.Items.Count() {
        set item=prod.Items.GetAt(i)
        if item.Name=..#SERVICE {
            set services=services+1
            if (item.ClassName'="BasketGuard.ReceiptAdvice.Service")||(item.PoolSize'=0)||('item.Enabled)||(item.Settings.Count()'=0) set invalid=1
        }
        if item.Name=..#OUTBOX {
            set outboxes=outboxes+1
            if (item.ClassName'="BasketGuard.ReceiptAdvice.Operation")||(item.PoolSize'=1)||('item.Enabled)||(item.Settings.Count()'=0) set invalid=1
        }
    }
    quit (services=1)&&(outboxes=1)&&('invalid)
}

/// Set the app-level flag only after a local admin configured the exact separate hosts.
ClassMethod Configure(enable As %Boolean) As %DynamicObject
{
    if '..LocalAdmin() || ($tlevel'=0) quit {"state":"refused"}
    lock +^BasketGuard("receiptAdviceConfig"):2
    else  quit {"state":"busy"}
    kill ^BasketGuard("receiptAdviceEnabled")
    set result={"state":"disabled"}
    try {
        if enable {
            if ..ExactHosts() && $get(^BasketGuard("receivingEnabled")) && $get(^BasketGuard("partnerIntakeEnabled")) {
                set sc=##class(Ens.Director).CreateBusinessService(..#SERVICE,.service)
                if $$$ISOK(sc) && $isobject($get(service)) && (service.%ClassName(1)="BasketGuard.ReceiptAdvice.Service") {
                    set ^BasketGuard("receiptAdviceEnabled")=1,result={"state":"enabled"}
                } else { set result={"state":"refused","error":"The exact local request host is not available."} }
            } else { set result={"state":"refused","error":"Enable local intake and receiving and activate the exact local outbox hosts."} }
        }
    } catch { set result={"state":"refused","error":"Local outbox remains disabled."} }
    lock -^BasketGuard("receiptAdviceConfig")
    quit result
}

/// Body and audit key are process-private, never placed in the Production message or logs.
ClassMethod Enqueue(receipt As %String, shipment As %String, key As %String, priorBase64 As %String) As %DynamicObject
{
    if '..Ready() || ($tlevel'=0) || $data(^||BGReceiptAdviceClaim) quit {"state":"refused","error":"The local outbox is not enabled for this operator."}
    if '$match(receipt,"[a-zA-Z0-9_.-]{1,64}") || '$match(shipment,"[a-zA-Z0-9_.-]{1,64}") || '$match(key,"[a-f0-9]{64}") || ($length(priorBase64)>16004) quit {"state":"refused","error":"Give the exact receipt, shipment, applied despatch key and bounded original document."}
    lock +^BasketGuard("receiptAdviceConfig"):2
    else  quit {"state":"busy"}
    try { set result=..Dispatch(receipt,shipment,key,priorBase64) }
    catch { set result={"state":"check-local-outbox","error":"Check the local outbox before retrying."} }
    kill ^||BGReceiptAdviceClaim
    lock -^BasketGuard("receiptAdviceConfig")
    quit result
}

ClassMethod Dispatch(receipt,shipment,key,body) As %DynamicObject [ Private ]
{
    if '..Ready() quit {"state":"not-dispatched"}
    set sc=##class(Ens.Director).CreateBusinessService(..#SERVICE,.service)
    if $$$ISERR(sc) || '$isobject($get(service)) || (service.%ClassName(1)'="BasketGuard.ReceiptAdvice.Service") quit {"state":"not-dispatched"}
    set token=$system.Util.CreateGUID(),input=##class(BasketGuard.ReceiptAdvice.Request).%New(),input.Correlation=token
    set ^||BGReceiptAdviceClaim=$listbuild(token,$job,$username,receipt,shipment,key,body)
    set sc=service.ProcessInput(input,.out)
    if $$$ISERR(sc) || '$isobject($get(out)) || (out.Correlation'=token) || (out.TraceSession="") {
        quit {"state":"check-local-outbox","error":"No verified local Production response. Check the local outbox before retrying."}
    }
    quit {"state":(out.Outcome),"draftId":(out.DraftId),"correlation":(token),"session":(out.TraceSession),"delivery":"local draft only; not sent"}
}

ClassMethod Authorized(token As %String) As %Boolean
{
    if (token="") || '..Ready() quit 0
    set claim=$get(^||BGReceiptAdviceClaim)
    quit ($listget(claim,1)=token)&&($listget(claim,2)=$job)&&($listget(claim,3)=$username)
}

/// The original operator/job is retained by the adapterless in-process Production route.
ClassMethod Record(token As %String, session As %String) As %DynamicObject
{
    if '..Authorized(token) || ($tlevel'=0) || '$match(session,"[0-9]{1,32}") quit {"state":"refused"}
    set claim=^||BGReceiptAdviceClaim
    kill ^||BGReceiptAdviceClaim
    lock +^BasketGuard("decisions"):2
    else  quit {"state":"busy"}
    set level=$tlevel
    try {
        tstart
        set result=..RecordLocked(claim,session)
        tcommit
    } catch {
        while $tlevel>level { trollback 1 }
        set result={"state":"refused","error":"The exact stored receipt and inbound audit could not be verified. No draft was added."}
    }
    lock -^BasketGuard("decisions")
    quit result
}

ClassMethod RecordLocked(claim,session) As %DynamicObject [ Private ]
{
    if '..Ready() quit {"state":"refused"}
    set receipt=$listget(claim,4),shipment=$listget(claim,5),key=$listget(claim,6)
    set now=$zdatetime($ztimestamp,3)
    set doc={}.%FromJSON(..Generate(receipt,shipment,key,$listget(claim,7),now))
    set known=..Lookup(receipt,shipment)
    if $isobject(known) {
        if (known.inputDigest=doc.inputDigest)&&(known.draftId=doc.draftId) quit {"state":"replayed","draftId":(known.draftId)}
        quit {"state":"refused","error":"A different exact draft exists for this native receipt or shipment."}
    }
    set doc.state="queued",doc.delivery="local draft only; not sent",doc.queuedBy=$username
    set doc.queuedAtUTC=$translate($extract(now,1,19)," ","T")_"Z",doc.traceSession=session,doc.correlation=$listget(claim,1)
    set packed=doc.%ToJSON()
    if $length(packed)>30000 quit {"state":"refused","error":"The local audit exceeds its bounded storage."}
    set row=##class(BasketGuard.Data.ReceiptAdviceDraft).%New()
    set row.receiptUid=receipt,row.shipmentUid=shipment,row.draftUid=doc.draftId,row.inputDigest=doc.inputDigest
    set row.artifact=##class(%Stream.GlobalCharacter).%New()
    $$$ThrowOnError(row.artifact.Write(packed))
    $$$ThrowOnError(row.%Save())
    set stored=..Lookup(receipt,shipment)
    if '$isobject(stored) || (stored.xmlSha256'=doc.xmlSha256) throw ##class(%Exception.General).%New("Exact draft readback failed.")
    quit {"state":"queued","draftId":(doc.draftId)}
}

ClassMethod Show(receipt As %String,shipment As %String) As %DynamicObject
{
    if '..LocalAdmin() || '$get(^BasketGuard("receiptAdviceEnabled")) quit {"state":"refused"}
    try { set result=..Lookup(receipt,shipment) } catch { set result="" }
    quit $select($isobject(result):result,1:{"state":"not-found"})
}

ClassMethod Lookup(receipt,shipment) As %DynamicObject [ Private ]
{
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT ID FROM BasketGuard_Data.ReceiptAdviceDraft WHERE %EXACT(receiptUid)=? OR %EXACT(shipmentUid)=?",receipt,shipment)
    if '$isobject(rs) || (rs.%SQLCODE<0) throw ##class(%Exception.General).%New("Cannot check the local outbox.")
    quit:'rs.%Next() ""
    set row=##class(BasketGuard.Data.ReceiptAdviceDraft).%OpenId(rs.ID)
    if (row.receiptUid'=receipt)||(row.shipmentUid'=shipment)||rs.%Next() throw ##class(%Exception.General).%New("Outbox identity conflict.")
    do row.artifact.Rewind()
    quit {}.%FromJSON(row.artifact.Read(31000))
}

ClassMethod ReadReceipt(receipt,shipment) As %String [ Private ]
{
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT ID FROM BasketGuard_Data.ReceivingReceipt WHERE %EXACT(receiptUid)=? AND %EXACT(shipmentUid)=?",receipt,shipment)
    if '$isobject(rs) || (rs.%SQLCODE<0) throw ##class(%Exception.General).%New("Cannot read the local physical receipt.")
    quit:'rs.%Next() ""
    set row=##class(BasketGuard.Data.ReceivingReceipt).%OpenId(rs.ID)
    if rs.%Next() throw ##class(%Exception.General).%New("Physical receipt identity conflict.")
    do row.artifact.Rewind()
    quit row.artifact.Read(31000)
}

ClassMethod Generate(receipt As %String, shipment As %String, key As %String, body As %String, timestamp As %String) As %String [ Language = python, Private ]
{
    import sys, iris
    path=iris.gref("^BasketGuard")["home"]+"/python"
    if path not in sys.path:
        sys.path.insert(0,path)
    from basketguard_receipt_advice import execute
    from basketguard_partner_intake import guard_native
    # No IMMEDIATE unlock; hold native shipment/PO protection through outbox commit.
    with guard_native(lambda sql: iris.sql.exec(sql)):
        return execute(iris,receipt,shipment,key,body,timestamp)
}
}
