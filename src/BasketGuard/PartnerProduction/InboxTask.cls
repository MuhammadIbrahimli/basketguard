/// The local administrator opts in and manually schedules this task as the same operator.
Class BasketGuard.PartnerProduction.InboxTask Extends %SYS.Task.Definition
{
Parameter TaskName = "BasketGuard local staged despatch inbox";

Method OnTask() As %Status
{
    do ##class(BasketGuard.PartnerProduction.Inbox).Tick()
    quit $$$OK
}
}
