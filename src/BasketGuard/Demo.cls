/// Shared demo activity and a lazy cloud-only reset. No browser identity is stored.
Class BasketGuard.Demo
{

Parameter IDLESECONDS = 1200;

/// UTC seconds on IRIS's date base, with no timezone or clock formatting ambiguity.
ClassMethod Now() As %Numeric
{
    set stamp = $ztimestamp
    quit ((+$piece(stamp, ",", 1)) * 86400) + ($piece(stamp, ",", 2) \ 1)
}

ClassMethod Enabled() As %Boolean
{
    quit +$get(^BasketGuard("demo")) = 1
}

/// Private setting: CI may use a short interval in its disposable container.
ClassMethod IdleSeconds() As %Integer
{
    set seconds = +$get(^BasketGuard("demoIdleSeconds"), ..#IDLESECONDS)
    quit $select((seconds >= 1) && (seconds <= 86400): seconds, 1: ..#IDLESECONDS)
}

ClassMethod Actor(user As %String) As %String [ Private ]
{
    if (user = "") || ($zconvert(user, "U") = "UNKNOWNUSER") quit "demo visitor"
    quit $extract(user, 1, 64)
}

/// Call only while holding ^BasketGuard("decisions"), after a real demo write.
ClassMethod Touch(kind As %String, user As %String = "")
{
    if ..Enabled() set ^BasketGuard("demoChanged") = $listbuild(..Now(), ..Actor(user), kind)
}

/// The existing reset owns the decision lock and marks the restored data fresh.
ClassMethod MarkClean()
{
    if ..Enabled() {
        kill ^BasketGuard("demoChanged")
        set ^BasketGuard("demoResetAt") = ..Now()
    }
}

ClassMethod Status() As %DynamicObject
{
    if '..Enabled() quit {"shared": false}
    set change = $get(^BasketGuard("demoChanged")), cleanAt = +$get(^BasketGuard("demoResetAt"))
    set out = {"shared": true, "idleSeconds": (..IdleSeconds()), "used": (change '= ""),
               "resetAt": ($select(cleanAt > 0: cleanAt, 1: ""))}
    if change '= "" {
        set out.lastChange = {"secondsAgo": ($select(..Now() > $listget(change, 1): ..Now() - $listget(change, 1), 1: 0)),
                              "by": ($listget(change, 2)), "kind": ($listget(change, 3))}
    }
    quit out
}

/// Called for the HTML page, not for background dashboard API polling.
ClassMethod ResetIfIdle() As %DynamicObject
{
    if '..Enabled() quit {"reset": false, "reason": "local"}
    lock +^BasketGuard("decisions"):2
    else  quit {"reset": false, "reason": "busy"}
    set result = {"reset": false, "reason": "active"}
    try {
        set change = $get(^BasketGuard("demoChanged"))
        if (change '= "") && ((..Now() - $listget(change, 1)) > ..IdleSeconds()) && '..RecentSubmission() {
            // Reset uses the same re-entrant lock and marks the workspace clean
            // only after restoration succeeds. A second visitor rechecks the flag.
            set result = ##class(BasketGuard.Decisions).Reset()
        }
    } catch ex {
        set result = {"reset": false, "reason": "reset failed"}
    }
    lock -^BasketGuard("decisions")
    quit result
}

/// Do not reset between accepting a visitor's choice and the asynchronous effect.
ClassMethod RecentSubmission() As %Boolean [ Private ]
{
    set uid = "", waiting = 0, now = ..Now()
    for {
        set uid = $order(^BasketGuard("workflowSubmit", uid))
        quit:uid=""
        set sentAt = +$listget($get(^BasketGuard("workflowSubmit", uid)), 5)
        if sentAt && ((now - sentAt) < 120) set waiting = 1 quit
    }
    quit waiting
}

}
