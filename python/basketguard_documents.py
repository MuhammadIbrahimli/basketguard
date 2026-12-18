"""Unsent planning receipts and optional UBL 2.1 draft files; no transfer."""
from basketguard_ubl_drafts import encode

UNSENT = "not sent, demo"


def record(journal, kind, reference, payload):
    tag, standard = {"purchaseOrder": ("PO", "850"), "advanceShipNotice": ("ASN", "856")}[kind]
    docid = tag + "-" + reference.removeprefix("BG-PO-").removeprefix("BG-ASN-")
    doc = {"documentId": docid, "type": kind, "style": standard, "status": UNSENT, **payload}
    try:
        doc["ublXml"] = encode(kind, doc)
    except ValueError as exc:
        # Preserve the existing JSON receipt, never guess a missing code or invent shipment facts.
        doc["ublUnavailableReason"] = str(exc)
    journal.entries.append({"op": "document", "table": "BasketGuard.Document", "id": docid, "old": {},
                            "new": {"status": UNSENT, "type": standard, "reference": reference}, "payload": doc})


def record_purchase(journal, uid):
    header = next(c["new"] for c in journal.entries if c["table"] == "SC_Data.PurchaseOrder" and c["new"]["uid"] == uid)
    lines = [e["new"] for e in journal.entries if e["table"] == "SC_Data.PurchaseOrderLine" and e["new"]["purchaseOrderId"] == uid]
    if not lines:
        raise ValueError("Cannot record a purchase document with no SCO order lines.")
    record(journal, "purchaseOrder", uid, {"purchaseOrder": uid, "supplier": header["supplierId"],
           "shipTo": header["shipToLocationId"], "orderPlaced": header["orderPlacedDate"],
           "requestedDelivery": header["requestedDeliveryDate"], "currency": header["orderCurrency"],
           "orderValue": header["orderValue"],
           "lines": [{"line": l["lineNumber"], "product": l["productId"], "quantity": l["quantity"],
                      "unit": l["unitOfMeasure"], "value": l["value"]} for l in lines]})
