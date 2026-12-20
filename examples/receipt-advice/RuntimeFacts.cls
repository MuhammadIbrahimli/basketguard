/// Disposable fixture only; registers exactly the two optional local hosts.
Class BasketGuard.Tests.ReceiptAdviceFacts
{
ClassMethod Hosts(enable As %Boolean) As %Status
{
    set prod=##class(Ens.Config.Production).%OpenId("SC.Core.BP.SCDefaultProduction")
    if '$isobject(prod) quit $$$ERROR($$$GeneralError,"SCO config missing")
    set found=0
    for i=prod.Items.Count():-1:1 {
        set item=prod.Items.GetAt(i)
        if (item.Name="BG Local ReceiptAdvice Request")||(item.Name="BG Local ReceiptAdvice Outbox") {
            if enable { set found=1 }
            else  { do prod.Items.RemoveAt(i) }
        }
    }
    if found quit $$$ERROR($$$GeneralError,"Unexpected duplicate test host.")
    if enable {
        for role="Request","Outbox" {
            set item=##class(Ens.Config.Item).%New()
            set item.Name="BG Local ReceiptAdvice "_role
            set item.ClassName=$select(role="Request":"BasketGuard.ReceiptAdvice.Service",1:"BasketGuard.ReceiptAdvice.Operation")
            set item.Enabled=1,item.PoolSize=$select(role="Request":0,1:1)
            do prod.Items.Insert(item)
        }
    }
    set sc=prod.%Save() quit:$$$ISERR(sc) sc
    set sc=prod.SaveToClass() quit:$$$ISERR(sc) sc
    quit ##class(Ens.Director).UpdateProduction(10,1)
}

ClassMethod Trace(session As %Integer) As %DynamicArray
{
    set out=[], rs=##class(%SQL.Statement).%ExecDirect(,"SELECT SourceConfigName,TargetConfigName,MessageBodyClassName,MessageBodyId FROM Ens.MessageHeader WHERE SessionId=? ORDER BY ID",session)
    while rs.%Next() {
        set cls=rs.%GetData(3),id=rs.%GetData(4)
        set item={"source":(rs.%GetData(1)),"target":(rs.%GetData(2)),"class":(cls)}
        if cls="BasketGuard.ReceiptAdvice.Request" {
            set body=##class(BasketGuard.ReceiptAdvice.Request).%OpenId(id)
            set item.correlation=body.Correlation
        }
        if cls="BasketGuard.ReceiptAdvice.Reply" {
            set body=##class(BasketGuard.ReceiptAdvice.Reply).%OpenId(id)
            set item.correlation=body.Correlation,item.outcome=body.Outcome,item.draftId=body.DraftId
        }
        do out.%Push(item)
    }
    quit out
}
}
