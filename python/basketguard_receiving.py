"""Strictly local receipt reconciliation for one closed, confirmed native truck chase."""
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta
from decimal import Decimal
import hashlib
import json
import re

from basketguard_action_chain_plan import snapshot
from basketguard_journal import api_value, sco_api
from basketguard_logic import dt
from basketguard_partner_intake import guard_native
from basketguard_truck_response import read as chase_read

SHIPMENT = "SC_Data.SupplyShipment"
INVENTORY = "SC_Data.ProductInventory"
LOCATION = "LOC-WARE-001"
UTC = "%Y-%m-%dT%H:%M:%SZ"
IDENT = re.compile(r"[A-Za-z0-9_.-]{1,64}")
LOT = re.compile(r"[A-Za-z0-9_.-]{1,48}")
FMT_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
RECEIPT_FIELDS = {"receiptId", "issueUid", "shipmentUid", "actualUTC", "lines"}
LINE_FIELDS = {"lineUid", "partId", "poLineUid", "shipped", "observed", "accepted", "rejected", "short",
               "lot", "expiryUTC", "rejectionReason", "shortReason"}


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=True)


def strict_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("Duplicate JSON field: " + key)
        out[key] = value
    return out


def key(val, pattern=IDENT):
    if not isinstance(val, str) or not pattern.fullmatch(val):
        raise ValueError("Use an exact native identifier or declared lot label.")
    return val


def time_utc(value):
    key(value, FMT_TIME)
    try:
        return datetime.strptime(value, UTC)
    except ValueError:
        raise ValueError("Use a valid, explicit UTC timestamp ending in Z.") from None


def parse(body):
    request = json.loads(body, object_pairs_hook=strict_pairs)
    if not isinstance(request, dict) or set(request) != RECEIPT_FIELDS:
        raise ValueError("Receipt must contain exact receiptId, issueUid, shipmentUid, actualUTC and lines.")
    for k in ("receiptId", "issueUid", "shipmentUid"):
        key(request[k])
    time_utc(request["actualUTC"])
    if not isinstance(request["lines"], list) or not 1 <= len(request["lines"]) <= 20:
        raise ValueError("Account for every shipment line (one to 20 lines).")
    seen, seen_tags = set(), set()
    for line in request["lines"]:
        if not isinstance(line, dict) or set(line) != LINE_FIELDS:
            raise ValueError("Every line requires native line/SKU/PO identifiers, all counts, and explicit disposition fields.")
        for k in ("lineUid", "partId", "poLineUid"):
            key(line[k])
        if line["lineUid"] in seen:
            raise ValueError("Repeated native shipment line.")
        seen.add(line["lineUid"])
        for k in ("shipped", "observed", "accepted", "rejected", "short"):
            if type(line[k]) is not int or not 0 <= line[k] <= 1_000_000:
                raise ValueError("Receipt counts must be nonnegative whole units.")
        if not line["shipped"] or line["observed"] != line["accepted"] + line["rejected"] or line["shipped"] != line["observed"] + line["short"]:
            raise ValueError("Observed must equal accepted + rejected; shipped must equal observed + short.")
        for n, note in (("rejected", "rejectionReason"), ("short", "shortReason")):
            text = line[note]
            if not isinstance(text,str) or text != text.strip() or len(text)>180 or any(ord(c)<32 for c in text) or bool(text) != bool(line[n]):
                raise ValueError("Supply a short reason for each non-zero rejected or short count, and no reason for zero.")
        if line["accepted"]:
            tag = key(line["lot"], LOT)
            if (line["partId"],tag.casefold()) in seen_tags:
                raise ValueError("Duplicate lot label for the same product.")
            seen_tags.add((line["partId"],tag.casefold()))
            time_utc(line["expiryUTC"])
        elif line["lot"] != "" or line["expiryUTC"] != "":
            raise ValueError("A zero-accepted line cannot create any native lot.")
    request["lines"].sort(key=lambda row: row["lineUid"])
    return request


def just_one(q, sql, *arg):
    rows = q(sql,*arg)
    if len(rows) != 1:
        raise ValueError("Expected one exact native record.")
    return rows[0]


def clean_ship(q, ship):
    columns = ("uid","supplierId","status","destinationLocationId","actualShipDate","requestedTimeOfArrival",
               "estimatedTimeOfArrival","committedTimeOfArrival","actualTimeOfArrival","notifyCarrier")
    vals=just_one(q,"SELECT "+",".join(columns)+" FROM "+SHIPMENT+" WHERE %EXACT(uid)=?",ship)
    return {k:api_value(v,k) if v not in ("",None) else None for k,v in zip(columns,vals)}


def manifest(q, ship):
    rows=q("SELECT uid,productId,purchaseOrderLineId,quantityShipped,unitOfMeasure FROM SC_Data.SupplyShipmentLine "
           "WHERE %EXACT(supplyShipmentId)=? ORDER BY uid",ship)
    if not 1<=len(rows)<=20 or len(rows)!=len({r[0] for r in rows}):
        raise ValueError("No bounded, unique native manifest.")
    out=[]
    for uid,item,po,qty,uom in rows:
        for ident in (uid,item,po):
            key(ident)
        shipped=Decimal(str(qty))
        if uom!="Each" or not shipped.is_finite() or shipped!=int(shipped) or not 1<=shipped<=1_000_000:
            raise ValueError("Only native Each lines with positive whole-unit shipments are supported.")
        out.append({"lineUid":uid,"partId":item,"poLineUid":po,"shipped":int(shipped),"uom":uom})
    return out


def balance(q, line, supplier):
    ordered, item, poid, uom, native_supplier = just_one(q,
      "SELECT l.quantity,l.productId,l.purchaseOrderId,l.unitOfMeasure,p.supplierId FROM SC_Data.PurchaseOrderLine l "
      "JOIN SC_Data.PurchaseOrder p ON p.uid=l.purchaseOrderId WHERE %EXACT(l.uid)=?",line["poLineUid"])
    if item!=line["partId"] or uom!=line["uom"] or supplier!=native_supplier:
        raise ValueError("Native shipment line does not match its own PO part, UOM and supplier.")
    shipped,=just_one(q,"SELECT SUM(quantityShipped) FROM SC_Data.SupplyShipmentLine WHERE %EXACT(purchaseOrderLineId)=?",line["poLineUid"])
    return {"poUid":poid,"ordered":float(ordered),"dispatched":float(shipped or 0),
            "remainingUndispatched":max(0,float(ordered)-float(shipped or 0))}


def planning(q, asof, window, parts):
    ledger,_=snapshot(q,asof,window)
    stock={sku:ledger["stock"][sku] for sku in parts}
    inbound={sku:Counter((t["type"],t.get("shipment") or t.get("purchaseOrderLine") or "",qty)
                           for _,qty,t in ledger["inbound"][sku]) for sku in parts}
    return stock,inbound


def lot_read(q, uid):
    columns=("uid","productId","siteLocationId","lotNumber","expirationDate","quantity","quantityUom","storageDate")
    row=just_one(q,"SELECT "+",".join(columns)+" FROM "+INVENTORY+" WHERE %EXACT(uid)=?",uid)
    return {k:api_value(v,k) for k,v in zip(columns,row)}


@contextmanager
def lock_inventory(run):
    """Protect both the absent lot check and insert against supported native stock mutations."""
    run("LOCK TABLE SC_Data.ProductInventory IN EXCLUSIVE MODE WAIT 2")
    try:
        yield
    finally:
        # Without IMMEDIATE, IRIS defers release to the outer commit or rollback.
        run("UNLOCK TABLE SC_Data.ProductInventory IN EXCLUSIVE MODE")


def execute(iris, body, operator, recorded_at):
    if not iris.cls("BasketGuard.Receiving").Allowed():
        raise ValueError("Receiving is not enabled in this local operator session.")
    req=parse(body)
    ship,issue,receipt=req["shipmentUid"],req["issueUid"],req["receiptId"]
    digest=hashlib.sha256(canon(req).encode()).hexdigest()
    impl=iris.cls("BasketGuard.Receiving")
    saved=impl.Find(ship,receipt)
    if saved:
        prior=json.loads(saved)
        if prior["inputDigest"]!=digest:
            raise ValueError("An immutable receipt already exists for this shipment or identifier.")
        return canon({"state":"replayed","receipt":prior})
    q=lambda sql,*args:[tuple(x) for x in iris.sql.exec(sql,*args)]
    run=lambda sql,*args:iris.sql.exec(sql,*args)
    util=iris.cls("BasketGuard.Util")
    asof=str(util.AsOf())
    window=int(util._GetParameter("SHIPWINDOWDAYS"))
    now=dt(recorded_at)
    planned=dt(asof)
    actual=time_utc(req["actualUTC"])
    if not planned or not now or actual>min(now,planned) or (planned.date()-actual.date()).days>1:
        raise ValueError("Arrival must have been observed no later than the active plan time and be within its receiving shift.")
    with guard_native(run), lock_inventory(run):
        kind,part,undone,decided,raw=just_one(q,"SELECT kind,objectId,undoneAt,decidedAt,done FROM "
                                            "BasketGuard_Data.Decision WHERE %EXACT(issueUid)=?",issue)
        status,=just_one(q,"SELECT status FROM SC_Data.Issue WHERE %EXACT(uid)=?",issue)
        dd=dt(decided)
        if status!="closed" or kind!="shortage" or undone or not dd or dd>now or now-dd>timedelta(days=1):
            raise ValueError("The original native chase must be closed, current and not undone.")
        done=json.loads(raw)
        chase,reply=done.get("truckChase",{}),done.get("truckResponse",{})
        before_ship=clean_ship(q,ship)
        if (chase.get("uid")!=ship or reply.get("shipment")!=ship or reply.get("outcome")!="confirmed" or reply.get("sample")
            or before_ship["status"]!="Shipped" or before_ship["destinationLocationId"]!=LOCATION
            or before_ship["notifyCarrier"] not in (None, False, 0)
            or before_ship["actualTimeOfArrival"] or not before_ship["actualShipDate"]
            or actual<time_utc(before_ship["actualShipDate"])):
            raise ValueError("Require the exact still-in-transit chased truck and a confirmed local supplier response.")
        row_id,=just_one(q,"SELECT ID FROM "+SHIPMENT+" WHERE %EXACT(uid)=?",ship)
        if chase_read(q,row_id,ship,part)!=reply.get("observed"):
            raise ValueError("Native truck or original part data changed after the response.")
        native_lines=manifest(q,ship)
        if len(native_lines)!=len(req["lines"]):
            raise ValueError("Account for every native line; no missing line is released.")
        before_balances={}
        for u,n in zip(req["lines"],native_lines):
            if any(u[k]!=n[k] for k in ("lineUid","partId","poLineUid","shipped")):
                raise ValueError("A declared line does not match the exact native manifest.")
            before_balances[n["poLineUid"]]=balance(q,n,before_ship["supplierId"])
            if not u["accepted"]:
                continue
            if (time_utc(u["expiryUTC"]).date()-planned.date()).days<window:
                raise ValueError("This tool cannot release an expired or near-expiry lot under the existing shelf-life rule.")
            if q("SELECT ID FROM "+INVENTORY+" WHERE productId=? AND siteLocationId=? AND lotNumber=?",u["partId"],LOCATION,u["lot"]):
                raise ValueError("The declared lot label already exists for that part and warehouse.")
        parts=sorted({u["partId"] for u in req["lines"]})
        before_stock,before_inbound=planning(q,asof,window,parts)
        lots=[]
        sco_api("Update",SHIPMENT,ship,{"actualTimeOfArrival":req["actualUTC"]})
        for i,u in enumerate(req["lines"]):
            if not u["accepted"]:
                continue
            lot_uid="BG-RCV-"+digest[:24]+"-"+str(i+1)
            if q("SELECT ID FROM "+INVENTORY+" WHERE uid=?",lot_uid):
                raise ValueError("Native receipt inventory identifier already exists.")
            fields={"uid":lot_uid,"productId":u["partId"],"siteLocationId":LOCATION,"lotNumber":u["lot"],
                    "expirationDate":u["expiryUTC"],"storageDate":req["actualUTC"],"quantity":u["accepted"],"quantityUom":"Each"}
            sco_api("Create",INVENTORY,None,fields)
            observed=lot_read(q,lot_uid)
            if observed!=fields:
                raise ValueError("Native inventory does not match the accepted lot.")
            lots.append(observed)
        if clean_ship(q,ship)!={**before_ship,"actualTimeOfArrival":req["actualUTC"]} or manifest(q,ship)!=native_lines:
            raise ValueError("Native arrival readback altered an unrelated field or dispatched history.")
        for n in native_lines:
            if balance(q,n,before_ship["supplierId"])!=before_balances[n["poLineUid"]]:
                raise ValueError("Native PO balance unexpectedly changed.")
        after_stock,after_inbound=planning(q,asof,window,parts)
        plan={}
        for sku in parts:
            expected=Counter({k:v for k,v in before_inbound[sku].items() if k[1]!=ship})
            arrived=sum(k[2]*v for k,v in before_inbound[sku].items() if k[1]==ship)
            accepted=sum(x["accepted"] for x in req["lines"] if x["partId"]==sku)
            if (after_stock[sku]-before_stock[sku]!=accepted or after_inbound[sku]!=expected or
                arrived!=sum(n["shipped"] for n in native_lines if n["partId"]==sku)):
                raise ValueError("Native stock and forecast did not account for this truck exactly once.")
            plan[sku]={"eligibleStockBefore":before_stock[sku],"eligibleStockAfter":after_stock[sku],
                       "removedInTransit":arrived,"thisTruckFutureInbound":0}
        proof={"schemaVersion":1,"receiptId":receipt,"issueUid":issue,"shipmentUid":ship,"operator":operator,
               "recordedAtUTC":now.strftime(UTC),"actualUTC":req["actualUTC"],"inputDigest":digest,
               "status":"not sent / local reconciliation","lines":req["lines"],"nativeAcceptedLots":lots,
               "unchangedPOBalances":before_balances,"plan":plan,"replacementCreated":False}
        if str(util.AsOf())!=asof or int(util._GetParameter("SHIPWINDOWDAYS"))!=window:
            raise ValueError("The plan or shelf-life policy changed during reconciliation.")
        packed=canon(proof)
        if len(packed)>28000:
            raise ValueError("Audit artifact exceeds its immutable record bound.")
        impl.Append(ship,receipt,issue,digest,operator,recorded_at,packed)
        if impl.Find(ship,receipt)!=packed:
            raise ValueError("Immutable receiving artifact did not read back.")
        return canon({"state":"recorded","receipt":proof})
