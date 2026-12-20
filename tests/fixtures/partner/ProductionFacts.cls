/// Test-only reader; not in the product package.
Class BasketGuard.Tests.PartnerProductionFacts
{
ClassMethod Hosts() As %DynamicArray
{
    set result=[]
    set prod=##class(Ens.Config.Production).%OpenId("SC.Core.BP.SCDefaultProduction")
    if '$isobject(prod) quit result
    for i=1:1:prod.Items.Count() {
        set item=prod.Items.GetAt(i)
        do result.%Push({"name":(item.Name),"class":(item.ClassName),"enabled":(+item.Enabled),"pool":(+item.PoolSize),"settings":(item.Settings.Count())})
    }
    quit result
}

ClassMethod Trace(session As %Integer) As %DynamicArray
{
    set rows=[]
    set st=##class(%SQL.Statement).%ExecDirect(,"SELECT SourceConfigName,TargetConfigName,MessageBodyClassName,MessageBodyId FROM Ens.MessageHeader WHERE SessionId = ? ORDER BY ID",session)
    if '$isobject(st) quit rows
    while st.%Next() {
        set cls=st.%GetData(3),id=st.%GetData(4)
        set row={"source":(st.%GetData(1)),"target":(st.%GetData(2)),"bodyClass":(cls),"bodyId":(id)}
        if cls="BasketGuard.PartnerProduction.Request" {
            set msg=##class(BasketGuard.PartnerProduction.Request).%OpenId(id)
            if $isobject(msg) set row.correlation=msg.Correlation
        }
        if cls="BasketGuard.PartnerProduction.Reply" {
            set msg=##class(BasketGuard.PartnerProduction.Reply).%OpenId(id)
            if $isobject(msg) set row.correlation=msg.Correlation,row.outcome=msg.Outcome,row.session=msg.TraceSession
        }
        do rows.%Push(row)
    }
    quit rows
}

ClassMethod Replay(correlation As %String) As %DynamicObject
{
    set sc=##class(Ens.Director).CreateBusinessService("BG Local Partner Despatch Intake",.service)
    if $$$ISERR(sc) quit {"state":"not-dispatched"}
    set input=##class(BasketGuard.PartnerProduction.Request).%New(),input.Correlation=correlation
    set sc=service.ProcessInput(input,.output)
    if $$$ISERR(sc)||'$isobject($get(output)) quit {"state":"not-dispatched"}
    quit {"state":(output.Outcome),"session":(output.TraceSession)}
}

ClassMethod Collision(enable As %Boolean) As %Status
{
    set name="BG Local Partner Despatch Intake",cls="BasketGuard.Weather.Service"
    set prod=##class(Ens.Config.Production).%OpenId("SC.Core.BP.SCDefaultProduction")
    if '$isobject(prod) quit $$$ERROR($$$GeneralError,"SCO config missing")
    if enable {
        set i=##class(Ens.Config.Item).%New(),i.Name=name,i.ClassName=cls,i.Enabled=0
        do prod.Items.Insert(i)
    } else {
        for k=prod.Items.Count():-1:1 {
            set i=prod.Items.GetAt(k)
            if (i.Name=name)&&(i.ClassName=cls) do prod.Items.RemoveAt(k)
        }
    }
    set sc=prod.%Save() quit:$$$ISERR(sc) sc
    quit prod.SaveToClass()
}

/// Disposable fixture standing in for explicit admin clicks. Never packaged.
ClassMethod ConfigureHosts(enable As %Boolean) As %Status
{
    set prod=##class(Ens.Config.Production).%OpenId("SC.Core.BP.SCDefaultProduction")
    if '$isobject(prod) quit $$$ERROR($$$GeneralError,"SCO config missing")
    set found=0
    for i=prod.Items.Count():-1:1 {
        set item=prod.Items.GetAt(i)
        set intake=(item.Name="BG Local Partner Despatch Intake")
        if intake||(item.Name="BG Local Partner Despatch Receiver") {
            set expected=$select(intake:"BasketGuard.PartnerProduction.Service",1:"BasketGuard.PartnerProduction.Operation")
            if enable||(item.ClassName'=expected) {
                set found=1
            } else {
                do prod.Items.RemoveAt(i)
            }
        }
    }
    if found quit $$$ERROR($$$GeneralError,"Unexpected test-owned host")
    if enable {
        for role="Intake","Receiver" {
            set item=##class(Ens.Config.Item).%New()
            set item.Name="BG Local Partner Despatch "_role
            set item.ClassName=$select(role="Intake":"BasketGuard.PartnerProduction.Service",1:"BasketGuard.PartnerProduction.Operation")
            set item.Enabled=1,item.PoolSize=$select(role="Intake":0,1:1)
            do prod.Items.Insert(item)
        }
    }
    set sc=prod.%Save() quit:$$$ISERR(sc) sc
    set sc=prod.SaveToClass() quit:$$$ISERR(sc) sc
    quit ##class(Ens.Director).UpdateProduction(10,1)
}
}
