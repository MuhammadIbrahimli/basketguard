/// One-call setup: BasketGuard.Installer.Setup("/opt/basketguard")
Class BasketGuard.Installer
{

Parameter WEBAPP = "/api/basketguard";

Parameter PRODUCTION = "SC.Core.BP.SCDefaultProduction";

Parameter ITEM = "BasketGuard.Weather";

ClassMethod Setup(home As %String = "/opt/basketguard", loadData As %Boolean = 1) As %Status
{
    set sc = $$$OK
    try {
        set ^BasketGuard("home") = home
        set:'$data(^BasketGuard("asOf")) ^BasketGuard("asOf") = ##class(BasketGuard.Util).#DEFAULTASOF
        set:'$data(^BasketGuard("humidityThreshold")) ^BasketGuard("humidityThreshold") = ##class(BasketGuard.Weather.Monitor).#DEFAULTTHRESHOLD
        if loadData $$$ThrowOnError(..LoadData(home))
        $$$ThrowOnError(..WebAndSSL())
        $$$ThrowOnError(..BuildCubes())
        $$$ThrowOnError(..AddWeatherService())
        write !, "BasketGuard set up. Dashboard: http://localhost:52773"_..#WEBAPP_"/", !
    } catch ex {
        set sc = ex.AsStatus()
        write !, "Setup failed: ", $system.Status.GetErrorText(sc), !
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

/// Build (or rebuild) the BasketGuard cubes. The date-based ones depend on the as-of date.
ClassMethod BuildCubes() As %Status
{
    set sc = $$$OK
    for cube = "BGSupplierDelivery", "BGLotFreshness", "BGOrderService", "BGHumidity" {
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

}
