/// BasketGuard REST API, mounted at /api/basketguard (see BasketGuard.Installer).
Class BasketGuard.API Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

Parameter CHARSET = "utf-8";

Parameter HandleCorsRequest = 1;

XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
  <Route Url="/" Method="GET" Call="Dashboard"/>
  <Route Url="/dashboard" Method="GET" Call="Dashboard"/>
  <Route Url="/bi/supplier-shipments" Method="GET" Call="SupplierShipments"/>
  <Route Url="/health" Method="GET" Call="Health"/>
  <Route Url="/build-info" Method="GET" Call="BuildInfo"/>
  <Route Url="/lots/next/:item" Method="GET" Call="NextLot"/>
  <Route Url="/suppliers/ontime" Method="GET" Call="SupplierOnTime"/>
  <Route Url="/monday" Method="GET" Call="Monday"/>
  <Route Url="/christmas" Method="GET" Call="Christmas"/>
  <Route Url="/humidity" Method="GET" Call="Humidity"/>
  <Route Url="/humidity/poll" Method="POST" Call="HumidityPoll"/>
  <Route Url="/zones/accuracy" Method="GET" Call="ZoneAccuracy"/>
  <Route Url="/zones" Method="GET" Call="ZonePlan"/>
  <Route Url="/shift" Method="GET" Call="ShiftPlan"/>
  <Route Url="/shift" Method="POST" Call="ShiftSave"/>
  <Route Url="/shift" Method="DELETE" Call="ShiftRemove"/>
  <Route Url="/shift/:uid/confirm-call" Method="POST" Call="ShiftConfirmCall"/>
  <Route Url="/shortages/whatif" Method="GET" Call="ShortageWhatIf"/>
  <Route Url="/native-sam-case" Method="GET" Call="NativeSamCase"/>
  <Route Url="/native-sam-expiry" Method="GET" Call="NativeExpirySamCase"/>
  <Route Url="/kpi/:name" Method="GET" Call="KpiValue"/>
  <Route Url="/revenue" Method="GET" Call="Revenue"/>
  <Route Url="/items" Method="GET" Call="Items"/>
  <Route Url="/asof" Method="GET" Call="GetAsOf"/>
  <Route Url="/asof" Method="PUT" Call="SetAsOf"/>
  <Route Url="/demo/partner-sample" Method="GET" Call="PartnerSampleState"/>
  <Route Url="/demo/partner-sample/preview" Method="GET" Call="PartnerSamplePreview"/>
  <Route Url="/demo/partner-sample/apply/:proof" Method="POST" Call="ApplyPartnerSample"/>
  <Route Url="/demo/partner-sample/undo" Method="POST" Call="UndoPartnerSample"/>
  <Route Url="/demo/partner-despatch/sample" Method="GET" Call="PartnerDespatchSample"/>
  <Route Url="/demo/partner-despatch/preview" Method="POST" Call="PartnerDespatchPreview"/>
  <Route Url="/demo/partner-despatch/apply/:proof" Method="POST" Call="ApplyPartnerDespatch"/>
  <Route Url="/demo/inbound-notice" Method="GET" Call="InboundNoticeState"/>
  <Route Url="/demo/inbound-notice" Method="POST" Call="ApplyInboundNotice"/>
  <Route Url="/demo/inbound-notice/undo" Method="POST" Call="UndoInboundNotice"/>
  <Route Url="/decisions" Method="GET" Call="DecisionsState"/>
  <Route Url="/decisions/:uid/documents/:docId" Method="GET" Call="DecisionDocument"/>
  <Route Url="/decisions/:uid/undo" Method="POST" Call="UndoDecision"/>
  <Route Url="/decisions/:uid/sample-truck-response/:outcome" Method="POST" Call="SampleTruckResponse"/>
  <Route Url="/decisions/:uid/supplier-response/:outcome" Method="POST" Call="OperatorSupplierResponse"/>
  <Route Url="/decisions/:uid" Method="POST" Call="Decide"/>
  <Route Url="/demo/state" Method="GET" Call="DemoState"/>
  <Route Url="/demo/reset" Method="POST" Call="DemoReset"/>
  <Route Url="/selftest" Method="GET" Call="SelfTest"/>
  <Route Url="/sco/:entity" Method="GET" Call="ScoRead"/>
  <Route Url="/sco/:entity/:uid" Method="GET" Call="ScoReadOne"/>
  <Route Url="/openapi.json" Method="GET" Call="OpenAPISpec"/>
  <Route Url="/docs" Method="GET" Call="Docs"/>
</Routes>
}

/// GET /bi/supplier-shipments - fixed projection for Power BI, excluding contact details.
ClassMethod SupplierShipments() As %Status
{
    quit ..LeaseRoute("LiveSupplierShipments", "read")
}

ClassMethod LiveSupplierShipments() As %Status [ Private ]
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT Supplier, ShipmentId, Carrier, DeliveryStatus, DaysLate, CommittedArrival, EstimatedArrival, ActualArrival FROM BasketGuard_BI.SupplierShipments")
    set rows = []
    while rs.%Next() {
        set row = {}
        for i=1:1:8 {
            set key = $piece("Supplier,ShipmentId,Carrier,DeliveryStatus,DaysLate,CommittedArrival,EstimatedArrival,ActualArrival",",",i)
            set value = rs.%GetData(i)
            if value="" {
                do row.%Set(key,"","null")
            } else {
                do row.%Set(key,value,$select(key="DaysLate":"number",1:"string"))
            }
        }
        do rows.%Push(row)
    }
    if rs.%SQLCODE<0 {
        set %response.Status = "500 Internal Server Error"
        write {"error":"Shipment data unavailable"}.%ToJSON()
        quit $$$OK
    }
    do rows.%ToJSON()
    quit $$$OK
}

/// GET /build-info — deterministic fingerprints of the packaged cloud build inputs, not a Git SHA or live database checksum.
/// Response: {"status": "available", "schema": "basketguard-build-inputs-v1", "appInputsSha256": "...", "seedInputsSha256": "..."}
ClassMethod BuildInfo() As %Status
{
    do %response.SetHeader("Cache-Control", "no-store")
    set result = {"status": "unavailable"}
    try {
        set file = "/opt/basketguard/cloud/build-info.json"
        if ##class(%File).Exists(file) {
            set stream = ##class(%Stream.FileCharacter).%New()
            set sc = stream.LinkToFile(file)
            if sc {
                set data = {}.%FromJSON(stream.Read(1024))
                if (data.status = "available") && (data.schema = "basketguard-build-inputs-v1") && $match(data.appInputsSha256, "[a-f0-9]{64}") && $match(data.seedInputsSha256, "[a-f0-9]{64}") {
                    set result = {"status": "available", "schema": (data.schema), "appInputsSha256": (data.appInputsSha256), "seedInputsSha256": (data.seedInputsSha256)}
                }
            }
        }
    } catch ex { }
    write result.%ToJSON()
    quit $$$OK
}

/// GET /health — liveness check: app name and the as-of date the plan uses.
ClassMethod Health() As %Status
{
    write {"status": "ok", "app": "BasketGuard", "asOf": (##class(BasketGuard.Util).AsOf())}.%ToJSON()
    quit $$$OK
}

/// GET /lots/next/{item}?location=LOC-WARE-001&asOf=2026-12-14&windowDays=21 — next lot to pick (first expiring lot that still clears the ship window), with every skipped lot and why, the last day each lot may ship (lastShipDate) and the zones the item is stored in (pickZones, from the SCO custom objects BGZoneSlot and BGZone). asOf defaults to the app's as-of date (GET /asof), the same day the dashboard shows; days are whole calendar days.
/// Response: {"item": "PART003", "itemName": "Butter Sugar Cookies (12 ct)", "asOf": "2026-12-14", "shipWindowDays": 21, "shipRule": "Whole calendar days from the as-of date to the expiry date. A lot with 21 or more days left can ship (exactly 21 ships); fewer than 21 cannot, and 0 days means it expires today. lastShipDate is the last day a lot still has 21 days left.", "nextLot": {"lot": "111f92ef-a269-4ef6-8e60-475015b0d418", "inventoryId": "111f92ef-a269-4ef6-8e60-475015b0d418", "location": "LOC-WARE-001", "quantity": 2960, "uom": "Each", "expirationDate": "2027-01-11 14:26:00", "daysToExpiry": 28, "lastShipDate": "2026-12-21"}, "found": true, "skipped": [{"lot": "d9abe5f0-6cc5-4c2d-afac-3991f6893ea7", "inventoryId": "d9abe5f0-6cc5-4c2d-afac-3991f6893ea7", "location": "LOC-WARE-001", "quantity": 1690, "uom": "Each", "expirationDate": "2026-12-14 11:53:00", "daysToExpiry": 0, "reason": "expires today (11:53), so it cannot ship"}], "shippable": [{"lot": "111f92ef-a269-4ef6-8e60-475015b0d418", "inventoryId": "111f92ef-a269-4ef6-8e60-475015b0d418", "location": "LOC-WARE-001", "quantity": 2960, "uom": "Each", "expirationDate": "2027-01-11 14:26:00", "daysToExpiry": 28, "lastShipDate": "2026-12-21"}], "summary": {"expiredLots": 1, "tooSoonLots": 4, "shippableLots": 3, "shippableUnits": 9400}, "message": "Pick lot 111f92ef-a269-4ef6-8e60-475015b0d418 (2960 Each, expires 2027-01-11, ships until 2026-12-21). The item is stored in Mezzanine C, dehumidified cage (50%), Aisle B, middle racking (50%).", "pickZones": [{"zoneId": "Z-MEZZ-C", "name": "Mezzanine C, dehumidified cage", "sharePct": 50}, {"zoneId": "Z-AISLE-B", "name": "Aisle B, middle racking", "sharePct": 50}]}
ClassMethod NextLot(item As %String) As %Status
{
    quit ..LeaseRoute("LiveNextLot", "read", item)
}

ClassMethod LiveNextLot(item As %String) As %Status [ Private ]
{
    set asOf = $get(%request.Data("asOf", 1)), window = $get(%request.Data("windowDays", 1))
    if (asOf '= "") && '##class(BasketGuard.Util).IsDate(asOf) { quit ..BadRequest("asOf must be a real date YYYY-MM-DD.") }
    if (window '= "") && '$match(window, "\d{1,4}") { quit ..BadRequest("windowDays must be a whole number of days, 0 or more.") }
    set r = ##class(BasketGuard.Lots).NextLot(item, $get(%request.Data("location", 1)), asOf, window)
    if r.%IsDefined("error") {
        set %response.Status = "400 Bad Request"
    } elseif ('r.summary.shippableLots) && ('r.skipped.%Size()) {
        set found = "" &sql(SELECT uid INTO :found FROM SC_Data.Product WHERE uid = :item)
        set %response.Status = "404 Not Found", r.message = $select(found = "": "Unknown item "_item_": no SCO product has this id.", 1: "No stock of "_item_" in the warehouse.")
    }
    write r.%ToJSON()
    quit $$$OK
}

/// GET /zones/accuracy — synthetic loggers held out for 48 hours: error and per-limit outcomes.
ClassMethod ZoneAccuracy() As %Status
{
    quit ..LeaseRoute("LiveZoneAccuracy", "read")
}

ClassMethod LiveZoneAccuracy() As %Status [ Private ]
{
    write ##class(BasketGuard.Zones).AccuracyJSON()
    quit $$$OK
}

/// GET /shift?crew=6&hours=8 - the recommended decisions fitted into today's crew and clock.
/// Each task can include native.issue and native.workflow for an existing SCO issue. A workOrder UID means this exact task and timing were saved as planned; it never means completed. This GET does not create an Issue or save a plan.
/// Response: {"asOf": "2026-12-14 08:00:00", "crew": 6, "hoursPerPerson": 8, "crewHours": 48, "shiftStart": "Mon 8 AM", "shiftEnd": "Mon 4 PM", "timesAre": "warehouse time (America/New_York)", "workNeededHours": 74.2, "headline": "Your crew of 6 for 8 hours (48 crew-hours) fits 44 of 75 tasks...", "today": [{"kind": "shortage", "task": "Call Cocoa Ridge Chocolatiers about the late truck (requested arrival today)", "hours": 0.5, "start": "Mon 8 AM", "end": "Mon 8:05 AM", "deadline": "Mon 9 AM", "protects": 1994.58, "why": "23 store orders are already late", "waitCost": 1994.58, "late": false}], "nextShift": [], "protectedToday": 136893.83, "waitCost": 0, "lateTasks": 0, "assumptions": "Crew, shift length and work rates are assumptions you can change...", "saved": []}
ClassMethod ShiftPlan() As %Status
{
    quit ..LeaseRoute("LiveShiftPlan", "read")
}

ClassMethod LiveShiftPlan() As %Status [ Private ]
{
    if '..ShiftArgs(.crew, .hours) quit $$$OK
    write ##class(BasketGuard.Shift).PlanJSON(crew, hours)
    quit $$$OK
}

/// POST /shift?crew=6&hours=8 - save today's part of the plan as SCO work orders (custom object BGWorkOrder).
ClassMethod ShiftSave() As %Status
{
    quit ..LeaseRoute("LiveShiftSave", "write")
}

ClassMethod LiveShiftSave() As %Status [ Private ]
{
    if '..ShiftArgs(.crew, .hours) quit $$$OK
    set r = ##class(BasketGuard.Shift).Save(crew, hours)
    set %response.Status = r.httpStatus
    do r.%Remove("httpStatus")
    write r.%ToJSON()
    quit $$$OK
}

/// DELETE /shift - remove today's saved work orders.
ClassMethod ShiftRemove() As %Status
{
    quit ..LeaseRoute("LiveShiftRemove", "write")
}

ClassMethod LiveShiftRemove() As %Status [ Private ]
{
    set n = ##class(BasketGuard.Shift).Remove()
    if n < 0 {
        set %response.Status = 409
        write {"error": "Another warehouse update is in progress. Reload and try again."}.%ToJSON()
        quit $$$OK
    }
    do:n ##class(BasketGuard.Demo).Touch("shift", "")
    write {"removed": (n)}.%ToJSON()
    quit $$$OK
}

/// POST /shift/{uid}/confirm-call {"performed": true, "proof": "...", "note": "..."} — record a call already performed by an authenticated local operator.
/// Updates the exact planned BGWorkOrder to done and appends an actor/time/note audit. Never contacts anyone or changes an Issue, shipment or stock.
ClassMethod ShiftConfirmCall(uid As %String) As %Status
{
    if '##class(BasketGuard.Shift).CanConfirm() {
        set %response.Status = 403
        write {"error": "Only an authenticated local operator can record a call."}.%ToJSON()
        quit $$$OK
    }
    if '$match(uid, "WO-\d{4}-\d{2}-\d{2}-\d{3}") quit ..BadRequest("Unknown saved work order.")
    if ($zconvert($piece(%request.ContentType, ";", 1), "L") '= "application/json") {
        quit ..BadRequest("Send a JSON call confirmation.")
    }
    if '$isobject(%request.Content) || (%request.Content.Size > 4096) quit ..BadRequest("Send a short JSON call confirmation.")
    try {
        set body = {}.%FromJSON(%request.Content)
        set verified = (body.%GetTypeOf("performed") = "boolean") && body.performed
        set valid = verified && (body.%GetTypeOf("proof") = "string") && (body.%GetTypeOf("note") = "string")
    } catch {
        set valid = 0
    }
    if 'valid quit ..BadRequest("Confirm you performed this call, review its proof and add a note.")
    set r = ##class(BasketGuard.Shift).ConfirmCall(uid, body.proof, body.note)
    set %response.Status = r.httpStatus
    do r.%Remove("httpStatus")
    write r.%ToJSON()
    quit $$$OK
}

ClassMethod ShiftArgs(Output crew, Output hours) As %Boolean [ Private ]
{
    set crew = $get(%request.Data("crew", 1), 6), hours = $get(%request.Data("hours", 1), 8)
    if '$match(crew, "\d{1,2}") || (crew < 1) { do ..BadRequest("crew is a whole number of people from 1 to 50.") quit 0 }
    if '$match(hours, "\d{1,2}(\.\d+)?") || (hours < 1) || (hours > 12) { do ..BadRequest("hours is the shift length per person, from 1 to 12.") quit 0 }
    set:crew>50 crew = 50
    quit 1
}

/// GET /zones[?outdoorPeak=95] — zone-by-zone humidity plan from BasketGuard's own dataset
/// Response: {"location": "LOC-WARE-001", "asOf": "2026-12-14 08:00:00", "forecast": {"source": "open-meteo", "peakOutdoorRH": 86.0, "at": "2026-12-20 02:00:00"}, "headline": "$54,805 of stock in 5 slots (9,106 units) is forecast to exceed its humidity limit; move 9,106...", "shipWindowDays": 21, "unshippableUnitsLeftOut": 73024, "accuracy": {"summary": "Checked on our synthetic loggers: off by 1.6 %RH on average; 704 of 720 above/below-lim...", "zones": [{"zoneId": "Z-AISLE-B", "maeRH": 1.94, "worstMissRH": 6.0, "confidence": "checked"}]}, "zones": [{"zoneId": "Z-DOCK-A", "name": "Dock A, beside bay doors 1-4", "shortName": "Dock A", "nearDockDoors": true, "dehumidifier": false, "freeCapacityUnits": 2000, "readings": 336, "base": 13.27, "gain": 0.734, "r2": 0.915, "confidence": "checked", "productsAtRisk": 4, "unitsAtRisk": 7394, "predictedPeakRH": 76.4}], "moves": [{"productId": "PART013", "name": "Caramel Popcorn Tin", "family": "Popcorn", "limitRH": 60.0, "whatGoesWrong": "Caramel coating turns sticky", "fromZone": "Z-DOCK-A", "fromZoneName": "Dock A", "fromPeakRH": 76.4, "units": 2040, "overBy": 16.4, "unitCost": 6.5, "valueAtRisk": 13260.0, "toZone": "Z-MEZZ-C", "toZoneName": "Mezzanine C", "toPeakRH": 47.1, "unitsToMove": 2040, "value": 13260.0, "confidence": "checked", "confidenceNote": ""}], "unmoved": [], "unitsToMove": 9106, "valueAtRisk": 54804.5, "valueMoved": 54804.5, "valueNotMoved": 0.0, "currency": "USD", "dataset": "BasketGuard own dataset (data/own), synthetic logger readings, see data/own/README.md"}
ClassMethod ZonePlan() As %Status
{
    quit ..LeaseRoute("LiveZonePlan", "read")
}

ClassMethod LiveZonePlan() As %Status [ Private ]
{
    set peak = $get(%request.Data("outdoorPeak", 1))
    if (peak '= "") && ('$match(peak, "\d{1,3}(\.\d+)?") || (peak > 100)) { quit ..BadRequest("outdoorPeak is a relative humidity from 0 to 100.") }
    write ##class(BasketGuard.Zones).PlanJSON(peak)
    quit $$$OK
}

/// GET /native-sam-case — match a retained native SCO shortage analysis to the exact current sample inputs. Read only, no new analysis or operational writes. Returns matched, stale, or unavailable; opens no issue.
ClassMethod NativeSamCase() As %Status
{
    do %response.SetHeader("Cache-Control", "no-store")
    quit ..LeaseRoute("LiveNativeSamCase", "read")
}

ClassMethod LiveNativeSamCase() As %Status [ Private ]
{
    lock +^BasketGuard("decisions"):0
    else  quit ..NativeSamUnavailable()
    try {
        set result = ##class(BasketGuard.NativeSam).StatusJSON()
    } catch ex {
        set result = {"status":"unavailable"}.%ToJSON()
    }
    lock -^BasketGuard("decisions")
    write result
    quit $$$OK
}

ClassMethod NativeSamUnavailable() As %Status [ Private ]
{
    write {"status":"unavailable"}.%ToJSON()
    quit $$$OK
}

/// GET /native-sam-expiry — check a retained SCO scenario against the current expiry Issue and sampled lot inputs. Read only; no new SAM run or decision.
ClassMethod NativeExpirySamCase() As %Status
{
    do %response.SetHeader("Cache-Control", "no-store")
    quit ..LeaseRoute("LiveNativeExpirySamCase", "read")
}

ClassMethod LiveNativeExpirySamCase() As %Status [ Private ]
{
    lock +^BasketGuard("decisions"):0
    else  quit ..NativeSamUnavailable()
    try {
        set result = ##class(BasketGuard.NativeExpirySam).StatusJSON()
    } catch ex {
        set result = {"status":"unavailable"}.%ToJSON()
    }
    lock -^BasketGuard("decisions")
    write result
    quit $$$OK
}

/// GET /shortages/whatif?part=PART001&units=50&arrives=2026-12-16 — what-if for a short part: if this many more units arrive on this date, which waiting store orders ship on their date, which still wait, and when the last one ships.
/// Response: {"asOf": "2026-12-14 08:00:00", "part": "PART001", "name": "Candy Canes (12 ct)", "delivery": {"units": 50.0, "arrives": "2026-12-14"}, "baselineInbound": [{"arrives": "2026-12-15", "units": 290.0, "type": "open PO", "supplierId": "SUP-0002", "purchaseOrder": "75ec0d2d-690f-4f17-a5a9-0049c7bacb58", "purchaseOrderLine": "75ec0d2d-690f-4f17-a5a9-0049c7bacb58-30", "promised": "2026-12-14", "likely": "2026-12-15"}], "before": {"ordersWaiting": 23, "valueWaiting": 1994.58, "notCovered": 0, "lastShips": "2026-12-15"}, "after": {"ordersWaiting": 0, "valueWaiting": 0.0, "notCovered": 0, "lastShips": null}, "ordersFreed": 23, "valueFreed": 1994.58, "summary": "With 50 more Candy Canes (12 ct) on Mon, Dec 14, 23 store orders ($1,995) can ship today.", "orders": [{"order": "de9a5575-66ce-4c5f-ba9e-02d317e45ac9", "store": "Main Street Market", "shipBy": "2026-12-11", "value": 34.99, "before": "2026-12-15", "after": "2026-12-14", "waitingBefore": true, "waitingAfter": false, "daysSooner": 1, "stillWaitsFor": []}]}
ClassMethod ShortageWhatIf() As %Status
{
    quit ..LeaseRoute("LiveShortageWhatIf", "read")
}

ClassMethod LiveShortageWhatIf() As %Status [ Private ]
{
    set part = $get(%request.Data("part", 1)), units = $get(%request.Data("units", 1)), arrives = $get(%request.Data("arrives", 1))
    if part = "" { quit ..BadRequest("part is required, for example part=PART001.") }
    &sql(SELECT uid INTO :found FROM SC_Data.Product WHERE uid = :part)
    if SQLCODE '= 0 { set %response.Status = "404 Not Found" write {"error": ("No product "_part_".")}.%ToJSON() quit $$$OK }
    if '$match(units, "\d{1,7}(\.\d+)?") || (units <= 0) { quit ..BadRequest("units is the number of extra units that arrive, more than 0.") }
    set asOf = ##class(BasketGuard.Util).AsOf()
    if arrives = "" set arrives = $extract(asOf, 1, 10)
    if '##class(BasketGuard.Util).IsDate(arrives) { quit ..BadRequest("arrives must be a real date YYYY-MM-DD.") }
    if $extract(arrives, 1, 10) ] $zdate($zdateh($extract(asOf, 1, 10), 3) + 60, 3) { quit ..BadRequest("arrives must be within 60 days of the as-of date.") }
    write ##class(BasketGuard.Monday).WhatIfJSON(asOf, part, units, $extract(arrives, 1, 10), ##class(BasketGuard.Monday).#HORIZONDAYS, ##class(BasketGuard.Util).#SHIPWINDOWDAYS)
    quit $$$OK
}

/// GET /suppliers/ontime — supplier scorecard, best first: rank, on-time % (against the promise and against the date CrunchCo asked for), a rating against the average of all suppliers, average days late, shipments in transit past their promise.
/// Response: {"asOf": "2026-12-14 08:00:00", "definition": "On time = delivered no later than the supplier's committed arrival date. byRequested counts deliveries that arrived by the date CrunchCo asked for. rank 1 is the most often on time. rating compares a supplier with the average of all suppliers (59.7% on time): 3 points or more above is 'better than most', 3 or more below is 'worse than most'. expectedSlipDays is the average days late per delivery, counting on-time deliveries as 0; BasketGuard adds it to a promised date to get the likely date.", "averageOnTimePct": 59.7, "suppliers": [{"supplierId": "SUP-0003", "supplier": "Cocoa Ridge Chocolatiers", "delivered": 276, "onTime": 185, "late": 91, "inTransit": 20, "inTransitPastPromise": 10, "openPOs": 43, "openPOValue": 111615.0, "byRequested": 247, "onTimePct": 67.0, "byRequestedPct": 89.5, "avgDaysLateWhenLate": 2.1, "expectedSlipDays": 0.7, "rank": 1, "rating": "better than most"}]}
ClassMethod SupplierOnTime() As %Status
{
    quit ..LeaseRoute("LiveSupplierOnTime", "read")
}

ClassMethod LiveSupplierOnTime() As %Status [ Private ]
{
    write ##class(BasketGuard.Monday).SupplierScorecard().%ToJSON()
    quit $$$OK
}

/// GET /monday — Sam's Monday plan: actions, shortages by part, late store orders, expiring lots, suppliers.
/// Response: {"asOf": "2026-12-14 08:00:00", "horizonDays": 14, "shipWindowDays": 21, "headline": {"openOrdersDue": 304, "openValueDue": 26894.71, "ordersAtRisk": 23, "valueAtRisk": 1994.58, "ordersAlreadyLate": 127, "partsShort": 1, "lotsExpiringOrExpired": 64, "valueExpired": 56897.5, "valueExpiring": 331546.0}, "actions": [{"priority": 1, "kind": "shortage", "part": "PART001", "text": "Candy Canes (12 ct): 50 units short for 23 store orders worth $1,994.58 (Gingerbread Ho..."}], "shortages": [{"part": "PART001", "name": "Candy Canes (12 ct)", "unitsShort": 50.0, "ordersAtRisk": 23, "valueAtRisk": 1994.58, "firstShipBy": "2026-12-11", "baskets": ["Gingerbread House Kit Basket"], "shippableStock": 70.0, "inboundSoon": [{"likely": "2026-12-15", "qty": 290.0, "supplier": "Golden Oven Bakery", "supplierOnTimePct": 56.5, "type": "open PO", "supplierId": "SUP-0002", "purchaseOrder": "75ec0d2d-690f-4f17-a5a9-0049c7bacb58", "purchaseOrderLine": "75ec0d2d-690f-4f17-a5a9-0049c7bacb58-30", "promised": "2026-12-14"}], "bestSupplier": {"supplier": "Cocoa Ridge Chocolatiers", "supplierId": "SUP-0003", "onTimePct": 67.0}, "partSuppliers": [{"supplier": "Cocoa Ridge Chocolatiers", "supplierId": "SUP-0003", "onTimePct": 67.0}]}], "ordersAtRisk": [{"order": "de9a5575-66ce-4c5f-ba9e-02d317e45ac9", "store": "Main Street Market", "shipBy": "2026-12-11", "alreadyLate": true, "value": 34.99, "baskets": [{"product": "PROD002", "name": "Peppermint Lovers Basket", "qty": 1.0}], "missingParts": [{"part": "PART001", "name": "Candy Canes (12 ct)", "short": 2.0}]}], "lateOrdersByStore": [{"store": "Hilltop General Store", "orders": 16, "value": 1229.77}], "expiringLots": [{"lot": "364c0237-587f-47e1-821e-b92595de7cc7", "item": "PART015", "itemName": "Chocolate Covered Pretzels (8 oz)", "quantity": 230.0, "expirationDate": "2026-11-21", "daysToExpiry": -23, "state": "expired", "value": 1092.5}], "suppliers": [{"supplierId": "SUP-0001", "supplier": "North Pole Confections", "delivered": 304, "onTime": 169, "late": 135, "inTransit": 13, "inTransitPastPromise": 5, "openPOs": 28, "openPOValue": 88487.5, "onTimePct": 55.6, "avgDaysLateWhenLate": 2.5, "expectedSlipDays": 1.1, "rating": "poor"}]}
ClassMethod Monday() As %Status
{
    quit ..LeaseRoute("LiveMonday", "read")
}

ClassMethod LiveMonday() As %Status [ Private ]
{
    write ##class(BasketGuard.Monday).Brief().%ToJSON()
    quit $$$OK
}

/// GET /christmas — Christmas Eve countdown: every open store order whose store asked for delivery by Dec 24, when it ships, when it lands at the store, and why it is late against the asked date.
/// Response: {"asOf": "2026-12-14 08:00:00", "christmasEve": "2026-12-24", "daysLeft": 10, "definition": "Christmas orders: open store orders whose store asked for delivery by Christmas Eve. Sh...", "orders": 216, "value": 17046.57, "byChristmasEve": 216, "onAskedDate": 112, "afterChristmasEve": 0, "noStock": 0, "lateAgainstAsked": {"dateGone": 101, "parts": 2, "queue": 1}, "lateParts": [{"part": "Candy Canes (12 ct)", "orders": 2}], "truckDays": {"CUST003": 4, "CUST006": 3, "CUST005": 3, "CUST009": 3, "CUST001": 3, "CUST010": 3, "CUST008": 3, "CUST007": 3, "CUST004": 3, "CUST002": 3}, "days": [{"date": "2026-12-14", "arrive": 0, "wanted": 15}], "stores": [{"store": "Riverbend Pharmacy", "late": 18, "orders": 29}], "list": [{"order": "6950087e-5fca-46df-bba4-d7ce3f77d40e", "store": "Northpoint Foods", "storeId": "CUST004", "value": 49.99, "wanted": "2026-12-12", "truckDays": 3, "ships": "2026-12-14", "arrives": "2026-12-17", "status": "by Christmas Eve", "why": "the asked date is closer than a truck can make it"}]}
ClassMethod Christmas() As %Status
{
    quit ..LeaseRoute("LiveChristmas", "read")
}

ClassMethod LiveChristmas() As %Status [ Private ]
{
    write ##class(BasketGuard.Monday).ChristmasJSON(##class(BasketGuard.Util).AsOf(), ##class(BasketGuard.Util).#SHIPWINDOWDAYS)
    quit $$$OK
}

/// GET /humidity — stored hourly humidity around now, the alert threshold and open humidity issues (times in UTC).
/// Response: {"location": "LOC-WARE-001", "threshold": 80, "timesAreUTC": true, "now": "2026-12-19 06:59:15", "hours": [{"time": "2026-12-18 07:00:00", "rh": 80, "tempC": -1.4, "source": "open-meteo"}], "openIssues": [{"uid": "BG-HUM-20261219044912", "description": "Humidity 86% forecast at the warehouse, 12-20 02:00 UTC. Protect cookies.", "severity": 2, "urgency": 2, "raisedAt": "2026-12-19 04:49:12.688"}], "raisedAtIs": "the real clock time SCO raised the issue (UTC). The warehouse itself is replayed at 'now', so the two differ in the demo."}
ClassMethod Humidity() As %Status
{
    quit ..LeaseRoute("LiveHumidity", "read")
}

ClassMethod LiveHumidity() As %Status [ Private ]
{
    write ##class(BasketGuard.Weather.Monitor).Status().%ToJSON()
    quit $$$OK
}

/// POST /humidity/poll {"source":"file"} — fetch the forecast now, store it and open an SCO Issue if it crosses the threshold (send source "file" to use the bundled sample feed)
ClassMethod HumidityPoll() As %Status
{
    quit ..LeaseRoute("LiveHumidityPoll", "write")
}

ClassMethod LiveHumidityPoll() As %Status [ Private ]
{
    set body = {}
    try { set:$isobject(%request.Content) body = {}.%FromJSON(%request.Content) } catch { }
    set source = $get(%request.Data("source", 1), body.source)
    set r = ##class(BasketGuard.Weather.Monitor).Poll(source, $username)
    write r.%ToJSON()
    quit $$$OK
}

/// GET /kpi/{name}[?expandDimension=x] — SCO Business KPI value from SCO's own KPI code
/// (the class behind /api/SC/scbi/v1/kpi/values), so the dashboard needs only one login.
/// Response: {"kpiName": "BG_SupplierOnTime", "values": [{"label": "kpi", "value": 60, "details": {"rawValue": 994, "baseValue": 1667}}]}
ClassMethod KpiValue(name As %String) As %Status
{
    quit ..LeaseRoute("LiveKpiValue", "read", name)
}

ClassMethod LiveKpiValue(name As %String) As %Status [ Private ]
{
    if $extract(name, 1, 3) '= "BG_" { set %response.Status = "404 Not Found" write {"error": "unknown KPI"}.%ToJSON() quit $$$OK }
    set r = ##class(BasketGuard.Util).KpiValue(name, $get(%request.Data("expandDimension", 1)), .status)
    set %response.Status = status
    write r.%ToJSON()
    quit $$$OK
}

/// GET /revenue — basket revenue by product: shipped vs still open.
ClassMethod Revenue() As %Status
{
    quit ..LeaseRoute("LiveRevenue", "read")
}

ClassMethod LiveRevenue() As %Status [ Private ]
{
    set out = []
    set sql = "SELECT l.productId, p.name, SUM(CASE WHEN %EXACT(o.orderStatus) IN ('Closed','FullShip') THEN l.value ELSE 0 END) shipped,"
            _" SUM(CASE WHEN %EXACT(o.orderStatus) IN ('Open','PartialShip') THEN l.value ELSE 0 END) openv, SUM(l.quantity) units"
            _" FROM SC_Data.SalesOrderLine l JOIN SC_Data.SalesOrder o ON o.uid = l.salesOrderId LEFT JOIN SC_Data.Product p ON p.uid = l.productId"
            _" GROUP BY l.productId ORDER BY SUM(l.value) DESC"
    set rs = ##class(%SQL.Statement).%ExecDirect(, sql)
    while rs.%Next() {
        do out.%Push({"product": (rs.productId), "name": (rs.name), "shippedRevenue": (+rs.shipped), "openRevenue": (+rs.openv), "units": (+rs.units)})
    }
    write {"currency": "USD", "products": (out)}.%ToJSON()
    quit $$$OK
}

/// GET /sco/{entity} — SCO's own Data API answer, read-only and without a login on the live
/// demo, so anyone can check BasketGuard's claims against SCO itself. entity is one of SCO's
/// Data API paths: issues, bgproblems, bgzones, bgzoneslots, bgzonereadings, bgweatherreadings,
/// bghumiditylimits, bgworkorders, bgexpectations, purchaseorders, purchaseorderlines, supplyshipments, salesshipments. The
/// answer is exactly what /api/SC/scdata/v1/{entity} returns (SCO lists at most 100 records).
ClassMethod ScoRead(entity As %String) As %Status
{
    quit ..LeaseRoute("LiveScoRead", "read", entity)
}

/// GET /sco/{entity}/{uid} — one record from SCO's own Data API, as /api/SC/scdata/v1/{entity}/{uid}.
ClassMethod ScoReadOne(entity As %String, uid As %String) As %Status
{
    quit ..LeaseRoute("LiveScoRead", "read", entity_"|"_uid)
}

ClassMethod LiveScoRead(arg As %String) As %Status [ Private ]
{
    set entity = $piece(arg, "|"), uid = $piece(arg, "|", 2, *)
    set names = {"issues": "Issue", "bgproblems": "BGProblem", "bgzones": "BGZone", "bgzoneslots": "BGZoneSlot", "bgzonereadings": "BGZoneReading",
                 "bgweatherreadings": "BGWeatherReading", "bghumiditylimits": "BGHumidityLimit", "bgworkorders": "BGWorkOrder", "bgexpectations": "BGExpectation", "purchaseorders": "PurchaseOrder",
                 "purchaseorderlines": "PurchaseOrderLine", "supplyshipments": "SupplyShipment", "salesshipments": "SalesShipment"}
    set one = names.%Get(entity)
    if one = "" quit ..BadRequest("Unknown SCO entity. Use one of: issues, bgproblems, bgzones, bgzoneslots, bgzonereadings, bgweatherreadings, bghumiditylimits, bgworkorders, bgexpectations, purchaseorders, purchaseorderlines, supplyshipments, salesshipments.")
    set method = $select(uid '= "": "Get"_one_"ById", 1: "Get"_one_"s")
    // SCO's implementation writes trace lines to the current device and its answer to %response.
    set io = $io, null = "/dev/null"
    open null:("W"):2
    set quiet = $test
    use:quiet null
    try {
        set r = $select(uid '= "": $classmethod("datamodelAPI.impl", method, uid), 1: $classmethod("datamodelAPI.impl", method))
    } catch ex {
        set r = {"Status": "Error", "Message": (ex.DisplayString())}
    }
    if quiet { use io  close null }
    write $select($isobject(r): r.%ToJSON(), 1: r)
    quit $$$OK
}

/// GET /items — parts held in the warehouse, for the lot finder.
ClassMethod Items() As %Status
{
    quit ..LeaseRoute("LiveItems", "read")
}

ClassMethod LiveItems() As %Status [ Private ]
{
    set out = []
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT %EXACT(i.productId) productId, MAX(%EXACT(p.name)) name FROM SC_Data.ProductInventory i LEFT JOIN SC_Data.Product p ON p.uid = i.productId GROUP BY %EXACT(i.productId) ORDER BY 1")
    while rs.%Next() { do out.%Push({"id": (rs.productId), "name": (rs.name)}) }
    write out.%ToJSON()
    quit $$$OK
}

/// GET /asof — the date the plan treats as "today".
ClassMethod GetAsOf() As %Status
{
    quit ..LeaseRoute("LiveGetAsOf", "read")
}

ClassMethod LiveGetAsOf() As %Status [ Private ]
{
    write {"asOf": (##class(BasketGuard.Util).AsOf())}.%ToJSON()
    quit $$$OK
}

/// PUT /asof {"asOf":"2026-12-21"} — set the date the plan treats as "today" (send "today" for the real date); rebuilds the date-based cubes.
ClassMethod SetAsOf() As %Status
{
    quit ..LeaseRoute("LiveSetAsOf", "write")
}

ClassMethod LiveSetAsOf() As %Status [ Private ]
{
    set asOf = ""
    try {
        set body = {}.%FromJSON(%request.Content)
        set:body.%IsA("%Library.DynamicObject")&&(body.%GetTypeOf("asOf")="string") asOf = body.asOf
    } catch { }
    if '##class(BasketGuard.Util).IsDate(asOf, 1) {
        quit ..BadRequest("asOf must be a real date (YYYY-MM-DD) or ""today"", sent as JSON: {""asOf"":""2026-12-21""}. The as-of date was not changed.")
    }
    set shared = ##class(BasketGuard.Demo).Enabled(), problem = "", acquired = 1
    if shared {
        lock +^BasketGuard("decisions"):10
        set acquired = $test
    }
    if 'acquired {
        set %response.Status = "409 Conflict"
        write {"error": "A demo change is in progress. Try again in a moment."}.%ToJSON()
        quit $$$OK
    }
    try {
        if $get(^BasketGuard("asOf")) '= asOf {
            set ^BasketGuard("asOf") = asOf
            do ##class(BasketGuard.Demo).Touch("date", $username)
        }
        do ##class(BasketGuard.Installer).BuildCubes()
    } catch ex {
        set problem = $system.Status.GetErrorText(ex.AsStatus())
    }
    if shared { lock -^BasketGuard("decisions") }
    if problem '= "" {
        set %response.Status = "500 Internal Server Error"
        write {"error": (problem)}.%ToJSON()
        quit $$$OK
    }
    write {"asOf": (##class(BasketGuard.Util).AsOf())}.%ToJSON()
    quit $$$OK
}

/// GET /decisions — problems to decide as open SCO Issues, with the options SCO's issue analysis saved, the cost of doing nothing and today's decisions.
/// Response: {"asOf": "2026-12-14 08:00:00", "currency": "USD", "headline": "23 store orders wait for 50 more Candy Canes (12 ct). Chase Cocoa Ridge Chocolatiers' t...", "estimateNote": "Dollar figures are estimates per option, not measured savings: a shortage option's figure is money spent, a damp-air...", "open": [{"uid": "BG-SHT-20261219045103-R60", "kind": "shortage", "title": "Candy Canes (12 ct) short: $1,995 of store orders waiting", "atStake": 1994.58, "severity": 2, "urgency": 1, "opened": "2026-12-19 04:51:03.813", "analysis": {"status": "ready", "run": 1, "analysisId": "113", "rootCause": "Candy Canes (12 ct) is 50 units short for 23 store orders (Gingerbread House Kit Basket...", "impact": "$1,995 of store orders cannot be packed.", "recommendation": "Chase Cocoa Ridge Chocolatiers' late truck", "options": [{"number": "1", "name": "Chase Cocoa Ridge Chocolatiers' late truck", "description": "A truck with 440 units left Cocoa Ridge Chocolatiers and was due Tue, Dec 8; it is now ...", "costImpact": 0, "timeImpact": 1, "recommended": 1}], "analysedAt": "2026-12-19 04:52:00.427"}, "workflow": {"status": "waiting", "message": "Waiting for your decision (an SCO Workflow task for the BasketGuard Planner role)."}}], "pending": 0, "done": [], "lastFailure": "", "how": "Each problem is an SCO Issue. The planner chooses one native scenario. The card shows w..."}
ClassMethod DecisionsState() As %Status
{
    quit ..LeaseRoute("LiveDecisionsState", "read")
}

ClassMethod LiveDecisionsState() As %Status [ Private ]
{
    set sameSite = %request.GetCgiEnv("HTTP_SEC_FETCH_SITE") = "same-origin"
    do %response.SetHeader("Cache-Control", "no-store")
    write ##class(BasketGuard.Decisions).State(sameSite).%ToJSON()
    quit $$$OK
}

/// POST /decisions/{uid} {"option":"1","why":"dry zones have room"} — carry out one of SCO's options for the issue and close it in SCO, recording who, when and why.
ClassMethod Decide(uid As %String) As %Status
{
    quit ..LeaseRoute("LiveDecide", "write", uid)
}

ClassMethod LiveDecide(uid As %String) As %Status [ Private ]
{
    set body = ""
    try { set body = {}.%FromJSON(%request.Content) } catch { }
    if '$isobject(body) || 'body.%IsA("%Library.DynamicObject") || (body.option = "") {
        quit ..BadRequest("Send the option number as JSON: {""option"":""1"",""why"":""...""}.")
    }
    set why = $select(body.%GetTypeOf("why") = "string": body.why, 1: "")
    set r = ##class(BasketGuard.Decisions).Decide(uid, body.option_"", why)
    set %response.Status = r.httpStatus
    do r.%Remove("httpStatus")
    write r.%ToJSON()
    quit $$$OK
}

/// GET /decisions/{uid}/documents/{docId}?format=ubl — download an unsent draft as JSON (default) or UBL 2.1 XML; Undo cancels it.
ClassMethod DecisionDocument(uid As %String, docId As %String) As %Status
{
    do %response.SetHeader("Cache-Control", "no-store")
    if '$match(docId, "(PO|ASN)-[a-f0-9]{32}") {
        set %response.Status = "404 Not Found"
        write {"error": "No live draft for this decision."}.%ToJSON()
        quit $$$OK
    }
    set doc = ##class(BasketGuard.Decisions).Document(uid, docId)
    if '$isobject(doc) {
        set %response.Status = "404 Not Found"
        write {"error": "No live draft for this decision."}.%ToJSON()
        quit $$$OK
    }
    set format = $get(%request.Data("format", 1))
    if format = "ubl" {
        if 'doc.%IsDefined("ublXml") {
            set %response.Status = "404 Not Found"
            write {"error": "No UBL draft for this decision. The JSON planning receipt may still be available."}.%ToJSON()
            quit $$$OK
        }
        set %response.ContentType = "application/xml"
        do %response.SetHeader("Content-Disposition", "attachment; filename="""_docId_"-DRAFT.xml""")
        write doc.ublXml
        quit $$$OK
    }
    if (format '= "") && (format '= "json") quit ..BadRequest("Use format=json or format=ubl.")
    if doc.%IsDefined("ublXml") do doc.%Remove("ublXml")
    do %response.SetHeader("Content-Disposition", "attachment; filename="""_docId_".json""")
    write doc.%ToJSON()
    quit $$$OK
}

/// POST /decisions/{uid}/undo — restore saved values and open a new SCO issue linked to this one.
ClassMethod UndoDecision(uid As %String) As %Status
{
    quit ..LeaseRoute("LiveUndoDecision", "write", uid)
}

ClassMethod LiveUndoDecision(uid As %String) As %Status [ Private ]
{
    set why = ""
    if $isobject(%request.Content) && (%request.Content.Size > 0) {
        try { set body = {}.%FromJSON(%request.Content) } catch { set body = "" }
        if '$isobject(body) || 'body.%IsA("%Library.DynamicObject") quit ..BadRequest("Send optional reason as a JSON object.")
        if body.%GetTypeOf("why") = "string" set why = body.why
    }
    set r = ##class(BasketGuard.Decisions).Undo(uid, why)
    set %response.Status = r.httpStatus
    do r.%Remove("httpStatus")
    write r.%ToJSON()
    quit $$$OK
}

/// POST /decisions/{uid}/sample-truck-response/{outcome} {"proof":"<opaque receipt key>"} — replay only a fixed confirmed/refused example for the exact chased truck.
/// Requires an isolated demo warehouse and an active prior chase for the seeded truck. The only body field allowed is the exact response key. No external message or stock receipt.
ClassMethod SampleTruckResponse(uid As %String, outcome As %String) As %Status
{
    if '$match(uid, "[a-zA-Z0-9-]{1,256}") quit ..BadRequest("Use the exact Issue identifier.")
    if (outcome '= "confirmed") && (outcome '= "refused") quit ..BadRequest("Use confirmed or refused.")
    quit ..LeaseRoute("LiveSampleTruckResponse", "write", uid_"|"_outcome)
}

ClassMethod LiveSampleTruckResponse(key As %String) As %Status [ Private ]
{
    set uid = $piece(key, "|", 1), outcome = $piece(key, "|", 2)
    set invalid = "Reload the exact decision receipt; send only its response key."
    if '$isobject(%request.Content) || (%request.Content.Size = 0) || (%request.Content.Size > 128) quit ..BadRequest(invalid)
    set body = ""
    try { set body = {}.%FromJSON(%request.Content) } catch { }
    if '$isobject(body) || 'body.%IsA("%Library.DynamicObject") quit ..BadRequest(invalid)
    set it = body.%GetIterator(), n = 0, proof = ""
    while it.%GetNext(.field, .value) {
        set n = n+1
        if (field = "proof") && (body.%GetTypeOf("proof") = "string") set proof = value
    }
    if (n '= 1) || '$match(proof, "[a-f0-9]{32}") quit ..BadRequest(invalid)
    set r = ##class(BasketGuard.Decisions).RecordSampleTruckResponse(uid, outcome, proof)
    set %response.Status = r.httpStatus
    do r.%Remove("httpStatus")
    write r.%ToJSON()
    quit $$$OK
}

/// POST /decisions/{uid}/supplier-response/{outcome} — an enabled local operator records an already-received reply for the exact truck.
/// Accepts only same-origin browser JSON and the current private X-BasketGuard-Reply receipt key. No messages, uploads or stock receipts.
ClassMethod OperatorSupplierResponse(uid As %String, outcome As %String) As %Status
{
    do %response.SetHeader("Cache-Control", "no-store")
    set host = %request.GetCgiEnv("HTTP_HOST"), https = $zconvert(%request.GetCgiEnv("HTTPS"), "L")
    set origin = $select((https = "on") || (https = "1"): "https://", 1: "http://")_host
    set sameOrigin = (host '= "") && (%request.GetCgiEnv("HTTP_ORIGIN") = origin) && (%request.GetCgiEnv("HTTP_SEC_FETCH_SITE") = "same-origin") && (%request.GetCgiEnv("HTTP_SEC_FETCH_MODE") = "same-origin")
    set proof = %request.GetCgiEnv("HTTP_X_BASKETGUARD_REPLY")
    if '##class(BasketGuard.Decisions).SupplierResponseAllowed() || 'sameOrigin || '$match(proof, "[a-f0-9]{32}") {
        set %response.Status = "403 Forbidden"
        write {"error": "This action requires the current receipt in an enabled, authenticated local browser on the same origin."}.%ToJSON()
        quit $$$OK
    }
    if '$match(uid, "[a-zA-Z0-9-]{1,256}") || ((outcome '= "confirmed") && (outcome '= "refused")) quit ..BadRequest("Use the exact Issue identifier and confirmed or refused reply.")
    if ($zconvert($piece(%request.ContentType, ";", 1), "L") '= "application/json") || '$isobject(%request.Content) || (%request.Content.Size > 1000) quit ..BadRequest("Send only a short JSON reply.")
    set valid = 0
    try {
        set body = {}.%FromJSON(%request.Content)
        set valid = body.%IsA("%Library.DynamicObject") && (body.%Size() = 3) && $match(body.shipment, "[a-zA-Z0-9-]{1,128}") && (body.%GetTypeOf("etaUTC") = "string") && (body.%GetTypeOf("reference") = "string")
    } catch { set valid = 0 }
    if 'valid quit ..BadRequest("Send the exact shipment, reported UTC ETA (empty for refusal), and a short received-reply reference.")
    set r = ##class(BasketGuard.Decisions).RecordBrowserSupplierResponse(uid, outcome, body.etaUTC, body.reference, proof, body.shipment)
    set %response.Status = r.httpStatus
    do r.%Remove("httpStatus")
    write r.%ToJSON()
    quit $$$OK
}

/// GET /demo/inbound-notice — read the receipt and forecast comparison for the bundled sample.
ClassMethod InboundNoticeState() As %Status
{
    quit ..LeaseRoute("LiveInboundNoticeState", "read")
}

ClassMethod LiveInboundNoticeState() As %Status [ Private ]
{
    write ##class(BasketGuard.InboundNotice).State().%ToJSON()
    quit $$$OK
}

/// POST /demo/inbound-notice — apply the bundled sample in the December 15 scenario; no documents are sent.
ClassMethod ApplyInboundNotice() As %Status
{
    quit ..LeaseRoute("LiveInboundNotice", "write", "apply")
}

/// POST /demo/inbound-notice/undo — restore the prior native estimated arrival if nothing else changed it.
ClassMethod UndoInboundNotice() As %Status
{
    quit ..LeaseRoute("LiveInboundNotice", "write", "undo")
}

ClassMethod LiveInboundNotice(action As %String) As %Status [ Private ]
{
    if $isobject(%request.Content) && (%request.Content.Size > 0) quit ..BadRequest("This sample endpoint does not accept uploads or request data.")
    set out = ##class(BasketGuard.InboundNotice).Act(action)
    if out.%IsDefined("httpStatus") {
        set %response.Status = out.httpStatus
        do out.%Remove("httpStatus")
    }
    write out.%ToJSON()
    quit $$$OK
}

/// GET /demo/partner-sample — active receipt for the fixed partner despatch sample in this warehouse.
ClassMethod PartnerSampleState() As %Status
{
    quit ..LeaseRoute("LivePartnerSample", "read", "state")
}

/// GET /demo/partner-sample/preview — preview native fields and planning impact without writing anything.
ClassMethod PartnerSamplePreview() As %Status
{
    quit ..LeaseRoute("LivePartnerSample", "read", "preview")
}

/// POST /demo/partner-sample/apply/{proof} — save only the bundled despatch after a matching warehouse preview.
ClassMethod ApplyPartnerSample(proof As %String) As %Status
{
    if '$match(proof, "[a-f0-9]{64}") quit ..BadRequest("Run a fresh sample preview before applying.")
    quit ..LeaseRoute("LivePartnerSample", "write", proof)
}

/// POST /demo/partner-sample/undo — restore the native warehouse after the fixed despatch sample.
ClassMethod UndoPartnerSample() As %Status
{
    quit ..LeaseRoute("LivePartnerSample", "write", "undo")
}

ClassMethod LivePartnerSample(action As %String) As %Status [ Private ]
{
    if $isobject(%request.Content) && (%request.Content.Size > 0) quit ..BadRequest("No documents can be uploaded to this sample.")
    set r = $select((action = "state") || (action = "preview") || (action = "undo"): ##class(BasketGuard.PartnerSample).Run(action),
                    1: ##class(BasketGuard.PartnerSample).Run("apply", action))
    if r.%IsDefined("httpStatus") {
        set %response.Status = r.httpStatus
        do r.%Remove("httpStatus")
    }
    write r.%ToJSON()
    quit $$$OK
}

/// GET /demo/partner-despatch/sample — the bundled UBL 2.1 DespatchAdvice as text, to edit and paste back.
ClassMethod PartnerDespatchSample() As %Status
{
    write {"xml": (##class(BasketGuard.PartnerSample).SampleXML())}.%ToJSON()
    quit $$$OK
}

/// POST /demo/partner-despatch/preview {"xml": "<DespatchAdvice ...>"} — preview your own UBL 2.1 DespatchAdvice without writing anything.
/// Same strict profile and SCO checks as the bundled sample: known supplier, carrier, places and open PO lines, up to 12,000 bytes.
ClassMethod PartnerDespatchPreview() As %Status
{
    quit ..LeaseRoute("LivePartnerDespatch", "read", "preview")
}

/// POST /demo/partner-despatch/apply/{proof} {"xml": "<DespatchAdvice ...>"} — record the same document in SCO after a matching preview.
/// Undo with POST /demo/partner-sample/undo; Reset demo also removes it.
ClassMethod ApplyPartnerDespatch(proof As %String) As %Status
{
    if '$match(proof, "[a-f0-9]{64}") quit ..BadRequest("Run a fresh preview of your document before recording it.")
    quit ..LeaseRoute("LivePartnerDespatch", "write", proof)
}

ClassMethod LivePartnerDespatch(action As %String) As %Status [ Private ]
{
    set why = "Send {""xml"": ""...""} with one UBL 2.1 DespatchAdvice of up to 12,000 bytes."
    if '$isobject(%request.Content) || (%request.Content.Size = 0) || (%request.Content.Size > 60000) quit ..BadRequest(why)
    try {
        set body = {}.%FromJSON(%request.Content)
        set raw = $zconvert(body.%Get("xml"), "O", "UTF8")
    } catch {
        set raw = ""
    }
    if (raw = "") || ($length(raw) > 12000) quit ..BadRequest(why)
    set payload = $system.Encryption.Base64Encode(raw, 1)
    set r = $select(action = "preview": ##class(BasketGuard.PartnerSample).Run("preview", "", payload),
                    1: ##class(BasketGuard.PartnerSample).Run("apply", action, payload))
    if r.%IsDefined("httpStatus") {
        set %response.Status = r.httpStatus
        do r.%Remove("httpStatus")
    }
    write r.%ToJSON()
    quit $$$OK
}

/// GET /demo/state — shared-demo idle window and its most recent change; never resets.
ClassMethod DemoState() As %Status
{
    quit ..LeaseRoute("", "state")
}

/// POST /demo/reset — put the demo back as installed: zones, lots and the as-of date; decisions are forgotten, closed SCO Issues stay as history.
ClassMethod DemoReset() As %Status
{
    quit ..LeaseRoute("LiveDemoReset", "write")
}

ClassMethod LiveDemoReset() As %Status [ Private ]
{
    set shared = ##class(BasketGuard.Demo).Enabled()
    set r = $select(shared: ##class(BasketGuard.Demo).VisitorReset(), 1: ##class(BasketGuard.Decisions).Reset())
    set:'r.reset %response.Status = $select(r.busy: "409 Conflict", 1: "500 Internal Server Error")
    write r.%ToJSON()
    quit $$$OK
}

/// GET /selftest — check everything: runs the checks a judge would make (data, KPIs, lot finder, weather issue, decisions, API) and answers pass or fail for each.
ClassMethod SelfTest() As %Status
{
    quit ..LeaseRoute("LiveSelfTest", "read")
}

ClassMethod LiveSelfTest() As %Status [ Private ]
{
    write ##class(BasketGuard.SelfTest).Run(%request.GetCgiEnv("HTTP_AUTHORIZATION")).%ToJSON()
    quit $$$OK
}

/// GET / — the BasketGuard dashboard (HTML).
ClassMethod Dashboard() As %Status
{
    if ##class(BasketGuard.Demo).Enabled() {
        do %response.SetHeader("Cache-Control", "no-store")
        // Live demo with warehouse copies: go to your own warehouse, or a free one.
        // One visitor cookie per answer: the redirect check and the lease share it.
        set visitor = ..VisitorKey(1)
        set target = ##class(BasketGuard.Slots).Target(visitor)
        if target '= "" {
            set %response.Status = "302 Found"
            do %response.SetHeader("Location", target)
            quit $$$OK
        }
        do ..LeaseRoute("", "page", , , visitor)
    }
    quit ..ServeFile("/dashboard/index.html")
}

/// GET /openapi.json?class=BasketGuard.API — OpenAPI 3.0.3 description of this API, built from the compiled class (Community Idea DPI-I-767). Pass class= to document another %CSP.REST class.
ClassMethod OpenAPISpec() As %Status
{
    set cls = $get(%request.Data("class", 1), $classname())
    if '##class(BasketGuard.OpenAPI).IsRestClass(cls) {
        set %response.Status = "404 Not Found"
        write {"error": ("Not a compiled %CSP.REST class: "_cls)}.%ToJSON()
        quit $$$OK
    }
    set base = $select(cls = $classname(): %request.Application, 1: ##class(BasketGuard.OpenAPI).AppPathFor(cls))
    if $extract(base, *) = "/" { set base = $extract(base, 1, *-1) }
    write ##class(BasketGuard.OpenAPI).SpecJSON(cls, base, $select(cls = $classname(): "BasketGuard API", 1: cls))
    quit $$$OK
}

/// GET /docs — interactive API explorer: read each endpoint and try it from the browser (Community Idea DPI-I-767).
ClassMethod Docs() As %Status
{
    quit ..ServeFile("/dashboard/docs.html")
}

/// Guard the optional draft-download route from the native action-chain change
/// when both independently reviewed branches are installed. Local downloads are unchanged.
ClassMethod OnPreDispatch(pUrl As %String, pMethod As %String, ByRef pContinue As %Boolean) As %Status
{
    if pMethod '= "GET" quit $$$OK
    if '##class(BasketGuard.Demo).Enabled() quit $$$OK
    set relative = $piece(pUrl, "?", 1)
    if $extract(relative, 1) = "/" set relative = $extract(relative, 2, *)
    if $piece(relative, "/", 1) '= "decisions" quit $$$OK
    if $piece(relative, "/", 3) '= "documents" quit $$$OK
    if $length(relative, "/") '= 4 quit $$$OK
    set pContinue = 0
    quit ..LeaseRoute("DecisionDocument", "read", $piece(relative, "/", 2), $piece(relative, "/", 4))
}

/// Serialize reads and edits while the shared demo has a visitor. This wrapper
/// does not take the decisions lock; native SCO workflow workers can still finish.
ClassMethod LeaseRoute(handler As %String, mode As %String, arg As %String = "", docId As %String = "", knownVisitor As %String = "") As %Status [ Private ]
{
    if '##class(BasketGuard.Demo).Enabled() {
        if mode = "state" {
            write ##class(BasketGuard.Demo).Status().%ToJSON()
            quit $$$OK
        }
        quit ..LeaseInvoke(handler, arg, docId)
    }
    if %response.GetHeader("Cache-Control") '= "no-store" do %response.SetHeader("Cache-Control", "no-store")
    lock +^BasketGuard("demoLeaseGate"):10
    else  quit $select(mode = "page": $$$OK, 1: ..LeaseBlocked(""))
    set sc = $$$OK
    try {
        set visitor = $select(knownVisitor '= "": knownVisitor, 1: ..VisitorKey((mode = "page") || (mode = "state")))
        set sc = ..LeaseLocked(handler, mode, arg, visitor, docId)
    } catch ex {
        set sc = ex.AsStatus()
    }
    lock -^BasketGuard("demoLeaseGate")
    quit sc
}

ClassMethod LeaseInvoke(handler As %String, arg As %String, docId As %String) As %Status [ Private ]
{
    if handler = "DecisionDocument" quit ..OptionalDocument(arg, docId)
    if arg = "" quit $classmethod("BasketGuard.API", handler)
    quit $classmethod("BasketGuard.API", handler, arg)
}

ClassMethod OptionalDocument(uid As %String, docId As %String) As %Status [ Private ]
{
    set cls = "BasketGuard.API", method = "DecisionDocument"
    if ##class(%Dictionary.CompiledMethod).%ExistsId(cls_"||"_method) quit $classmethod(cls, method, uid, docId)
    set %response.Status = "404 Not Found"
    write {"error": "No live draft for this decision."}.%ToJSON()
    quit $$$OK
}

ClassMethod LeaseLocked(handler As %String, mode As %String, arg As %String, visitor As %String, docId As %String) As %Status [ Private ]
{
    set lease = ##class(BasketGuard.Demo).Lease()
    set expires = +$listget(lease, 2)
    set expired = (lease '= "") && (expires <= ##class(BasketGuard.Demo).Now())
    if mode = "page" {
        if expired {
            do ##class(BasketGuard.Demo).ClearForHandoff()
        } elseif lease = "" {
            do ##class(BasketGuard.Demo).ResetIfIdle()
        }
        quit $$$OK
    }
    set blocked = (lease '= "") && (expired || '##class(BasketGuard.Demo).LeaseOwner(lease, visitor))
    if mode = "state" {
        if blocked {
            write ..LeaseNotice(lease).%ToJSON()
        } else {
            set status = ##class(BasketGuard.Demo).Status()
            set status.heldByYou = (lease '= ""), status.secondsRemaining = $select(lease = "": 0, 1: expires - ##class(BasketGuard.Demo).Now())
            if $listlength(##class(BasketGuard.Slots).List()) > 1 set status.warehouse = ##class(BasketGuard.Slots).Which()
            write status.%ToJSON()
        }
        quit $$$OK
    }
    if blocked && (mode = "read") && (handler '= "DecisionDocument") {
        // Reading never waits on another visitor: send the GET to a free warehouse copy, where
        // the same answer is computed from the same SCO data. Only when every copy is in use
        // does a read get the "reserved" answer (and then never another visitor's private state).
        set free = ##class(BasketGuard.Slots).FreeUrl()
        if free '= "" {
            set app = $piece(%request.URL, "/", 1, 3), rest = $extract(%request.URL, $length(app) + 2, *)
            set q = $piece(%request.CgiEnvs("QUERY_STRING"), " ", 1)
            set %response.Status = "307 Temporary Redirect"
            do %response.SetHeader("Location", free_rest_$select(q '= "": "?"_q, 1: ""))
            write {"redirect": (free_rest), "why": "This warehouse copy is in use by another visitor; the same read is answered by a free copy."}.%ToJSON()
            quit $$$OK
        }
    }
    if blocked quit ..LeaseBlocked(lease)
    if mode = "read" quit ..LeaseInvoke(handler, arg, docId)
    if visitor = "" {
        set %response.Status = "409 Conflict"
        write {"error": "Open the demo page with cookies enabled before making a change."}.%ToJSON()
        quit $$$OK
    }
    set before = +$get(^BasketGuard("demoRevision"))
    set sc = ..LeaseInvoke(handler, arg)
    if sc && ((before '= +$get(^BasketGuard("demoRevision"))) || (+%response.Status = 202)) {
        do ##class(BasketGuard.Demo).Hold(visitor)
    }
    quit sc
}

ClassMethod LeaseNotice(lease As %String) As %DynamicObject [ Private ]
{
    set now = ##class(BasketGuard.Demo).Now(), expires = +$listget(lease, 2)
    quit {"shared": true, "blocked": true, "idleSeconds": (##class(BasketGuard.Demo).IdleSeconds()),
          "expiresUnix": ($select(expires > 0: expires - (47117 * 86400), 1: 0)),
          "secondsRemaining": ($select(expires > now: expires - now, 1: 0)),
          "snapshotUrl": "https://muhammadibrahimli.github.io/basketguard/",
          "freeUrl": (##class(BasketGuard.Slots).FreeUrl())}
}

ClassMethod LeaseBlocked(lease As %String) As %Status [ Private ]
{
    set %response.Status = "423 Locked"
    set notice = ..LeaseNotice(lease), notice.error = "The live demo is reserved by another visitor or resetting. Open the read-only snapshot or reload when it frees up."
    write notice.%ToJSON()
    quit $$$OK
}

ClassMethod VisitorKey(issue As %Boolean) As %String [ Private ]
{
    // The deployed site is HTTPS. Only the disposable HTTP CI fixture can opt out.
    set secure = '$get(^BasketGuard("demoAllowHttpCookie"))
    set name = $select(secure: "__Host-BGVisitor", 1: "BGVisitor")
    set token = %request.GetCookie(name)
    if (%request.CountCookie(name) '= 1) || ($length(token) '= 52) || ($translate(token, "0123456789ABCDEFGHIJKLMNOPQRSTUV") '= "") {
        if 'issue quit ""
        set token = $system.Encryption.Base32HexEncode($system.Encryption.GenCryptRand(32, 1), 1)
        do %response.SetCookie(name, token, "", "/", "", secure, 1, "Lax")
    }
    quit $system.Encryption.Base32HexEncode($system.Encryption.SHAHash(256, token))
}

/// Answer 400 with a message a person can act on.
ClassMethod BadRequest(message As %String) As %Status [ Private ]
{
    set %response.Status = "400 Bad Request"
    write {"error": (message)}.%ToJSON()
    quit $$$OK
}

/// The open decisions as plain HTML, in the page before its script runs (the script redraws them).
ClassMethod CasesHTML() [ Private ]
{
    try {
        set d = ##class(BasketGuard.Decisions).State(), open = d.open
        write "<p><b>", ..EscapeHTML(d.headline), "</b></p>"
        write "<p>Each problem below is an SCO issue with priced options (as of ", ..EscapeHTML($extract(d.asOf, 1, 10)), "). The JSON is at <a href=""decisions"">decisions</a>.</p><ul>"
        for i = 0:1:open.%Size() - 1 {
            set c = open.%Get(i), rec = ""
            set opts = $select($isobject(c.analysis) && $isobject(c.analysis.options): c.analysis.options, 1: [])
            for j = 0:1:opts.%Size() - 1 { set o = opts.%Get(j) if (rec = "") && o.recommended set rec = o }
            if (rec = "") && opts.%Size() set rec = opts.%Get(0)
            write "<li><b>", ..EscapeHTML(c.title), "</b>"
            write:rec'="" ": recommended <i>", ..EscapeHTML(rec.name), "</i>. ", ..EscapeHTML(rec.description)
            write "</li>"
        }
        write "</ul>"
    } catch {
        write "<p class=""muted"">Loading…</p>"
    }
}

/// Every route of this API as a plain table, in the docs page before its script runs.
ClassMethod RoutesHTML() [ Private ]
{
    try {
        set spec = {}.%FromJSON(##class(BasketGuard.OpenAPI).SpecJSON($classname(), "", "BasketGuard API"))
        write "<table><tr><th>Method</th><th>Path</th><th>What it does</th></tr>"
        set it = spec.paths.%GetIterator()
        while it.%GetNext(.path, .item) {
            set it2 = item.%GetIterator()
            while it2.%GetNext(.method, .op) {
                continue:'$isobject(op)
                write "<tr><td>", $zconvert(method, "U"), "</td><td><code>", ..EscapeHTML(path), "</code></td><td>", ..EscapeHTML(op.summary), "</td></tr>"
            }
        }
        write "</table>"
    } catch {
        write "<p class=""muted"">Loading the OpenAPI description…</p>"
    }
}

ClassMethod ServeFile(rel As %String) As %Status [ Private ]
{
    set %response.ContentType = "text/html"
    set home = $get(^BasketGuard("home")), file = home_rel
    set stream = ##class(%Stream.FileCharacter).%New()
    set stream.TranslateTable = "UTF8"
    if '##class(%File).Exists(file) { write "<p>File not found: ", ..EscapeHTML(file), "</p>" quit $$$OK }
    do stream.LinkToFile(file)
    // The page is kept in parts (dashboard/app.css, dashboard/js/*.js, the bundled fonts) and put
    // together here, where it says /*BG_FONTS*/ or /*BG_FILE:name*/, so the browser gets one page.
    set html = stream.Read(3000000), dir = home_"/dashboard/"
    for {
        set at = $find(html, "/*BG_")
        quit:'at
        set end = $find(html, "*/", at)
        quit:'end
        write $extract(html, 1, at - 6)
        set marker = $extract(html, at, end - 3), part = ""
        if marker = "FONTS" set part = dir_"fonts/fonts.css"
        if $extract(marker, 1, 5) = "FILE:" set part = dir_$extract(marker, 6, *)
        // Readers without JavaScript (and tools that only read the HTML) get the answers in the page itself.
        if marker = "CASES" do ..CasesHTML()
        if (marker = "BRIEF") && ##class(BasketGuard.Demo).Enabled() set part = dir_"brief-snapshot.html"
        if (marker = "BRIEF_LINKS") && ##class(BasketGuard.Demo).Enabled() set part = dir_"brief-links.html"
        if marker = "ROUTES" do ..RoutesHTML()
        if (part '= "") && (part '[ "..") && ##class(%File).Exists(part) {
            set inc = ##class(%Stream.FileCharacter).%New()
            set inc.TranslateTable = "UTF8"
            do inc.LinkToFile(part)
            do inc.OutputToDevice()
        }
        set html = $extract(html, end, *)
    }
    write html
    quit $$$OK
}


}
