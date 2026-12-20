"""Isolated native receipt proof; never loaded by the application."""
import hashlib
import json
import re
from datetime import datetime, timedelta
from decimal import Decimal

from basketguard_action_chain_plan import snapshot
from basketguard_journal import sco_api, api_value
from basketguard_partner_intake import guard_native

TRUCK="d9882c88-e199-4d8b-a7c6-42243814230c"
PART="PART001"
SUPPLIER="SUP-0003"
WH="LOC-WARE-001"
ASOF="2026-12-14 08:00:00"
PREFIX="BG-LAB-RECEIPT-"
TABLE_SH="SC_Data.SupplyShipment"
TABLE_IN="SC_Data.ProductInventory"


def canon(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),default=str)


def getq(iris):
    return lambda sql,*args: [tuple(row) for row in iris.sql.exec(sql,*args)]


def truck(q):
    f=("uid","supplierId","status","destinationLocationId","actualShipDate",
       "requestedTimeOfArrival","estimatedTimeOfArrival","committedTimeOfArrival","actualTimeOfArrival")
    rows=q("SELECT "+",".join(f)+" FROM "+TABLE_SH+" WHERE %EXACT(uid)=?",TRUCK)
    if len(rows)!=1:
        raise ValueError("Exact truck absent")
    return {k:api_value(v,k) if v not in ("",None) else None for k,v in zip(f,rows[0])}


def manifest(q):
    return [{"line":str(uid),"part":str(item),"poLine":str(po or ""), "shipped":int(Decimal(str(qty))),"uom":str(uom)}
            for uid,item,po,qty,uom in q("SELECT uid,productId,purchaseOrderLineId,quantityShipped,unitOfMeasure FROM SC_Data.SupplyShipmentLine "
                                       "WHERE %EXACT(supplyShipmentId)=? ORDER BY lineNumber,uid",TRUCK)
            if Decimal(str(qty)).is_finite() and Decimal(str(qty))==int(Decimal(str(qty))) and Decimal(str(qty))>0]


def lots(q):
    return [{k:api_value(v,k) for k,v in zip(("uid","productId","siteLocationId","lotNumber","expirationDate","quantity","quantityUom"),row)}
            for row in q("SELECT uid,productId,siteLocationId,lotNumber,expirationDate,quantity,quantityUom FROM "
                         +TABLE_IN+" WHERE uid %STARTSWITH ? ORDER BY uid",PREFIX)]


def plan_state(q, lines):
    ledger,_=snapshot(q,ASOF,21)
    stock=ledger["stock"]
    skus=sorted({x["part"] for x in lines})
    return {"stock":{part:stock[part] for part in skus},
        "inbound":{part:sorted((typ["type"],typ.get("shipment") or typ.get("purchaseOrderLine") or "",
                               when.isoformat(),qty) for when,qty,typ in ledger["inbound"][part]) for part in skus}}


def inspect(iris):
    q=getq(iris)
    names=("SupplyShipment","SupplyShipmentLine","ProductInventory","PurchaseOrderLine")
    return canon({"schema":{t:q("SELECT column_name,data_type FROM INFORMATION_SCHEMA.COLUMNS WHERE lower(table_schema)='sc_data' "
                                "AND lower(table_name)=? ORDER BY ordinal_position",t.lower()) for t in names},
                  "truck":truck(q),"manifest":manifest(q),"lots":lots(q)})


def stamp(val):
    if not isinstance(val,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",val):
        raise ValueError("Explicit fixture UTC time required")
    return datetime.strptime(val,"%Y-%m-%dT%H:%M:%SZ")


def execute(iris,issue,body,forced):
    lab=iris.cls("BasketGuardSpike.ReceiptLab")
    if not lab.GuardEnabled():
        raise ValueError("Not an enabled disposable namespace")
    payload=json.loads(body)
    if set(payload)!={"shipment","receiptId","actual","scope","lines"} or payload["shipment"]!=TRUCK or payload["scope"]!="synthetic receiving fixture":
        raise ValueError("Exact lab truck and synthetic operator input are mandatory")
    if not re.fullmatch(r"BG-LAB-[A-Z0-9-]{1,24}",payload["receiptId"]):
        raise ValueError("Explicit lab receipt identifier")
    if not re.fullmatch(r"[0-9A-Fa-f-]{36}",issue):
        raise ValueError("Exact native issue identifier required")
    digest=hashlib.sha256(canon([issue,payload]).encode()).hexdigest()
    q=getq(iris)
    audit=lab.FindReceipt(TRUCK)
    if audit:
        saved=json.loads(audit)
        if saved["inputDigest"]!=digest:
            raise ValueError("Shipment already reconciled by another receipt or different disposition")
        return canon({"state":"replayed","receipt":saved})
    if str(iris.cls("BasketGuard.Util").AsOf())!=ASOF:
        raise ValueError("Seeded case date mismatch")
    actual=stamp(payload["actual"])
    if actual!=datetime.strptime(ASOF,"%Y-%m-%d %H:%M:%S"):
        raise ValueError("Lab arrival must be explicitly observed at the snapshot time, never before/after")
    run=lambda sql,*args: iris.sql.exec(sql,*args)
    with guard_native(run):
        decision=q("SELECT kind,objectId,undoneAt,done FROM BasketGuard_Data.Decision WHERE %EXACT(issueUid)=?",issue)
        status=q("SELECT status FROM SC_Data.Issue WHERE %EXACT(uid)=?",issue)
        if len(decision)!=1 or status!=[("closed",)] or decision[0][0:2]!=("shortage",PART) or decision[0][2]:
            raise ValueError("Exact closed original native Issue/decision is required")
        done=json.loads(decision[0][3])
        chase,reply=done.get("truckChase",{}),done.get("truckResponse",{})
        prior=truck(q)
        if chase.get("uid")!=TRUCK or reply.get("outcome")!="confirmed" or reply.get("shipment")!=TRUCK or prior["actualTimeOfArrival"] or prior["supplierId"]!=SUPPLIER or prior["destinationLocationId"]!=WH or prior["estimatedTimeOfArrival"]!=reply["estimatedAfter"]:
            raise ValueError("Receiver must verify the exact outstanding shipment and its recorded response")
        lines=manifest(q)
        existing={x["line"]:x for x in lines}
        if not lines or sum(x["shipped"] for x in lines if x["part"]==PART)!=440:
            raise ValueError("The exact 440-unit Candy Canes manifest was not found")
        all_native=q("SELECT COUNT(*) FROM SC_Data.SupplyShipmentLine WHERE %EXACT(supplyShipmentId)=?",TRUCK)
        if len(existing)!=int(all_native[0][0]) or not isinstance(payload["lines"],list) or len(payload["lines"])!=len(existing):
            raise ValueError("Every native shipment line needs an explicit disposition")
        if lots(q):
            raise ValueError("An unaudited lab stock row already exists")
        balances={}
        for row in lines:
            qty=q("SELECT quantity FROM SC_Data.PurchaseOrderLine WHERE %EXACT(uid)=?",row["poLine"])
            shipped=q("SELECT SUM(quantityShipped) FROM SC_Data.SupplyShipmentLine WHERE %EXACT(purchaseOrderLineId)=?",row["poLine"])
            if len(qty)!=1 or len(shipped)!=1:
                raise ValueError("Existing native PO line balance unavailable")
            balances[row["poLine"]]={"ordered":float(qty[0][0]),"dispatched":float(shipped[0][0] or 0),
                                     "remainingUndispatched":max(0,float(qty[0][0])-float(shipped[0][0] or 0))}
        batch=[]
        for incoming in payload["lines"]:
            if set(incoming)!={"line","accepted","rejected","short","lot","expiry"}:
                raise ValueError("Exact line and all counts, lot and expiry fields required")
            expected=existing.pop(incoming["line"],None)
            if expected is None:
                raise ValueError("Unknown or repeated shipment line")
            counts=[incoming[k] for k in ("accepted","rejected","short")]
            if any(type(n) is not int or n<0 for n in counts) or sum(counts)!=expected["shipped"]:
                raise ValueError("Accepted + rejected + short must match that exact line's shipped count")
            n,tag,exp=counts[0],incoming["lot"],incoming["expiry"]
            if n and (not re.fullmatch(r"LAB-[A-Z0-9-]{1,24}",tag) or stamp(exp)<actual+timedelta(days=21)):
                raise ValueError("Accepted units need an explicit fixture lot identifier and shippable expiry")
            if not n and (tag or exp):
                raise ValueError("Rejected/short-only lines never create stock")
            batch.append({**expected,**incoming,"observedAtDock":counts[0]+counts[1],"nativePOBalance":balances[expected["poLine"]]})
        if existing or len({x["lot"] for x in batch if x["accepted"]})!=sum(bool(x["accepted"]) for x in batch):
            raise ValueError("Untold line or duplicate lot")
        baseline=plan_state(q,lines)
        before_lines=lines
        # Stamp actual arrival through the native Data Model API, then stage only independently accepted quantities.
        sco_api("Update",TABLE_SH,TRUCK,{"actualTimeOfArrival":payload["actual"]})
        for line in batch:
            if not line["accepted"]:
                continue
            fields={"uid":PREFIX+line["lot"],"productId":line["part"],"siteLocationId":WH,"lotNumber":line["lot"],
                    "expirationDate":line["expiry"],"quantity":line["accepted"],"quantityUom":line["uom"]}
            sco_api("Create",TABLE_IN,None,fields)
            if forced:
                # Caller must see rollback even after native arrival and first accepted-lot writes.
                try:
                    sco_api("Create",TABLE_IN,None,{**fields,"productId":"BG-LAB-NONEXISTENT-PRODUCT"})
                except ValueError as exc:
                    raise ValueError("forced bad native line rejected after writes: "+str(exc)) from None
                raise ValueError("forced line unexpectedly accepted")
        seen=truck(q)
        if seen!={**prior,"actualTimeOfArrival":payload["actual"]} or manifest(q)!=before_lines:
            raise ValueError("Native arrival readback changed an unconfirmed field or the manifest")
        rows=lots(q)
        expected_rows=sorted(((PREFIX+x["lot"],x["part"],WH,x["lot"],x["expiry"],x["accepted"],x["uom"])
                             for x in batch if x["accepted"]))
        columns=("uid","productId","siteLocationId","lotNumber","expirationDate","quantity","quantityUom")
        if sorted(tuple(x[k] for k in columns) for x in rows)!=expected_rows:
            raise ValueError("Native accepted lots differ from the exact operator disposition")
        updated=plan_state(q,lines)
        def sources(rows):
            return sorted((typ,key,qty) for typ,key,_,qty in rows)
        for sku in updated["stock"]:
            accepted=sum(x["accepted"] for x in batch if x["part"]==sku)
            removed=[r for r in baseline["inbound"][sku] if r[1]==TRUCK]
            remaining=[r for r in baseline["inbound"][sku] if r[1]!=TRUCK]
            if (not removed or sources(updated["inbound"][sku])!=sources(remaining)
                or updated["stock"][sku]-baseline["stock"][sku]!=accepted):
                raise ValueError("Planning reconciliation failed; do not double-count or silently release a PO line")
        saved={"issue":issue,"shipment":TRUCK,"actual":payload["actual"],"source":"synthetic receiving fixture",
               "receiptId":payload["receiptId"],"inputDigest":digest,"lines":batch,"nativeLots":rows,
               "noOutboundSubmission":True,"before":baseline,"after":updated}
        lab.StoreReceipt(TRUCK,canon(saved))
        return canon({"state":"committed-fixture","receipt":saved})
