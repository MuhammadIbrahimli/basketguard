/// One-call setup: BasketGuard.Installer.Setup("/opt/basketguard")
Class BasketGuard.Installer
{

Parameter WEBAPP = "/api/basketguard";

Parameter PRODUCTION = "SC.Core.BP.SCDefaultProduction";

Parameter ITEM = "BasketGuard.Weather";

ClassMethod Setup(home As %String = "/opt/basketguard", loadData As %Boolean = 1) As %Status
{
    set sc = $$$OK
    // IPM runs Setup inside a transaction. Adding the weather service makes SCO recompile its
    // production class, which ends that transaction, so open it again at the end for IPM to commit.
    set tlevel = $tlevel
    try {
        set ^BasketGuard("home") = home
        set:'$data(^BasketGuard("asOf")) ^BasketGuard("asOf") = ##class(BasketGuard.Util).#DEFAULTASOF
        set:'$data(^BasketGuard("humidityThreshold")) ^BasketGuard("humidityThreshold") = ##class(BasketGuard.Weather.Monitor).#DEFAULTTHRESHOLD
        // The SCO custom objects first: the zone dataset and the weather readings are stored in them.
        $$$ThrowOnError(..ScoObjects(home))
        if loadData $$$ThrowOnError(..LoadData(home))
        $$$ThrowOnError(..WebAndSSL())
        $$$ThrowOnError(..BuildCubes())
        $$$ThrowOnError(..AddWeatherService())
        $$$ThrowOnError(..AddDecisionProcess())
        $$$ThrowOnError(..TuneIssueAnalysis())
        $$$ThrowOnError(..CreateKpis(home))
        set poll = ##class(BasketGuard.Weather.Monitor).Poll()
        write !, "Weather: ", $select(poll.source '= "": poll.source, 1: "?"), ", ", $select(poll.action '= "": poll.action, 1: ""), !
        // Open an SCO Issue for each problem to decide, so SCO's issue analysis can start on the options.
        set dec = ##class(BasketGuard.Decisions).State()
        write "Decisions: ", dec.open.%Size(), " SCO issues open for Sam; ", dec.headline, !
        write !, "BasketGuard set up. Dashboard: "_..#WEBAPP_"/ on your web server.", !
    } catch ex {
        set sc = ex.AsStatus()
        write !, "Setup failed: ", $system.Status.GetErrorText(sc), !
    }
    while $tlevel < tlevel { tstart }
    quit sc
}

/// Create or update the five SCO Business KPIs from home/kpi/*.json through SCO's own KPI
/// class, the same code the /api/SC/scbi/v1/kpi/definitions endpoint runs. Safe to re-run.
ClassMethod CreateKpis(home As %String = "/opt/basketguard") As %Status
{
    set sc = $$$OK
    // The KPI class sets an HTTP status on %response, as it does inside the REST call.
    new %response
    set %response = ##class(%CSP.Response).%New()
    try {
        set impl = "SC.Core.API.KPI.KpiApiImpl", dir = ##class(%File).NormalizeDirectory(home_"/kpi")
        set rs = ##class(%File).FileSetFunc(dir, "*.json")
        while rs.%Next() {
            set file = ##class(%Stream.FileCharacter).%New()
            $$$ThrowOnError(file.LinkToFile(rs.Name))
            set body = {}.%FromJSON(file)
            if +$classmethod(impl, "GetKpiIdByName", body.name) > 0 {
                set r = $classmethod(impl, "UpdateKpiDefinition", body.name, body)
            } else {
                set r = $classmethod(impl, "CreateKpiDefinition", body)
            }
            // The KPI class answers with the saved definition as JSON text.
            if '$isobject(r) && ($extract(r) = "{") set r = {}.%FromJSON(r)
            set ok = $isobject(r) && (r.name = body.name)
            write "KPI ", body.name, ": ", $select(ok: "ok", 1: "FAILED "_$select($isobject(r): r.%ToJSON(), 1: r)), !
            if 'ok set sc = $$$ADDSC(sc, $$$ERROR($$$GeneralError, "KPI "_body.name_" was not saved"))
        }
    } catch ex {
        set sc = ex.AsStatus()
    }
    quit sc
}

/// Load the contest CSVs (home/data) into SC_Data with scripts/load_data.py, then the
/// zone dataset (home/data/own). Safe to re-run.
ClassMethod LoadData(home As %String = "/opt/basketguard") As %Status [ Language = python ]
{
    import sys, os, importlib, iris
    os.environ["BG_DATA"] = os.path.join(home, "data")
    sys.path.insert(0, os.path.join(home, "scripts"))
    import load_data
    importlib.reload(load_data)
    try:
        load_data.main()
    except SystemExit:
        return iris.system.Status.Error(5001, "Data load: row counts do not match the CSV files")
    # BasketGuard's own dataset: warehouse zones, slotting, limits and logger readings
    return iris.cls("BasketGuard.Zones").Load(home)
}

/// Web application for the REST API + dashboard, and a TLS client config for the weather call.
ClassMethod WebAndSSL() As %Status
{
    new $namespace
    set ns = $namespace, $namespace = "%SYS"
    if '##class(Security.Applications).Exists(..#WEBAPP) {
        set p("NameSpace") = ns, p("DispatchClass") = "BasketGuard.API", p("AutheEnabled") = 32
        set p("Enabled") = 1, p("Description") = "BasketGuard REST API and dashboard"
        set sc = ##class(Security.Applications).Create(..#WEBAPP, .p)
        quit:$$$ISERR(sc) sc
    }
    if '##class(Security.SSLConfigs).Exists("BasketGuardSSL") {
        set s("Description") = "BasketGuard weather client", s("Type") = 0
        set sc = ##class(Security.SSLConfigs).Create("BasketGuardSSL", .s)
        quit:$$$ISERR(sc) sc
    }
    quit $$$OK
}

/// Create BasketGuard's SCO custom objects (home/sco/*.json) through SCO's Data Model
/// definition API (the code behind POST /api/SC/scmodel/v1/objects), which also generates their
/// Data API endpoints under /api/SC/scdata/v1. Then load the cube over them (home/sco/*.cls),
/// which can only compile once its source class exists. Safe to re-run.
ClassMethod ScoObjects(home As %String = "/opt/basketguard") As %Status
{
    set sc = $$$OK
    new %response
    set %response = ##class(%CSP.Response).%New()
    try {
        set dir = ##class(%File).NormalizeDirectory(home_"/sco")
        set rs = ##class(%File).FileSetFunc(dir, "*.json")
        while rs.%Next() {
            set file = ##class(%Stream.FileCharacter).%New()
            $$$ThrowOnError(file.LinkToFile(rs.Name))
            set body = {}.%FromJSON(file)
            if ##class(%Dictionary.CompiledClass).%ExistsId("SC.Data."_body.objectName) {
                write "SCO custom object ", body.objectName, ": exists", !
                continue
            }
            set r = ##class(scmodelAPI.impl).CreateCustomObject(body)
            if '$isobject(r) && ($extract(r) = "{") set r = {}.%FromJSON(r)
            set ok = ##class(%Dictionary.CompiledClass).%ExistsId("SC.Data."_body.objectName)
            write "SCO custom object ", body.objectName, ": ", $select(ok: "ok", 1: "FAILED "_$select($isobject(r): r.%ToJSON(), 1: r)), !
            if 'ok set sc = $$$ADDSC(sc, $$$ERROR($$$GeneralError, "Custom object "_body.objectName_" was not created"))
        }
        set rs = ##class(%File).FileSetFunc(dir, "*.cls")
        while rs.%Next() { set sc = $$$ADDSC(sc, $system.OBJ.Load(rs.Name, "ck-d")) }
    } catch ex {
        set sc = ex.AsStatus()
    }
    quit sc
}

/// Build (or rebuild) the BasketGuard cubes. The date-based ones depend on the as-of date.
ClassMethod BuildCubes() As %Status
{
    set sc = $$$OK
    for cube = "BGSupplierDelivery", "BGLotFreshness", "BGOrderService", "BGHumidity", "BGProblems" {
        continue:(cube = "BGProblems")&&'##class(%Dictionary.CompiledClass).%ExistsId("BasketGuard.Cube.Problems")
        continue:(cube = "BGHumidity")&&'##class(%Dictionary.CompiledClass).%ExistsId("BasketGuard.Cube.Humidity")
        set s = ##class(%DeepSee.Utils).%BuildCube(cube, 0, 0)
        set:$$$ISERR(s) sc = $$$ADDSC(sc, s)
    }
    quit sc
}

/// Add the weather business service to SCO's running production (polls every hour).
ClassMethod AddWeatherService(interval As %Integer = 3600, source As %String = "open-meteo") As %Status
{
    set prod = ##class(Ens.Config.Production).%OpenId(..#PRODUCTION)
    if '$isobject(prod) quit $$$ERROR($$$GeneralError, "Production "_..#PRODUCTION_" not found")
    set found = 0
    for i = 1:1:prod.Items.Count() { set:prod.Items.GetAt(i).Name=..#ITEM found = 1 }
    if 'found {
        set item = ##class(Ens.Config.Item).%New()
        set item.Name = ..#ITEM, item.ClassName = "BasketGuard.Weather.Service", item.PoolSize = 1, item.Enabled = 1
        set item.Comment = "BasketGuard: hourly warehouse humidity from Open-Meteo"
        set st = ##class(Ens.Config.Setting).%New(), st.Name = "CallInterval", st.Target = "Adapter", st.Value = interval
        do item.Settings.Insert(st)
        set st = ##class(Ens.Config.Setting).%New(), st.Name = "Source", st.Target = "Host", st.Value = source
        do item.Settings.Insert(st)
        do prod.Items.Insert(item)
        set sc = prod.%Save()
        quit:$$$ISERR(sc) sc
        set sc = prod.SaveToClass()
        quit:$$$ISERR(sc) sc
    }
    quit ##class(Ens.Director).UpdateProduction(10, 1)
}

/// Add the decision process to SCO's production. SCO's issue analysis sends
/// IssueAnalysisRequest to the production item named in an issue's processName.
ClassMethod AddDecisionProcess() As %Status
{
    set name = ##class(BasketGuard.Decisions).#PROCESS, role = ##class(BasketGuard.Workflow).#ROLE
    set prod = ##class(Ens.Config.Production).%OpenId(..#PRODUCTION)
    if '$isobject(prod) quit $$$ERROR($$$GeneralError, "Production "_..#PRODUCTION_" not found")
    kill ^BasketGuard("workflowEnabled")
    set workflow = 0
    try {
        set sc = ##class(BasketGuard.Workflow).SetupRole()
        set workflow = $$$ISOK(sc)
        if 'workflow write "BasketGuard will use direct SCO decisions: ", $system.Status.GetErrorText(sc), !
    } catch ex {
        write "BasketGuard will use direct SCO decisions: ", $system.Status.GetErrorText(ex.AsStatus()), !
    }
    set (found, opFound, changed) = 0
    for i = 1:1:prod.Items.Count() {
        set:prod.Items.GetAt(i).Name=name found = 1
        set:prod.Items.GetAt(i).Name=role opFound = 1
    }
    if 'found {
        set item = ##class(Ens.Config.Item).%New()
        set item.Name = name, item.ClassName = name, item.PoolSize = 1, item.Enabled = 1
        set item.Comment = "BasketGuard: writes Sam's options into SCO's issue analysis"
        do prod.Items.Insert(item)
        set changed = 1
    }
    if workflow && 'opFound {
        set item = ##class(Ens.Config.Item).%New()
        set item.Name = role, item.ClassName = "EnsLib.Workflow.Operation", item.PoolSize = 1, item.Enabled = 1
        set item.Comment = "BasketGuard planner's native Workflow Inbox"
        do prod.Items.Insert(item)
        set changed = 1
    }
    if changed {
        set sc = prod.%Save()
        quit:$$$ISERR(sc) sc
        set sc = prod.SaveToClass()
        quit:$$$ISERR(sc) sc
    }
    set sc = ##class(Ens.Director).UpdateProduction(10, 1)
    if $$$ISOK(sc) && workflow set ^BasketGuard("workflowEnabled") = 1
    quit sc
}

/// SCO's issue analysis runs through two items of SCO's production: "Queue Issue Analysis" looks for
/// new analysis requests every 30 seconds and "Run Issue Analysis" handles one at a time. BasketGuard
/// raises three issues at once (after a reset or a new as-of date), so with those settings the third
/// card waits about two minutes on a laptop and longer on a small cloud server. This checks for work
/// every 5 seconds and lets SCO start three analysis jobs side by side (one per problem kind).
/// BasketGuard's own decision process stays one at a time, because it also carries out choices.
/// Only these production settings change; SCO's code and its other items stay as they are.
ClassMethod TuneIssueAnalysis(interval As %Integer = 5, pool As %Integer = 1) As %Status
{
    set prod = ##class(Ens.Config.Production).%OpenId(..#PRODUCTION)
    if '$isobject(prod) quit $$$ERROR($$$GeneralError, "Production "_..#PRODUCTION_" not found")
    set changed = 0
    for i = 1:1:prod.Items.Count() {
        set item = prod.Items.GetAt(i)
        if item.ClassName = "SC.Core.BP.Service.QueueIssueAnalysis" {
            for j = 1:1:item.Settings.Count() {
                set st = item.Settings.GetAt(j)
                if (st.Name = "CallInterval") && (st.Value '= interval) set st.Value = interval, changed = 1
            }
        }
        if (item.ClassName = "SC.Core.BP.Process.RunIssueAnalysisJob") && (item.PoolSize < pool) {
            set item.PoolSize = pool, changed = 1
        }
    }
    quit:'changed $$$OK
    set sc = prod.%Save()
    quit:$$$ISERR(sc) sc
    set sc = prod.SaveToClass()
    quit:$$$ISERR(sc) sc
    quit ##class(Ens.Director).UpdateProduction(10, 1)
}

/// Developer Cloud (and any public demo): run while the image is built, after Setup.
/// The dashboard and its API open without a login, and the built-in accounts get a random password so the image never keeps SYS.
ClassMethod CloudSetup() As %Status
{
    new $namespace
    set sc = $$$OK, ns = $namespace
    try {
        set ^BasketGuard("demo") = 1
        set $namespace = "%SYS"
        // The BasketGuard app answers without a login. Its code is the only code it runs;
        // SCO's own apps and the Management Portal still need a password.
        do ##class(Security.Applications).Get(..#WEBAPP, .p)
        set p("AutheEnabled") = 64, p("MatchRoles") = ":%All"
        $$$ThrowOnError(##class(Security.Applications).Modify(..#WEBAPP, .p))
        kill u set u("Enabled") = 1
        $$$ThrowOnError(##class(Security.Users).Modify("UnknownUser", .u))
        $$$ThrowOnError(..LockAccounts())
        write "Public demo: dashboard open without a login; built-in accounts have new passwords.", !
    } catch ex {
        set sc = ex.AsStatus()
    }
    quit sc
}

/// Developer Cloud runs this after IRIS starts ("IRIS init method"): SC:##class(BasketGuard.Installer).CloudStart()
/// It sets the admin password from the BG_ADMIN_PASSWORD variable (or a random one),
/// fetches today's forecast and opens the SCO issues for Sam.
ClassMethod CloudStart() As %Status
{
    set sc = $$$OK
    try {
        $$$ThrowOnError(..LockAccounts($system.Util.GetEnviron("BG_ADMIN_PASSWORD")))
        set poll = ##class(BasketGuard.Weather.Monitor).Poll()
        set dec = ##class(BasketGuard.Decisions).State()
        set ^BasketGuard("cloudStart") = $zdatetime($ztimestamp, 3)_" UTC: "_poll.action_" "_dec.open.%Size()_" issues open."
        // The same start in each warehouse copy (live demo only), so every visitor sees today's issues.
        set list = ##class(BasketGuard.Slots).List()
        for i = 2:1:$listlength(list) {
            new $namespace
            set $namespace = $listget($listget(list, i), 1)
            set poll = ##class(BasketGuard.Weather.Monitor).Poll()
            set dec = ##class(BasketGuard.Decisions).State()
            set ^BasketGuard("cloudStart") = $zdatetime($ztimestamp, 3)_" UTC: "_poll.action_" "_dec.open.%Size()_" issues open."
        }
    } catch ex {
        set sc = ex.AsStatus()
    }
    quit sc
}

/// New password for the built-in accounts that ship with "SYS".
ClassMethod LockAccounts(password As %String = "") As %Status [ Private ]
{
    new $namespace
    set $namespace = "%SYS", sc = $$$OK
    set:password="" password = ..RandomPassword()
    for name = "SuperUser", "_SYSTEM", "Admin", "IRISOwner", "_Ensemble" {
        continue:'##class(Security.Users).Exists(name)
        kill u set u("Password") = password, u("ChangePassword") = 0, u("PasswordNeverExpires") = 1
        set sc = $$$ADDSC(sc, ##class(Security.Users).Modify(name, .u))
    }
    quit sc
}

ClassMethod RandomPassword() As %String [ Private ]
{
    quit $translate($system.Encryption.Base64Encode($system.Encryption.GenCryptRand(18)), "+/=", "xyz")
}

}
