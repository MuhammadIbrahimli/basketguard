/// SCO issue analysis for BasketGuard's issues. SCO's "Run Issue Analysis" job sends each
/// analysis request here (the issue's processName). The options come from
/// BasketGuard.Decisions and are saved as SCO ActionScenarios on the issue's analysis.
Class BasketGuard.BP.DecisionAnalysis Extends Ens.BusinessProcessBPL
{

XData BPL [ XMLNamespace = "http://www.intersystems.com/bpl" ]
{
<process language='objectscript' request='SC.Core.BP.Message.IssueAnalysisRequest' response='Ens.Response' contextsuperclass='SC.Core.BP.IssueContext'>
<sequence>
<code name='Options' xpos='200' ypos='250'>
<annotation>Work out 2-3 options with their dollar cost and save them as SCO scenarios.</annotation>
<![CDATA[ $$$ThrowOnError(##class(BasketGuard.Decisions).FillAnalysis(context, request.issueId, request.issueAnalysisId)) ]]>
</code>
</sequence>
</process>
}

}
