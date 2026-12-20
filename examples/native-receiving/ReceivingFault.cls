/// Test-only native fault injection. Never packaged with BasketGuard.
Class BasketGuardSpike.ReceivingFault
{
ClassMethod Forced(body As %String) As %String [ Language = python ]
{
    import sys,iris
    path=iris.gref("^BasketGuard")["home"]+"/python"
    if path not in sys.path:
        sys.path.insert(0,path)
    import basketguard_receiving as receiving
    original=receiving.sco_api
    def writer(op, table, uid, fields):
        original(op,table,uid,fields)
        if op=="Create" and table==receiving.INVENTORY:
            try:
                original(op,table,None,{**fields,"productId":"BG-LAB-NONEXISTENT-PRODUCT"})
            except ValueError as exc:
                raise ValueError("FORCED_NATIVE_FAILURE after actual and first native lot") from exc
            raise ValueError("Unexpected native acceptance of forced invalid row")
    receiving.sco_api=writer
    try:
        return iris.cls("BasketGuard.Receiving").ReceiveJSON(body)
    finally:
        receiving.sco_api=original
}

ClassMethod State(truck As %String, receipt As %String) As %String [ Language = python ]
{
    import sys,iris,json
    path=iris.gref("^BasketGuard")["home"]+"/python"
    if path not in sys.path:
        sys.path.insert(0,path)
    import basketguard_receiving as receiving
    q=lambda sql,*args:[tuple(row) for row in iris.sql.exec(sql,*args)]
    lines=receiving.manifest(q,truck)
    stock,entries=receiving.planning(q,str(iris.cls("BasketGuard.Util").AsOf()),21,
                                     sorted({line["partId"] for line in lines}))
    uid=[r[0] for r in q("SELECT uid FROM SC_Data.ProductInventory WHERE lotNumber='LAB-CANDY-DEC14-001'")]
    n=q("SELECT COUNT(*) FROM BasketGuard_Data.ReceivingReceipt WHERE %EXACT(receiptUid)=?",receipt)[0][0]
    return receiving.canon({"truck":receiving.clean_ship(q,truck),"manifest":lines,
       "lot":[receiving.lot_read(q,uid_) for uid_ in uid],"auditCount":n,
       "stock":stock,"inbound": {part:[list(k)+[v] for k,v in sorted(c.items())] for part,c in entries.items()}})
}

ClassMethod HoldInventory()
{
    tstart
    &sql(LOCK TABLE SC_Data.ProductInventory IN EXCLUSIVE MODE WAIT 2)
    if SQLCODE<0 {
        trollback 1
        quit
    }
    write !,"NATIVE-INVENTORY-EXCLUSIVE",!
    hang 12
    &sql(UNLOCK TABLE SC_Data.ProductInventory IN EXCLUSIVE MODE)
    tcommit
}
}
