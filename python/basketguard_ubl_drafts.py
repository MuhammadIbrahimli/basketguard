"""Build unsent UBL 2.1 drafts from BasketGuard's own native planning receipt.

The drafts use a local CustomizationID and are not production EDI. An
estimated dispatch is not proof of shipment: do not emit DeliveredQuantity,
ActualDespatchDate, or ActualDeliveryDate for a planned store shipment.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
UBL = "urn:oasis:names:specification:ubl:schema:xsd:"
DRAFT = "urn:basketguard:unsent-planning-draft:1"
BUYER = "CRUNCHCO-DEMO"
NOTE = "DRAFT - not sent; planning data only."
UNITS = {"Each": "C62", "C62": "C62"}


def add(parent, ns, tag, value=None, **attrs):
    node = ET.SubElement(parent, f"{{{ns}}}{tag}", attrs)
    if value is not None:
        node.text = str(value)
    return node


def value(d, key):
    raw = d.get(key)
    v = "" if raw is None else str(raw).strip()
    if not v or len(v) > 240 or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF
                                    or c in "\ufffe\uffff" for c in v):
        raise ValueError(f"Cannot export UBL without a supported {key}.")
    return v


def day(d, key):
    return date.fromisoformat(value(d, key)[:10]).isoformat()


def number(d, key, allow_zero=False):
    try:
        n = Decimal(value(d, key))
    except InvalidOperation as exc:
        raise ValueError(f"Unsupported {key}.") from exc
    if not n.is_finite() or n < 0 or (not allow_zero and n == 0) or n.adjusted() > 12 or n.as_tuple().exponent < -10:
        raise ValueError(f"Unsupported {key}.")
    return format(n, "f")


def party(parent, label, uid):
    node = add(add(parent, CAC, label), CAC, "Party")
    add(add(node, CAC, "PartyIdentification"), CBC, "ID", uid)


def delivery(parent, ship_to):
    node = add(parent, CAC, "Delivery")
    add(add(node, CAC, "DeliveryLocation"), CBC, "ID", ship_to)
    return node


def item(parent, product, label):
    node = add(parent, CAC, "Item")
    add(add(node, CAC, label), CBC, "ID", product)


def encode(kind, d):
    """Return a schema-shaped XML draft; an unknown or unusable row cannot invent data."""
    purchase = kind == "purchaseOrder"
    if not purchase and kind != "advanceShipNotice":
        raise ValueError("Unsupported draft type.")
    name = "Order" if purchase else "DespatchAdvice"
    root = ET.Element(f"{{{UBL}{name}-2}}{name}")
    add(root, CBC, "UBLVersionID", "2.1")
    add(root, CBC, "CustomizationID", DRAFT)
    add(root, CBC, "ID", value(d, "purchaseOrder" if purchase else "documentId"))
    add(root, CBC, "IssueDate", day(d, "orderPlaced" if purchase else "plannedShipDate"))
    add(root, CBC, "Note", NOTE)
    lines = d.get("lines", [])
    if not lines or len(lines) > 250:
        raise ValueError("The UBL draft requires 1 to 250 lines.")
    if purchase:
        currency = value(d, "currency")
        if len(currency) != 3 or not currency.isascii() or not currency.isalpha() or currency != currency.upper():
            raise ValueError("Unsupported currency.")
        add(root, CBC, "DocumentCurrencyCode", currency)
        party(root, "BuyerCustomerParty", BUYER)
        party(root, "SellerSupplierParty", value(d, "supplier"))
        node = delivery(root, value(d, "shipTo"))
        add(add(node, CAC, "RequestedDeliveryPeriod"), CBC, "StartDate", day(d, "requestedDelivery"))
        for line in lines:
            unit = UNITS.get(value(line, "unit"))
            if unit is None:
                raise ValueError("No audited UBL unit code for this purchase order.")
            node = add(add(root, CAC, "OrderLine"), CAC, "LineItem")
            add(node, CBC, "ID", value(line, "line"))
            add(node, CBC, "Quantity", number(line, "quantity"), unitCode=unit)
            add(node, CBC, "LineExtensionAmount", number(line, "value", True), currencyID=currency)
            item(node, value(line, "product"), "BuyersItemIdentification")
    else:
        party(root, "DespatchSupplierParty", BUYER)
        party(root, "DeliveryCustomerParty", value(d, "store"))
        shipment = add(root, CAC, "Shipment")
        add(shipment, CBC, "ID", value(d, "shipment"))
        node = delivery(shipment, value(d, "shipTo"))
        add(add(node, CAC, "Despatch"), CBC, "EstimatedDespatchDate", day(d, "plannedShipDate"))
        for i, line in enumerate(lines, start=1):
            planned = number(line, "plannedQuantity")
            unit = value(line, "unit")
            node = add(root, CAC, "DespatchLine")
            add(node, CBC, "ID", 10 * i)
            add(node, CBC, "Note", f"Planned quantity: {planned} ({unit}); not shipped.")
            ref = add(node, CAC, "OrderLineReference")
            add(ref, CBC, "LineID", value(line, "orderLineNumber"))
            add(add(ref, CAC, "OrderReference"), CBC, "ID", value(d, "order"))
            item(node, value(line, "product"), "SellersItemIdentification")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
