/// Task 3: humidity alerts for the warehouse.
/// Poll() pulls hourly relative humidity for the warehouse coordinates from Open-Meteo
/// (free, no key), stores it, rebuilds the humidity cube, and opens an SCO Issue
/// when the next 48 hours reach the threshold. BasketGuard.Weather.Service calls it
/// on a schedule from the SCO interoperability production.
Class BasketGuard.Weather.Monitor
{

Parameter LOCATION = "LOC-WARE-001";

Parameter DEFAULTTHRESHOLD = 80;

Parameter ISSUECATEGORY = "Humidity";

/// Current time in UTC (weather readings are stored in UTC).
ClassMethod NowUTC(addDays As %Integer = 0) As %String
{
    set ts = $ztimestamp
    quit $zdatetime(($piece(ts, ",", 1) + addDays)_","_($piece(ts, ",", 2) \ 1), 3)
}

ClassMethod Threshold() As %Numeric
{
    quit +$get(^BasketGuard("humidityThreshold"), ..#DEFAULTTHRESHOLD)
}

/// Cube helper: which forecast window a reading falls in, relative to now.
ClassMethod Window(time As %String) As %String
{
    set h = ##class(BasketGuard.Util).DaysBetween(..NowUTC(), time)
    quit:h="" "Unknown"
    quit $select(h < -1: "Older", h < 0: "Last24h", h <= 2: "Next48h", 1: "Later")
}

ClassMethod Level(rh As %Numeric) As %String
{
    quit:rh="" "Unknown"
    quit $select(rh >= 90: "Very damp (90%+)", rh >= ..Threshold(): "Damp", rh >= 60: "Normal", 1: "Dry")
}

/// Poll the weather source, store readings, rebuild the cube, raise an issue if needed.
/// source: "" or "open-meteo" (live, falls back to the sample if unreachable), or "file" (bundled sample).
ClassMethod Poll(source As %String = "", changedBy As %String = "") As %DynamicObject
{
    set out = {"location": (..#LOCATION), "threshold": (..Threshold())}
    set loc = ..#LOCATION
    &sql(SELECT latitude, longitude INTO :lat, :lon FROM SC_Data.Location WHERE uid = :loc)
    if SQLCODE '= 0 quit {"error": ("Location "_loc_" not found")}
    set json = "", used = ""
    // Reset owns the decision and visitor leases. It may reuse fresh live data,
    // but must not wait on an external network service while either lock is held.
    if source = "cached" {
        set cache = $get(^BasketGuard("weatherLiveCache"))
        if (cache '= "") && ((##class(BasketGuard.Demo).Now() - $listget(cache, 1)) < 7200) {
            set json = $listget(cache, 2), used = "open-meteo"
        }
    } elseif source '= "file" {
        set sc = ..FetchOpenMeteo(lat, lon, .json)
        if $$$ISOK(sc) { set used = "open-meteo" } else { set out.liveError = $system.Status.GetErrorText(sc) }
    }
    if json = "" {
        set sc = ..ReadSample(.json), used = "sample-file"
        if $$$ISERR(sc) quit {"error": ($system.Status.GetErrorText(sc))}
    }
    set out.source = used, shared = ##class(BasketGuard.Demo).Enabled(), n = 0
    // The network fetch is outside the lock. Writes are serialized with Reset.
    if shared {
        lock +^BasketGuard("decisions"):10
        else  quit {"error": "A demo change is in progress. Try again in a moment."}
    }
    try {
        set data = {}.%FromJSON(json)
        set times = data.hourly.time, rhs = data.hourly."relative_humidity_2m", temps = data.hourly."temperature_2m"
        for i = 0:1:times.%Size()-1 {
            set t = $translate(times.%Get(i), "T", " ")_$select($length(times.%Get(i)) = 16: ":00", 1: "")
            set sc = ##class(BasketGuard.Data.HumidityReading).Upsert(loc, t, rhs.%Get(i), $select($isobject(temps): temps.%Get(i), 1: ""), used)
            set:$$$ISOK(sc) n = n + 1
        }
        do ##class(%DeepSee.Utils).%BuildCube("BGHumidity", 0, 0)
        set eval = ..Evaluate(used)
        if (n > 0) && (source '= "cached") && (used = "open-meteo") {
            set ^BasketGuard("weatherLiveCache") = $listbuild(##class(BasketGuard.Demo).Now(), json)
        }
        set out.peak = eval.peak, out.issue = eval.issue, out.action = eval.action
    } catch ex {
        set out.parseError = ex.DisplayString()
    }
    set out.readingsStored = n
    // A human weather check counts; periodic forecasts and Reset's own refresh do not.
    if (n > 0) && (changedBy '= "") do ##class(BasketGuard.Demo).Touch("weather", changedBy)
    if shared { lock -^BasketGuard("decisions") }
    quit out
}

ClassMethod FetchOpenMeteo(lat As %Numeric, lon As %Numeric, Output json As %String) As %Status
{
    set json = ""
    try {
        set req = ##class(%Net.HttpRequest).%New()
        set req.Server = "api.open-meteo.com", req.Https = 1, req.SSLConfiguration = "BasketGuardSSL", req.Timeout = 15
        set url = "/v1/forecast?latitude="_lat_"&longitude="_lon_"&hourly=relative_humidity_2m,temperature_2m&past_days=1&forecast_days=3&timezone=GMT"
        set sc = req.Get(url)
        if $$$ISERR(sc) return sc
        if req.HttpResponse.StatusCode '= 200 return $$$ERROR($$$GeneralError, "Open-Meteo returned HTTP "_req.HttpResponse.StatusCode)
        set json = req.HttpResponse.Data.Read(10000000)
    } catch ex {
        return ex.AsStatus()
    }
    quit $$$OK
}

/// The bundled sample feed (Open-Meteo response format), shifted so its hours start
/// today (UTC) and the damp spell falls tomorrow; used offline or when the live source cannot be reached.
ClassMethod ReadSample(Output json As %String) As %Status
{
    set file = $get(^BasketGuard("home"))_"/weather/sample-open-meteo.json"
    set stream = ##class(%Stream.FileCharacter).%New()
    set sc = stream.LinkToFile(file)
    if $$$ISERR(sc) quit sc
    if 'stream.Size quit $$$ERROR($$$GeneralError, "Sample weather file not found: "_file)
    set data = {}.%FromJSON(stream)
    // shift sample hours so the damp spell is always "tomorrow"
    set today = +$ztimestamp, times = []
    for i = 0:1:data.hourly.time.%Size()-1 {
        set h = today + (i \ 24)
        do times.%Push($zdate(h, 3)_"T"_$translate($justify(i # 24, 2), " ", "0")_":00")
    }
    set data.hourly.time = times
    set json = data.%ToJSON()
    quit $$$OK
}

/// Look at the next 48 hours; open one SCO Issue per damp spell (none while one is open).
ClassMethod Evaluate(source As %String = "") As %DynamicObject
{
    set loc = ..#LOCATION, thr = ..Threshold(), now = ..NowUTC(), until = ..NowUTC(2)
    &sql(SELECT TOP 1 relativeHumidity, readingTime INTO :rh, :at FROM BasketGuard_Data.HumidityReading
         WHERE locationId = :loc AND readingTime >= :now AND readingTime <= :until ORDER BY relativeHumidity DESC, readingTime)
    if SQLCODE '= 0 quit {"peak": null, "issue": null, "action": "No forecast hours stored yet."}
    set peak = {"relativeHumidity": (+rh), "at": (at)}
    set cat = ..#ISSUECATEGORY
    // The hourly service and a manual poll can run at the same moment: one at a time.
    lock +^BasketGuard("issue"):10
    set out = ..OpenOrReuse(source, loc, thr, now, rh, at, peak, cat)
    lock -^BasketGuard("issue")
    quit out
}

ClassMethod OpenOrReuse(source, loc, thr, now, rh, at, peak, cat) As %DynamicObject [ Private ]
{
    &sql(SELECT TOP 1 uid INTO :openUid FROM SC_Data.Issue WHERE issueCategory = :cat AND impactedObjectId = :loc AND status IN ('open','workflow','workflow action triggered','workflow action error'))
    set hasOpen = (SQLCODE = 0)
    set issue = ""
    if hasOpen {
        &sql(SELECT ID INTO :openId FROM SC_Data.Issue WHERE uid = :openUid)
        set:SQLCODE=0 issue = ##class(SC.Data.Issue).%OpenId(openId)
    }
    if rh < thr {
        // An issue opened from the bundled sample feed is not real: once the live forecast
        // stays dry, close it so the dashboard and SCO show the real weather again.
        if $isobject(issue) && (issue.triggerObjectId = "sample-file") && (source = "open-meteo") {
            set sc = ##class(BasketGuard.IssueApi).Update(openUid, {"status": "closed", "closeTime": (##class(BasketGuard.IssueApi).Time()),
                "resolutionNote": ("Opened from the bundled sample forecast; the live forecast stays below "_thr_"%.")})
            if $$$ISOK(sc) quit {"peak": (peak), "issue": "", "action": ("Closed sample-data issue "_openUid_": the live forecast stays below "_thr_"%.")}
        }
        quit {"peak": (peak), "issue": ($select(hasOpen: openUid, 1: "")), "action": ("Humidity stays below "_thr_"% for the next 48 hours.")}
    }
    set isNew = '$isobject(issue)
    // Sam already chose what to do about this damp spell: no second issue for the same spell.
    set decided = $select(isNew: ##class(BasketGuard.Decisions).DecidedRecently("zone", loc), 1: "")
    if decided '= "" quit {"peak": (peak), "issue": "", "action": ("Sam already decided on this damp spell (issue "_decided_"); no new issue for "_##class(BasketGuard.Decisions).#QUIETHOURS_" hours.")}
    // Every write goes through SCO's Issue API (BasketGuard.IssueApi).
    if isNew {
        set uid = "BG-HUM-"_$translate($zdatetime($horolog, 8), ": ", "")
        set body = {"uid": (uid), "issueCategory": (cat), "impactedObjectType": "Location", "impactedObjectId": (loc),
                    "triggerType": "externalEvent", "source": "BasketGuard", "status": "open"}
    } else {
        set uid = issue.uid, body = {}
    }
    // A new forecast refreshes the open issue, so its text always matches the latest peak.
    set reopened = ""
    if 'isNew && (issue.triggerObjectId = "BasketGuard.Undo") {
        try { set reopened = {}.%FromJSON(issue.issueData).reopenedFrom } catch { }
    } else {
        set body.triggerObjectId = $select(source '= "": source, 1: "weather")
    }
    // SCO's issue analysis runs BasketGuard's decision process, which offers Sam the options.
    set body.processName = ##class(BasketGuard.Decisions).#PROCESS
    set description = $extract("Humidity "_(+rh)_"% forecast at the warehouse, "_$extract(at, 6, 16)_" UTC. Protect cookies.", 1, 128)
    set body.description = description
    set body.severity = $select(rh >= 90: 1, 1: 2)
    set hours = ##class(BasketGuard.Util).DaysBetween(now, at) * 24
    set body.urgency = $select(hours < 12: 1, hours < 24: 2, 1: 3)
    set data = {"peakHumidity": (+rh), "peakAt": (at), "threshold": (thr), "softGoodsUnits": (..SoftGoodsUnits()),
        "advice": "Move cookies and gingerbread away from dock doors, close bay doors, run dehumidifiers."}
    if reopened '= "" do data.%Set("reopenedFrom", reopened)
    set note = ##class(BasketGuard.Zones).IssueNote()
    set:note'="" data.zonePlan = note
    set body.issueData = $extract(data.%ToJSON(), 1, 512)
    set sc = $select(isNew: ##class(BasketGuard.IssueApi).Create(body), 1: ##class(BasketGuard.IssueApi).Update(uid, body))
    if $$$ISERR(sc) quit {"peak": (peak), "issue": ($select(isNew: null, 1: openUid)), "action": ("Could not save issue: "_$system.Status.GetErrorText(sc))}
    if 'isNew quit {"peak": (peak), "issue": (uid), "action": ("Updated open issue "_uid_" to the latest forecast: "_description)}
    quit {"peak": (peak), "issue": (uid), "action": ("Opened issue "_uid_": "_description)}
}

/// Units of soft goods (cookies) in the warehouse that damp air spoils first.
ClassMethod SoftGoodsUnits() As %Numeric
{
    set loc = ..#LOCATION
    &sql(SELECT SUM(i.quantity) INTO :u FROM SC_Data.ProductInventory i JOIN SC_Data.Product p ON p.uid = i.productId
         WHERE i.siteLocationId = :loc AND p.productCategory = 'Cookies')
    quit +$get(u)
}

/// For the API/dashboard: latest readings, the 48-hour peak and open humidity issues.
ClassMethod Status() As %DynamicObject
{
    set out = {"location": (..#LOCATION), "threshold": (..Threshold()), "timesAreUTC": true, "now": (..NowUTC()), "hours": [], "openIssues": []}
    set now = ..NowUTC(-1), until = ..NowUTC(2), loc = ..#LOCATION
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT readingTime, relativeHumidity, temperatureC, source FROM BasketGuard_Data.HumidityReading WHERE locationId = ? AND readingTime BETWEEN ? AND ? ORDER BY readingTime", loc, now, until)
    while rs.%Next() { do out.hours.%Push({"time": (rs.readingTime), "rh": (+rs.relativeHumidity), "tempC": (rs.temperatureC), "source": (rs.source)}) }
    set cat = ..#ISSUECATEGORY
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid, description, severity, urgency, recordCreatedTime FROM SC_Data.Issue WHERE issueCategory = ? AND status IN ('open','workflow','workflow action triggered','workflow action error') ORDER BY recordCreatedTime DESC", cat)
    while rs.%Next() { do out.openIssues.%Push({"uid": (rs.uid), "description": (rs.description), "severity": (rs.severity), "urgency": (rs.urgency), "created": (rs.recordCreatedTime)}) }
    quit out
}

}
