/// Supplier delivery performance: one fact per supply shipment (inbound delivery
/// against a purchase order). Feeds the BG_SupplierOnTime Business KPI.
Class BasketGuard.Cube.SupplierDelivery Extends %DeepSee.CubeDefinition [ DependsOn = BasketGuard.Util, ProcedureBlock ]
{

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube name="BGSupplierDelivery" displayName="BasketGuard Supplier Delivery"
  sourceClass="SC.Data.SupplyShipment" countMeasureName="%COUNT" buildRestriction="">
  <dimension name="Supplier" displayName="Supplier" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Supplier" sourceExpression="##class(BasketGuard.Util).SupplierName(%source.supplierId)" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="DeliveryStatus" displayName="Delivery status" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Status" sourceExpression="##class(BasketGuard.Util).DeliveryStatus(%source.actualTimeOfArrival,%source.committedTimeOfArrival)"/>
    </hierarchy>
  </dimension>
  <dimension name="Delivered" displayName="Delivered" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Delivered" sourceExpression="$select(%source.actualTimeOfArrival'=&quot;&quot;:&quot;Yes&quot;,1:&quot;No&quot;)"/>
    </hierarchy>
  </dimension>
  <dimension name="CommittedDate" displayName="Committed arrival" sourceProperty="committedTimeOfArrival" type="time" hasAll="true">
    <hierarchy name="H1">
      <level name="Year" timeFunction="Year"/>
      <level name="Month" timeFunction="MonthYear"/>
      <level name="Week" timeFunction="WeekYear"/>
      <level name="Day" timeFunction="DayMonthYear"/>
    </hierarchy>
  </dimension>
  <measure name="Shipments" displayName="Shipments" sourceExpression="1" aggregate="SUM" type="integer"/>
  <measure name="OnTimeShipments" displayName="On-time shipments" sourceExpression="##class(BasketGuard.Util).DeliveryStatus(%source.actualTimeOfArrival,%source.committedTimeOfArrival)=&quot;OnTime&quot;" aggregate="SUM" type="integer"/>
  <measure name="DaysLate" displayName="Days late" sourceExpression="##class(BasketGuard.Util).DaysLate(%source.actualTimeOfArrival,%source.committedTimeOfArrival)" aggregate="SUM" type="integer"/>
  <listing name="Shipments" fieldList="uid,supplierId,status,committedTimeOfArrival,actualTimeOfArrival"/>
</cube>
}

}
