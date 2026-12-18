"""UBL draft adapter assertions; pass an official UBL 2.1 XSD folder for validation."""
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from basketguard_ubl_drafts import CAC, CBC, DRAFT, UBL, encode

PURCHASE = {
    "documentId": "PO-123", "purchaseOrder": "BG-PO-123", "supplier": "SUP-0001",
    "shipTo": "LOC-WARE-001", "orderPlaced": "2026-12-14 08:00:00",
    "requestedDelivery": "2026-12-18 08:00:00", "currency": "USD",
    "lines": [{"line": "10", "product": "PART001", "quantity": "50", "unit": "Each", "value": "23.25"}],
}
DISPATCH = {
    "documentId": "ASN-123", "shipment": "BG-ASN-123", "order": "ORDER-1",
    "store": "STORE-1", "shipTo": "LOC-STORE-1", "plannedShipDate": "2026-12-14",
    "lines": [{"orderLineNumber": "20", "product": "BASKET-<2>", "plannedQuantity": "2.5", "unit": "Each"}],
}
NS = {"a": CAC, "b": CBC}


class Drafts(unittest.TestCase):
    def test_purchase(self):
        x = ET.fromstring(encode("purchaseOrder", PURCHASE))
        self.assertEqual(x.tag, "{" + UBL + "Order-2}Order")
        self.assertEqual(x.findtext("b:ID", namespaces=NS), PURCHASE["purchaseOrder"])
        self.assertEqual(x.findtext("b:CustomizationID", namespaces=NS), DRAFT)
        self.assertEqual(x.findtext("a:SellerSupplierParty/a:Party/a:PartyIdentification/b:ID", namespaces=NS), PURCHASE["supplier"])
        q = x.find("a:OrderLine/a:LineItem/b:Quantity", NS)
        self.assertEqual((q.text, q.attrib["unitCode"]), ("50", "C62"))

    def test_dispatch(self):
        x = ET.fromstring(encode("advanceShipNotice", DISPATCH))
        self.assertEqual(x.findtext("a:Shipment/b:ID", namespaces=NS), DISPATCH["shipment"])
        self.assertEqual(x.findtext("a:DespatchLine/a:OrderLineReference/b:LineID", namespaces=NS), "20")
        self.assertEqual(x.findtext("a:DespatchLine/a:Item/a:SellersItemIdentification/b:ID", namespaces=NS), "BASKET-<2>")
        self.assertIn("not shipped", x.findtext("a:DespatchLine/b:Note", namespaces=NS))
        for t in ("DeliveredQuantity", "ActualDespatchDate", "ActualDeliveryDate"):
            self.assertIsNone(x.find(".//b:" + t, NS))

    def test_refuses_invented_values(self):
        with self.assertRaises(ValueError):
            encode("advanceShipNotice", {**DISPATCH, "lines": [{"product": "abc", "plannedQuantity": "1", "unit": "Each"}]})
        with self.assertRaises(ValueError):
            encode("purchaseOrder", {**PURCHASE, "lines": [{**PURCHASE["lines"][0], "unit": "Unknown"}]})


if __name__ == "__main__":
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_dir():
        from lxml import etree
        maindoc = Path(sys.argv.pop(1)) / "maindoc"
        for name, kind, payload in (
            ("Order", "purchaseOrder", PURCHASE),
            ("DespatchAdvice", "advanceShipNotice", DISPATCH),
        ):
            schema = etree.XMLSchema(etree.parse(str(maindoc / f"UBL-{name}-2.1.xsd")))
            schema.assertValid(etree.fromstring(encode(kind, payload).encode()))
            print(f"Official OASIS UBL 2.1 XSD valid: {name}")
    unittest.main()
