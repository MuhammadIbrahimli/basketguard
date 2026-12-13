/// One hourly relative-humidity value for a location, from a weather source.
Class BasketGuard.Data.HumidityReading Extends %Persistent
{

Property locationId As %String(MAXLEN = 64) [ Required ];

/// Local time of the reading (warehouse time zone).
Property readingTime As %TimeStamp [ Required ];

Property relativeHumidity As %Numeric(SCALE = 1);

Property temperatureC As %Numeric(SCALE = 1);

/// Where the value came from, e.g. "open-meteo" or "sample-file".
Property source As %String(MAXLEN = 64);

Property fetchedAt As %TimeStamp [ InitialExpression = {$zdatetime($horolog, 3)} ];

Index LocTime On (locationId, readingTime) [ Unique ];

/// Insert or update one reading.
ClassMethod Upsert(loc As %String, time As %String, rh As %Numeric, temp As %Numeric, src As %String) As %Status
{
    if ..LocTimeExists(loc, time, .id) {
        set r = ..%OpenId(id)
    } else {
        set r = ..%New(), r.locationId = loc, r.readingTime = time
    }
    set r.relativeHumidity = rh, r.temperatureC = temp, r.source = src, r.fetchedAt = $zdatetime($horolog, 3)
    quit r.%Save()
}

}
