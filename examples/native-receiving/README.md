# Local native receiving (opt-in)

This is a receiving ledger for one known warehouse truck, not a carrier integration. It is off by default, local terminal only, for an already authenticated IRIS operator with **%All**. It is disabled in Developer Cloud and demo namespaces. There is no browser, REST, or outbound transport command.

## Record an observed receipt

1. Work in the local **SC** namespace. Ensure the native shortage Issue was closed by a **chase** and that the confirmed supplier response for the same native truck was already recorded using BasketGuard's separate local reply flow. A reply is not a receipt. The tool refuses a shipment configured for carrier notifications. Use current original line, SKU, and PO line IDs; the supported unit is whole native **Each**.
2. Prepare bounded JSON using the format in [receipt-format.json](receipt-format.json). Replace every placeholder with the operator-observed values. Include **every** shipment line. On each line: observed = accepted + rejected; originally dispatched = observed + short. Give separate reasons for rejected and short amounts. Enter a real lot label and exact UTC expiry only when accepting stock. Near-expiry, unknown/changed identities, duplicate lots and unsupported units are not released by this command.
3. Explicitly enable the local operation. In the authenticated IRIS terminal, paste your receipt JSON as one ObjectScript string (double each inner quote; limit 12,000 characters). This command does not read files:

   ```objectscript
   set ^BasketGuard("receivingEnabled")=1
   write ##class(BasketGuard.Receiving).ReceiveJSON("{""receiptId"":""your-receipt-id"",...}"),!
   kill ^BasketGuard("receivingEnabled")
   ```

4. Keep the returned JSON from the terminal as the reconciliation receipt. It is **not sent**. It records the authenticated operator, native truck and Issue, original native line IDs, accepted/rejected/short quantities, accepted lot identities, and the unmodified PO balances. Repeating the identical request returns the same recorded receipt; no updates or deletion are available through this tool. A different receipt for the same truck is blocked.

The actual arrival and eligible accepted lots are written through the existing validated SCO Data Model API together with one immutable local audit record. A bounded native inventory lock serializes checking and creating the lot through commit or rollback. The original shipped history and PO are not rewritten. Rejected or missing quantities do not enter stock, and no replacement is inferred. Verify counts before recording: the earlier chase Undo cannot clear an actual arrival; resolving a real receiving correction is outside this command.
