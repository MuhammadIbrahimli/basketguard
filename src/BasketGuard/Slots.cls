/// Live cloud demo only: separate SCO warehouses, one per active visitor.
/// Each copy is a whole SC namespace (its own database, production, workflow,
/// interoperability temp database and SCO tasks), made from the SC database file
/// while IRIS is stopped during the image build, so no copy starts mid-transaction.
/// A visitor who opens the demo while their warehouse is in use by someone else is
/// sent to a free copy. The local install never creates copies.
Class BasketGuard.Slots
{

/// Extra warehouses besides SC. Three in all fit the 2 GB Developer Cloud size.
Parameter COPIES = 2;

Parameter WEBAPP = "/api/basketguard";

/// $listbuild of $listbuild(namespace, web path), SC first. Empty when not configured.
ClassMethod List() As %List
{
    quit $get(^BasketGuard("demoSlots"))
}

/// Run in SC before the image build stops IRIS: record the plan and write the
/// database copies the build script makes ("source destination" per line).
ClassMethod Plan(file As %String) As %Status
{
    new $namespace
    set sc = $$$OK
    try {
        set list = $listbuild($listbuild("SC", ..#WEBAPP))
        set $namespace = "%SYS"
        $$$ThrowOnError(##class(Config.Databases).Get("SC", .db))
        set src = ##class(%File).NormalizeDirectory(db("Directory"))
        set out = ##class(%Stream.FileCharacter).%New()
        $$$ThrowOnError(out.LinkToFile(file))
        for k = 2:1:(..#COPIES + 1) {
            set dir = ##class(%File).NormalizeDirectory(src_"../bgslot"_k)
            do out.WriteLine(src_"IRIS.DAT "_dir_"IRIS.DAT")
            set list = list_$listbuild($listbuild("SC"_k, ..#WEBAPP_"-"_k))
        }
        $$$ThrowOnError(out.%Save())
        set $namespace = "SC"
        set ^BasketGuard("demoSlots") = list
    } catch ex {
        set sc = ex.AsStatus()
    }
    quit sc
}

/// Run in %SYS after the database files are copied: register each copy as a
/// namespace with SC's mappings, web apps and tasks, and start its production.
ClassMethod Prepare() As %Status
{
    new $namespace
    set sc = $$$OK
    try {
        set $namespace = "%SYS"
        $$$ThrowOnError(##class(Config.Databases).Get("SC", .db))
        set src = ##class(%File).NormalizeDirectory(db("Directory"))
        for k = 2:1:(..#COPIES + 1) {
            $$$ThrowOnError(..PrepareOne("SC"_k, ##class(%File).NormalizeDirectory(src_"../bgslot"_k), ..#WEBAPP_"-"_k))
        }
        // SCO's master task runs in each warehouse in turn, not in all of them at the same moment.
        set $namespace = "SC"
        $$$ThrowOnError(##class(BasketGuard.SlotsTask).Install())
    } catch ex {
        set sc = ex.AsStatus()
    }
    quit sc
}

ClassMethod PrepareOne(ns As %String, dir As %String, webapp As %String) As %Status [ Private ]
{
    set sc = $$$OK
    try {
        if '##class(Config.Databases).Exists(ns) {
            kill p set p("Directory") = dir
            $$$ThrowOnError(##class(Config.Databases).Create(ns, .p))
        }
        // A database first seen while its file was not yet writable mounts read-only.
        set d = ##class(SYS.Database).%OpenId(dir)
        if $isobject(d) && d.ReadOnlyMounted {
            do ##class(SYS.Database).DismountDatabase(dir)
            $$$ThrowOnError(##class(SYS.Database).MountDatabase(dir))
        }
        if '##class(Config.Namespaces).Exists(ns) {
            kill p set p("Globals") = ns, p("Routines") = ns
            $$$ThrowOnError(##class(Config.Namespaces).Create(ns, .p))
        }
        // Its own interoperability temp database, so the two productions never share runtime state.
        $$$ThrowOnError(##class(%Library.EnsembleMgr).EnableNamespace(ns, 0))
        set sec = ns_"SECONDARY", secDir = dir_"secondary/"
        if '##class(Config.Databases).Exists(sec) {
            do ##class(%File).CreateDirectoryChain(secDir)
            $$$ThrowOnError(##class(SYS.Database).CreateDatabase(secDir))
            kill p set p("Directory") = secDir
            $$$ThrowOnError(##class(Config.Databases).Create(sec, .p))
        }
        for kind = "MapGlobals", "MapPackages", "MapRoutines" {
            set cls = "Config."_kind, rs = ##class(%ResultSet).%New(cls_":List")
            $$$ThrowOnError(rs.Execute("SC", "*"))
            while rs.Next() {
                set name = rs.Data("Name"), target = rs.Data("Database")
                continue:$classmethod(cls, "Exists", ns, name)
                set target = $case(target, "SC": ns, "SCENSTEMP": ns_"ENSTEMP", "SCSECONDARY": sec, : target)
                kill q set q("Database") = target
                $$$ThrowOnError($classmethod(cls, "Create", ns, name, .q))
            }
        }
        // The BasketGuard app (already open without a login) and SCO's own REST apps.
        set rs = ##class(%ResultSet).%New("Security.Applications:List")
        $$$ThrowOnError(rs.Execute("*"))
        while rs.Next() {
            set app = rs.Data("Name")
            continue:rs.Data("Namespace")'="SC"
            set copy = $select(app = ..#WEBAPP: webapp, $extract(app, 1, 8) = "/api/SC/": "/api/"_ns_"/"_$extract(app, 9, *), 1: "")
            continue:(copy = "")||##class(Security.Applications).Exists(copy)
            kill w
            $$$ThrowOnError(##class(Security.Applications).Get(app, .w))
            set w("NameSpace") = ns
            $$$ThrowOnError(##class(Security.Applications).Create(copy, .w))
        }
        // SCO's scheduled tasks run per namespace.
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT ID FROM %SYS.Task WHERE NameSpace = 'SC'")
        while rs.%Next() {
            // Open without a lock: the Task Manager holds one on SC_MasterTask while it runs
            // (every minute), and a locked open returns no object.
            set t = ##class(%SYS.Task).%OpenId(rs.ID, 0, .sc)
            $$$ThrowOnError(sc)
            set name = $replace(t.Name, "SC_", ns_"_")
            continue:##class(%SYS.Task).FindId(name)'=""
            set c = t.%ConstructClone(), c.NameSpace = ns, c.Name = name, c.JobGUID = ""
            $$$ThrowOnError(c.%Save())
        }
        // Every SCO task must exist in the copy too, or its issues are never analysed.
        set want = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM %SYS.Task WHERE NameSpace = 'SC'")
        set have = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM %SYS.Task WHERE NameSpace = ?", ns)
        do want.%Next(), have.%Next()
        if have.n < want.n {
            $$$ThrowStatus($$$ERROR($$$GeneralError, ns_" has "_have.n_" of "_want.n_" SCO tasks"))
        }
        new $namespace
        set $namespace = ns
        if '##class(Ens.Director).IsProductionRunning() {
            $$$ThrowOnError(##class(Ens.Director).StartProduction("SC.Core.BP.SCDefaultProduction"))
        }
        write "Warehouse copy ", ns, " ready at ", webapp, "/", !
    } catch ex {
        set sc = ex.AsStatus()
    }
    quit sc
}

/// Where to send a visitor who opens this warehouse's page: their own warehouse,
/// or a free one when this one is in use by someone else. "" means stay here.
ClassMethod Target(visitor As %String) As %String
{
    set list = ..List()
    quit:$listlength(list)<2 ""
    set here = $namespace, now = ##class(BasketGuard.Demo).Now(), free = "", hereBusy = 0, own = ""
    for i = 1:1:$listlength(list) {
        set ns = $listget($listget(list, i), 1), path = $listget($listget(list, i), 2)
        set lease = $get(^|ns|BasketGuard("demoLease"))
        set live = (lease '= "") && (+$listget(lease, 2) > now)
        if live && (visitor '= "") && ($listget(lease, 1) = visitor) {
            set:ns'=here own = path
            continue
        }
        if ns = here {
            set hereBusy = live
        } elseif 'live && (free = "") {
            set free = path
        }
    }
    if own '= "" quit own_"/"
    if hereBusy && (free '= "") quit free_"/"
    quit ""
}

/// A free warehouse's page, for the "in use" notice; "" when all are in use.
ClassMethod FreeUrl() As %String
{
    set list = ..List(), now = ##class(BasketGuard.Demo).Now(), url = ""
    for i = 1:1:$listlength(list) {
        set ns = $listget($listget(list, i), 1)
        continue:ns=$namespace
        set lease = $get(^|ns|BasketGuard("demoLease"))
        if (lease = "") || (+$listget(lease, 2) <= now) set url = $listget($listget(list, i), 2)_"/" quit
    }
    quit url
}

/// Which warehouse this is, for the dashboard: {"number": 2, "of": 3}.
ClassMethod Which() As %DynamicObject
{
    set list = ..List(), n = 1
    for i = 1:1:$listlength(list) if $listget($listget(list, i), 1) = $namespace set n = i
    set of = $listlength(list)
    set:of<1 of = 1
    quit {"number": (n), "of": (of)}
}

}
