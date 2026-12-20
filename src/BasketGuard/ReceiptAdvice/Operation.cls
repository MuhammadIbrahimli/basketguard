/// In-process local ledger writer. There is no outbound adapter or address.
Class BasketGuard.ReceiptAdvice.Operation Extends Ens.BusinessOperation
{
Parameter ADAPTER = "";
Parameter INVOCATION = "InProc";

Method OnMessage(request As Ens.Request, Output reply As Ens.Response) As %Status
{
    set reply=##class(BasketGuard.ReceiptAdvice.Reply).%New(),reply.TraceSession=..%SessionId,reply.Outcome="refused"
    quit:'$isobject(request) $$$OK
    quit:'request.%IsA("BasketGuard.ReceiptAdvice.Request") $$$OK
    set reply.Correlation=request.Correlation
    set result=##class(BasketGuard.ReceiptAdvice.Queue).Record(request.Correlation,reply.TraceSession)
    set reply.Outcome=result.state,reply.DraftId=result.draftId
    quit $$$OK
}
}
