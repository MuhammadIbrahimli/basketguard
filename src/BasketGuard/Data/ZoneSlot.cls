/// Share of a product's warehouse stock that sits in a zone (data/own/zoneSlotting.csv).
Class BasketGuard.Data.ZoneSlot Extends %Persistent
{

Property productId As %String(MAXLEN = 64) [ Required ];

Property zoneId As %String(MAXLEN = 32) [ Required ];

Property shareOfStock As %Numeric(SCALE = 2);

Index ProdZone On (productId, zoneId) [ Unique ];

}
