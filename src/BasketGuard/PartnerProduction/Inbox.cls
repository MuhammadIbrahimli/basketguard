/// Local-only inbox. The administrator manually schedules InboxTask; install never does.
Class BasketGuard.PartnerProduction.Inbox
{
Parameter TTL = 300;
Parameter MAXRECEIPTS = 128;

ClassMethod Admin() As %Boolean [ Private ]
{
    quit ($namespace="SC") && '##class(BasketGuard.Demo).Enabled() && '$get(^BasketGuard("cloudStart")) && ($username'="") && ($zconvert($username,"U")'="UNKNOWNUSER") && $listfind($listfromstring($roles),"%All") && ($tlevel=0)
}

ClassMethod Owner() As %Boolean [ Private ]
{
    quit ..Admin() && ($get(^BasketGuard("partnerInboxOwner"))=$username)
}

ClassMethod Bound() As %Boolean [ Private ]
{
    quit ..Owner() && ($get(^BasketGuard("partnerInboxEnabled"))=1) && ($get(^BasketGuard("partnerInboxBuyer"))=$get(^BasketGuard("partnerIntakeBuyer"))) && ##class(BasketGuard.PartnerProduction.Service).Ready()
}

ClassMethod Seconds() As %Numeric [ Private ]
{
    set utc=$ztimestamp
    quit ($piece(utc,",",1)*86400)+$piece(utc,",",2)
}

ClassMethod Configure(enable As %Boolean) As %DynamicObject
{
    if '..Admin() quit {"state":"refused","error":"Local SC administrator required."}
    lock +^BasketGuard("partnerInboxLock"):2
    else  quit {"state":"refused","error":"Local inbox is processing; retry after it finishes."}
    set result={"state":"refused","error":"Enable the exact local SCO Production route first."}
    try {
        set owner=$get(^BasketGuard("partnerInboxOwner")),next=$get(^BasketGuard("partnerInboxNext"))
        if (owner'="")&&(owner'=$username) {
            set result={"state":"refused","error":"Use the existing configured local operator."}
        } elseif 'enable {
            tstart
            kill ^BasketGuard("partnerInboxEnabled")
            set ^BasketGuard("partnerInboxEpoch")=+$get(^BasketGuard("partnerInboxEpoch"))+1
            tcommit
            // Do not leave a formerly approved payload queued across disable/re-enable.
            if next'="" do ..Finish(next,"cancelled","Local inbox was disabled.")
            set result={"state":"disabled"}
        } elseif ##class(BasketGuard.PartnerProduction.Service).Ready() {
            set ^BasketGuard("partnerInboxOwner")=$username,^BasketGuard("partnerInboxBuyer")=$get(^BasketGuard("partnerIntakeBuyer")),^BasketGuard("partnerInboxEnabled")=1
            set result={"state":"enabled","pendingLimit":1,"expirySeconds":(..#TTL),"receiptLimit":(..#MAXRECEIPTS)}
        }
    } catch ex {
        if $tlevel trollback 1
        set result={"state":"refused","error":"Local inbox could not be configured."}
    }
    lock -^BasketGuard("partnerInboxLock")
    quit result
}

ClassMethod Read(id As %String) As %DynamicObject
{
    if '..Admin() || ($get(^BasketGuard("partnerInboxOwner"))'=$username) || '$match(id,"^[A-Fa-f0-9{}-]{36,38}$") quit {"state":"refused","error":"Local inbox receipt unavailable."}
    set r=$get(^BasketGuard("partnerInboxReceipt",id))
    if r="" quit {"state":"refused","error":"Local inbox receipt unavailable."}
    quit {}.%FromJSON(r)
}

/// Administrator staging only: the supported CLI checks the local official UBL XSD first.
/// The native preview here validates the strict profile and binds bytes, identity, and current data.
ClassMethod Stage(payload As %String, proof As %String) As %DynamicObject
{
    if '..Bound() || ($length(payload)>16004) || '$match(proof,"^[a-f0-9]{64}$") quit {"state":"refused","error":"Enabled local inbox and exact preview approval required."}
    lock +^BasketGuard("partnerInboxLock"):2
    else  quit {"state":"refused","error":"Local inbox is busy."}
    try {
        set result=..StageLocked(payload,proof)
    } catch ex {
        if $tlevel trollback 1
        set result={"state":"refused","error":"Notice was not staged."}
    }
    lock -^BasketGuard("partnerInboxLock")
    quit result
}

ClassMethod StageLocked(payload As %String, proof As %String) As %DynamicObject [ Private ]
{
    if '..Bound() quit {"state":"refused","error":"Local inbox is disabled."}
    if $get(^BasketGuard("partnerInboxNext"))'="" quit {"state":"refused","error":"One approved notice is already awaiting this inbox."}
    if +$get(^BasketGuard("partnerInboxCount"))'<..#MAXRECEIPTS quit {"state":"refused","error":"Local inbox receipt limit reached; review and archive before continuing."}
    set p=##class(BasketGuard.PartnerIntake).Run("preview",payload)
    if (p.state'="preview") || (p.mode'="update") || (p.confirmation'=proof) quit {"state":"refused","error":"A current preview approval for an existing exact shipment is required."}
    set id=$system.Util.CreateGUID()
    set m={"id":(id),"correlation":(id),"state":"queued","nativeReceipt":(p.key),"shipment":(p.proposed.uid),"estimatedBefore":(p.before.estimatedTimeOfArrival),"estimatedAfter":(p.proposed.estimatedTimeOfArrival),"approvedBy":($username),"approvedUTC":($zdatetime($ztimestamp,3,1)),"acknowledgment":"Local inbox only; no partner delivery or physical receipt."}
    tstart
    set ^BasketGuard("partnerInboxReceipt",id)=m.%ToJSON()
    set ^BasketGuard("partnerInboxPayload")=$listbuild(payload,proof,..Seconds(),$get(^BasketGuard("partnerIntakeBuyer")),+$get(^BasketGuard("partnerInboxEpoch")))
    set ^BasketGuard("partnerInboxNext")=id
    set ^BasketGuard("partnerInboxCount")=+$get(^BasketGuard("partnerInboxCount"))+1
    tcommit
    quit m
}

/// Each scheduled wake is bounded to one staged notice. No automatic retry after dispatch.
ClassMethod Tick() As %DynamicObject
{
    if '..Owner() quit {"state":"disabled"}
    lock +^BasketGuard("partnerInboxLock"):0
    else  quit {"state":"busy"}
    try {
        set result=..TickLocked()
    } catch ex {
        if $tlevel trollback 1
        set id=$get(^BasketGuard("partnerInboxNext"))
        if id'="" do ..Finish(id,"review","An outcome could not be verified. Check the saved receipt and Visual Trace; no retry.")
        set result={"state":"review"}
    }
    kill ^||BGPartnerInboxClaim
    lock -^BasketGuard("partnerInboxLock")
    quit result
}

ClassMethod TickLocked() As %DynamicObject [ Private ]
{
    if '..Owner() quit {"state":"disabled"}
    set id=$get(^BasketGuard("partnerInboxNext"))
    if id="" quit {"state":($select(..Bound():"idle",1:"disabled"))}
    set m=..Read(id)
    if m.state'="queued" quit ..Finish(id,"review","An earlier dispatch did not finish here. Review the native receipt and Visual Trace; no retry.")
    set x=$get(^BasketGuard("partnerInboxPayload")),age=..Seconds()-$listget(x,3)
    if (age<0)||(age>..#TTL)||($listget(x,4)'=$get(^BasketGuard("partnerIntakeBuyer")))||($listget(x,5)'=+$get(^BasketGuard("partnerInboxEpoch"))) quit ..Finish(id,"expired","The local approval is no longer current.")
    if '..Bound() quit {"state":"disabled"}
    set m.state="dispatching",m.dispatchedUTC=$zdatetime($ztimestamp,3,1)
    // Commit the stable correlation and consume the payload BEFORE the native call.
    // A killed job leaves review-required evidence but can never resubmit the payload.
    tstart
    set ^BasketGuard("partnerInboxReceipt",id)=m.%ToJSON()
    kill ^BasketGuard("partnerInboxPayload")
    tcommit
    set ^||BGPartnerInboxClaim=$listbuild(id,$job,$username)
    set r=##class(BasketGuard.PartnerProduction.Service).ApplyQueued($listget(x,1),$listget(x,2),id)
    kill ^||BGPartnerInboxClaim
    if r.state="applied",r.correlation=id,r.key=m.nativeReceipt,r.session'="" {
        set audit=##class(BasketGuard.PartnerIntake).Run("show",m.nativeReceipt)
        if (audit.state="applied") && (audit.after.uid=m.shipment) && (audit.appliedBy=m.approvedBy) && (audit.after.estimatedTimeOfArrival=m.estimatedAfter) {
            quit ..Finish(id,"applied","Native receipt and same-shipment ETA verified.",r.session)
        }
    }
    if (r.state="refused")||(r.state="not-dispatched") quit ..Finish(id,"refused","The approved notice could not be applied. No retry.",r.%Get("session"))
    quit ..Finish(id,"review","Check the native receipt and Visual Trace before any further action. No retry.")
}

ClassMethod Finish(id As %String, state As %String, detail As %String, session As %String = "") As %DynamicObject [ Private ]
{
    set m=..Read(id)
    if m.state="refused" quit m
    set m.state=state,m.detail=detail,m.finishedUTC=$zdatetime($ztimestamp,3,1)
    if session'="" set m.session=session
    tstart
    set ^BasketGuard("partnerInboxReceipt",id)=m.%ToJSON()
    kill ^BasketGuard("partnerInboxPayload"),^BasketGuard("partnerInboxNext")
    tcommit
    quit m
}
}
