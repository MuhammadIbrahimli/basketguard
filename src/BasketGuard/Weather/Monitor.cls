/// Task 3: humidity alerts for the warehouse.
/// Poll() pulls hourly relative humidity for the warehouse coordinates from Open-Meteo
/// (free, no key), stores it, rebuilds the humidity cube, and opens an SCO Issue
/// when, in the next 48 hours, some stock will sit above its humidity limit in its zone
/// (BasketGuard.Zones: outside dew point, zone temperature). BasketGuard.Weather.Service calls it
/// on a schedule from the SCO interoperability production.
Class BasketGuard.Weather.Monitor
{

Parameter LOCATION = "LOC-WARE-001";

Parameter DEFAULTTHRESHOLD = 80;

Parameter ISSUECATEGORY = "Humidity";

/// 1 while the sheet replays a past day (the as-of date is before today, UTC). Then the weather
/// follows the replayed day too: Open-Meteo's weather for those dates, not today's forecast,
/// so the humidity chart, issue, KPI and zone plan are on the same day as the rest of the sheet.
ClassMethod Replay() As %Boolean
{
    quit $zdateh($extract(##class(BasketGuard.Util).AsOf(), 1, 10), 3) < +$ztimestamp
}

/// The weather clock in UTC (weather readings are stored in UTC): the as-of moment while
/// replaying a past day, otherwise now.
ClassMethod NowUTC(addDays As %Integer = 0) As %String
{
    set ts = $select(..Replay(): $zdatetimeh(##class(BasketGuard.Util).AsOf(), 3), 1: $ztimestamp)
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
    set replay = ..Replay(), day = $extract(..NowUTC(), 1, 10), live = $select(replay: "open-meteo-replay", 1: "open-meteo")
    if source = "cached" {
        set cache = $get(^BasketGuard("weatherLiveCache"))
        if (cache '= "") && ($listget(cache, 3) = $select(replay: day, 1: "")) && (replay || ((##class(BasketGuard.Demo).Now() - $listget(cache, 1)) < 7200)) {
            set json = $listget(cache, 2), used = live
        }
    } elseif source '= "file" {
        set sc = ..FetchOpenMeteo(lat, lon, .json, $select(replay: day, 1: ""))
        if $$$ISOK(sc) { set used = live } else { set out.liveError = $system.Status.GetErrorText(sc) }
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
            set sc = ..SaveReading(loc, t, rhs.%Get(i), $select($isobject(temps): temps.%Get(i), 1: ""), used)
            set:$$$ISOK(sc) n = n + 1
        }
        do ##class(%DeepSee.Utils).%BuildCube("BGHumidity", 0, 0)
        set eval = ..Evaluate(used)
        if (n > 0) && (source '= "cached") && (used = live) {
            set ^BasketGuard("weatherLiveCache") = $listbuild(##class(BasketGuard.Demo).Now(), json, $select(replay: day, 1: ""))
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

/// day "" asks for today's forecast (yesterday and the next 3 days); a past day "YYYY-MM-DD"
/// asks for Open-Meteo's weather from the day before it to 3 days after (its forecast API serves past days too).
ClassMethod FetchOpenMeteo(lat As %Numeric, lon As %Numeric, Output json As %String, day As %String = "") As %Status
{
    set json = ""
    try {
        set req = ##class(%Net.HttpRequest).%New()
        set req.Server = "api.open-meteo.com", req.Https = 1, req.SSLConfiguration = "BasketGuardSSL", req.Timeout = 15
        if day = "" {
            set range = "&past_days=1&forecast_days=3"
        } else {
            set d = $zdateh(day, 3), range = "&start_date="_$zdate(d - 1, 3)_"&end_date="_$zdate(d + 3, 3)
        }
        set url = "/v1/forecast?latitude="_lat_"&longitude="_lon_"&hourly=relative_humidity_2m,temperature_2m"_range_"&timezone=GMT"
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
    set today = $zdateh($extract(..NowUTC(), 1, 10), 3), times = []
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
    // Readings are records of the SCO custom object BGWeatherReading (dynamic SQL: the table exists once installed).
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT TOP 1 relativeHumidity, readingTime FROM SC_Data.BGWeatherReading WHERE locationId = ? AND readingTime >= ? AND readingTime <= ? ORDER BY relativeHumidity DESC, readingTime", loc, now, until)
    if 'rs.%Next() quit {"peak": null, "issue": null, "action": "No forecast hours stored yet."}
    set rh = rs.relativeHumidity, at = rs.readingTime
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
    // The open issue for this location: one SCO raised through the damp-air issue KPI, or an older direct one.
    set openId = ##class(BasketGuard.Decisions).OpenIssueId("zone", cat, loc), hasOpen = (openId '= ""), issue = "", openUid = ""
    if hasOpen set issue = ##class(SC.Data.Issue).%OpenId(openId), openUid = issue.uid
    // The alert follows the zones, not the outside number: the issue opens when some stock will
    // sit above its own humidity limit in its zone (dew point outside, temperature inside),
    // and the outside threshold is kept only as the KPI's watch line.
    set plan = ##class(BasketGuard.Zones).Plan(), worst = ""
    if $isobject(plan.zones) && plan.zones.%Size() set worst = plan.zones.%Get(0)
    if +plan.valueAtRisk <= 0 {
        // An issue opened from the bundled sample feed is not real: once the live forecast
        // stays dry, close it so the dashboard and SCO show the real weather again.
        if $isobject(issue) && ((issue.triggerObjectId = "sample-file") || (issue.issueData [ """weatherSource"":""sample-file""")) && ($extract(source, 1, 10) = "open-meteo") {
            set sc = ##class(BasketGuard.IssueApi).Update(openUid, {"status": "closed", "closeTime": (##class(BasketGuard.IssueApi).Time()),
                "resolutionNote": "Opened from the bundled sample forecast; with the real weather no stock goes above its limit."})
            if $$$ISOK(sc) quit {"peak": (peak), "issue": "", "action": ("Closed sample-data issue "_openUid_": with the real weather no stock goes above its limit.")}
        }
        quit {"peak": (peak), "issue": ($select(hasOpen: openUid, 1: "")), "action": ("Outside humidity peaks at "_(+rh)_"%, but no zone goes above the limit of the items stored there in the next 48 hours.")}
    }
    set isNew = '$isobject(issue)
    // Sam already chose what to do about this damp spell: no second issue for the same spell.
    set decided = $select(isNew: ##class(BasketGuard.Decisions).DecidedRecently("zone", loc), 1: "")
    if decided '= "" quit {"peak": (peak), "issue": "", "action": ("Sam already decided on this damp spell (issue "_decided_"); no new issue for "_##class(BasketGuard.Decisions).#QUIETHOURS_" hours.")}
    // Every write goes through SCO's Issue API (BasketGuard.IssueApi).
    if isNew {
        set uid = "BG-HUM-"_$translate($zdatetime($horolog, 8), ": ", "")
        set body = {"issueCategory": (cat), "triggerType": "externalEvent", "source": "BasketGuard"}
    } else {
        set uid = issue.uid, body = {}
    }
    // A new forecast refreshes the open issue, so its text always matches the latest peak.
    set reopened = ""
    if 'isNew && ((issue.triggerObjectId = "BasketGuard.Undo") || (issue.issueData [ """reopenedFrom""")) {
        try { set reopened = {}.%FromJSON(issue.issueData).reopenedFrom } catch { }
    } elseif 'isNew && (issue.triggerType '= "KPI") {
        // An issue SCO raised keeps its KPI as trigger; the weather source goes in issueData.
        set body.triggerObjectId = $select(source '= "": source, 1: "weather")
    }
    // SCO's issue analysis runs BasketGuard's decision process, which offers Sam the options.
    set body.processName = ##class(BasketGuard.Decisions).#PROCESS
    set hasZone = $isobject(worst) && (worst.predictedPeakRH '= "")
    set when = ..WarehouseTime($select(hasZone && (worst.peakAt '= ""): worst.peakAt, 1: at))
    set inside = $select(hasZone: "; "_worst.shortName_" reaches "_(+worst.predictedPeakRH)_"% inside by "_when, 1: ", "_when)
    set description = $extract("Humidity "_(+rh)_"% outside"_inside_". $"_$fnumber(plan.valueAtRisk, ",", 0)_" of stock above its limit.", 1, 128)
    set body.description = description
    // Severity follows the money at stake, the same rule as the shortage and expiry issues.
    set body.severity = $select(+plan.valueAtRisk >= 10000: 1, 1: 2)
    set hours = ##class(BasketGuard.Util).DaysBetween(now, at) * 24
    set body.urgency = $select(hours < 12: 1, hours < 24: 2, 1: 3)
    // peakHumidity and peakAt are the outside air's peak; the description names the zone that goes
    // highest inside and its own hour (zonePeakAt). Times here are UTC; the text uses warehouse time.
    set data = {"weatherSource": ($select(source '= "": source, 1: "weather")), "peakHumidity": (+rh), "peakAt": (at), "timesAre": "UTC", "threshold": (thr), "valueAtRisk": (+plan.valueAtRisk), "softGoodsUnits": (..SoftGoodsUnits())}
    if hasZone do data.%Set("zone", worst.shortName), data.%Set("zonePeakRH", +worst.predictedPeakRH), data.%Set("zonePeakAt", worst.peakAt)
    if reopened '= "" do data.%Set("reopenedFrom", reopened)
    set note = ##class(BasketGuard.Zones).IssueNote()
    set:note'="" data.zonePlan = note
    // SCO keeps 512 characters of issueData; drop the zone plan text rather than cut the JSON.
    if $length(data.%ToJSON()) > 512 do data.%Remove("zonePlan")
    set body.issueData = $extract(data.%ToJSON(), 1, 512)
    if isNew {
        // SCO raises the issue itself: a BGProblem record and the damp-air issue KPI (BasketGuard.Problems).
        set body.atStake = +plan.valueAtRisk
        set uid = ##class(BasketGuard.Problems).Raise("zone", uid, "Location", loc, body, .err)
        set sc = $select(uid = "": $$$ERROR($$$GeneralError, err), 1: $$$OK)
    } else {
        set sc = ##class(BasketGuard.IssueApi).Update(uid, body)
    }
    if $$$ISERR(sc) quit {"peak": (peak), "issue": ($select(isNew: null, 1: openUid)), "action": ("Could not save issue: "_$system.Status.GetErrorText(sc))}
    if 'isNew quit {"peak": (peak), "issue": (uid), "action": ("Updated open issue "_uid_" to the latest forecast: "_description)}
    quit {"peak": (peak), "issue": (uid), "action": ("Opened issue "_uid_": "_description)}
}

/// Insert or update one hourly reading, a record of the SCO custom object BGWeatherReading,
/// through SCO's Data Model API (uid = location@time).
ClassMethod SaveReading(loc As %String, time As %String, rh As %Numeric, temp As %Numeric, src As %String) As %Status
{
    set uid = loc_"@"_$extract(time, 1, 19), iso = ##class(BasketGuard.IssueApi).Time(time)
    set body = {"relativeHumidity": (+rh), "source": (src), "fetchedAt": (##class(BasketGuard.IssueApi).Time())}
    if temp '= "" do body.%Set("temperatureC", +temp)
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT ID FROM SC_Data.BGWeatherReading WHERE uid = ?", uid)
    if rs.%Next() {
        set err = ##class(BasketGuard.DataApi).Call("Update", "BGWeatherReading", uid, body.%ToJSON())
    } else {
        set body.uid = uid, body.locationId = loc, body.readingTime = iso
        set err = ##class(BasketGuard.DataApi).Call("Create", "BGWeatherReading", "", body.%ToJSON())
    }
    quit $select(err = "": $$$OK, 1: $$$ERROR($$$GeneralError, err))
}

/// A UTC reading time as the warehouse reads it (America/New_York, standard time in December), e.g. "Mon, Dec 14, 10 AM".
ClassMethod WarehouseTime(utc As %String) As %String
{
    set h = $zdatetimeh($extract(utc, 1, 19), 3), d = $piece(h, ","), t = $piece(h, ",", 2) - 18000
    if t < 0 set t = t + 86400, d = d - 1
    set ymd = $zdate(d, 3), hr = t \ 3600, mi = t # 3600 \ 60
    quit $piece("Sun,Mon,Tue,Wed,Thu,Fri,Sat", ",", $zdate(d, 10) + 1)_", "_$piece("Jan,Feb,Mar,Apr,May,Jun,Jul,Aug,Sep,Oct,Nov,Dec", ",", +$extract(ymd, 6, 7))_" "_(+$extract(ymd, 9, 10))_", "_$select(hr # 12 = 0: 12, 1: hr # 12)_$select(mi: ":"_$translate($justify(mi, 2), " ", "0"), 1: "")_$select(hr < 12: " AM", 1: " PM")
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
    set out = {"location": (..#LOCATION), "threshold": (..Threshold()), "timesAreUTC": true, "warehouseTimeZone": "America/New_York, UTC-5 in December; warehouseTime gives each hour there", "now": (..NowUTC()), "hours": [], "openIssues": []}
    set now = ..NowUTC(-1), until = ..NowUTC(2), loc = ..#LOCATION
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT readingTime, relativeHumidity, temperatureC, source FROM SC_Data.BGWeatherReading WHERE locationId = ? AND readingTime BETWEEN ? AND ? ORDER BY readingTime", loc, now, until)
    while rs.%Next() {
        // December at the warehouse is UTC-5 (no daylight saving in the replayed weeks).
        set h = $zdatetimeh(rs.readingTime, 3), secs = $piece(h, ",", 2) - 18000, d = +h
        if secs < 0 set secs = secs + 86400, d = d - 1
        set wt = $translate($zdatetime(d_","_secs, 3), " ", "T")_"-05:00"
        do out.hours.%Push({"time": (rs.readingTime), "warehouseTime": (wt), "rh": (+rs.relativeHumidity), "tempC": (rs.temperatureC), "source": (rs.source)})
    }
    set cat = ..#ISSUECATEGORY
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid, description, severity, urgency, recordCreatedTime FROM SC_Data.Issue WHERE issueCategory = ? AND status IN ('open','workflow','workflow action triggered','workflow action error') ORDER BY recordCreatedTime DESC", cat)
    while rs.%Next() { do out.openIssues.%Push({"uid": (rs.uid), "description": (rs.description), "severity": (rs.severity), "urgency": (rs.urgency), "raisedAt": (rs.recordCreatedTime)}) }
    // The demo replays the warehouse at "now"; SCO stamps an issue with the real clock time it raised it.
    set out.raisedAtIs = "the real clock time SCO raised the issue (UTC). The warehouse itself is replayed at 'now', so the two differ in the demo."
    quit out
}

}
