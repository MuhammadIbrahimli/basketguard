"""Read metadata from the disposable CI install; never contact a partner."""
import iris

def show(label, sql, *params):
    print("BG_SCHEMA", label)
    try:
        for row in iris.sql.exec(sql, *params):
            print("|".join("" if v is None else str(v) for v in row))
    except Exception as e:
        print("BG_SCHEMA_QUERY_ERROR", str(e))

names = ("SalesOrder","SalesOrderLine","SalesShipment","SalesShipmentLine","OutboundShipment","OutboundShipmentLine","Location","Customer","OutboundDocument","EDIMessage","ProductInventory")
for table in names:
    show(table, "SELECT COLUMN_NAME,DATA_TYPE,IS_NULLABLE,COLUMN_DEFAULT FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='SC_Data' AND TABLE_NAME=? ORDER BY ORDINAL_POSITION", table)
for cls in ("SalesOrder","SalesOrderLine","SalesShipment","SalesShipmentLine","OutboundShipment","OutboundShipmentLine"):
    qname = "SC.Data." + cls
    show(qname + " properties", "SELECT Name,Type,Required,Parameters,Relationship,Cardinality,Inverse FROM %Dictionary.CompiledProperty WHERE parent = ? ORDER BY Name", qname)
    show(qname + " indexes", "SELECT Name,Properties,Unique,IdKey FROM %Dictionary.CompiledIndex WHERE parent = ? ORDER BY Name", qname)
show("candidate classes", "SELECT Name FROM %Dictionary.CompiledClass WHERE Name %STARTSWITH 'SC.' AND (Name LIKE '%SalesShipment%' OR Name LIKE '%Outbound%' OR Name LIKE '%ShipmentApi%') ORDER BY Name")
show("native document tables", "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA='SC_Data' AND (TABLE_NAME LIKE '%Document%' OR TABLE_NAME LIKE '%EDI%')")
show("sample sales orders", "SELECT TOP 2 * FROM SC_Data.SalesOrder")
show("sample sales shipments", "SELECT TOP 2 * FROM SC_Data.SalesShipment")
show("sample shipment lines", "SELECT TOP 2 * FROM SC_Data.SalesShipmentLine")
print("BG_CHAIN_SCHEMA_OK")
