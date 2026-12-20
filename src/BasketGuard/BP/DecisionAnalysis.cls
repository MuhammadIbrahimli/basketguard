/// SCO issue analysis for BasketGuard's issues. SCO's "Run Issue Analysis" job sends each
/// analysis request here (the issue's processName). The options come from
/// BasketGuard.Decisions and are saved as SCO ActionScenarios on the issue's analysis.
Class BasketGuard.BP.DecisionAnalysis Extends Ens.BusinessProcessBPL
{

XData BPL [ XMLNamespace = "http://www.intersystems.com/bpl" ]
{
<process language='objectscript' request='SC.Core.BP.Message.IssueAnalysisRequest' response='Ens.Response' contextsuperclass='SC.Core.BP.IssueContext'>
<context>
<property name='choice' type='%String'/>
<property name='actor' type='%String'/>
<property name='reason' type='%String'/>
</context>
<sequence>
<code name='Options' xpos='200' ypos='250'>
<annotation>Work out 2-3 options with their dollar cost and save them as SCO scenarios.</annotation>
<![CDATA[ $$$ThrowOnError(##class(BasketGuard.Decisions).FillAnalysis(context, request.issueId, request.issueAnalysisId)) ]]>
</code>
<if name='Ready for a planner' condition='(context.analysis.scenarios.Count() &gt; 0) &amp;&amp; ##class(BasketGuard.Workflow).Enabled()' xpos='200' ypos='350'>
<true>
<code name='Require the planner task' xpos='200' ypos='450'>
<![CDATA[ do ##class(BasketGuard.Workflow).Require(request.issueId) ]]>
</code>
<call name='PlannerInbox' target='BasketGuard Planner' async='1' xpos='300' ypos='550'>
<request type='EnsLib.Workflow.TaskRequest'>
<assign property='callrequest.%Subject' value='##class(BasketGuard.Workflow).Subject(request.issueId, request.issueAnalysisId)' action='set'/>
<assign property='callrequest.%Message' value='##class(BasketGuard.Workflow).Instructions(context.analysis)' action='set'/>
<assign property='callrequest.%Actions' value='##class(BasketGuard.Workflow).Actions(context.analysis)' action='set'/>
<assign property='callrequest.%Priority' value='1' action='set'/>
<assign property='callrequest.%FormFields' value='"Reason"' action='set'/>
</request>
<response type='EnsLib.Workflow.TaskResponse'>
<assign property='context.choice' value='callresponse.%Action' action='set'/>
<assign property='context.actor' value='callresponse.%UserName' action='set'/>
<assign property='context.reason' value='callresponse.%FormValues.GetAt("Reason")' action='set'/>
</response>
</call>
<code name='Link the Inbox task to this SCO analysis' xpos='300' ypos='600'>
<![CDATA[ $$$ThrowOnError(##class(BasketGuard.Workflow).LinkTask(context, request.issueId, request.issueAnalysisId)) ]]>
</code>
<if name='Task linked' condition='$length(context.analysis.workflowId) &gt; 0' xpos='300' ypos='625'>
<true>
<sync name='Wait for the planner' calls='PlannerInbox' type='all' xpos='300' ypos='650'/>
<code name='Record the choice' xpos='300' ypos='750'>
<![CDATA[ $$$ThrowOnError(##class(BasketGuard.Decisions).FinalizeWorkflow(request.issueId, request.issueAnalysisId, context.choice, context.actor, context.reason)) ]]>
</code>
</true>
</if>
</true>
</if>
</sequence>
</process>
}

}
