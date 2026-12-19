/// Open BasketGuard problems, one fact per BGProblem (an SCO custom object). The three issue
/// KPIs (kpi/BG_*Issue.json) list the open ones of their kind through this cube's listing, and
/// SCO's UpdateKpiIssues raises one Issue per listed problem and closes the Issue when the
/// problem drops off the list. Loaded by BasketGuard.Installer after the custom object exists.
Class BasketGuard.Cube.Problems Extends %DeepSee.CubeDefinition [ ProcedureBlock ]
{

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube name="BGProblems" displayName="BasketGuard Problems" sourceClass="SC.Data.BGProblem"
  countMeasureName="%COUNT" defaultListing="problemListing">
  <dimension name="Kind" displayName="Kind" hasAll="true" type="data">
    <hierarchy name="H1"><level name="Kind" sourceProperty="kind"/></hierarchy>
  </dimension>
  <dimension name="State" displayName="State" hasAll="true" type="data">
    <hierarchy name="H1"><level name="State" sourceProperty="state"/></hierarchy>
  </dimension>
  <measure name="Problems" displayName="Problems" sourceExpression="1" aggregate="SUM" type="integer"/>
  <measure name="AtStake" displayName="Dollars at stake" sourceProperty="atStake" aggregate="SUM" type="number"/>
  <listing name="problemListing" fieldList="uid,kind,state,objectType,objectId,title,atStake" orderBy="uid"/>
</cube>
}

}
