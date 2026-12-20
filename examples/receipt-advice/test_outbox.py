"""Disposable SCO only; all partner/dock observations are synthetic and nothing is sent."""
import base64
from hashlib import sha256
import os
from pathlib import Path
import re
import secrets
import sys

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native-receiving"))
import test_local_truck_chain as chain
from test_local_receiving import shell

QUEUE = "##class(BasketGuard.ReceiptAdvice.Queue)."
FACTS = "##class(BasketGuard.Tests.ReceiptAdviceFacts)"
NS = {"a": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
      "b": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"}
TABLE = "BasketGuard_Data.ReceiptAdviceDraft"
SCHEMA = Path(os.environ["RECEIPT_ADVICE_SCHEMA"])


def enqueue(receipt, shipment, key, raw, prefix=""):
    body=base64.b64encode(raw).decode()
    return chain.invoke(QUEUE+"Enqueue", receipt, shipment, key, body, prefix=prefix, object_result=True)


def adjust(enable):
    assert chain.iris(f'set sc={FACTS}.Hosts({int(enable)}) write !,"BG-HOST:",+sc,!',"BG-HOST:")==["1"]


def configure(enable):
    return chain.reply('set r='+QUEUE+f'Configure({int(enable)})')


def show(receipt, shipment):
    return chain.invoke(QUEUE+"Show", receipt, shipment, object_result=True)


def prove_limited_operator(receipt, shipment, key, raw):
    account="BasketGuardOutboxReader"
    password="Z1!"+secrets.token_urlsafe(16)
    setup=shell('zn "%SYS" set sc=##class(Security.Users).Create("'+account+'","%Developer","'+password+
                '","Disposable local outbox check","SC","","",0,1) write !,"BG-LOW-CREATE:",+sc,!')
    assert "BG-LOW-CREATE:1" in setup, "Could not create disposable non-%All user"
    try:
        args=",".join('"'+x+'"' for x in (receipt,shipment,key,base64.b64encode(raw).decode()))
        target=QUEUE+"Enqueue("+args+")"
        output=shell('new $roles set sc=$SYSTEM.Security.Login("'+account+'") '
                     'write !,"BG-LOW-ROLE:",+sc,"|",$username,"|",$listfind($listfromstring($roles),"%All"),! '
                     'if sc set r='+target+' write !,"BG-LOW-RESULT:",r.state,!')
        assert "BG-LOW-ROLE:1|"+account+"|0" in output, "Low-privilege user was not authenticated"
        assert "BG-LOW-RESULT:refused" in output or "<PROTECT>" in output, "Non-%All user was not refused"
    finally:
        removed=shell('zn "%SYS" set sc=##class(Security.Users).Delete("'+account+'") write !,"BG-LOW-DELETE:",+sc,!')
        assert "BG-LOW-DELETE:1" in removed, "Could not delete disposable user"


def verify(receipt, unchanged, key, original):
    rid, ship = receipt["receiptId"], receipt["shipmentUid"]
    count = lambda: chain.sql_count(TABLE)
    chain.assert_compile("/opt/basketguard/examples/receipt-advice/RuntimeFacts.cls")
    assert count()=="0"
    assert configure(True)["state"]=="refused"
    assert enqueue(rid, ship, key, original)["state"]=="refused"
    assert not any("receipt-advice" in path for path in chain.read(chain.A+"/openapi.json")["paths"])
    adjust(True)
    try:
        assert enqueue(rid,ship,key,original)["state"]=="refused" and count()=="0"
        assert configure(True)["state"]=="enabled"
        prove_limited_operator(rid,ship,key,original)
        assert count()=="0"
        for flag in ("demo","cloudStart"):
            try:
                assert enqueue(rid,ship,key,original,prefix=f'set ^BasketGuard("{flag}")=1\n')["state"]=="refused"
            finally:
                chain.iris(f'kill ^BasketGuard("{flag}")')
        assert enqueue("different-receipt",ship,key,original)["state"]=="refused"
        assert enqueue(rid,"different-shipment",key,original)["state"]=="refused"
        assert enqueue(rid,ship,key,original+b"\n")["state"]=="refused"
        assert count()=="0" and chain.inspect()==unchanged
        queued=enqueue(rid,ship,key,original)
        assert queued["state"]=="queued" and re.fullmatch(r"\d+",str(queued["session"])),queued
        proof=show(rid,ship)
        assert proof["state"]=="queued" and proof["draftId"]==queued["draftId"]
        assert str(proof["traceSession"])==str(queued["session"]) and proof["correlation"]==queued["correlation"]
        assert proof["despatchKey"]==key and proof["despatchSha256"]==sha256(original).hexdigest()
        assert proof["receiptDigest"]==receipt["inputDigest"] and proof["actualUTC"]==receipt["actualUTC"]
        assert proof["issueUid"]==receipt["issueUid"] and proof["shipmentUid"]==ship
        xml=proof["xml"].encode()
        assert sha256(xml).hexdigest()==proof["xmlSha256"]
        root=etree.fromstring(xml,parser=etree.XMLParser(resolve_entities=False,no_network=True))
        etree.XMLSchema(etree.parse(str(SCHEMA))).assertValid(root)
        get=lambda p, n=root:n.findtext(p,namespaces=NS)
        assert get("a:DespatchDocumentReference/b:ID")==proof["despatchId"]==chain.NOTICE
        assert get("a:AdditionalDocumentReference/b:ID")==rid and get("a:Shipment/b:ID")==ship
        assert get("a:DespatchSupplierParty/a:Party/a:PartyIdentification/b:ID")==proof["supplier"]=="SUP-0003"
        assert get("a:DeliveryCustomerParty/a:Party/a:PartyIdentification/b:ID")==proof["buyer"]=="CRUNCHCO-DEMO"
        data={row["lineUid"]:row for row in receipt["lines"]}
        lines=root.findall("a:ReceiptLine",NS)
        assert len(lines)==len(data)==len(proof["lines"])
        for line in lines:
            ident=get("b:ID",line)
            facts=data.pop(ident)
            assert tuple(int(get("b:"+f,line)) for f in ("ReceivedQuantity","RejectedQuantity","ShortQuantity"))==tuple(facts[k] for k in ("observed","rejected","short"))
            assert get("b:Note",line) == "Accepted into stock: " + str(facts["accepted"])
            assert get("a:DespatchLineReference/b:LineID",line)==ident.rsplit("-",1)[1]
            assert get("a:DespatchLineReference/a:DocumentReference/b:ID", line)==proof["despatchId"]
        assert not data
        trace=chain.reply(f'set r={FACTS}.Trace({queued["session"]})')
        assert [x["class"] for x in trace]==["BasketGuard.ReceiptAdvice.Request","BasketGuard.ReceiptAdvice.Reply"],trace
        assert trace[0]["source"]=="BG Local ReceiptAdvice Request" and trace[0]["target"]=="BG Local ReceiptAdvice Outbox"
        assert all(x["correlation"]==queued["correlation"] for x in trace)
        assert trace[1]["draftId"]==queued["draftId"] and trace[1]["outcome"]=="queued"
        again=enqueue(rid,ship,key,original)
        assert again["state"]=="replayed" and again["draftId"]==queued["draftId"]
        assert count()=="1" and show(rid,ship)==proof and chain.inspect()==unchanged
        assert proof["delivery"]=="local draft only; not sent"
        print("PASS final OASIS XSD, exact native transport/receipt/PO/party quantities, two-event Production trace and duplicate draft suppression",flush=True)
        return {"receiptAdvice":proof,"trace":trace,"singleStableDraft":True,"schema":"OASIS UBL 2.1 ReceiptAdvice"}
    finally:
        assert configure(False)["state"]=="disabled"
        adjust(False)
        assert enqueue(rid,ship,key,original)["state"]=="refused" and count()=="1"


if __name__ == "__main__":
    chain.main(verify)
