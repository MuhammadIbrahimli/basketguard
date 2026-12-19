"""Record planned dispatches in SCO without marking units shipped or notifying carriers."""
from uuid import uuid4

from basketguard_action_chain_plan import advances
from basketguard_logic import day, dt
from basketguard_supply_actions import WAREHOUSE


def plan(q, journal, before, after, part, as_of):
    planned = []
    today = day(dt(as_of))
    for order, _, newly_today in advances(before, after, part, as_of):
        if not newly_today:
            continue
        head = q("SELECT o.customerId,o.shipToLocationId FROM SC_Data.SalesOrder o "
                 "JOIN SC_Data.Customer c ON c.uid=o.customerId JOIN SC_Data.Location l ON l.uid=o.shipToLocationId "
                 "WHERE o.uid=? AND %EXACT(o.orderStatus) IN ('Open','PartialShip')", order)
        if len(head) != 1:
            continue  # no real destination to which we can plan dispatch
        if q("SELECT TOP 1 l.ID FROM SC_Data.SalesShipmentLine l "
             "JOIN SC_Data.SalesShipment s ON s.uid=l.salesShipmentId "
             "WHERE l.salesOrderId=? AND %EXACT(s.status)='Planned' AND s.cancelledDateTime IS NULL", order):
            continue
        lines = q("SELECT l.uid,l.lineNumber,l.productId,l.unitOfMeasure,l.quantity-COALESCE("
                  "(SELECT SUM(sh.quantityShipped) FROM SC_Data.SalesShipmentLine sh WHERE sh.salesOrderLineId=l.uid),0) "
                  "FROM SC_Data.SalesOrderLine l WHERE l.salesOrderId=? AND %EXACT(l.status)='Active' ORDER BY l.ID", order)
        lines = [(uid, num, product, uom, left) for uid, num, product, uom, left in lines
                 if uid and num and product and uom and left and left > 0]
        if not lines:
            continue
        customer, destination = head[0]
        shipment = "BG-ASN-" + uuid4().hex
        journal.insert("SC_Data.SalesShipment", {"uid": shipment, "customerId": customer, "status": "Planned",
                      "originLocationId": WAREHOUSE, "destinationLocationId": destination, "notifyCarrier": 0,
                      "notes": "BasketGuard: not sent, demo; planned dispatch " + today + ", waits for the supplier to confirm the inbound date"})
        payload = []
        for seq, (line, line_no, product, uom, qty) in enumerate(lines, start=1):
            n = seq * 10
            journal.insert("SC_Data.SalesShipmentLine", {"uid": shipment + "-" + str(n), "salesShipmentId": shipment,
                          "lineNumber": str(n), "salesOrderId": order, "salesOrderLineId": line,
                          "salesOrderLineNumber": line_no, "productId": product, "quantityShipped": 0, "unitOfMeasure": uom})
            payload.append({"salesOrderLine": line, "orderLineNumber": str(line_no), "product": product,
                            "plannedQuantity": str(qty), "unit": uom})
        planned.append({"shipment": shipment, "order": order, "store": customer, "shipTo": destination,
                        "plannedShipDate": today, "lines": payload})
    return planned
