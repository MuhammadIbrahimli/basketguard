"""Change an internal SCO planning date or create an unsent requisition.

Only identities from the server-built scenario are used. No supplier notification,
integration or actual/committed arrival field is written by BasketGuard.
"""
from decimal import Decimal
from uuid import uuid4

from basketguard_logic import day, dt

WAREHOUSE = "LOC-WARE-001"


def apply(q, journal, action, part, as_of):
    kind = action["type"]
    if kind == "wait":
        return {"summary": "Waiting for the regular deliveries."}
    supplier = action.get("supplierId")
    arrives, now = dt(action.get("arrives")), dt(as_of)
    if not supplier or not part or not arrives or not now or arrives.date() < now.date() or (kind == "buy" and arrives.date() == now.date()):
        raise ValueError("The planning choice is missing a supplier, part or future arrival date.")
    target = arrives.strftime("%Y-%m-%d %H:%M:%S")
    if kind == "expedite":
        if action.get("shipment"):
            uid = action["shipment"]
            rows = q("SELECT DISTINCT s.ID FROM SC_Data.SupplyShipment s "
                     "JOIN SC_Data.SupplyShipmentLine l ON l.supplyShipmentId = s.uid "
                     "WHERE s.uid = ? AND s.supplierId = ? AND l.productId = ? AND s.actualTimeOfArrival IS NULL",
                     uid, supplier, part)
            # A truck on the road: record what CrunchCo asks for (requested arrival). The supplier's
            # estimate stays as it is until they confirm, so nothing downstream is planned on a phone call.
            table, field = "SC_Data.SupplyShipment", "requestedTimeOfArrival"
        elif action.get("purchaseOrder") and action.get("line"):
            uid = action["purchaseOrder"]
            rows = q("SELECT DISTINCT l.ID FROM SC_Data.PurchaseOrder p "
                     "JOIN SC_Data.PurchaseOrderLine l ON l.purchaseOrderId = p.uid "
                     "WHERE p.uid = ? AND l.uid = ? AND p.supplierId = ? AND l.productId = ? "
                     "AND %EXACT(p.orderStatus) IN ('Open','PartialShip') "
                     "AND l.quantity > COALESCE((SELECT SUM(s.quantityShipped) FROM SC_Data.SupplyShipmentLine s "
                     "WHERE s.purchaseOrderLineId = l.uid),0)",
                     uid, action["line"], supplier, part)
            table, field = "SC_Data.PurchaseOrderLine", "requestedDeliveryDate"
        else:
            raise ValueError("The original SCO receipt is no longer available.")
        if len(rows) != 1:
            raise ValueError("The selected receipt is no longer open for that supplier and part.")
        rowid = str(rows[0][0])
        previous = dt(action.get("previousLikely"))
        if not previous or previous.date() <= arrives.date():
            raise ValueError("The new date would not bring the forecast receipt forward.")
        # An overdue receipt can have a stale ETA before today but a forecast after it.
        # The named date replaces the stale estimate, not the actual arrival.
        if arrives.date() == now.date():
            target = now.strftime("%Y-%m-%d %H:%M:%S")
        journal.update(table, rowid, {field: target})
        if field == "requestedTimeOfArrival":
            return {"summary": f"Recorded in SCO that CrunchCo asks for shipment {uid} on {day(arrives)} (requested arrival). "
                               "Its expected arrival stays as it is until the supplier confirms, so no store dispatch is planned yet. Supplier not contacted from here.",
                    "arrival": day(arrives), "supplierOrder": uid, "awaitsConfirmation": True}
        return {"summary": f"Updated SCO receipt {uid} to {day(arrives)}. Supplier not contacted: this is a planning date until they confirm it.",
                "arrival": day(arrives), "supplierOrder": uid}
    if kind != "buy":
        raise ValueError("Unknown shortage choice.")
    units = Decimal(str(action.get("units")))
    if not units.is_finite() or units <= 0:
        raise ValueError("A positive number of units is required.")
    history = q("SELECT TOP 1 l.unitOfMeasure, l.valueCurrency, l.value, l.quantity "
                "FROM SC_Data.PurchaseOrderLine l JOIN SC_Data.PurchaseOrder p ON p.uid = l.purchaseOrderId "
                "WHERE p.supplierId = ? AND l.productId = ? AND l.quantity > 0 AND l.value > 0 "
                "AND l.unitOfMeasure IS NOT NULL AND l.valueCurrency IS NOT NULL "
                "ORDER BY p.orderPlacedDate DESC,l.ID DESC", supplier, part)
    if not history:
        raise ValueError("No supported unit price for this supplier and part. No draft order was created.")
    uom, currency, value, quantity = history[0]
    total = (Decimal(str(value)) / Decimal(str(quantity)) * units).quantize(Decimal("0.01"))
    if total <= 0:
        raise ValueError("This purchase would have an empty value.")
    uid = "BG-PO-" + uuid4().hex
    journal.insert("SC_Data.PurchaseOrder", {"uid": uid, "supplierId": supplier, "orderStatus": "Open",
                  "shipToLocationId": WAREHOUSE, "orderPlacedDate": now.strftime("%Y-%m-%d %H:%M:%S"),
                  "orderCurrency": currency, "orderValue": str(total), "requestedShipDate": target,
                  "requestedDeliveryDate": target})
    journal.insert("SC_Data.PurchaseOrderLine", {"uid": uid + "-10", "purchaseOrderId": uid, "lineNumber": 10,
                  "productId": part, "quantity": str(units), "unitOfMeasure": uom, "status": "Active",
                  "valueCurrency": currency, "value": str(total)})
    return {"summary": f"Created unsent SCO purchase order {uid} for {units:g} units, planned for {day(arrives)}.",
            "arrival": day(arrives), "supplierOrder": uid}
