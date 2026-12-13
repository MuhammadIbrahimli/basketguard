/// Inventory lots by freshness as of BasketGuard.Util.AsOf(). A lot that expires
/// within 21 days can no longer ship to stores. Feeds BG_ShippableInventory.
Class BasketGuard.Cube.LotFreshness Extends %DeepSee.CubeDefinition [ DependsOn = BasketGuard.Util, ProcedureBlock ]
{

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube name="BGLotFreshness" displayName="BasketGuard Lot Freshness"
  sourceClass="SC.Data.ProductInventory" countMeasureName="%COUNT">
  <dimension name="Item" displayName="Item" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Item" sourceExpression="##class(BasketGuard.Util).ProductName(%source.productId)"/>
    </hierarchy>
  </dimension>
  <dimension name="Freshness" displayName="Freshness" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Freshness" sourceExpression="##class(BasketGuard.Util).Freshness(%source.expirationDate)"/>
    </hierarchy>
  </dimension>
  <dimension name="Shippable" displayName="Shippable" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Shippable" sourceExpression="$select(##class(BasketGuard.Util).IsShippable(%source.expirationDate):&quot;Yes&quot;,1:&quot;No&quot;)"/>
    </hierarchy>
  </dimension>
  <dimension name="Location" displayName="Location" hasAll="true" type="data">
    <hierarchy name="H1">
      <level name="Location" sourceProperty="siteLocationId"/>
    </hierarchy>
  </dimension>
  <measure name="Units" displayName="Units" sourceProperty="quantity" aggregate="SUM" type="number"/>
  <measure name="Lots" displayName="Lots" sourceExpression="1" aggregate="SUM" type="integer"/>
</cube>
}

}
