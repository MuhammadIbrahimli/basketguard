"""Disposable-only checkout. Discover native shipment/inventory columns through IRIS."""
import json
import subprocess
import replay as r

def native_python(body):
    import base64
    encoded=base64.b64encode(body.encode()).decode()
    p=subprocess.run(["docker","compose","exec","-T","sco","/usr/irissys/bin/irispython","-c",
                      "import base64; exec(base64.b64decode('"+encoded+"'))"],text=True,capture_output=True,check=True,timeout=30)
    print(p.stdout)

native_python("""
import iris, json
q=lambda sql,*args: [list(row) for row in iris.sql.exec(sql,*args)]
uid='d9882c88-e199-4d8b-a7c6-42243814230c'
print('SCHEMA '+json.dumps({t:q("SELECT column_name,data_type FROM INFORMATION_SCHEMA.COLUMNS WHERE lower(table_schema)='sc_data' AND lower(table_name)=? ORDER BY ordinal_position",t.lower()) for t in ('SupplyShipment','SupplyShipmentLine','ProductInventory','PurchaseOrderLine')},default=str))
print('TRUCK '+json.dumps(q("SELECT uid,supplierId,status,destinationLocationId,actualShipDate,requestedTimeOfArrival,estimatedTimeOfArrival,committedTimeOfArrival,actualTimeOfArrival FROM SC_Data.SupplyShipment WHERE uid=?",uid),default=str))
print('LINES '+json.dumps(q("SELECT uid, productId, purchaseOrderLineId, quantityShipped, unitOfMeasure FROM SC_Data.SupplyShipmentLine WHERE supplyShipmentId=?",uid),default=str))
print('LOTS '+json.dumps(q("SELECT TOP 3 uid, productId, siteLocationId, lotNumber, expirationDate, quantity, unitOfMeasure, status FROM SC_Data.ProductInventory WHERE productId='PART001'"),default=str))
""")
