/// Live cloud demo only: one scheduled task that runs SCO's every-minute master task in each
/// warehouse copy, one copy after the other. When the copies ran their own master tasks in the
/// same minute, their KPI issue runs overlapped and SCO closed open issues as "no longer valid"
/// (and raised empty KPI issues) a few minutes after they were analysed. Run one at a time,
/// every issue stays open until Sam decides or its problem really goes away.
Class BasketGuard.SlotsTask Extends %SYS.Task.Definition
{

Parameter TaskName = "BasketGuard warehouse copies";

Method OnTask() As %Status
{
    set sc = $$$OK, list = ##class(BasketGuard.Slots).List()
    for i = 1:1:$listlength(list) {
        set ns = $listget($listget(list, i), 1)
        try {
            new $namespace
            set $namespace = ns
            set st = ##class(SC.Tasks.MasterTask).%New().OnTask()
            set:$$$ISERR(st) sc = $$$ADDSC(sc, st)
        } catch ex {
            set sc = $$$ADDSC(sc, ex.AsStatus())
        }
    }
    quit sc
}

/// Run in %SYS after the copies exist: pause each namespace's own SCO master task and
/// schedule this task (in SC, every minute) in their place.
ClassMethod Install() As %Status
{
    new $namespace
    set $namespace = "%SYS", sc = $$$OK
    try {
        set list = $get(^|"SC"|BasketGuard("demoSlots"))
        quit:$listlength(list)<2
        for i = 1:1:$listlength(list) {
            set id = ##class(%SYS.Task).FindId($listget($listget(list, i), 1)_"_MasterTask")
            continue:id=""
            // The master task may be running right now and hold its row (SQLCODE -110):
            // wait a little and try again instead of failing the image build.
            for try = 1:1:30 {
                set st = ##class(%SYS.Task).Suspend(id)
                quit:$$$ISOK(st)
                hang 1
            }
            $$$ThrowOnError(st)
        }
        quit:##class(%SYS.Task).FindId(..#TaskName)'=""
        // Same every-minute schedule and user as SCO's own master task.
        set master = ##class(%SYS.Task).%OpenId(##class(%SYS.Task).FindId("SC_MasterTask"), 0, .sc)
        $$$ThrowOnError(sc)
        set t = master.%ConstructClone()
        set t.Name = ..#TaskName, t.NameSpace = "SC", t.TaskClass = $classname(), t.JobGUID = "", t.Suspended = 0
        set t.Description = "Runs SCO's master task in each BasketGuard warehouse copy in turn (live demo only)."
        $$$ThrowOnError(t.%Save())
    } catch ex {
        set sc = ex.AsStatus()
    }
    quit sc
}

}
