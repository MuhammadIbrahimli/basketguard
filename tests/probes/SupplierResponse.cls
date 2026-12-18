Class BasketGuard.Probe.SupplierResponse
{

ClassMethod Run()
{
    lock +^BasketGuard("decisions"):10
    if '$test {
        write !,"SUPPLIER_DATE_PROBE:ERROR no decision lock",!
        quit
    }
    set level = $tlevel
    tstart
    try {
        write !,..Inspect(),!
    } catch ex {
        write !,"SUPPLIER_DATE_PROBE:ERROR ",$system.Status.GetErrorText(ex.AsStatus()),!
    }
    while $tlevel > level { trollback 1 }
    lock -^BasketGuard("decisions")
}

ClassMethod Inspect() As %String [ Language = python ]
{
    import json, sys
    import iris
    path = iris.gref("^BasketGuard")["home"] + "/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketguard_journal import Journal, EDIT
    q = lambda sql, *args: [tuple(r) for r in iris.sql.exec(sql, *args)]
    table = "SC_Data.PurchaseOrderLine"
    # Report only schema and public fixture evidence, never unrelated rows.
    for table_name in ("PurchaseOrderLine", "PurchaseOrder", "SupplyShipment"):
        fields = q("SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS "
                   "WHERE TABLE_SCHEMA = 'SC_Data' AND TABLE_NAME = ? ORDER BY ORDINAL_POSITION", table_name)
        print("DATE_SCHEMA", table_name, json.dumps([(n, t) for n, t in fields if "date" in n.lower() or "arrival" in n.lower()]))
        if table_name == "PurchaseOrderLine":
            native_fields = {name.lower(): name for name, t in fields if "timestamp" in str(t).lower() or "date" in str(t).lower()}
    if "requesteddeliverydate" not in native_fields:
        raise RuntimeError("PO line SQL metadata unavailable")
    oid = "75ec0d2d-690f-4f17-a5a9-0049c7bacb58"
    uid = oid + "-30"
    fixture = q("SELECT l.ID, l.lineNumber, l.quantity, l.requestedDeliveryDate, p.requestedDeliveryDate, "
                "l.unitOfMeasure, COALESCE((SELECT SUM(s.quantityShipped) FROM SC_Data.SupplyShipmentLine s "
                "WHERE s.purchaseOrderLineId=l.uid),0) "
                "FROM SC_Data.PurchaseOrderLine l JOIN SC_Data.PurchaseOrder p ON p.uid=l.purchaseOrderId "
                "WHERE p.uid=? AND l.uid=? AND p.supplierId=? AND l.productId=? AND l.lineNumber=? "
                "AND p.orderStatus IN ('Open','PartialShip') AND l.status='Active'",
                oid, uid, "SUP-0002", "PART001", 30)
    if len(fixture) != 1 or int(fixture[0][2] - fixture[0][6]) != 290:
        return "SUPPLIER_DATE_PROBE:STOP supplier response identity/open quantity does not match fixture: " + repr(fixture)
    row, lineno, qty, old_requested, header_requested, uom, shipped = fixture[0]
    opt = next((a["action"] for c in json.loads(iris.cls("BasketGuard.Decisions").CasesJSON())["cases"]
                if c["kind"] == "shortage" and c["objectId"] == "PART001"
                for a in c["options"] if a["action"]["type"] == "expedite"), None)
    if opt is None or opt.get("purchaseOrder") != oid or opt.get("line") != uid or opt.get("supplierId") != "SUP-0002":
        return "SUPPLIER_DATE_PROBE:STOP currently stored shortage choice does not match fixture: " + repr(opt)
    print("SUPPLIER_FIXTURE", oid, uid, lineno, qty, shipped, uom, repr(old_requested), repr(header_requested))
    field = native_fields.get("committeddeliverydate") or native_fields.get("promiseddeliverydate")
    if field is None:
        return "SUPPLIER_DATE_PROBE:STOP PO line has no separate committed/promised delivery field; no mutation attempted"
    requested = "requestedDeliveryDate"
    protected = (field, requested)
    journal = Journal(q, lambda sql, *args: iris.sql.exec(sql, *args))
    before = journal.values(table, str(row), protected)
    target = "2026-12-14 08:00:00"
    if before.get(field) == target:
        target = "2026-12-14 09:00:00"
    original = EDIT[table]
    try:
        # Restrict this method change to the probe process only; no app module changes.
        EDIT[table] = original + (field,)
        journal.update(table, str(row), {field: target})
        after = journal.values(table, str(row), protected)
        if len(journal.entries) != 1 or before[field] == after[field] or after[requested] != before[requested]:
            raise RuntimeError("Promised write touched requested date, or did not write separate field")
        journal.undo(journal.entries)
        restored = journal.values(table, str(row), protected)
        if restored != before:
            raise RuntimeError("Separate promise did not restore exactly")
        print("PROMISE_BEFORE_AFTER_UNDO", json.dumps([before, after, restored], default=str))
    finally:
        EDIT[table] = original
    return "SUPPLIER_DATE_PROBE:PASS exact native identity and separate " + field + " write/reverse"
}
}
