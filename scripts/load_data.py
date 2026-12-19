"""Load the CrunchCo contest CSVs into SCO's SC_Data tables.

Inside IRIS (embedded Python, as the installer runs it) the data goes in through SCO's own
loader, SC.Core.Util.DataLoader.LoadData. That loader skips BOM.csv and leaves a few columns
empty (location latitude/longitude, lot numbers, shipment transport mode and last position),
so those rows and fields are then written through SCO's Data Model API (datamodelAPI.impl,
via BasketGuard.DataApi), never by SQL. PLAN below is the CSV-to-column mapping used to
check the result and fill the gaps.

From the host (the intersystems-irispython driver, IRIS_HOST etc.) there is no in-process
SCO loader, so the same PLAN is loaded with SQL INSERTs. Re-running is safe either way.
"""
import csv, os, sys

DATA = os.environ.get("BG_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))

def ts(v):
    v = (v or "").strip()
    if not v:
        return None
    return v + " 00:00:00" if len(v) == 10 else v

def num(v):
    v = (v or "").strip()
    return float(v) if v else None

def txt(v):
    v = (v or "").strip()
    return v or None

def yesno(v):
    return 1 if (v or "").strip().upper() in ("YES", "Y", "TRUE", "1") else 0

# (csv file, SC_Data table, [(csv header, column, converter)])
PLAN = [
    ("locations.csv", "Location", [("ID","uid",txt),("Name","name",txt),("Type","type",txt),("Status","status",txt),
        ("Street","street",txt),("City","city",txt),("State","stateProvince",txt),("Country","country",txt),
        ("Zip","postalCode",txt),("Coordinates","coordinates",txt)]),
    ("carriers.csv", "Carrier", [("ID","uid",txt),("Name","name",txt),("Type","type",txt),("Status","status",txt)]),
    ("suppliers.csv", "Supplier", [("ID","uid",txt),("Name","name",txt),("Type","type",txt),("Status","status",txt),
        ("PrimaryLocation","primaryLocationId",txt)]),
    ("customers.csv", "Customer", [("ID","uid",txt),("Name","name",txt),("Type","type",txt),("Status","status",txt),
        ("PrimaryLocation","primaryLocationId",txt)]),
    ("products.csv", "Product", [("ID","uid",txt),("Name","name",txt),("Type","type",txt),("Brand","productBrand",txt),
        ("Category","productCategory",txt),("Family","productFamily",txt)]),
    ("BOM.csv", "BOM", [("bomid","uid",txt),("ProductId","productId",txt),("ItemId","itemId",txt),
        ("Parent Item Id","parentItemId",txt),("Quantity","quantity",num),("Unit of Measure","unitOfMeasure",txt),
        ("Is Alternate","isAlternate",yesno),("SubstituteFor","substituteFor",txt)]),
    ("inventoryThresholds.csv", "InventoryThreshold", [("id","uid",txt),("LocationId","siteLocationId",txt),
        ("ProductId","productId",txt),("UpperThreshold","quantityUpperThreshold",num),("LowerThreshold","quantityLowerThreshold",num)]),
    ("productInventory.csv", "ProductInventory", [("id","uid",txt),("LocationId","siteLocationId",txt),("ProductId","productId",txt),
        ("Quantity","quantity",num),("UoM","quantityUom",txt),("ExpirationDate","expirationDate",ts),("id","lotNumber",txt)]),
    ("demandPlan.csv", "DemandPlan", [("ID","uid",txt),("Product","productId",txt),("Location","locationId",txt),
        ("StartDate","startDate",ts),("PeriodLength","timeFrameDays",num),("Quantity","quantity",num),("QuantityUOM","quantityUom",txt)]),
    ("purchaseOrders.csv", "PurchaseOrder", [("ID","uid",txt),("SupplierId","supplierId",txt),("Status","orderStatus",txt),
        ("PlacedDate","orderPlacedDate",ts),("ShipTo","shipToLocationId",txt),("OrderValue","orderValue",num),
        ("ValueCurrency","orderCurrency",txt),("RequestShipDate","requestedShipDate",ts),("RequestedDeliveryDate","requestedDeliveryDate",ts)]),
    ("purchaseOrderLines.csv", "PurchaseOrderLine", [("ID","uid",txt),("OrderId","purchaseOrderId",txt),("lineNumber","lineNumber",txt),
        ("ProductId","productId",txt),("Quantity","quantity",num),("UoM","unitOfMeasure",txt),("Status","status",txt),
        ("Value","value",num),("Currency","valueCurrency",txt)]),
    ("salesOrders.csv", "SalesOrder", [("ID","uid",txt),("CustomerId","customerId",txt),("Status","orderStatus",txt),
        ("PlacedDate","orderPlacedDate",ts),("ShipTo","shipToLocationId",txt),("OrderValue","orderValue",num),("ValueCurrency","orderCurrency",txt),
        ("RequestShipDate","requestedShipDate",ts),("RequestedDeliveryDate","requestedDeliveryDate",ts),
        ("CommittedShipDate","committedShipDate",ts),("CommittedDeliveryDate","committedDeliveryDate",ts)]),
    ("salesOrderLines.csv", "SalesOrderLine", [("ID","uid",txt),("OrderId","salesOrderId",txt),("lineNumber","lineNumber",txt),
        ("ProductId","productId",txt),("Quantity","quantity",num),("UoM","unitOfMeasure",txt),("Status","status",txt),
        ("Value","value",num),("Currency","valueCurrency",txt)]),
    ("supplyShipments.csv", "SupplyShipment", [("ID","uid",txt),("SupplierId","supplierId",txt),("Status","status",txt),("CarrierID","carrierId",txt),
        ("OriginId","originLocationId",txt),("DestinationId","destinationLocationId",txt),("ShipDate","actualShipDate",ts),
        ("ETA","estimatedTimeOfArrival",ts),("DeliveryDate","actualTimeOfArrival",ts),("RequestedDeliveryDate","requestedTimeOfArrival",ts),
        ("CommittedDeliveryDate","committedTimeOfArrival",ts),("TransportMode","transportMode",txt),("LatestCoordinate","latestCoordinate",txt)]),
    ("supplyShipmentLines.csv", "SupplyShipmentLine", [("ID","uid",txt),("ShipmentId","supplyShipmentId",txt),("lineNumber","lineNumber",txt),
        ("OrderLineId","purchaseOrderLineId",txt),("OrderId","purchaseOrderId",txt),("OrderLineNumber","purchaseOrderLineNumber",txt),
        ("ProductId","productId",txt),("Quantity","quantityShipped",num),("UoM","unitOfMeasure",txt)]),
    ("salesShipments.csv", "SalesShipment", [("ID","uid",txt),("CustomerId","customerId",txt),("Status","status",txt),("CarrierID","carrierId",txt),
        ("OriginId","originLocationId",txt),("DestinationId","destinationLocationId",txt),("ShipDate","actualShipDate",ts),
        ("ETA","estimatedTimeOfArrival",ts),("DeliveryDate","actualTimeOfArrival",ts),("RequestedDeliveryDate","requestedTimeOfArrival",ts),
        ("CommittedDeliveryDate","committedTimeOfArrival",ts),("TransportMode","transportMode",txt),("LatestCoordinate","latestCoordinate",txt)]),
    ("salesShipmentLines.csv", "SalesShipmentLine", [("ID","uid",txt),("ShipmentId","salesShipmentId",txt),("lineNumber","lineNumber",txt),
        ("OrderLineId","salesOrderLineId",txt),("OrderId","salesOrderId",txt),("OrderLineNumber","salesOrderLineNumber",txt),
        ("ProductId","productId",txt),("Quantity","quantityShipped",num),("UoM","unitOfMeasure",txt)]),
]

class DB:
    def __init__(self):
        import iris
        if hasattr(iris, "sql"):          # embedded Python inside IRIS
            self.iris, self.conn = iris, None
        else:                              # native driver from the host
            self.conn = iris.connect(os.environ.get("IRIS_HOST", "localhost"), int(os.environ.get("IRIS_PORT", "1972")),
                                     os.environ.get("IRIS_NAMESPACE", "SC"), os.environ.get("IRIS_USER", "superuser"),
                                     os.environ.get("IRIS_PASSWORD", "SYS"))
            self.cur = self.conn.cursor()
    def exec(self, sql, args=()):
        if self.conn is None:
            try:
                return list(self.iris.sql.exec(sql, *args))
            except Exception as e:
                if getattr(e, "sqlcode", None) == 100:   # e.g. DELETE on an empty table
                    return []
                raise
        self.cur.execute(sql, list(args))
        try:
            return self.cur.fetchall()
        except Exception:
            return []
    def many(self, table, names, rows):
        if self.conn is None:
            # Embedded Python passes None as an empty string, which date and number
            # columns reject, so leave empty fields out of each INSERT (they become NULL).
            stmts = {}
            for r in rows:
                keep = tuple(i for i, v in enumerate(r) if v is not None)
                if keep not in stmts:
                    cols = [names[i] for i in keep]
                    stmts[keep] = self.iris.sql.prepare(
                        f"INSERT INTO SC_Data.{table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})")
                stmts[keep].execute(*[r[i] for i in keep])
        else:
            sql = f"INSERT INTO SC_Data.{table} ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})"
            self.cur.executemany(sql, rows)
            self.conn.commit()

def main_sco(db):
    """SCO's loader first, then the rows and fields it leaves out, through SCO's Data API."""
    import json
    iris = db.iris
    loader = iris.cls("SC.Core.Util.DataLoader")
    loader.DeleteAll()
    loader.LoadData(os.path.join(DATA, ""))
    api = iris.cls("BasketGuard.DataApi")
    log = iris.gref("^BasketGuard")
    log.kill(["loadLog"])

    def say(text):
        print(text)
        n = (log.get(["loadLog"]) or 0) + 1
        log[["loadLog"]] = n
        log[["loadLog", n]] = text

    def iso(v, k=""):
        if k == "isAlternate":            # a boolean in SCO's model
            return bool(v)
        return v.replace(" ", "T") if isinstance(v, str) and len(v) == 19 and v[10] == " " else v

    for fname, table, cols in PLAN:
        with open(os.path.join(DATA, fname), newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        want = {}
        for r in rows:
            vals = {c: conv(r.get(h)) for h, c, conv in cols}
            if table == "Location" and r.get("Coordinates"):
                lat, lon = [x.strip() for x in r["Coordinates"].split(",")]
                vals["latitude"], vals["longitude"] = lat, lon   # text columns in SCO's model
            want[vals["uid"]] = vals
        names = sorted({c for v in want.values() for c in v if c != "uid"})
        have = {r[0]: dict(zip(names, r[1:])) for r in db.exec(f"SELECT uid, {', '.join(names)} FROM SC_Data.{table}")}
        created = filled = 0
        for uid, vals in want.items():
            if uid not in have:
                body = {k: iso(v, k) for k, v in vals.items() if v is not None}
                err = api.Call("Create", table, "", json.dumps(body))
                if err:
                    say(f"{table} {uid}: {err}")
                    raise SystemExit(1)
                created += 1
                continue
            gap = {k: iso(v, k) for k, v in vals.items() if k != "uid" and v is not None and have[uid].get(k) in (None, "")}
            if gap:
                err = api.Call("Update", table, uid, json.dumps(gap))
                if err:
                    say(f"{table} {uid}: {err}")
                    raise SystemExit(1)
                filled += 1
        n = db.exec(f"SELECT COUNT(*) FROM SC_Data.{table}")[0][0]
        status = "ok" if n == len(rows) else "MISMATCH"
        say(f"{table:20s} csv={len(rows):5d} loaded={n:5d} {status}"
            + (f"  (Data API: {created} created, {filled} filled)" if created or filled else ""))
        if n != len(rows):
            sys.exit(1)


def main():
    db = DB()
    if db.conn is None and db.iris.cls("%Dictionary.CompiledClass")._ExistsId("SC.Core.Util.DataLoader"):
        return main_sco(db)
    for _, table, _ in reversed(PLAN):
        db.exec(f"DELETE FROM SC_Data.{table}")
    for fname, table, cols in PLAN:
        with open(os.path.join(DATA, fname), newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        out = []
        for r in rows:
            vals = [conv(r.get(h)) for h, _, conv in cols]
            if table == "Location" and r.get("Coordinates"):
                lat, lon = [x.strip() for x in r["Coordinates"].split(",")]
                vals += [float(lat), float(lon)]
            out.append(vals)
        names = [c for _, c, _ in cols] + (["latitude", "longitude"] if table == "Location" else [])
        if table == "Location":
            out = [v if len(v) == len(names) else v + [None, None] for v in out]
        db.many(table, names, out)
        n = db.exec(f"SELECT COUNT(*) FROM SC_Data.{table}")[0][0]
        status = "ok" if n == len(rows) else "MISMATCH"
        print(f"{table:20s} csv={len(rows):5d} loaded={n:5d} {status}")
        if n != len(rows):
            sys.exit(1)

if __name__ == "__main__":
    main()
