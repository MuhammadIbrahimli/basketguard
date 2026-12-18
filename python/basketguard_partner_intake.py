"""Narrow, authenticated local UBL 2.1 DespatchAdvice profile. No web endpoint.

Only native SupplyShipment and linked lines can be written. A projected receipt
list lets preview exercise the real allocator without writing to SCO.
"""
from collections import Counter
from contextlib import contextmanager
from decimal import Decimal
from hashlib import sha256
import json
import re
from xml.etree import ElementTree as ET

from basketguard_action_chain_plan import snapshot
from basketguard_journal import Journal, scalar
from basketguard_logic import dt, day

TABLE = "SC_Data.SupplyShipment"
LINE = "SC_Data.SupplyShipmentLine"
ETA = "estimatedTimeOfArrival"
HEADER = ("uid", "supplierId", "status", "carrierId", "originLocationId", "destinationLocationId",
          "actualShipDate", ETA, "actualTimeOfArrival", "requestedTimeOfArrival", "committedTimeOfArrival",
          "notifyCarrier", "cancelledDateTime", "deliveredDateTime", "trackStartDateTime", "trackingStatus", "externalShipmentID")
LINES = ("uid", "supplyShipmentId", "lineNumber", "purchaseOrderLineId", "purchaseOrderId",
         "purchaseOrderLineNumber", "productId", "quantityShipped", "unitOfMeasure")
NS = {
    "d": "urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2",
    "b": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "a": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
}
MAX_XML = 12000
MAX_LINES = 8
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
TIME = re.compile(r"[0-9]{2}:[0-9]{2}:[0-9]{2}\Z")
NUMBER = re.compile(r"[1-9][0-9]{0,5}\Z")
# Exactly this subset is supported. Anything that carries additional business
# semantics (split quantities, substitutions, alternate buyers, timezone, etc.) is rejected.
PARTY = (("a:PartyIdentification", (("b:ID", None, 1, 1),), 1, 1),)
PERIOD = (("b:StartDate", None, 1, 1), ("b:StartTime", None, 1, 1))
ORDER_REF = (("b:ID", None, 1, 1),)
LINE_SHAPE = (
    ("b:ID", None, 1, 1), ("b:DeliveredQuantity", "quantity", 1, 1),
    ("a:OrderLineReference", (("b:LineID", None, 1, 1), ("a:OrderReference", ORDER_REF, 1, 1)), 1, 1),
    ("a:Item", (("a:BuyersItemIdentification", ORDER_REF, 1, 1),), 1, 1),
)
ROOT_SHAPE = (
    ("b:UBLVersionID", None, 1, 1), ("b:ID", None, 1, 1), ("b:IssueDate", None, 1, 1),
    ("b:Note", None, 0, 1),
    ("a:DespatchSupplierParty", (("a:Party", PARTY, 1, 1),), 1, 1),
    ("a:DeliveryCustomerParty", (("a:Party", PARTY, 1, 1),), 1, 1),
    ("a:Shipment", (
        ("b:ID", None, 1, 1),
        ("a:ShipmentStage", (("a:CarrierParty", PARTY, 1, 1),), 1, 1),
        ("a:Delivery", (
            ("a:DeliveryLocation", ORDER_REF, 1, 1),
            ("a:EstimatedDeliveryPeriod", PERIOD, 1, 1),
            ("a:Despatch", (
                ("b:ActualDespatchDate", None, 1, 1), ("b:ActualDespatchTime", None, 1, 1),
                ("a:DespatchLocation", ORDER_REF, 1, 1),
            ), 1, 1),
        ), 1, 1),
    ), 1, 1),
    ("a:DespatchLine", LINE_SHAPE, 1, MAX_LINES),
)


def name(key):
    ns, local = key.split(":")
    return "{%s}%s" % (NS[ns], local)


def profile(node, shape):
    children = list(node)
    if node.attrib or (node.text or "").strip() or any((child.tail or "").strip() for child in children):
        raise ValueError("Unexpected attributes or text in UBL profile.")
    accepted = []
    for tag, spec, low, high in shape:
        matches = [c for c in children if c.tag == name(tag)]
        if not low <= len(matches) <= high:
            raise ValueError("Unsupported or ambiguous field: " + tag)
        for child in matches:
            accepted.append(child)
            if spec is None or spec == "quantity":
                attrs = {"unitCode": "C62"} if spec == "quantity" else {}
                if list(child) or child.attrib != attrs or not (child.text or "").strip() or len(child.text) > 180:
                    raise ValueError("Invalid value or unsupported units: " + tag)
            else:
                profile(child, spec)
    if accepted != children:
        raise ValueError("Unsupported field or element order in UBL profile.")


def parse(raw):
    if len(raw) > MAX_XML or not raw or b"\0" in raw or re.search(br"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
        raise ValueError("Only plain UTF-8 UBL documents within the intake size limit are accepted.")
    try:
        decoded = raw.decode("utf-8")
        root = ET.fromstring(decoded)
    except (ET.ParseError, UnicodeError) as exc:
        raise ValueError("Not well-formed UTF-8 XML.") from exc
    if root.tag != name("d:DespatchAdvice"):
        raise ValueError("Expected a UBL DespatchAdvice document.")
    profile(root, ROOT_SHAPE)

    def get(path, node=root, fmt=ID):
        value = node.find(path, NS).text.strip()
        if not fmt.fullmatch(value):
            raise ValueError("Unsupported UBL value: " + path)
        return value

    def timestamp(path, d, t):
        result = get(path + "b:" + d, fmt=DATE) + " " + get(path + "b:" + t, fmt=TIME)
        if not dt(result):
            raise ValueError("Invalid date or time.")
        return result

    if get("b:UBLVersionID") != "2.1":
        raise ValueError("Only UBL 2.1 is accepted.")
    delivery = "a:Shipment/a:Delivery/"
    despatch = delivery + "a:Despatch/"
    party_id = "a:PartyIdentification/b:ID"
    issue = get("b:IssueDate", fmt=DATE)
    shipped = timestamp(despatch, "ActualDespatchDate", "ActualDespatchTime")
    eta = timestamp(delivery + "a:EstimatedDeliveryPeriod/", "StartDate", "StartTime")
    if not dt(issue) or shipped[:10] > issue or eta[:10] < issue or dt(eta) <= dt(shipped):
        raise ValueError("Notice, despatch and estimated delivery dates are inconsistent.")
    lines = [
        dict(n=get("b:ID", ln, NUMBER), quantity=get("b:DeliveredQuantity", ln, NUMBER),
             po=get("a:OrderLineReference/a:OrderReference/b:ID", ln),
             poLine=get("a:OrderLineReference/b:LineID", ln, NUMBER),
             part=get("a:Item/a:BuyersItemIdentification/b:ID", ln))
        for ln in root.findall("a:DespatchLine", NS)
    ]
    if len({l["n"] for l in lines}) != len(lines) or len({(l["po"], l["poLine"]) for l in lines}) != len(lines):
        raise ValueError("Duplicate shipment line number or purchase order line.")
    return dict(id=get("b:ID"), sha=sha256(raw).hexdigest(),
                supplier=get("a:DespatchSupplierParty/a:Party/" + party_id),
                buyer=get("a:DeliveryCustomerParty/a:Party/" + party_id),
                shipment=get("a:Shipment/b:ID"), carrier=get("a:Shipment/a:ShipmentStage/a:CarrierParty/" + party_id),
                destination=get(delivery + "a:DeliveryLocation/b:ID"),
                origin=get(despatch + "a:DespatchLocation/b:ID"),
                shipped=shipped, eta=eta, lines=lines)


def asdict(columns, row):
    return {k: scalar(v) for k, v in zip(columns, row, strict=True)}


def native(q, p):
    head = q("SELECT ID," + ",".join(HEADER) + " FROM " + TABLE + " WHERE uid=?", p["shipment"])
    lines = q("SELECT " + ",".join(LINES) + " FROM " + LINE + " WHERE supplyShipmentId=? ORDER BY lineNumber", p["shipment"])
    if len(head) > 1 or not head and lines:
        raise ValueError("Native shipment identity is ambiguous.")
    return (asdict(("ID", *HEADER), head[0]) if head else None, [asdict(LINES, l) for l in lines])


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def document_key(p):
    return digest([p["supplier"], p["id"]])


def target(q, p, buyer, current_asof):
    if p["buyer"] != buyer:
        raise ValueError("The notice is not addressed to this configured buyer.")
    if dt(p["shipped"]) > dt(current_asof):
        raise ValueError("The warehouse date precedes the stated despatch.")
    old, native_lines = native(q, p)
    if not old:
        if not all(q("SELECT ID FROM SC_Data.Location WHERE uid=?", p[k]) for k in ("origin", "destination")):
            raise ValueError("Unknown native despatch or delivery place.")
        if not q("SELECT ID FROM SC_Data.Carrier WHERE uid=? AND status='Active'", p["carrier"]):
            raise ValueError("The carrier is not active in SCO.")
        if p["origin"] != p["supplier"]:
            raise ValueError("The new shipment's despatch point must identify the supplier's own native location.")
    header = dict(uid=p["shipment"], supplierId=p["supplier"], status="Shipped", carrierId=p["carrier"],
                  originLocationId=p["origin"], destinationLocationId=p["destination"], actualShipDate=p["shipped"],
                  estimatedTimeOfArrival=p["eta"], notifyCarrier=0)
    lines, line_refs = [], []
    for doc in p["lines"]:
        found = q("SELECT p.supplierId,p.orderStatus,p.shipToLocationId,l.uid,l.productId,l.quantity,l.unitOfMeasure,l.status,l.shipToLocationId "
                  "FROM SC_Data.PurchaseOrder p JOIN SC_Data.PurchaseOrderLine l ON l.purchaseOrderId=p.uid "
                  "WHERE p.uid=? AND l.lineNumber=?", doc["po"], doc["poLine"])
        if len(found) != 1:
            raise ValueError("The purchase line is missing or ambiguous.")
        sup, status, dest, uid, product, qty, unit, line_status, line_dest = found[0]
        allowed = ("Open", "PartialShip", "FullShip") if old else ("Open", "PartialShip")
        if (sup, dest, product, unit, line_status) != (p["supplier"], p["destination"], doc["part"], "Each", "Active") or status not in allowed or (line_dest and line_dest != dest):
            raise ValueError("PO supplier, destination, status, part or unit does not match this notice.")
        already = q("SELECT COALESCE(SUM(quantityShipped),0) FROM " + LINE + " WHERE purchaseOrderLineId=?", uid)[0][0]
        if not old and Decimal(doc["quantity"]) > Decimal(str(qty)) - Decimal(str(already)):
            raise ValueError("The despatch exceeds the unshipped purchase quantity.")
        ref = f"{p['shipment']}-{doc['n']}"
        if not ID.fullmatch(ref):
            raise ValueError("Native shipment-line key is too long.")
        if not old and q("SELECT ID FROM " + LINE + " WHERE uid=?",ref):
            raise ValueError("The shipment line key already exists.")
        lines.append(dict(uid=ref, supplyShipmentId=p["shipment"], lineNumber=doc["n"], purchaseOrderLineId=uid,
                          purchaseOrderId=doc["po"], purchaseOrderLineNumber=doc["poLine"], productId=product,
                          quantityShipped=doc["quantity"], unitOfMeasure="Each"))
        line_refs.append([uid, str(qty), str(already), status])
    if old:
        for k in ("supplierId", "status", "carrierId", "originLocationId", "destinationLocationId"):
            if old[k] != header[k]:
                raise ValueError("Existing shipment does not match the notice's " + k)
        if old["actualTimeOfArrival"] or old["cancelledDateTime"] or old["deliveredDateTime"] or dt(old["actualShipDate"]) != dt(p["shipped"]) or not dt(old[ETA]):
            raise ValueError("The existing shipment must be despatched, unreceived and have a prior ETA.")
        identity = lambda l: tuple(Decimal(str(l[key])) if key == "quantityShipped" else str(l[key]) for key in LINES[1:])
        if Counter(map(identity, native_lines)) != Counter(map(identity, lines)):
            raise ValueError("The document must match the existing shipment's complete line set.")
        if dt(old[ETA]) == dt(p["eta"]):
            raise ValueError("The new estimate matches SCO's current ETA; there is nothing to apply.")
    return dict(mode="update" if old else "create", before=old, proposed=header, nativeLines=native_lines, lines=lines, poFacts=line_refs)


def project(rows, plan):
    header = plan["proposed"]
    if plan["mode"] == "update":
        return [r[:2] + (header[ETA],) + r[3:] if r[0] == header["uid"] else r for r in rows]
    return rows + [(header["uid"], header["supplierId"], header[ETA], None, None, l["productId"],
                    l["quantityShipped"], l["purchaseOrderLineId"]) for l in plan["lines"]]


def forecasts(before, after):
    ledger, old = before
    other, new = after
    if len(old) > 2000 or len(new) > 2000:
        raise ValueError("This local comparator supports up to 2,000 store orders per preview window.")
    if old.keys() != new.keys():
        raise ValueError("The set of orders changed during this comparison.")
    rows, counts = [], Counter()
    for uid, order in sorted(ledger["orders"].items(), key=lambda item: (item[1]["shipBy"], item[0])):
        b, a = old[uid][0], new[uid][0]
        due = order["shipBy"].date()
        b_missed = not b or b.date() > due
        a_missed = not a or a.date() > due
        counts["missedBefore"] += b_missed
        counts["missedAfter"] += a_missed
        if day(b) != day(a):
            counts["changed"] += 1
            rows.append(dict(order=uid, store=order["store"], due=due.isoformat(), before=day(b), after=day(a),
                             missedBefore=b_missed, missedAfter=a_missed))
    return dict(changed=counts["changed"], missedBefore=counts["missedBefore"], missedAfter=counts["missedAfter"],
                orders=rows)


def preview(q, p, buyer, asof, window):
    facts = target(q, p, buyer, asof)
    before = snapshot(q, asof, window)
    modeled = snapshot(q, asof, window, lambda rows: project(rows, facts))
    impact = forecasts(before, modeled)
    public = {k: facts[k] for k in ("mode", "before", "proposed", "lines", "nativeLines")}
    if facts["mode"] == "update":
        public["proposed"] = {**facts["before"], ETA: facts["proposed"][ETA]}
    public.update(document=p["id"], supplier=p["supplier"], asOf=asof, **impact)
    public["confirmation"] = digest([p, facts, asof, before[1], modeled[1]])
    return facts, public, before


@contextmanager
def guard_native(run):
    """Hold native receipt and PO locks through the surrounding transaction.

    Fixed lock order and a short timeout complement the BasketGuard application
    lock for edits made directly in SCO by an operator or a background process.
    """
    locked = []
    pairs = (("SC_Data.PurchaseOrder", "SHARE"), ("SC_Data.PurchaseOrderLine", "SHARE"),
             (TABLE, "EXCLUSIVE"), (LINE, "EXCLUSIVE"))
    try:
        for table, mode in pairs:
            run(f"LOCK TABLE {table} IN {mode} MODE WAIT 2")
            locked.append((table, mode))
        yield
    finally:
        # No IMMEDIATE: IRIS takes the release at the outer commit/rollback.
        for table, mode in reversed(locked):
            run(f"UNLOCK TABLE {table} IN {mode} MODE")


def apply(q, run, p, buyer, asof, window, token):
    facts, result, before = preview(q, p, buyer, asof, window)
    if result["confirmation"] != token:
        raise ValueError("SCO data or the notice changed. Preview again; nothing was written.")
    journal = Journal(q, run)
    if facts["mode"] == "update":
        journal.update(TABLE, str(facts["before"]["ID"]), {ETA: p["eta"]})
    else:
        journal.insert(TABLE, facts["proposed"])
        for line in facts["lines"]:
            journal.insert(LINE, line)
    after = native(q, p)
    if not journal.entries or not after[0] or dt(after[0][ETA]) != dt(p["eta"]):
        raise ValueError("The native ETA did not persist.")
    native_impact = forecasts(before, snapshot(q, asof, window))
    if any(native_impact[k] != result[k] for k in native_impact):
        raise ValueError("Persisted receipt did not match the preview; nothing was written.")
    return dict(result, after=after[0], afterLines=after[1], journal=journal.entries,
                documentSha256=p["sha"], key=document_key(p), state="applied")


def undo(q, run, audit):
    p = dict(shipment=audit["proposed"]["uid"])
    current = native(q, p)
    expected = (audit["after"], audit["afterLines"])
    if current != expected:
        raise ValueError("The native member records changed after apply; Undo did not overwrite them.")
    Journal(q, run).undo(audit["journal"])
    if native(q, p) != (audit["before"], audit["nativeLines"]):
        raise ValueError("Could not restore the exact saved native records.")
