/// Disposable CI-only experiment. No public route, no Resolve/call action.
Class BasketGuardSpike.SAM.Shortage
{
ClassMethod Wait(asOf As %String, part As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %Status
{
    // The unmodified baseline still runs through native SAM validation and impact.
    quit $$$OK
}

ClassMethod Early(asOf As %String, part As %String, uid As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %Status
{
    set stage="lookup source line"
    try {
        set found=snapshot.Query("SELECT uid FROM SC_Data.SupplyShipmentLine WHERE supplyShipmentId=? AND productId=?",[(uid),(part)])
        if (found.%SQLCODE<0)||'found.%Next() throw ##class(%Exception.General).%New("No in-transit line matches this SKU")
        set stage="update hypothetical estimated arrival"
        // Native estimate ONLY in the snapshot. No actual, committed or requested field is changed.
        set p=[(asOf),(uid)]
        set r=snapshot.Query("UPDATE SC_Data.SupplyShipment SET estimatedTimeOfArrival = ? WHERE uid = ? AND actualTimeOfArrival IS NULL",p)
        if r.%SQLCODE<0 throw ##class(%Exception.General).%New(r.%Message)
        if r.%ROWCOUNT'=1 throw ##class(%Exception.General).%New("Expected one updated shipment")
    } catch ex {
        set failed=$system.Status.GetErrorText(ex.AsStatus())
    }
    if $data(failed) quit $$$ERROR($$$GeneralError,"Early SAM "_stage_": "_failed)
    quit $$$OK
}

ClassMethod Buy(asOf As %String, part As %String, supplier As %String, units As %String, arrives As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %Status
{
    if +units'>0 quit $$$ERROR($$$GeneralError,"Missing positive quantity for hypothetical purchase")
    set stage="load native price"
    try {
        set p=[(supplier),(part)]
        set priced=snapshot.Query("SELECT l.unitOfMeasure, l.valueCurrency, l.value, l.quantity FROM SC_Data.PurchaseOrderLine l JOIN SC_Data.PurchaseOrder o ON o.uid=l.purchaseOrderId WHERE o.supplierId=? AND l.productId=? AND l.quantity>0 AND l.value>0 AND l.unitOfMeasure IS NOT NULL AND l.valueCurrency IS NOT NULL ORDER BY o.orderPlacedDate DESC,l.uid DESC",p)
        if priced.%SQLCODE<0 throw ##class(%Exception.General).%New(priced.%Message)
        if 'priced.%Next() throw ##class(%Exception.General).%New("No native purchase history for chosen SKU/supplier")
        set unit=priced.%GetData(1), currency=priced.%GetData(2), price=$fnumber(priced.%GetData(3)/priced.%GetData(4)*units,"",2)
        if currency'="USD" throw ##class(%Exception.General).%New("Expected USD pricing in contest fixture")
        set id="BG-PO-SAM-"_$system.Util.CreateGUID(), lineId=id_"-10"
        set stage="insert hypothetical purchase"
        set p=[(id),(supplier),"Open","LOC-WARE-001",(asOf),(currency),(price),(arrives),(arrives)]
        set r=snapshot.Query("INSERT INTO SC_Data.PurchaseOrder(uid,supplierId,orderStatus,shipToLocationId,orderPlacedDate,orderCurrency,orderValue,requestedShipDate,requestedDeliveryDate) VALUES (?,?,?,?,?,?,?,?,?)",p)
        if r.%SQLCODE<0 throw ##class(%Exception.General).%New(r.%Message)
        if r.%ROWCOUNT'=1 throw ##class(%Exception.General).%New("Expected one hypothetical purchase")
        set stage="insert hypothetical purchase line"
        set p=[(lineId),(id),10,(part),(units),(unit),"Active",(currency),(price)]
        set r=snapshot.Query("INSERT INTO SC_Data.PurchaseOrderLine(uid,purchaseOrderId,lineNumber,productId,quantity,unitOfMeasure,status,valueCurrency,value) VALUES (?,?,?,?,?,?,?,?,?)",p)
        if r.%SQLCODE<0 throw ##class(%Exception.General).%New(r.%Message)
        if r.%ROWCOUNT'=1 throw ##class(%Exception.General).%New("Expected one hypothetical purchase line")
    } catch ex {
        set failed=$system.Status.GetErrorText(ex.AsStatus())
    }
    if $data(failed) quit $$$ERROR($$$GeneralError,"Buy SAM "_stage_": "_failed)
    quit $$$OK
}

ClassMethod Valid(part As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %Boolean
{
    set r=snapshot.Query("SELECT uid FROM SC_Data.Product WHERE uid = ?",[(part)])
    quit (r.%SQLCODE=0)&&r.%Next()
}

ClassMethod Cost(part As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %String
{
    try {
        set p=["BG-PO-SAM-%",(part)]
        set r=snapshot.Query("SELECT value FROM SC_Data.PurchaseOrderLine WHERE purchaseOrderId LIKE ? AND productId=?",p)
        if r.%SQLCODE<0 throw ##class(%Exception.General).%New(r.%Message)
        set ans=0
        while r.%Next() { set ans=ans+(+r.%GetData(1)) }
    } catch ex {
        throw ##class(%Exception.General).%New("SAM cost: "_$system.Status.GetErrorText(ex.AsStatus()))
    }
    quit ans
}

ClassMethod Ready(asOf As %String, part As %String, ctx As %DynamicObject, snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot) As %String
{
    try {
        set queries = [].%FromJSON(..QueryList(asOf)), payload = []
        for i=0:1:queries.%Size()-1 {
            set q=queries.%Get(i), rows=[]
            if q.%Get(1)'="" set rows=[].%FromJSON(..SnapshotRows(snapshot,q.%Get(1),"[]"))
            do payload.%Push({"query": (q.%Get(0)), "rows": (rows)})
        }
        set ans=..ReadyCalc(asOf,part,payload.%ToJSON())
    } catch ex {
        throw ##class(%Exception.General).%New("SAM ready: "_$system.Status.GetErrorText(ex.AsStatus()))
    }
    quit ans
}

/// Build the actual read-only planning queries. The ledger issues this finite
/// fixed query list even when each receives no rows.
ClassMethod QueryList(asOf As %String) As %String [ Language = python ]
{
    import json
    import re
    import sys
    path = "/opt/basketguard/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketguard_action_chain_plan import snapshot as plan
    original = []

    def record(sql, *params):
        if params or not sql.upper().startswith("SELECT "):
            raise AssertionError("Snapshot ledger query list has changed")
        # Readiness consumes ledger stock, inbound and order/BOM rows only.
        # This exact query runs only to value expiring lots, not to determine
        # what can ship. Purchase cost is separately read from the exact native
        # scenario line in Cost(). Do not run the unrelated snapshot GROUP BY.
        if sql == ("SELECT %EXACT(productId), SUM(value), SUM(quantity) FROM SC_Data.PurchaseOrderLine "
                   "WHERE quantity > 0 GROUP BY %EXACT(productId)"):
            original.append([sql, ""])
            return []
        native = re.sub(r"%EXACT\(([A-Za-z][A-Za-z0-9_.]*)\)", r"\1", sql)
        original.append([sql, native])
        return []

    plan(record, asOf, 21)
    return json.dumps(original)
}

ClassMethod SnapshotRows(snapshot As SC.Core.Analytics.SAM.Data.Internal.Snapshot, sql As %String, args As %String) As %String
{
    try {
        set p=[].%FromJSON(args), r=snapshot.Query(sql,p)
        if r.%SQLCODE<0 throw ##class(%Exception.General).%New(r.%Message)
        set out=[], width=r.%ResultColumnCount
        while r.%Next() {
            set row=[]
            for col=1:1:width { do row.%Push(r.%GetData(col),"string") }
            do out.%Push(row)
        }
    } catch ex {
        throw ##class(%Exception.General).%New($extract(sql,1,150)_": "_$system.Status.GetErrorText(ex.AsStatus()))
    }
    quit out.%ToJSON()
}

ClassMethod ReadyCalc(asOf As %String, part As %String, payload As %String) As %String [ Language = python ]
{
    import json
    import sys
    import iris
    path = "/opt/basketguard/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketguard_action_chain_plan import snapshot as plan
    from basketguard_logic import dt

    frames = iter(json.loads(payload)) if payload else None

    def q(sql, *params):
        if frames is None:
            return [tuple(row) for row in iris.sql.exec(sql, *params)]
        frame = next(frames)
        if frame["query"] != sql or params:
            raise AssertionError("Snapshot ledger query sequence changed")
        records = frame["rows"]
        if sql.endswith("FROM SC_Data.BOM"):
            for row in records:
                row[3] = int(row[3] or 0)
        return [tuple(row) for row in records]

    ledger, dates = plan(q, asOf, 21)
    if frames is not None and next(frames, None) is not None:
        raise AssertionError("Unused snapshot query")
    use = {p for p, ingredients in ledger["bom"].items() if any(i == part for i, _ in ingredients)}
    today = dt(asOf).date()
    return str(sum(1 for order in ledger["orders"].values()
                   if any(p in use for p, _ in order["lines"])
                   and dates[order["order"]][0] is not None
                   and dates[order["order"]][0].date() <= today))
}

/// Native operational fields are read back before and after comparison.
ClassMethod SourceReceipt(uid As %String, part As %String, asOf As %String) As %String
{
    set o = {}
    set r=##class(%SQL.Statement).%ExecDirect(,"SELECT estimatedTimeOfArrival,requestedTimeOfArrival,committedTimeOfArrival,actualTimeOfArrival FROM SC_Data.SupplyShipment WHERE uid = ?",uid)
    if (r.%SQLCODE<0)||'r.%Next() quit ""
    set o.estimate=r.%GetData(1),o.requested=r.%GetData(2),o.committed=r.%GetData(3),o.actual=r.%GetData(4)
    set r=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*),COALESCE(SUM(quantity),0) FROM SC_Data.PurchaseOrderLine WHERE productId = ?",part)
    if (r.%SQLCODE<0)||'r.%Next() quit ""
    set o.orderLines=+r.%GetData(1),o.orderQuantity=+r.%GetData(2)
    set r=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*),COALESCE(SUM(quantity),0) FROM SC_Data.ProductInventory WHERE productId = ?",part)
    if (r.%SQLCODE<0)||'r.%Next() quit ""
    set o.inventoryLots=+r.%GetData(1),o.inventoryQuantity=+r.%GetData(2)
    set r=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM SC_Data.SalesShipment")
    if (r.%SQLCODE<0)||'r.%Next() quit ""
    set o.salesShipments=+r.%GetData(1)
    set o.ready=+..ReadyCalc(asOf,part,"")
    quit o.%ToJSON()
}
}
