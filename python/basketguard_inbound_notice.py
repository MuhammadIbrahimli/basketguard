"""One bundled UBL 2.1 demonstration, not a general inbound XML service."""
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

from basketguard_action_chain_plan import snapshot
from basketguard_journal import Journal
from basketguard_logic import day, dt

TABLE = "SC_Data.SupplyShipment"
FIELD = "estimatedTimeOfArrival"
BEFORE = "2026-12-15 09:00:00"
SCENARIO = "2026-12-15 08:00:00"
FIXTURE = "data/own/sample-inbound-despatch.xml"
# Pinned to bytes validated against the official OASIS UBL 2.1 schema, including imports.
FIXTURE_SHA256 = "09ee3b1c1f068b44ec99ad027411adf6747d7c4f60de94fccc43c5cfe714de0f"
NS = {
    "doc": "urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}


def packet(home):
    raw = (Path(home) / FIXTURE).read_bytes().replace(b"\r\n", b"\n")
    digest = sha256(raw).hexdigest()
    if digest != FIXTURE_SHA256:
        raise ValueError("The schema-checked bundled sample did not match.")
    root = ET.fromstring(raw)
    if root.tag != "{%s}DespatchAdvice" % NS["doc"] or len(root.findall("cac:DespatchLine", NS)) != 1:
        raise ValueError("Only the bundled single-line UBL DespatchAdvice is supported.")

    def val(path):
        nodes = root.findall(path, NS)
        if len(nodes) != 1 or not nodes[0].text:
            raise ValueError("Incomplete bundled despatch advice.")
        return nodes[0].text.strip()

    eta = "cac:Shipment/cac:Delivery/cac:EstimatedDeliveryPeriod/"
    line = "cac:DespatchLine/"
    return dict(
        id=val("cbc:ID"), sha256=digest,
        uid=val("cac:Shipment/cbc:ID"),
        supplier=val("cac:DespatchSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID"),
        destination=val("cac:Shipment/cac:Delivery/cac:DeliveryLocation/cbc:ID"),
        date=val(eta + "cbc:StartDate") + " " + val(eta + "cbc:StartTime"),
        line=val(line + "cbc:ID"),
        quantity=val(line + "cbc:DeliveredQuantity"),
        order_line=val(line + "cac:OrderLineReference/cbc:LineID"),
        order=val(line + "cac:OrderLineReference/cac:OrderReference/cbc:ID"),
        product=val(line + "cac:Item/cac:BuyersItemIdentification/cbc:ID"),
    )


def match(q, p, expected):
    r = q("SELECT ID,supplierId,status,destinationLocationId,estimatedTimeOfArrival,actualTimeOfArrival,"
          "requestedTimeOfArrival,committedTimeOfArrival FROM SC_Data.SupplyShipment WHERE uid=?", p["uid"])
    l = q("SELECT lineNumber,productId,quantityShipped,purchaseOrderId,purchaseOrderLineId,"
          "purchaseOrderLineNumber,unitOfMeasure FROM SC_Data.SupplyShipmentLine WHERE supplyShipmentId=?", p["uid"])
    if (len(r) != 1 or len(l) != 1 or r[0][1:4] != (p["supplier"], "Shipped", p["destination"])
            or r[0][5] or dt(r[0][4]) != dt(expected)
            or str(l[0][0]) != p["line"] or l[0][1] != p["product"]
            or Decimal(str(l[0][2])) != Decimal(p["quantity"]) or l[0][3] != p["order"]
            or l[0][4] != p["order"] + "-" + p["order_line"]
            or str(l[0][5]) != p["order_line"] or l[0][6] != "Each"):
        raise ValueError("This sample needs the unchanged, in-transit shipment from the contest dataset.")
    return r[0]


def impact(old, new):
    ledger, before = old
    _, after = new
    slower = missed = 0
    examples = []
    for uid, order in sorted(ledger["orders"].items(), key=lambda item: (item[1]["shipBy"], item[0])):
        b, a = before[uid][0], after[uid][0]
        if not b or (a and a.date() <= b.date()):
            continue
        due = order["shipBy"].date()
        now_missed = b.date() <= due and (not a or a.date() > due)
        slower += 1
        missed += int(now_missed)
        if len(examples) < 5:
            examples.append(dict(order=uid, store=order["store"], shipBy=due.isoformat(),
                                 readyBefore=day(b), readyAfter=day(a)))
    return dict(ordersReadyLater=slower, newMissedShipDates=missed, examples=examples)


def apply(q, run, p, window):
    if not dt(p["date"]) or dt(p["date"]) <= dt(BEFORE):
        raise ValueError("The sample has no later estimated arrival.")
    old = snapshot(q, SCENARIO, window)
    row = match(q, p, BEFORE)
    journal = Journal(q, run)
    journal.update(TABLE, str(row[0]), {FIELD: p["date"]})
    after = match(q, p, p["date"])
    if row[6:] != after[6:] or not journal.entries:
        raise ValueError("The ETA was not updated independently from requested and committed arrival.")
    outcome = impact(old, snapshot(q, SCENARIO, window))
    products = old[0]["products"]
    suppliers = old[0]["supByID"]
    return {**outcome, "sampleQuantity": int(p["quantity"]), "productName": products.get(p["product"], p["product"]),
            "supplierName": suppliers.get(p["supplier"], {}).get("supplier", p["supplier"]), "active": True, "sample": True, "notice": p["id"], "shipment": p["uid"],
            "part": p["product"], "oldEta": BEFORE, "newEta": p["date"], "asOf": SCENARIO,
            "journal": journal.entries, "fixtureSha256": p["sha256"]}


def reverse(q, run, p, receipt):
    if p["id"] != receipt["notice"] or p["sha256"] != receipt["fixtureSha256"]:
        raise ValueError("The bundled notice identity changed; Undo did not overwrite any data.")
    match(q, p, p["date"])
    Journal(q, run).undo(receipt["journal"])
    match(q, p, BEFORE)
