"""Exact, narrowly scoped changes made by a BasketGuard decision.

Callers own the surrounding IRIS transaction. Never use client-supplied ledgers.
Undo checks the saved after-image first instead of overwriting someone else's edit.
"""
from datetime import date, datetime, time
from decimal import Decimal

KEYS = {
    "BasketGuard_Data.ZoneSlot": ("productId", "zoneId"),
    "BasketGuard_Data.Zone": ("zoneId",),
    "SC_Data.ProductInventory": ("uid",),
    "SC_Data.PurchaseOrder": ("uid",),
    "SC_Data.PurchaseOrderLine": ("uid",),
    "SC_Data.SupplyShipment": ("uid",),
    "SC_Data.SupplyShipmentLine": ("uid",),
    "SC_Data.SalesShipment": ("uid",),
    "SC_Data.SalesShipmentLine": ("uid",),
}
EDIT = {
    "BasketGuard_Data.ZoneSlot": ("shareOfStock",),
    "BasketGuard_Data.Zone": ("freeCapacityUnits",),
    "SC_Data.ProductInventory": ("status",),
    "SC_Data.PurchaseOrderLine": ("requestedDeliveryDate",),
    "SC_Data.SupplyShipment": ("estimatedTimeOfArrival",),
}
CREATE = {
    "SC_Data.SupplyShipment": ("uid", "supplierId", "status", "carrierId", "originLocationId",
                               "destinationLocationId", "actualShipDate", "estimatedTimeOfArrival", "notifyCarrier"),
    "SC_Data.SupplyShipmentLine": ("uid", "supplyShipmentId", "lineNumber", "purchaseOrderLineId",
                                   "purchaseOrderId", "purchaseOrderLineNumber", "productId", "quantityShipped", "unitOfMeasure"),
    "SC_Data.SalesShipment": ("uid", "customerId", "status", "originLocationId", "destinationLocationId",
                              "notifyCarrier", "notes"),
    "SC_Data.SalesShipmentLine": ("uid", "salesShipmentId", "lineNumber", "salesOrderId", "salesOrderLineId",
                                  "salesOrderLineNumber", "productId", "quantityShipped", "unitOfMeasure"),
    "BasketGuard_Data.ZoneSlot": ("productId", "zoneId", "shareOfStock"),
    "SC_Data.PurchaseOrder": ("uid", "supplierId", "orderStatus", "orderPlacedDate", "shipToLocationId",
                              "orderValue", "orderCurrency", "requestedShipDate", "requestedDeliveryDate"),
    "SC_Data.PurchaseOrderLine": ("uid", "purchaseOrderId", "lineNumber", "productId", "quantity",
                                  "unitOfMeasure", "status", "value", "valueCurrency"),
}


def scalar(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (date, time)):
        return value.isoformat()
    return value


class Journal:
    def __init__(self, q, run):
        self.q, self.run = q, run
        self.entries = []

    def id_for(self, table, *key):
        where = " AND ".join(col + " = ?" for col in KEYS[table])
        rows = self.q(f"SELECT ID FROM {table} WHERE {where}", *key)
        if len(rows) > 1:
            raise ValueError(f"Non-unique BasketGuard change target in {table}")
        return str(rows[0][0]) if rows else None

    def values(self, table, rowid, columns):
        rows = self.q(f"SELECT {','.join(columns)} FROM {table} WHERE ID = ?", rowid)
        if len(rows) != 1:
            raise ValueError(f"Missing BasketGuard change target {table}/{rowid}")
        return {col: scalar(v) for col, v in zip(columns, rows[0])}

    def update(self, table, rowid, changes):
        columns = tuple(changes)
        if not columns or not set(columns) <= set(EDIT[table]):
            raise ValueError("Unsupported BasketGuard update")
        before = self.values(table, rowid, columns)
        self._write(table, rowid, changes)
        after = self.values(table, rowid, columns)
        if before != after:
            self.entries.append(dict(op="update", table=table, id=str(rowid), old=before, new=after))

    def insert(self, table, values):
        columns = tuple(values)
        if set(columns) != set(CREATE[table]):
            raise ValueError("Unsupported BasketGuard insert")
        key = tuple(values[col] for col in KEYS[table])
        if self.id_for(table, *key) is not None:
            raise ValueError(f"BasketGuard row already exists in {table}")
        marks = ",".join("?" for _ in columns)
        self.run(f"INSERT INTO {table} ({','.join(columns)}) VALUES ({marks})", *values.values())
        rowid = self.id_for(table, *key)
        after = self.values(table, rowid, columns)
        self.entries.append(dict(op="insert", table=table, id=rowid, old={}, new=after))
        return rowid

    def _write(self, table, rowid, fields):
        # Embedded Python binds None as an empty string, not SQL NULL.
        assigns = ",".join(col + (" = NULL" if value is None else " = ?") for col, value in fields.items())
        args = [value for value in fields.values() if value is not None]
        self.run(f"UPDATE {table} SET {assigns} WHERE ID = ?", *args, rowid)

    def undo(self, entries):
        for entry in reversed(entries):
            table, rowid, old, new = (entry[k] for k in ("table", "id", "old", "new"))
            if entry["op"] == "document":
                if table != "BasketGuard.Document" or old or new.get("status") != "not sent, demo":
                    raise ValueError("Invalid BasketGuard document journal")
                # The owning Decision is marked undone in the same transaction.
                # The audit stream survives, but the artifact is no longer downloadable.
                continue
            if entry["op"] == "insert" and set(new) == set(CREATE[table]) and not old:
                if self.values(table, rowid, new) != new:
                    raise ValueError(f"Another change exists on {table}/{rowid}. Undo did not overwrite it.")
                if table == "SC_Data.SalesShipment":
                    states = self.values(table, rowid, ("actualShipDate", "actualTimeOfArrival", "deliveredDateTime",
                                                        "trackStartDateTime", "trackingStatus", "carrierId", "cancelledDateTime"))
                    if any(states.values()):
                        raise ValueError("This dispatch was changed outside the demo and cannot be undone.")
                    if self.q("SELECT TOP 1 ID FROM SC_Data.SalesShipmentLine WHERE salesShipmentId = ?", new["uid"]):
                        raise ValueError("This dispatch now has other lines and cannot be undone.")
                if table == "SC_Data.SupplyShipment":
                    states = self.values(table, rowid, ("actualTimeOfArrival", "deliveredDateTime",
                                                        "trackStartDateTime", "trackingStatus", "cancelledDateTime"))
                    if any(states.values()) or self.q("SELECT TOP 1 ID FROM SC_Data.SupplyShipmentLine WHERE supplyShipmentId = ?", new["uid"]):
                        raise ValueError("The inbound shipment was received, tracked or acquired more lines; Undo refused.")
                if table == "SC_Data.PurchaseOrderLine":
                    if self.q("SELECT TOP 1 ID FROM SC_Data.SupplyShipmentLine WHERE purchaseOrderLineId = ?", new["uid"]):
                        raise ValueError("This order line now has a shipment; it cannot be undone.")
                if table == "SC_Data.PurchaseOrder":
                    if self.q("SELECT TOP 1 ID FROM SC_Data.PurchaseOrderLine WHERE purchaseOrderId = ?", new["uid"]):
                        raise ValueError("This order now has other lines; it cannot be undone.")
                self.run(f"DELETE FROM {table} WHERE ID = ?", rowid)
            elif entry["op"] == "update" and set(old) == set(new) and set(old) <= set(EDIT[table]):
                if table == "SC_Data.SupplyShipment" and self.values(table, rowid, ("actualTimeOfArrival",))["actualTimeOfArrival"]:
                    raise ValueError("This shipment has arrived; its planning date cannot be undone.")
                if table == "SC_Data.PurchaseOrderLine":
                    if not self.q("SELECT p.ID FROM SC_Data.PurchaseOrder p JOIN SC_Data.PurchaseOrderLine l ON l.purchaseOrderId=p.uid "
                                  "WHERE l.ID=? AND p.orderStatus IN ('Open','PartialShip')", rowid):
                        raise ValueError("This purchase order is no longer open; its planning date cannot be undone.")
                if self.values(table, rowid, new) != new:
                    raise ValueError(f"Another change exists on {table}/{rowid}. Undo did not overwrite it.")
                self._write(table, rowid, old)
                if self.values(table, rowid, old) != old:
                    raise ValueError(f"Could not restore {table}/{rowid} exactly")
            else:
                raise ValueError("Invalid BasketGuard undo journal")
