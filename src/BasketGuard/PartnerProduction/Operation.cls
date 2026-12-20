/// Invoke the authoritative local intake in the original authenticated operator job.
Class BasketGuard.PartnerProduction.Operation Extends Ens.BusinessOperation
{
Parameter ADAPTER = "";
Parameter INVOCATION = "InProc";

Method OnMessage(pRequest As Ens.Request, Output pResponse As Ens.Response) As %Status
{
    set pResponse=##class(BasketGuard.PartnerProduction.Reply).%New()
    set pResponse.TraceSession=..%SessionId,pResponse.Outcome="refused"
    quit:'$isobject(pRequest) $$$OK
    quit:'pRequest.%IsA("BasketGuard.PartnerProduction.Request") $$$OK
    set token=pRequest.Correlation,pResponse.Correlation=token
    quit:'##class(BasketGuard.PartnerProduction.Service).Ready() $$$OK
    set claim=$get(^||BGPartnerProductionClaim)
    quit:(token="")||($listget(claim,1)'=token)||($listget(claim,2)'=$job)||($listget(claim,3)'=$username) $$$OK
    kill ^||BGPartnerProductionClaim
    // The existing implementation alone takes the decisions lock, re-previews,
    // applies the native change and commits the document receipt.
    set r=##class(BasketGuard.PartnerIntake).Run("apply",$listget(claim,4),$listget(claim,5))
    set:r.state="applied" pResponse.Outcome="applied"
    quit $$$OK
}
}
