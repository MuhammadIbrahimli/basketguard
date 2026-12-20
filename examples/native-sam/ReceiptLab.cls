/// Not a product class. Loaded explicitly only by the disposable receipt lab.
Class BasketGuardSpike.ReceiptLab
{
ClassMethod GuardEnabled() As %Boolean
{
    quit $get(^BasketGuardReceiptLab("disposable")) && '$get(^BasketGuard("demo")) && ($namespace="SC")
}

ClassMethod FindReceipt(shipment As %String) As %String
{
    quit $get(^BasketGuardReceiptLab("receipt",shipment))
}

ClassMethod StoreReceipt(shipment As %String, body As %String)
{
    set ^BasketGuardReceiptLab("receipt",shipment)=body
}

ClassMethod Apply(issue As %String, body As %String, forcedFailure As %Boolean=0) As %String
{
    if '..GuardEnabled() quit {"state":"blocked"}.%ToJSON()
    lock +^BasketGuard("decisions"):0
    else  quit {"state":"busy"}.%ToJSON()
    set level=$tlevel
    try {
        tstart
        set result=..Execute(issue,body,forcedFailure)
        tcommit
    } catch ex {
        while $tlevel>level { trollback 1 }
        set result={"state":"blocked","error":($system.Status.GetErrorText(ex.AsStatus()))}.%ToJSON()
    }
    lock -^BasketGuard("decisions")
    quit result
}

ClassMethod Execute(issue As %String, body As %String, forcedFailure As %Boolean) As %String [ Language = python ]
{
    import sys,iris
    repo=iris.gref("^BasketGuard")["home"]
    for path in (repo+"/examples/native-sam",repo+"/python"):
        if path not in sys.path:
            sys.path.insert(0,path)
    from receipt_lab import execute
    return execute(iris,issue,body,bool(forcedFailure))
}

ClassMethod Inspect() As %String [ Language = python ]
{
    import sys,iris
    repo=iris.gref("^BasketGuard")["home"]
    for path in (repo+"/examples/native-sam",repo+"/python"):
        if path not in sys.path:
            sys.path.insert(0,path)
    from receipt_lab import inspect
    return inspect(iris)
}
}
