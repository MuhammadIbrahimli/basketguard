"""Load the CrunchCo contest CSVs into SCO's SC_Data tables.

Runs inside the SCO container with InterSystems embedded Python (irispython),
or on the host with the intersystems-irispython driver (set IRIS_HOST etc).
The CSV headers differ from SC_Data column names, so the mapping is explicit.
Re-running is safe: each table is cleared before it is loaded.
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

def main():
    db = DB()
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
