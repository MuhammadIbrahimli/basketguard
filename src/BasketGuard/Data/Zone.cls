/// A storage zone inside a warehouse (BasketGuard's own dataset, data/own/zones.csv).
Class BasketGuard.Data.Zone Extends %Persistent
{

Property zoneId As %String(MAXLEN = 32) [ Required ];

Property locationId As %String(MAXLEN = 64) [ Required ];

Property name As %String(MAXLEN = 128);

Property nearDockDoors As %Boolean;

Property dehumidifier As %Boolean;

/// Units of stock the zone can still take.
Property freeCapacityUnits As %Integer;

Index ZoneIdx On zoneId [ Unique ];

}
