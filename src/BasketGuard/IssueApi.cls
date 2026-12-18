/// Every write BasketGuard makes to an SCO issue goes through SCO's published Data Model API
/// (the code behind /api/SC/scdata/v1/issues): CreateIssue for a new issue and UpdateIssue for
/// a change. BasketGuard reads issues with SQL and object access, but never saves SC.Data.Issue
/// itself, so SCO's own validation (impacted object, business process, field formats) runs on
/// every write.
Class BasketGuard.IssueApi
{

/// Create an issue. body holds SCO's Issue fields by their API names (uid, issueCategory, ...).
ClassMethod Create(body As %DynamicObject) As %Status
{
    quit ..Call("CreateIssue", "", body)
}

/// Change the given fields of the issue with this uid.
ClassMethod Update(uid As %String, body As %DynamicObject) As %Status
{
    quit ..Call("UpdateIssue", uid, body)
}

/// An IRIS timestamp ("YYYY-MM-DD HH:MM:SS", UTC) in the ISO 8601 form the Issue API takes.
ClassMethod Time(ts As %String = "") As %String
{
    if ts = "" set ts = $zdatetime($ztimestamp, 3)
    quit $translate($extract(ts, 1, 19), " ", "T")_"Z"
}

ClassMethod Call(method As %String, uid As %String, body As %DynamicObject) As %Status [ Private ]
{
    // The generated REST implementation reports through %response; keep the caller's own.
    new %response
    set %response = ##class(%CSP.Response).%New()
    set sc = $$$OK
    try {
        if method = "CreateIssue" {
            set r = ##class(datamodelAPI.impl).CreateIssue(body)
        } else {
            set r = ##class(datamodelAPI.impl).UpdateIssue(uid, body)
        }
        if '$isobject(r) {
            set text = r, r = {}
            try { set r = {}.%FromJSON(text) } catch { set r = {"Status": "Error", "Message": (text)} }
        }
        set code = +%response.Status
        if (code >= 400) || (r.Status = "Error") {
            set sc = $$$ERROR($$$GeneralError, "SCO Issue API "_method_" "_$select(uid '= "": uid, 1: body.uid)_": "_$select(r.Message '= "": r.Message, 1: "HTTP "_code))
        }
    } catch ex {
        set sc = ex.AsStatus()
    }
    quit sc
}

}
