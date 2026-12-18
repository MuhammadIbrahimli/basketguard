Class BasketGuard.Probe.Intake
{
ClassMethod Run() [ Language = python ]
{
    import iris, sys, json
    sys.path.insert(0, "/opt/basketguard/python")
    from basketguard_action_chain_plan import snapshot
    q = lambda sql,*a: [tuple(r) for r in iris.sql.exec(sql,*a)]
    run = lambda sql,*a: iris.sql.exec(sql,*a)
    for table in ("SupplyShipment","SupplyShipmentLine","PurchaseOrder","PurchaseOrderLine","Location"):
        print(table, json.dumps(q("SELECT COLUMN_NAME,DATA_TYPE,IS_NULLABLE,COLUMN_DEFAULT FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='SC_Data' AND TABLE_NAME=?",table)))
    at="2026-12-14 08:00:00"
    stk="BG-INTAKE-PROBE-001"
    po="75ec0d2d-690f-4f17-a5a9-0049c7bacb58"
    line=po+"-30"
    print("PO:",json.dumps(q("SELECT p.supplierId,p.shipToLocationId,p.orderStatus,l.productId,l.quantity,l.unitOfMeasure,l.lineNumber,l.status FROM SC_Data.PurchaseOrder p JOIN SC_Data.PurchaseOrderLine l ON l.purchaseOrderId=p.uid WHERE p.uid=? AND l.uid=?",po,line),default=str))
    print("before-shipments",q("SELECT COUNT(*) FROM SC_Data.SupplyShipmentLine WHERE purchaseOrderLineId=?",line))
    _,before=snapshot(q,at,21)
    run("INSERT INTO SC_Data.SupplyShipment (uid,supplierId,status,carrierId,originLocationId,destinationLocationId,actualShipDate,estimatedTimeOfArrival) VALUES (?,?,?,?,?,?,?,?)",stk,"SUP-0002","Shipped","CAR001","SUP-0002","LOC-WARE-001","2026-12-12 08:00:00","2026-12-14 08:00:00")
    run("INSERT INTO SC_Data.SupplyShipmentLine (uid,supplyShipmentId,lineNumber,purchaseOrderLineId,purchaseOrderId,purchaseOrderLineNumber,productId,quantityShipped,unitOfMeasure) VALUES (?,?,?,?,?,?,?,?,?)",stk+"-10",stk,10,line,po,30,"PART001",60,"Each")
    ledger,after=snapshot(q,at,21)
    earlier=[k for k,(t,_) in after.items() if t and before[k][0] and t.date()<before[k][0].date()]
    print("NEW EFFECT:",len(earlier),earlier[:3], q("SELECT uid,status,actualTimeOfArrival FROM SC_Data.SupplyShipment WHERE uid=?",stk))
    run("DELETE FROM SC_Data.SupplyShipmentLine WHERE supplyShipmentId=?",stk)
    run("DELETE FROM SC_Data.SupplyShipment WHERE uid=?",stk)
    assert len(earlier)>0 and snapshot(q,at,21)[1]==before
    print("NATIVE_INTAKE_PROBE:PASS")
}
}
