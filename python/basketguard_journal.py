"""Exact, narrowly scoped changes made by a BasketGuard decision.

Callers own the surrounding IRIS transaction. Never use client-supplied ledgers.
Undo checks the saved after-image first instead of overwriting someone else's edit.
"""
import json
import re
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
    "SC_Data.SupplyShipment": ("estimatedTimeOfArrival", "requestedTimeOfArrival"),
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


STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}")


NUMERIC = {"quantityShipped", "quantity", "value", "orderValue", "notifyCarrier"}
TEXT = {"lineNumber", "purchaseOrderLineNumber", "salesOrderLineNumber"}   # %String in SCO's model


def number(value):
    f = float(value)
    return int(f) if f.is_integer() else f


def api_value(value, field=""):
    """A value in the form SCO's Data Model API takes: timestamps as ISO 8601 UTC, numbers as numbers."""
    if value is not None and field in TEXT:
        return str(number(value)) if isinstance(value, (int, float, Decimal)) else str(value)
    if value is not None and (isinstance(value, Decimal) or field in NUMERIC) and not isinstance(value, bool):
        return number(value)
    value = scalar(value)
    if isinstance(value, str) and STAMP.match(value):
        return value[:10] + "T" + value[11:19] + "Z"
    return value


def sco_api(op, table, uid, fields=None):
    """Write an SCO business record through SCO's published Data Model API (datamodelAPI.impl),
    so SCO validates it, instead of writing its table with SQL."""
    import iris
    body = "" if fields is None else json.dumps({k: api_value(v, k) for k, v in fields.items()})
    err = iris.cls("BasketGuard.DataApi").Call(op, table.split(".", 1)[1], uid or "", body)
    if err:
        raise ValueError(err)


def scalar(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (date, time)):
        return value.isoformat()
    return value


def sql_api(q, run):
    """The same three writes done with plain SQL, for host-side tests without IRIS."""
    def api(op, table, uid, fields=None):
        if op == "Create":
            run(f"INSERT INTO {table} ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})", *fields.values())
        elif op == "Update":
            assigns = ",".join(col + (" = NULL" if v is None else " = ?") for col, v in fields.items())
            run(f"UPDATE {table} SET {assigns} WHERE uid = ?", *[v for v in fields.values() if v is not None], uid)
        else:
            run(f"DELETE FROM {table} WHERE uid = ?", uid)
    return api


class Journal:
    def __init__(self, q, run, api=None):
        self.q, self.run = q, run
        self.api = api or sco_api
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
        if table.startswith("SC_Data."):
            self.api("Create", table, "", values)
        else:
            marks = ",".join("?" for _ in columns)
            self.run(f"INSERT INTO {table} ({','.join(columns)}) VALUES ({marks})", *values.values())
        rowid = self.id_for(table, *key)
        after = self.values(table, rowid, columns)
        self.entries.append(dict(op="insert", table=table, id=rowid, old={}, new=after))
        return rowid

    def _write(self, table, rowid, fields):
        if table.startswith("SC_Data."):
            self.api("Update", table, self.values(table, rowid, ("uid",))["uid"], fields)
            return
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
                if table.startswith("SC_Data."):
                    self.api("Delete", table, new["uid"])
                else:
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
