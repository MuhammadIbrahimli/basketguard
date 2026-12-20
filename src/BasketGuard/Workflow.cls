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
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT ID FROM EnsLib_Workflow.TaskResponse WHERE %EXACT(%Subject) = ?", subject)
        if rs.%Next() {
            set id = rs.ID
            // A duplicate dispatch for the same issue/analysis is ambiguous. Do not choose a row.
            if rs.%Next() set id = ""
            quit
        }
        hang .25
    }
    if id = "" {
        // No task was found, so there is no workflow ID that can be safely submitted.
        // A delayed Inbox response is rejected by FinalizeWorkflow's matching check.
        set ^BasketGuard("workflowUnavailable", uid, aid) = 1
        set context.analysis.workflowId = ""
        quit context.saveAnalysisToIssue()
    }
    set context.analysis.workflowId = id
    set sc = context.saveWorkflowAnalysisToIssue()
    if $$$ISOK(sc) {
        set ^BasketGuard("workflowLinked", uid, aid) = id
        kill ^BasketGuard("workflowUnavailable", uid, aid)
    }
    quit sc
}

/// Confirm the exact Inbox link once, keyed by both the issue and its own analysis.
/// Older installs may not have a positive marker; verify the actual ID + unique subject,
/// rather than trusting an unscoped timeout marker or merely a populated workflowId.
ClassMethod HasLinkedTask(uid As %String, a) As %Boolean
{
    if '$isobject(a) quit 0
    set aid = a.%Id(), id = a.workflowId
    if (aid = "") || (id = "") quit 0
    if $get(^BasketGuard("workflowLinked", uid, aid)) = id quit 1
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT ID FROM EnsLib_Workflow.TaskResponse WHERE ID = ? AND %EXACT(%Subject) = ?", id, ..Subject(uid, aid))
    if '$isobject(rs) quit 0
    quit rs.%Next()
}

ClassMethod Actions(a As %Persistent) As %String
{
    set actions = ""
    for i = 1:1:a.scenarios.Count() {
        set s = a.scenarios.GetAt(i), actions = actions_$select(actions = "": "", 1: ",")_s.optionNumber
    }
    quit actions
}

ClassMethod Instructions(a As %Persistent) As %String
{
    set s = a.rootCauseAnalysis_$char(13,10), n = a.scenarios.Count()
    for i = 1:1:n {
        set o = a.scenarios.GetAt(i)
        set s = s_$char(13,10)_o.optionNumber_". "_o.optionName_": "_o.description
    }
    quit s
}

/// Missing or malformed config is not an explicit administrator opt-out.
ClassMethod Enabled() As %Boolean
{
    set flag = $get(^BasketGuard("workflowEnabled"), "1")
    quit ($length(flag) '= 1) || ($ascii(flag) '= 48)
}

/// Start required Workflow before dispatch so a missing task cannot downgrade this issue.
ClassMethod Require(uid As %String)
{
    set ^BasketGuard("workflowRequired", uid) = 1
}

/// A configured workflow, or evidence that one was already attempted for this
/// issue, is not permission to complete it through the direct closing API.
ClassMethod WithoutTask(issue As SC.Data.Issue, a) As %DynamicObject
{
    if '$isobject(a) quit {"status": "pending", "message": "SCO is preparing the decision."}
    set uid = issue.uid, aid = a.%Id()
    set required = ..Enabled() || $data(^BasketGuard("workflowRequired", uid)) || $data(^BasketGuard("workflowLinked", uid)) || $data(^BasketGuard("workflowUnavailable", uid)) || (a.workflowId '= "")
    if required {
        if $data(^BasketGuard("workflowUnavailable", uid, aid)) || (a.status = "failed") quit {"status": "error", "message": "The required SCO planner task could not be opened. No warehouse change was made."}
        quit {"status": "pending", "message": "Waiting for the required SCO planner task. No warehouse change was made."}
    }
    if a.status = "completed" quit {"status": "fallback", "message": "Direct SCO path: Workflow is disabled for this issue."}
    quit {"status": "pending", "message": "SCO is preparing the decision."}
}

ClassMethod Status(issue As SC.Data.Issue, a) As %DynamicObject
{
    if issue.status = "workflow" && $isobject(a) && (a.status = "workflow") && (a.workflowId '= "") {
        if $data(^BasketGuard("workflowSubmit", issue.uid)) quit {"status": "pending", "message": "SCO is completing this decision."}
        if '..HasLinkedTask(issue.uid, a) quit {"status": "pending", "message": "The Inbox task is not linked to this SCO issue yet."}
        quit {"status": "waiting", "message": "Waiting for your decision (an SCO Workflow task for the BasketGuard Planner role)."}
    }
    if issue.status = "workflow action triggered" quit {"status": "pending", "message": "SCO is carrying out the selected option."}
    if issue.status = "workflow action error" quit {"status": "error", "message": "SCO could not carry out this task. No automatic retry."}
    quit ..WithoutTask(issue, a)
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
