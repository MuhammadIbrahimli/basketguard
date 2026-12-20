"""Create a UBL 2.1 receipt advice from exact, previously saved local observations."""
import base64
from decimal import Decimal
from hashlib import sha256
import json
from xml.etree import ElementTree as ET

from basketguard_journal import api_value
from basketguard_partner_intake import MAX_XML, document_key, parse as parse_notice
from basketguard_receiving import canon, time_utc

ROOT = "urn:oasis:names:specification:ubl:schema:xsd:ReceiptAdvice-2"
A = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
B = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"


def node(parent, uri, tag, value=None, **attrs):
    element = ET.SubElement(parent, f"{{{uri}}}{tag}", attrs)
    if value is not None:
        text = str(value)
        if any(not (c in "\t\n\r" or 0x20 <= ord(c) <= 0xD7FF or
                    0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF) for c in text):
            raise ValueError("Receipt wording contains unsupported XML 1.0 characters.")
        element.text = text
    return element


def party(root, kind, identifier):
    p = node(node(root, A, kind), A, "Party")
    node(node(p, A, "PartyIdentification"), B, "ID", identifier)


def verified_lines(receive, notice, audit, truck, native_lines):
    ship = receive["shipmentUid"]
    actual = receive["actualUTC"]
    expected = (notice["supplier"], notice["destination"], actual, "Shipped")
    if truck != expected or notice["shipment"] != ship or audit.get("state") != "applied":
        raise ValueError("Native arrival, destination or applied notice does not match.")
    h = audit["after"]
    if (h["uid"], h["supplierId"], h["destinationLocationId"]) != (ship, *expected[:2]):
        raise ValueError("The inbound notice audit does not describe this truck.")
    inbound = {f'{ship}-{x["n"]}': x for x in notice["lines"]}
    saved = {x["uid"]: x for x in audit["afterLines"]}
    if len(inbound) != len(saved) or len(inbound) != len(native_lines) or len(inbound) != len(receive["lines"]):
        raise ValueError("The complete native and document manifests are required.")
    actual_lines = {x[0]: x for x in native_lines}
    if inbound.keys() != saved.keys() or inbound.keys() != actual_lines.keys():
        raise ValueError("The exact three line sets do not match.")
    out = []
    for line in receive["lines"]:
        uid = line["lineUid"]
        d, s, n = inbound[uid], saved[uid], actual_lines[uid]
        expected = (uid, line["partId"], line["poLineUid"], d["po"], d["poLine"], Decimal(str(line["shipped"])), "Each")
        if (n[:4] + (str(n[4]), Decimal(str(n[5])), n[6]) != expected
                or (s["productId"], s["purchaseOrderLineId"], s["purchaseOrderId"],
                    str(s["purchaseOrderLineNumber"]), Decimal(str(s["quantityShipped"])), s["unitOfMeasure"]) != expected[1:]
                or d["part"] != line["partId"] or Decimal(d["quantity"]) != expected[5]):
            raise ValueError("A native shipment line, SKU, PO or count no longer matches.")
        for field in ("shipped", "observed", "accepted", "rejected", "short"):
            if type(line[field]) is not int or line[field] < 0:
                raise ValueError("Only exact nonnegative whole units are supported.")
        if line["observed"] != line["accepted"] + line["rejected"] or line["shipped"] != line["observed"] + line["short"]:
            raise ValueError("Recorded receipt quantities do not reconcile.")
        out.append({**line, "despatchLine": d["n"], "orderId": d["po"], "orderLine": d["poLine"]})
    if len({x["lineUid"] for x in out}) != len(inbound):
        raise ValueError("Receipt repeats a shipment line.")
    return out


def xml_document(document, receive, notice, lines, recorded):
    for prefix, uri in (("", ROOT), ("cac", A), ("cbc", B)):
        ET.register_namespace(prefix, uri)
    root = ET.Element(f"{{{ROOT}}}ReceiptAdvice")
    node(root, B, "UBLVersionID", "2.1")
    node(root, B, "ID", document)
    node(root, B, "IssueDate", recorded[:10])
    node(root, B, "Note", "Local reconciliation draft; not sent. Native receipt: " + receive["receiptId"])
    node(root, B, "LineCountNumeric", len(lines))
    node(node(root, A, "DespatchDocumentReference"), B, "ID", notice["id"])
    node(node(root, A, "AdditionalDocumentReference"), B, "ID", receive["receiptId"])
    party(root, "DeliveryCustomerParty", notice["buyer"])
    party(root, "DespatchSupplierParty", notice["supplier"])
    node(node(root, A, "Shipment"), B, "ID", receive["shipmentUid"])
    for line in lines:
        item = node(root, A, "ReceiptLine")
        node(item, B, "ID", line["lineUid"])
        node(item, B, "Note", "Accepted into stock: " + str(line["accepted"]))
        if line["short"]:
            node(item, B, "Note", "Short reason: " + line["shortReason"])
        node(item, B, "ReceivedQuantity", line["observed"], unitCode="C62")
        node(item, B, "ShortQuantity", line["short"], unitCode="C62")
        node(item, B, "RejectedQuantity", line["rejected"], unitCode="C62")
        if line["rejected"]:
            node(item, B, "RejectReason", line["rejectionReason"])
        node(item, B, "ReceivedDate", receive["actualUTC"][:10])
        order = node(item, A, "OrderLineReference")
        node(order, B, "LineID", line["orderLine"])
        node(node(order, A, "OrderReference"), B, "ID", line["orderId"])
        ref = node(item, A, "DespatchLineReference")
        node(ref, B, "LineID", line["despatchLine"])
        node(node(ref, A, "DocumentReference"), B, "ID", notice["id"])
        node(node(node(item, A, "Item"), A, "BuyersItemIdentification"), B, "ID", line["partId"])
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def execute(iris, receipt_id, ship, key, original, recorded):
    if len(original) > MAX_XML * 4 // 3 + 4:
        raise ValueError("The original UBL document is too large.")
    notice = parse_notice(base64.b64decode(original, validate=True))
    raw = iris.cls("BasketGuard.PartnerIntake").LoadAudit(key)
    audit = json.loads(raw) if raw else {}
    if (notice["shipment"] != ship or document_key(notice) != key or audit.get("key") != key
            or audit.get("documentSha256") != notice["sha"] or audit.get("document") != notice["id"]):
        raise ValueError("Original document bytes do not match the applied intake audit.")
    read = lambda sql, *args: [tuple(x) for x in iris.sql.exec(sql, *args)]
    impl = iris.cls("BasketGuard.ReceiptAdvice.Queue")
    stored = json.loads(impl.ReadReceipt(receipt_id, ship) or "{}")
    if stored.get("receiptId") != receipt_id or stored.get("shipmentUid") != ship or not stored.get("inputDigest"):
        raise ValueError("No exact immutable physical receipt exists.")
    time_utc(stored["actualUTC"])
    heads = read("SELECT supplierId,destinationLocationId,actualTimeOfArrival,status FROM SC_Data.SupplyShipment WHERE %EXACT(uid)=?", ship)
    if len(heads) != 1:
        raise ValueError("Missing or ambiguous native arrival.")
    supplier, dest, actual, state = heads[0]
    truck = (supplier, dest, api_value(actual, "actualTimeOfArrival"), state)
    lines = read("SELECT uid,productId,purchaseOrderLineId,purchaseOrderId,purchaseOrderLineNumber,quantityShipped,unitOfMeasure "
                 "FROM SC_Data.SupplyShipmentLine WHERE %EXACT(supplyShipmentId)=?", ship)
    lines = verified_lines(stored, notice, audit, truck, lines)
    binding = sha256(canon([ship, receipt_id, stored["inputDigest"], key, notice["sha"]]).encode()).hexdigest()
    document = "BG-RA-" + binding[:32]
    xml = xml_document(document, stored, notice, lines, recorded)
    return canon({"receiptId":receipt_id,"shipmentUid":ship,"issueUid":stored["issueUid"],"draftId":document,
                  "inputDigest":binding,"receiptDigest":stored["inputDigest"],"despatchKey":key,"despatchId":notice["id"],
                  "despatchSha256":notice["sha"],"buyer":notice["buyer"],"supplier":notice["supplier"],
                  "actualUTC":stored["actualUTC"],"lines":lines,"xmlSha256":sha256(xml).hexdigest(),"xml":xml.decode()})
