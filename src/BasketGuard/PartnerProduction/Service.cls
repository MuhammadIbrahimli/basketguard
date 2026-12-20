/// Optional adapterless local UBL processing. Component definitions are only set by a local SCO administrator.
/// The same authenticated operator dispatches and executes in one IRIS job.
Class BasketGuard.PartnerProduction.Service Extends Ens.BusinessService
{
Parameter ADAPTER = "";
Parameter PRODUCTION = "SC.Core.BP.SCDefaultProduction";
Parameter INTAKE = "BG Local Partner Despatch Intake";
Parameter RECEIVER = "BG Local Partner Despatch Receiver";

Method OnProcessInput(pInput As %RegisteredObject, Output pOutput As %RegisteredObject) As %Status
{
    if '..Ready() quit $$$ERROR($$$GeneralError,"Local Production intake is not ready")
    if '$isobject(pInput) quit $$$ERROR($$$GeneralError,"Unexpected local intake message")
    if pInput.%ClassName(1)'="BasketGuard.PartnerProduction.Request" quit $$$ERROR($$$GeneralError,"Unexpected local intake message")
    set claim=$get(^||BGPartnerProductionClaim)
    if (pInput.Correlation="")||($listget(claim,1)'=pInput.Correlation)||($listget(claim,2)'=$job)||($listget(claim,3)'=$username) {
        quit $$$ERROR($$$GeneralError,"No current one-use local authorization")
    }
    quit ..SendRequestSync(..#RECEIVER,pInput,.pOutput,25)
}

ClassMethod LocalAdmin() As %Boolean [ Private ]
{
    quit ($namespace="SC") && '##class(BasketGuard.Demo).Enabled() && ($username'="") && ($zconvert($username,"U")'="UNKNOWNUSER") && $listfind($listfromstring($roles),"%All")
}

ClassMethod Ready() As %Boolean
{
    quit ..LocalAdmin() && $get(^BasketGuard("partnerProductionEnabled")) && $get(^BasketGuard("partnerIntakeEnabled")) && ($get(^BasketGuard("partnerIntakeBuyer"))'="") && ..CurrentHosts()
}

/// Toggle only the application's flag. Never changes the SCO Production definition.
ClassMethod Configure(enable As %Boolean) As %DynamicObject
{
    if '..LocalAdmin() || ($tlevel'=0) quit {"state":"refused","error":"An authenticated local SCO administrator is required."}
    lock +^BasketGuard("partnerProductionConfig"):15
    else  quit {"state":"refused","error":"The local Production intake is in use. Retry when it finishes."}
    kill ^BasketGuard("partnerProductionEnabled")
    try {
        if enable {
            set r=..EnableLocked()
        } else {
            set r={"state":"disabled"}
        }
    } catch ex {
        set r={"state":"refused","error":"Local intake remains disabled. Check the local SCO Production configuration."}
    }
    lock -^BasketGuard("partnerProductionConfig")
    quit r
}

ClassMethod EnableLocked() As %DynamicObject [ Private ]
{
    if '$get(^BasketGuard("partnerIntakeEnabled")) || ($get(^BasketGuard("partnerIntakeBuyer"))="") {
        quit {"state":"refused","error":"Enable the existing local intake and configure its buyer first."}
    }
    if '..CurrentHosts() {
        quit {"state":"refused","error":"In the running local SCO Production, configure and activate the two exact documented hosts first."}
    }
    set sc=##class(Ens.Director).CreateBusinessService(..#INTAKE,.service)
    if $$$ISERR(sc) || '$isobject($get(service)) || (service.%ClassName(1)'="BasketGuard.PartnerProduction.Service") {
        quit {"state":"refused","error":"The exact local SCO Production intake is unavailable."}
    }
    set ^BasketGuard("partnerProductionEnabled")=1
    quit {"state":"enabled"}
}

ClassMethod ClassFor(name As %String) As %String [ Private ]
{
    quit $select(name=..#INTAKE:"BasketGuard.PartnerProduction.Service",name=..#RECEIVER:"BasketGuard.PartnerProduction.Operation",1:"")
}

ClassMethod MatchesLocalHost(item As Ens.Config.Item) As %Boolean [ Private ]
{
    set cls=..ClassFor(item.Name)
    quit (cls'="") && (item.ClassName=cls) && (item.PoolSize=$select(item.Name=..#INTAKE:0,1:1)) && (item.Settings.Count()=0)
}

ClassMethod CurrentHosts() As %Boolean [ Private ]
{
    if ##class(Ens.Director).GetActiveProductionName() '= ..#PRODUCTION quit 0
    if ##class(Ens.Director).ProductionNeedsUpdate(.reason,1) quit 0
    set prod=##class(Ens.Config.Production).%OpenId(..#PRODUCTION)
    if '$isobject(prod) quit 0
    set (intake,receiver,wrong)=0
    for i=1:1:prod.Items.Count() {
        set item=prod.Items.GetAt(i)
        if ..ClassFor(item.Name)'="" {
            if item.Name=..#INTAKE { set intake=intake+1 }
            else { set receiver=receiver+1 }
            if ('..MatchesLocalHost(item))||('item.Enabled) set wrong=1
        }
    }
    quit (intake=1)&&(receiver=1)&&('wrong)
}

/// Route only the exact confirmed document, and never fall back to direct apply.
ClassMethod Apply(payload As %String, confirmation As %String) As %DynamicObject
{
    quit ..Dispatch(payload,confirmation,"")
}

/// A scheduled inbox supplies only its already-durable, one-use correlation.
ClassMethod ApplyQueued(payload As %String, confirmation As %String, correlation As %String) As %DynamicObject
{
    set claim=$get(^||BGPartnerInboxClaim)
    if '$match(correlation,"[A-Fa-f0-9{}-]{36,38}") || ($listget(claim,1)'=correlation) || ($listget(claim,2)'=$job) || ($listget(claim,3)'=$username) quit {"state":"refused","error":"No current local inbox claim."}
    kill ^||BGPartnerInboxClaim
    quit ..Dispatch(payload,confirmation,correlation)
}

ClassMethod Dispatch(payload As %String, confirmation As %String, correlation As %String) As %DynamicObject [ Private ]
{
    if '..Ready() || ($tlevel'=0) || $data(^||BGPartnerProductionClaim) quit {"state":"refused","error":"The local Production intake is not enabled."}
    if ($length(payload)>16004) || (confirmation'?64AN) quit {"state":"refused","error":"A document and exact preview confirmation are required."}
    lock +^BasketGuard("partnerProductionConfig"):15
    else  quit {"state":"refused","error":"The local Production intake is in use. Retry after it finishes."}
    try {
        set r=..ApplyLocked(payload,confirmation,correlation)
    } catch ex {
        // Dispatch may have committed; the original receipt is authoritative.
        set r={"state":"check-native-receipt","error":"Check the original receipt before retrying."}
    }
    kill ^||BGPartnerProductionClaim
    lock -^BasketGuard("partnerProductionConfig")
    quit r
}

ClassMethod ApplyLocked(payload As %String, confirmation As %String, correlation As %String) As %DynamicObject [ Private ]
{
    if '..Ready() || $data(^||BGPartnerProductionClaim) quit {"state":"refused","error":"No current local authorization to apply."}
    set preview=##class(BasketGuard.PartnerIntake).Run("preview",payload)
    if preview.state'="preview" quit preview
    if preview.confirmation'=confirmation quit {"state":"refused","error":"Preview again before applying this document."}
    set token=$select(correlation="":$system.Util.CreateGUID(),1:correlation)
    set sc=##class(Ens.Director).CreateBusinessService(..#INTAKE,.service)
    if $$$ISERR(sc) || '$isobject($get(service)) || (service.%ClassName(1)'="BasketGuard.PartnerProduction.Service") {
        quit {"state":"not-dispatched","error":"The local SCO Production intake is unavailable."}
    }
    set input=##class(BasketGuard.PartnerProduction.Request).%New(),input.Correlation=token
    // Process-private, not journaled; IRIS implements this in IRISTEMP, not guaranteed RAM.
    set ^||BGPartnerProductionClaim=$listbuild(token,$job,$username,payload,confirmation)
    set sc=service.ProcessInput(input,.output)
    kill ^||BGPartnerProductionClaim
    if $$$ISERR(sc) || '$isobject($get(output)) || (output.Correlation'=token) || (output.TraceSession="") {
        quit {"state":"check-native-receipt","key":(preview.key),"error":"No verified local trace response. Check the original receipt before retrying."}
    }
    if output.Outcome'="applied" quit {"state":"refused","session":(output.TraceSession),"error":"Local Production refused to apply the current document."}
    quit {"state":"applied","key":(preview.key),"session":(output.TraceSession),"correlation":(token),"acknowledgment":"Local processing only; not sent to a partner, not a physical receipt."}
}
}
