/// Hourly outside humidity readings (SCO custom object BGWeatherReading; loaded by the installer
/// once the object exists). Feeds the BG_WarehouseHumidity Business KPI.
Class BasketGuard.Cube.Humidity Extends %DeepSee.CubeDefinition [ DependsOn = BasketGuard.Weather.Monitor, ProcedureBlock ]
{

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube name="BGHumidity" displayName="BasketGuard Warehouse Humidity"
  sourceClass="SC.Data.BGWeatherReading" countMeasureName="%COUNT">
  <dimension name="Location" displayName="Location" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Location" sourceProperty="locationId"/>
    </hierarchy>
  </dimension>
  <dimension name="Window" displayName="Forecast window" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Window" sourceExpression="##class(BasketGuard.Weather.Monitor).Window(%source.readingTime)"/>
    </hierarchy>
  </dimension>
  <dimension name="Level" displayName="Humidity level" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Level" sourceExpression="##class(BasketGuard.Weather.Monitor).Level(%source.relativeHumidity)"/>
    </hierarchy>
  </dimension>
  <dimension name="ReadingTime" sourceProperty="readingTime" type="time" hasAll="true">
    <hierarchy name="H1">
      <level name="Day" timeFunction="DayMonthYear"/>
      <level name="Hour" timeFunction="HourNumber"/>
    </hierarchy>
  </dimension>
  <measure name="MaxHumidity" displayName="Max humidity %" sourceProperty="relativeHumidity" aggregate="MAX" type="number"/>
  <measure name="AvgHumidity" displayName="Average humidity %" sourceProperty="relativeHumidity" aggregate="AVG" type="number"/>
  <measure name="Readings" displayName="Readings" sourceExpression="1" aggregate="SUM" type="integer"/>
</cube>
}

}
