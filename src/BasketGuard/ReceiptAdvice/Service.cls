/// Native manual dispatch entry; automatically generates only after an explicit local queue request.
Class BasketGuard.ReceiptAdvice.Service Extends Ens.BusinessService
{
Parameter ADAPTER = "";

Method OnProcessInput(input As %RegisteredObject, Output output As %RegisteredObject) As %Status
{
    if '$isobject(input) quit $$$ERROR($$$GeneralError,"No exact local artifact request.")
    if input.%ClassName(1)'="BasketGuard.ReceiptAdvice.Request" quit $$$ERROR($$$GeneralError,"No exact local artifact request.")
    if '##class(BasketGuard.ReceiptAdvice.Queue).Authorized(input.Correlation) quit $$$ERROR($$$GeneralError,"No local queue authorization.")
    quit ..SendRequestSync("BG Local ReceiptAdvice Outbox",input,.output,25)
}
}
