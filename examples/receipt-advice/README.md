# Draft a local UBL ReceiptAdvice in SCO (opt-in)

A local administrator explicitly queues an already recorded receipt. SCO Production then validates its physical receiving audit and the exact earlier applied DespatchAdvice, generates a UBL 2.1 ReceiptAdvice, and stores it in the local outbox. This is not triggered by receiving itself. There is no sender, partner acknowledgment, public demo button, or REST route. No lot, order, receipt or date is changed by the queue.

In the running local SCO Production `SC.Core.BP.SCDefaultProduction`, add both enabled hosts with no custom settings:

| Name | Class | Pool |
| --- | --- | --- |
| BG Local ReceiptAdvice Request | `BasketGuard.ReceiptAdvice.Service` | 0 |
| BG Local ReceiptAdvice Outbox | `BasketGuard.ReceiptAdvice.Operation` | 1 |

Use the authenticated `SC` terminal with `%All` and the separate local intake and physical receiving flags enabled. Enable the queue with `write ##class(BasketGuard.ReceiptAdvice.Queue).Configure(1).%ToJSON(),!`. It stays unavailable if either host is missing or different, disabled or pending update.

Run `Enqueue(receiptId, shipmentUID, appliedDespatchAuditKey, originalDespatchBase64)` on the same class. Pass the original despatch bytes as base64 (up to the local intake bound); no file is opened by the server. The stored audit verifies those bytes and their buyer, supplier and full manifest. The native physical receipt and dispatched lines must match. There is no upload, automatic recipient selection, carrier action, or fallback. The terminal reply gives a local draft ID and native Visual Trace session.

Read the XML and immutable metrics with `Show(receiptId, shipmentUID)`. The XML carries the original despatch ID, exact shipment, local physical receipt ID and each original line reference. Received is physically observed; rejected and short are separate quantities. Accepted stock is explicit in the local ledger and recorded as a line note. Repeating the same valid request returns the first draft; a conflicting receipt/document does not create a second draft. Disable with `Configure(0)`.

The disposable proof is synthetic. It checks the final official OASIS UBL 2.1 ReceiptAdvice schema and both Production trace events. It does not prove interoperability with a particular partner's custom profile.
