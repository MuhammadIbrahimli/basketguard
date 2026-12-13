/// One row per supply shipment with its supplier and delivery status, for the Power BI report
/// (Business Intelligence bonus): Sam picks a supplier, sees its late and overdue shipments,
/// and decides whom to call. Status rules are the same as the BGSupplierDelivery cube and the
/// BG_SupplierOnTime KPI. In SQL: BasketGuard_BI.SupplierShipments.
Class BasketGuard.BI.SupplierShipments [ ClassType = view, CompileAfter = BasketGuard.Util, DdlAllowed, Not ProcedureBlock, SqlTableName = SupplierShipments, ViewQuery = {
SELECT s.ID AS ShipmentId,
       s.supplierId AS SupplierId,
       sup.name AS Supplier,
       sup.type AS SupplierType,
       sup.primaryContact AS Contact,
       sup.primaryPhone AS Phone,
       s.purchaseOrder AS PurchaseOrder,
       s.carrierId AS Carrier,
       s.status AS ShipmentState,
       s.actualShipDate AS ShippedAt,
       s.committedTimeOfArrival AS CommittedArrival,
       s.estimatedTimeOfArrival AS EstimatedArrival,
       s.actualTimeOfArrival AS ActualArrival,
       BasketGuard.ShipmentStatus(s.actualTimeOfArrival, s.committedTimeOfArrival) AS DeliveryStatus,
       BasketGuard.ShipmentDaysLate(s.actualTimeOfArrival, s.committedTimeOfArrival) AS DaysLate
FROM SC_Data.SupplyShipment s
LEFT JOIN SC_Data.Supplier sup ON sup.uid = s.supplierId
} ]
{

}
