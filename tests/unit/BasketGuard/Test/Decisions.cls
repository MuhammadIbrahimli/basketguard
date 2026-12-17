/// Decision workflow and draft PO defaults on the isolated contest fixture.
Class BasketGuard.Test.Decisions Extends %UnitTest.TestCase
{

Method TestPlannerRoleInstalled()
{
    set role = ##class(BasketGuard.Workflow).#ROLE
    do $$$AssertTrue(##class(EnsLib.Workflow.RoleDefinition).%ExistsId(role), "The planner role is in the Workflow engine")
    for user = "superuser", "_SYSTEM" {
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT ID FROM EnsLib_Workflow.RoleMembership WHERE RoleName = ? AND UserName = ?", role, user)
        do $$$AssertTrue(rs.%Next(), user_" is a planner")
    }
}

Method TestUndoRejectsMissingDecision()
{
    set r = ##class(BasketGuard.Decisions).Undo("BG-UNITTEST-NOT-A-DECISION", "", "_SYSTEM")
    do $$$AssertEquals(r.httpStatus, 404)
    do $$$AssertTrue(r.%IsDefined("error"))
}

Method TestSupplierWriteAndExactUndo()
{
    set cases = ##class(BasketGuard.Decisions).Cases(), selected = ""
    set rows = cases.cases.%GetIterator()
    while rows.%GetNext(, .c) {
        continue:c.kind'="shortage"
        set opts = c.options.%GetIterator()
        while opts.%GetNext(, .opt) {
            if opt.action.type="buy" set selected=opt.action, part=c.objectId quit
        }
    }
    do $$$AssertTrue($isobject(selected), "Fixture must offer a purchase for the short part")
    quit:'$isobject(selected)
    tstart
    try {
        set result = {}.%FromJSON(##class(BasketGuard.Decisions).ApplyJSON("shortage", selected.%ToJSON(), part))
        set entries = result.changes.%GetIterator(), native = 0, drafts = 0
        while entries.%GetNext(, .entry) {
            if (entry.table = "SC_Data.PurchaseOrder") || (entry.table = "SC_Data.PurchaseOrderLine") set native = native + 1
            if entry.op = "document" {
                set drafts = drafts + 1
                do $$$AssertEquals(entry.payload.status, "not sent, demo", "The purchase document is review-only")
                do $$$AssertEquals(entry.payload.purchaseOrder, result.supplierOrder, "The document points at the native order")
            }
        }
        do $$$AssertEquals(native, 2, "Order header and line are journaled")
        do $$$AssertEquals(drafts, 1, "One purchase draft is journaled")
        set uid = result.supplierOrder
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT p.orderStatus st,l.quantity q,l.productId part FROM SC_Data.PurchaseOrder p JOIN SC_Data.PurchaseOrderLine l ON l.purchaseOrderId=p.uid WHERE p.uid=?", uid)
        do $$$AssertTrue(rs.%Next(), "New row and line are queryable in native SCO")
        do $$$AssertEquals(rs.st, "Open")
        do $$$AssertEquals(rs.part, part)
        do $$$AssertEquals(+rs.q, +selected.units)
        do ##class(BasketGuard.Decisions).RestoreJSON(result.changes.%ToJSON())
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT ID FROM SC_Data.PurchaseOrder WHERE uid=?", uid)
        do $$$AssertTrue('rs.%Next(), "Undo deletes only the order created by this decision")
    } catch ex {
        trollback 1
        throw ex
    }
    trollback 1
}

}
