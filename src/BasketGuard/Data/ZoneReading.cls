/// One hourly reading from a zone logger, with the rooftop (outside) logger at the same hour
/// (data/own/zoneReadings.csv). Times are warehouse local time.
Class BasketGuard.Data.ZoneReading Extends %Persistent
{

Property zoneId As %String(MAXLEN = 32) [ Required ];

Property readingTime As %TimeStamp [ Required ];

Property indoorRH As %Numeric(SCALE = 1);

Property outdoorRH As %Numeric(SCALE = 1);

Index ZoneTime On (zoneId, readingTime) [ Unique ];

}
