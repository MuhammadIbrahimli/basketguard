# Every write, field by field, and how SCO reads it back

[Back to the README](../README.md)

A decision changes only the records below, and every change goes through SCO's published Data Model API: `datamodelAPI.impl`, the code behind `/api/SC/scdata/v1`, called in-process (`CreatePurchaseOrder`, `UpdateSupplyShipment`, `DeleteSalesShipment` and so on, in `BasketGuard.DataApi`), so SCO validates every write. Issues are raised by SCO's own issue KPIs ([SCO raises the issues](../README.md#sco-raises-the-issues)), get Sam's wording through `UpdateIssue`, and are analysed, closed and completed through `scbiAPI` (`RunIssueAnalysis`, `CloseIssue`, `CompleteWorkflow`). The API calls run inside one IRIS transaction with the decision record and its change log, so a decision commits or rolls back as a whole. A test (`tests/test_sco_api_usage.py`) fails the build if any application code (`src/`, `python/`) writes an `SC_Data` table with SQL, saves an issue directly, or names an SCO class other than the published API implementations, the business-process extension points and the one exception listed below. The one SQL writer it does not scan is the installer's contest-data loader (`scripts/load_data.py`), which bulk-loads the 17 contest CSVs into an empty `SC_Data` once, the starting state every entry shares.

| Decision | SCO table | What changes |
|---|---|---|
| Chase a late truck | `SupplyShipment` | `requestedTimeOfArrival` only; the supplier's `estimatedTimeOfArrival` is left alone |
| Expedite an open order line | `PurchaseOrderLine` | `requestedDeliveryDate` |
| Buy | `PurchaseOrder` + `PurchaseOrderLine` | a new open, unsent order and its one line |
| Buy, or a faster order line, that frees a store order | `SalesShipment` + `SalesShipmentLine` | a new `Planned` dispatch, zero units shipped, `notifyCarrier` off |
| Pull or sell locally | `ProductInventory` | `status` of the chosen lots (`BG-Pulled` or `BG-LocalSale`; SCO defines this field with no predefined values, and its own `ProductInventoryCube` shows it as *Inventory Status*) |
| Move before the damp spell | `BGZoneSlot` + `BGZone` (SCO custom objects) | share of stock per zone (parts per million) and free capacity |
| Every decision that promises an outcome | `BGExpectation` (SCO custom object) | what should be true by the next shift, the parts, items or lots it covers, the check time; later the result (`kept` or `broken`) and the follow-up issue SCO raised |
| Save the crew plan (not a decision; **Remove** deletes it) | `BGWorkOrder` (SCO custom object) | one record per task: what, crew-hours, start, end and deadline in UTC, dollars protected, state `planned` |

Every changed field goes into the decision's change log with its old and new value. Open **Changed fields** under **Done today**, or read `done[].changes` from `GET /api/basketguard/decisions`:

```json
[{"table": "SC_Data.SupplyShipment", "id": "79", "field": "requestedTimeOfArrival", "old": "2026-12-10 09:00:00", "new": "2026-12-14 08:00:00"}]
```

SCO's Data API then shows the same records: `GET /api/SC/scdata/v1/purchaseorders/{uid}` for a new order, `GET /api/SC/scdata/v1/salesshipments/{uid}` for a planned dispatch (status `Planned`), and `GET /api/SC/scdata/v1/issues` for the closed issue with who decided and why. The end-to-end tests read every new record back this way. **Undo** compares each field with the logged new value first and puts back the old values and removes the records it created. If a later edit exists, undo stops and says so.

**Where BasketGuard goes past SCO's published APIs**, stated plainly:

- The workflow callback moves the issue through `SC.Core.Util.IssueUtil.WorkflowActionStatus`, the same step SCO's own workflow action runs, because the Issue API has no public call for it.
- On a busy server SCO can accept a choice (the issue shows `workflow action triggered`) and then hold its workflow callback in the production queue for many minutes. If the callback has not arrived 90 seconds after SCO accepted the choice, BasketGuard carries out that accepted choice itself, through the same code the callback runs, and **Done today** says so. A saved decision blocks any second run, so a late callback changes nothing.
- BasketGuard fills SCO's issue analysis object (root cause, impact, scenarios) inside SCO's own analysis business process, the extension point SCO gives for custom analysis, and records the chosen option on it (`actionTaken`, `resolution`) when the decision is carried out.
