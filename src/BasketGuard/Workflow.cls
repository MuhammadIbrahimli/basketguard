/// Connects SCO issue analysis with the Interoperability Workflow Inbox.
Class BasketGuard.Workflow
{

Parameter ROLE = "BasketGuard Planner";

/// "superuser" is the existing one-command demo login. Do not grant Inbox access to
/// the anonymous public web account or publish any Management Portal credentials.
ClassMethod SetupRole() As %Status
{
    set role = ..#ROLE
    if '##class(EnsLib.Workflow.RoleDefinition).%ExistsId(role) {
        set sc = ##class(EnsLib.Workflow.RoleDefinition).CreateRole(role)
        quit:$$$ISERR(sc) sc
    }
    for user = "superuser", "_SYSTEM" {
        if '##class(EnsLib.Workflow.UserDefinition).%ExistsId(user) {
            $$$ThrowOnError(##class(EnsLib.Workflow.UserDefinition).CreateUser(user))
        }
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT TOP 1 ID FROM EnsLib_Workflow.RoleMembership WHERE RoleName = ? AND UserName = ?", role, user)
        if 'rs.%Next() { $$$ThrowOnError(##class(EnsLib.Workflow.RoleDefinition).AddUserToRole(role, user)) }
    }
    quit $$$OK
}

ClassMethod Subject(uid As %String, aid As %Integer) As %String
{
    quit "BasketGuard "_uid_" / analysis "_aid
}

/// SCO's complete workflow endpoint needs the actual Inbox task ID on this analysis.
/// Match the unique subject, not the newest task from an unrelated issue.
ClassMethod LinkTask(context As SC.Core.BP.IssueContext, uid As %String, aid As %Integer) As %Status
{
    set subject = ..Subject(uid, aid), id = ""
    for step = 1:1:40 {
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT TOP 1 ID FROM EnsLib_Workflow.TaskResponse WHERE %Subject = ? ORDER BY ID DESC", subject)
        if rs.%Next() set id = rs.ID quit
        hang .25
    }
    if id = "" {
        // No task was found, so there is no workflow ID that can be safely submitted.
        // A delayed Inbox response is rejected by FinalizeWorkflow's matching check.
        set ^BasketGuard("workflowUnavailable", aid) = 1
        quit context.saveAnalysisToIssue()
    }
    set context.analysis.workflowId = id
    quit context.saveWorkflowAnalysisToIssue()
}

ClassMethod Actions(a As SC.Core.Data.Internal.IssueAnalysis) As %String
{
    set actions = ""
    for i = 1:1:a.scenarios.Count() {
        set s = a.scenarios.GetAt(i), actions = actions_$select(actions = "": "", 1: ",")_s.optionNumber
    }
    quit actions
}

ClassMethod Instructions(a As SC.Core.Data.Internal.IssueAnalysis) As %String
{
    set s = a.rootCauseAnalysis_$char(13,10), n = a.scenarios.Count()
    for i = 1:1:n {
        set o = a.scenarios.GetAt(i)
        set s = s_$char(13,10)_o.optionNumber_". "_o.optionName_": "_o.description
    }
    quit s
}

ClassMethod Status(issue As SC.Data.Issue, a) As %DynamicObject
{
    if issue.status = "workflow" && $isobject(a) && (a.status = "workflow") && (a.workflowId '= "") {
        if $data(^BasketGuard("workflowSubmit", issue.uid)) quit {"status": "pending", "message": "SCO is completing this decision."}
        quit {"status": "waiting", "message": "Waiting for BasketGuard Planner in SCO workflow"}
    }
    if issue.status = "workflow action triggered" quit {"status": "pending", "message": "SCO is carrying out the selected option."}
    if issue.status = "workflow action error" quit {"status": "pending", "message": "SCO could not carry out this task. No automatic retry."}
    if $isobject(a) && (a.status = "completed") quit {"status": "fallback", "message": "Direct SCO fallback: no active Workflow Inbox task."}
    quit {"status": "pending", "message": "SCO is preparing the decision."}
}

/// Submit via SCO after releasing BasketGuard's decision lock: the BPL callback takes that lock.
ClassMethod Complete(uid As %String, optionNumber As %String, why As %String) As %DynamicObject
{
    set r = ##class(BasketGuard.Decisions).Sco("CompleteWorkflow", uid, {"selectedOption": (optionNumber), "comment": (why)})
    if r.Status '= "Success" {
        // Keep the submission marker. An uncertain native result must not allow a second write.
        quit {"httpStatus": 502, "error": ("SCO did not confirm the workflow submission: "_r.Message)}
    }
    quit {"httpStatus": 202, "issue": (uid), "path": "workflow", "pending": true}
}

}
