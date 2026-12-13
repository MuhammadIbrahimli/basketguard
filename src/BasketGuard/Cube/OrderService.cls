/// Store (sales) orders by service status as of BasketGuard.Util.AsOf().
/// Feeds BG_LateStoreOrders.
Class BasketGuard.Cube.OrderService Extends %DeepSee.CubeDefinition [ DependsOn = BasketGuard.Util, ProcedureBlock ]
{

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube name="BGOrderService" displayName="BasketGuard Store Order Service"
  sourceClass="SC.Data.SalesOrder" countMeasureName="%COUNT">
  <dimension name="ServiceStatus" displayName="Service status" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Status" sourceExpression="##class(BasketGuard.Util).OrderStatus(%source.orderStatus,%source.committedShipDate,%source.requestedShipDate,%source.uid)"/>
    </hierarchy>
  </dimension>
  <dimension name="Customer" displayName="Store" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Customer" sourceProperty="customerId"/>
    </hierarchy>
  </dimension>
  <measure name="Orders" displayName="Orders" sourceExpression="1" aggregate="SUM" type="integer"/>
  <measure name="OrderValue" displayName="Order value" sourceProperty="orderValue" aggregate="SUM" type="number"/>
  <measure name="OpenValue" displayName="Value not yet shipped" sourceExpression="##class(BasketGuard.Util).OpenValue(%source.uid,%source.orderStatus)" aggregate="SUM" type="number"/>
</cube>
}

}
