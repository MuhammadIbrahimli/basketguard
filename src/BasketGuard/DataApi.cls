/// Every write BasketGuard makes to SCO's business records (purchase orders and lines, inbound
/// and outbound shipments and lines, product inventory, and the rows and fields SCO's data
/// loader leaves out at install time) goes through SCO's published Data Model
/// API: the code behind /api/SC/scdata/v1 (Create..., Update..., Delete... in datamodelAPI.impl),
/// called in-process, so SCO's own validation runs on every write. BasketGuard still reads with
/// SQL, and keeps its own change journal so Undo can restore exactly what it changed.
Class BasketGuard.DataApi
{

/// SC_Data table name to the entity name used by the Data Model API methods.
Parameter ENTITIES = "Location,BOM,ProductInventory,PurchaseOrder,PurchaseOrderLine,SupplyShipment,SupplyShipmentLine,SalesShipment,SalesShipmentLine,BGProblem,BGZone,BGZoneSlot,BGZoneReading,BGHumidityLimit,BGWeatherReading,BGWorkOrder,BGExpectation";

/// op is Create, Update or Delete. entity is one of ENTITIES. bodyJSON holds the record's
/// fields by their API names (the same names as the SC_Data columns); dates as ISO 8601.
/// Returns "" on success, or SCO's error message.
ClassMethod Call(op As %String, entity As %String, uid As %String = "", bodyJSON As %String = "") As %String
{
    quit:(","_..#ENTITIES_",")'[(","_entity_",") "BasketGuard does not write "_entity
    quit:",Create,Update,Delete,"'[(","_op_",") "Unknown Data API operation "_op
    // The generated REST implementation reports through %response; keep the caller's own.
    new %response
    set %response = ##class(%CSP.Response).%New()
    set err = "", io = $io, null = "/dev/null"
    // SCO's implementation writes trace lines to the current device; keep them out of our REST answer.
    open null:("W"):2
    set quiet = $test
    use:quiet null
    try {
        set method = op_entity
        if op = "Create" {
            set r = $classmethod("datamodelAPI.impl", method, {}.%FromJSON(bodyJSON))
        } elseif op = "Update" {
            set r = $classmethod("datamodelAPI.impl", method, uid, {}.%FromJSON(bodyJSON))
        } else {
            set r = $classmethod("datamodelAPI.impl", method, uid)
        }
        if '$isobject(r) {
            set text = r, r = {}
            try { set r = {}.%FromJSON(text) } catch { set r = {"Status": ($select(text = "": "", 1: "Error")), "Message": (text)} }
        }
        set code = +%response.Status
        if (code >= 400) || (r.Status = "Error") {
            set err = "SCO Data API "_method_" "_uid_": "_$select(r.Message '= "": r.Message, 1: "HTTP "_code)
        }
    } catch ex {
        set err = "SCO Data API "_op_entity_" "_uid_": "_ex.DisplayString()
    }
    if quiet { use io  close null }
    quit err
}

}
