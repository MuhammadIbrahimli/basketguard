/// Optional adapterless local UBL processing. Registration is not part of the installer.
/// The same authenticated operator dispatches and executes in one IRIS job.
Class BasketGuard.PartnerProduction.Service Extends Ens.BusinessService
{
Parameter ADAPTER = "";
Parameter PRODUCTION = "SC.Core.BP.SCDefaultProduction";
Parameter INTAKE = "BG Local Partner Despatch Intake";
Parameter RECEIVER = "BG Local Partner Despatch Receiver";

Method OnProcessInput(pInput As %RegisteredObject, Output pOutput As %RegisteredObject) As %Status
{
    if '..Ready() || '..CurrentHosts() quit $$$ERROR($$$GeneralError,"Local Production intake is not ready")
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
    quit ..LocalAdmin() && $get(^BasketGuard("partnerProductionEnabled")) && $get(^BasketGuard("partnerIntakeEnabled")) && ($get(^BasketGuard("partnerIntakeBuyer"))'="") && (##class(Ens.Director).GetActiveProductionName()=..#PRODUCTION)
}

/// Only changes the two component definitions if no foreign item owns either name.
ClassMethod Configure(enable As %Boolean) As %DynamicObject
{
    if '..LocalAdmin() || ($tlevel'=0) quit {"state":"refused","error":"An authenticated local SCO administrator is required."}
    if enable && ('$get(^BasketGuard("partnerIntakeEnabled")) || ($get(^BasketGuard("partnerIntakeBuyer"))="")) {
        quit {"state":"refused","error":"Enable the existing local intake and configure its buyer first."}
    }
    if ##class(Ens.Director).GetActiveProductionName() '= ..#PRODUCTION {
        quit {"state":"refused","error":"Start the standard local SCO production first."}
    }
    lock +^BasketGuard("partnerProductionConfig"):15
    else  quit {"state":"refused","error":"The local Production intake is in use. Retry when it finishes."}
    try {
        set r=..ConfigureLocked(enable)
    } catch ex {
        // A possibly incomplete activation does not open the request path.
        kill ^BasketGuard("partnerProductionEnabled")
        set r={"state":"refused","error":"Local intake is disabled. Check the two owned Production items before re-enabling."}
    }
    lock -^BasketGuard("partnerProductionConfig")
    quit r
}

ClassMethod ClassFor(name As %String) As %String [ Private ]
{
    quit $select(name=..#INTAKE:"BasketGuard.PartnerProduction.Service",name=..#RECEIVER:"BasketGuard.PartnerProduction.Operation",1:"")
}

ClassMethod IsOwnedShape(item As Ens.Config.Item) As %Boolean [ Private ]
{
    set cls=..ClassFor(item.Name)
    quit (cls'="") && (item.ClassName=cls) && (item.PoolSize=$select(item.Name=..#INTAKE:0,1:1)) && (item.Settings.Count()=0)
}

ClassMethod CurrentHosts() As %Boolean [ Private ]
{
    set prod=##class(Ens.Config.Production).%OpenId(..#PRODUCTION)
    if '$isobject(prod) quit 0
    set (intake,receiver,wrong)=0
    for i=1:1:prod.Items.Count() {
        set item=prod.Items.GetAt(i)
        if ..ClassFor(item.Name)'="" {
            if item.Name=..#INTAKE { set intake=intake+1 }
            else { set receiver=receiver+1 }
            if ('..IsOwnedShape(item))||('item.Enabled) set wrong=1
        }
    }
    quit (intake=1)&&(receiver=1)&&('wrong)
}

ClassMethod SaveApply(prod As Ens.Config.Production) As %Status [ Private ]
{
    set sc=prod.%Save() quit:$$$ISERR(sc) sc
    set sc=prod.SaveToClass() quit:$$$ISERR(sc) sc
    quit ##class(Ens.Director).UpdateProduction(10,1)
}

ClassMethod Detach() As %Status [ Private ]
{
    set prod=##class(Ens.Config.Production).%OpenId(..#PRODUCTION)
    if '$isobject(prod) quit $$$ERROR($$$GeneralError,"Missing SCO Production")
    set (removed,foreign)=0
    for i=prod.Items.Count():-1:1 {
        set item=prod.Items.GetAt(i)
        if ..ClassFor(item.Name)'="" {
            if '..IsOwnedShape(item) { set foreign=1 }
            else {
                do prod.Items.RemoveAt(i)
                set removed=1
            }
        }
    }
    if foreign quit $$$ERROR($$$GeneralError,"Owned host definition was changed")
    quit:removed ..SaveApply(prod)
    quit $$$OK
}

ClassMethod ConfigureLocked(enable As %Boolean) As %DynamicObject [ Private ]
{
    set prod=##class(Ens.Config.Production).%OpenId(..#PRODUCTION)
    if '$isobject(prod) quit {"state":"refused","error":"SCO Production configuration is unavailable."}
    set (intake,receiver,foreign)=0
    for i=1:1:prod.Items.Count() {
        set item=prod.Items.GetAt(i)
        if ..ClassFor(item.Name)'="" {
            if item.Name=..#INTAKE { set intake=intake+1 }
            else { set receiver=receiver+1 }
            if '..IsOwnedShape(item) set foreign=1
            if enable && 'item.Enabled set foreign=1
        }
    }
    if foreign || (intake>1) || (receiver>1) || (((intake+receiver)>0) && '$get(^BasketGuard("partnerProductionOwned"))) {
        quit {"state":"refused","error":"A reserved Production host name already exists or its definition differs. No item was edited."}
    }
    if 'enable {
        kill ^BasketGuard("partnerProductionEnabled")
        set sc=..Detach()
        if $$$ISERR(sc) quit {"state":"disabled","error":"Intake is disabled. Owned host removal was not verified; retry after checking local Production."}
        kill ^BasketGuard("partnerProductionOwned")
        quit {"state":"disabled"}
    }

    if (intake'=receiver) || ((intake=1) && '$get(^BasketGuard("partnerProductionEnabled"))) {
        quit {"state":"refused","error":"Owned setup is incomplete. Disable the local Production path and retry."}
    }
    if intake=1 quit {"state":"enabled"}
    set ^BasketGuard("partnerProductionOwned")=1
    kill ^BasketGuard("partnerProductionEnabled")
    for name=..#INTAKE,..#RECEIVER {
        set item=##class(Ens.Config.Item).%New()
        set item.Name=name,item.ClassName=..ClassFor(name),item.Enabled=1,item.PoolSize=$select(name=..#INTAKE:0,1:1)
        do prod.Items.Insert(item)
    }
    try {
        set sc=..SaveApply(prod)
        if $$$ISOK(sc) set sc=##class(Ens.Director).CreateBusinessService(..#INTAKE,.probe)
    } catch ex {
        set sc=ex.AsStatus()
    }
    if $$$ISERR(sc) {
        set cleanup=..Detach()
        if $$$ISOK(cleanup) {
            kill ^BasketGuard("partnerProductionOwned")
            quit {"state":"refused","error":"Activation did not complete. Both added items were removed and intake stayed disabled."}
        }
        quit {"state":"disabled","error":"Activation failed with intake disabled. Owned item cleanup was not verified; run production-disable before retrying."}
    }
    set ^BasketGuard("partnerProductionEnabled")=1
    quit {"state":"enabled"}
}

/// Route only the exact confirmed document, and never fall back to direct apply.
ClassMethod Apply(payload As %String, confirmation As %String) As %DynamicObject
{
    if '..Ready() || ($tlevel'=0) || $data(^||BGPartnerProductionClaim) quit {"state":"refused","error":"The local Production intake is not enabled."}
    if ($length(payload)>16004) || (confirmation'?64AN) quit {"state":"refused","error":"A document and exact preview confirmation are required."}
    lock +^BasketGuard("partnerProductionConfig"):15
    else  quit {"state":"refused","error":"The local Production intake is in use. Retry after it finishes."}
    try {
        set r=..ApplyLocked(payload,confirmation)
    } catch ex {
        // Dispatch may have committed; the original receipt is authoritative.
        set r={"state":"check-native-receipt","error":"Check the original receipt before retrying."}
    }
    kill ^||BGPartnerProductionClaim
    lock -^BasketGuard("partnerProductionConfig")
    quit r
}

ClassMethod ApplyLocked(payload As %String, confirmation As %String) As %DynamicObject [ Private ]
{
    if '..Ready() || $data(^||BGPartnerProductionClaim) quit {"state":"refused","error":"No current local authorization to apply."}
    set preview=##class(BasketGuard.PartnerIntake).Run("preview",payload)
    if preview.state'="preview" quit preview
    if preview.confirmation'=confirmation quit {"state":"refused","error":"Preview again before applying this document."}
    set token=$system.Util.CreateGUID()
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
