/// Highest indoor relative humidity a product family should sit in (data/own/humidityLimits.csv).
Class BasketGuard.Data.HumidityLimit Extends %Persistent
{

Property family As %String(MAXLEN = 64) [ Required ];

Property maxIndoorRH As %Numeric(SCALE = 1);

Property whatGoesWrong As %String(MAXLEN = 200);

Index FamilyIdx On family [ Unique ];

}
