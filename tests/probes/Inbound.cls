Class BasketGuard.Probe.Inbound
{
ClassMethod Run() [ Language = python ]
{
    import iris, sys, json
    sys.path.insert(0, "/opt/basketguard/python")
    from basketguard_action_chain_plan import snapshot
    from basketguard_journal import Journal
    from basketguard_logic import dt
    q = lambda sql,*a: [tuple(r) for r in iris.sql.exec(sql,*a)]
    run = lambda sql,*a: iris.sql.exec(sql,*a)
    uid, asof = "99571a54-2447-4517-bc51-04cd31d803c3", "2026-12-15 08:00:00"
    table, field = "SC_Data.SupplyShipment", "estimatedTimeOfArrival"
    rows = q("SELECT ID, supplierId, status, destinationLocationId, estimatedTimeOfArrival, actualTimeOfArrival, requestedTimeOfArrival, committedTimeOfArrival FROM SC_Data.SupplyShipment WHERE uid=?",uid)
    assert len(rows)==1, rows
    row = rows[0]
    assert row[1:4] == ("SUP-0003","Shipped","LOC-WARE-001"), row
    assert dt(row[4]) == dt("2026-12-15 09:00:00") and not row[5], row
    lines=q("SELECT uid,productId,quantityShipped,purchaseOrderId,purchaseOrderLineId FROM SC_Data.SupplyShipmentLine WHERE supplyShipmentId=?",uid)
    assert len(lines)==1 and str(lines[0][2])=="460", lines
    assert lines[0][0]==uid+"-10" and lines[0][1]=="PART004" and lines[0][3]=="66626c0f-4cc3-4d36-ab54-1431ec46b3b1" and lines[0][4]==lines[0][3]+"-10", lines
    old, before = snapshot(q,asof,21)
    journal=Journal(q,run)
    journal.update(table,str(row[0]),{field:"2026-12-22 09:00:00"})
    _, after = snapshot(q,asof,21)
    changed = [k for k, (d,_) in before.items() if d and after[k][0] and d.date()<after[k][0].date()]
    missed = [k for k in changed if before[k][0].date() <= old["orders"][k]["shipBy"].date() < after[k][0].date()]
    journal.undo(journal.entries)
    restored=q("SELECT ID, supplierId, status, destinationLocationId, estimatedTimeOfArrival, actualTimeOfArrival, requestedTimeOfArrival, committedTimeOfArrival FROM SC_Data.SupplyShipment WHERE uid=?",uid)
    assert restored == rows, restored
    assert snapshot(q,asof,21)[1] == before
    assert changed, len(missed)
    print("INBOUND_PROBE:PASS", json.dumps({"slower":len(changed),"missed":len(missed), "first":changed[:2]}))
}
}
