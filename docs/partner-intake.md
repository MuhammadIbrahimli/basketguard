# Local partner despatch advice intake

BasketGuard can reconcile an actual, operator-supplied [OASIS UBL 2.1 DespatchAdvice](https://docs.oasis-open.org/ubl/os-UBL-2.1/UBL-2.1.html). This is a local administrator tool, not the public **Apply sample notice** button. The public cloud has no upload, no import endpoint, and never sends a message. The private intake is off by default. Files must come from a partner channel you already authenticate; XML schema validation does not authenticate a sender or a signature.

The supported profile has one shipment, one buyer, one supplier, an active carrier, known origins/destinations, an actual despatch date/time, an estimated delivery date/time, and 1–8 exact PO/item lines in whole **Each** units (UBL **C62**). Use warehouse-local timestamps, with no offset. An ETA revision must match the complete line set of a shipped but unreceived SCO shipment. With a new shipment ID, the notice can record an already despatched shipment only against open/partially shipped purchase lines with enough remaining quantity. No purchase date, arrival confirmation, notification or order promise is changed. The CLI rejects fields outside this profile rather than guessing.

## Try it locally with the contest data

1. Install BasketGuard with `./scripts/install.sh`. The CLI needs Python with `lxml` and access to the locally running Compose IRIS terminal. Install the Python package in your own environment, e.g. `python3 -m pip install lxml`.
2. Extract the complete `xsd/` folder from the [official OASIS archive](https://docs.oasis-open.org/ubl/os-UBL-2.1/UBL-2.1.zip). Set `UBL_SCHEMA` to the extracted `xsd/maindoc/UBL-DespatchAdvice-2.1.xsd`; keep its sibling schema folders in place. Validation does not fetch imports over the internet.
3. A signed-in local operator with IRIS `%All` (the default Docker owner) explicitly enables this in the **local** SC namespace. Replace the identifier with your actual buyer ID where appropriate. For the bundled fixtures only, set the planning date shown below.

   ```objectscript
   // In: docker compose exec sco iris session IRIS -U SC
   set ^BasketGuard("partnerIntakeEnabled")=1,^BasketGuard("partnerIntakeBuyer")="CRUNCHCO-DEMO"
   set ^BasketGuard("asOf")="2026-12-14 08:00:00"
   halt
   ```

4. Run preview. It does not edit SCO. Check the native fields, changed store orders with old and projected dates, and both missed-date counts. For a different example, use `revise-eta.xml` with **Dec 15, 08:00**.

   ```sh
   python3 scripts/partner_intake.py preview tests/fixtures/partner/new-despatch.xml --schema "$UBL_SCHEMA"
   ```

5. Confirm only the exact preview you reviewed. A changed document, different planning date or changed SCO input requires a fresh preview. The receipt records the authenticated operator, before/after fields, document hash and the independently recomputed native allocation.

   ```sh
   python3 scripts/partner_intake.py apply tests/fixtures/partner/new-despatch.xml --schema "$UBL_SCHEMA" --confirm <confirmation-from-preview>
   python3 scripts/partner_intake.py show <key-from-receipt>
   python3 scripts/partner_intake.py undo <key-from-receipt>
   ```

A repeated supplier/document ID is rejected, including after Undo. Undo restores the exact ETA for a revision or removes the newly inserted shipment and linked lines. It refuses to overwrite subsequent changes or remove a received shipment. It keeps the operator audit trail. The public/demo **Reset** deliberately does not discard local operational receipts. To disable the local intake, run `kill ^BasketGuard("partnerIntakeEnabled")` in your authenticated IRIS terminal.


## Optional: process confirmed files inside local SCO Production

The original commands above are unchanged. This extension is **off by default** and is unavailable in the public demo. It does not install, edit or remove any SCO Production items. A local SCO administrator can explicitly set it up:

1. Enable the existing local intake and set its buyer as above. In the IRIS Management Portal for namespace `SC`, open **Interoperability → Configure → Production** and select the standard running `SC.Core.BP.SCDefaultProduction`.
2. Add the adapterless business service `BasketGuard.PartnerProduction.Service` with exact name **BG Local Partner Despatch Intake** and pool size **0**.
3. Add the business operation `BasketGuard.PartnerProduction.Operation` with exact name **BG Local Partner Despatch Receiver** and pool size **1** (the class invokes it in the same IRIS job). Leave custom item settings empty, enable both and apply the configuration so it is active. Do not reuse an existing different component.
4. Enable the separate BasketGuard switch and choose `--production` on the existing CLI when applying a previously reviewed file:

   ```sh
   python3 scripts/partner_intake.py production-enable
   python3 scripts/partner_intake.py apply tests/fixtures/partner/revise-eta.xml --schema "$UBL_SCHEMA" --confirm <confirmation-from-preview> --production
   ```

The fixture is for the Dec 15 replay, not the truck in the separate supplier-call example. Preview with the normal command first. The **operator CLI** validates the official OASIS XSD without network access. Then the receiver checks the original strict supported profile, the exact preview, current SCO facts and normal native locks. It does not run an independent XSD validator inside Production. No automatic direct fallback is used. If the result says to check the receipt, use the original `show` before deciding whether to retry.

The command returns a **local** acknowledgment and Visual Trace session. In the same Portal select **Interoperability → View → Messages** and open that session. The two Production message **bodies** store only a generated correlation and local result, not the XML, confirmation or credentials. IRIS headers and logs retain their normal job/account metadata. The private intake audit keeps the authenticated IRIS account and field history; a shared account such as `_SYSTEM` does not identify an individual. The document bytes and confirmation live briefly in a process-private value backed by IRISTEMP (not guaranteed RAM-only and not journaled). It is consumed before applying and cleared on return; terminating the job clears it. Treat IRISTEMP as sensitive local data storage. The acknowledgment is **not sent to a partner**, is not a supplier reply and does not confirm a physical delivery.

```sh
python3 scripts/partner_intake.py production-disable
```

Disable before editing or stopping the local SCO Production hosts. This revokes BasketGuard routing even if those items are changed or no longer running; it does not modify the Production definition. Restoring the hosts does not re-enable routing. A local administrator can remove the two definitions manually if unused. There is no HTTP endpoint, watcher, or outbound partner connection.

## Read the history of one exact audited truck locally

From the same trusted Compose terminal, an authenticated local SCO administrator (`%All`) can read the recorded history for one exact truck and the selected audited chase Issue, not all Issues for that truck:

```sh
python3 scripts/truck_timeline.py --help
python3 scripts/truck_timeline.py SHIPMENT_ID --issue CHASE_ISSUE_ID
# Attach a separate local UBL receipt only if you have its exact audit key:
python3 scripts/truck_timeline.py SHIPMENT_ID --issue CHASE_ISSUE_ID --ubl-key UBL_RECEIPT_KEY
```

Use the shipment and Issue on the chase's own decision receipt, not a part ID or a new Issue from Undo. The tool checks the link before showing any facts, does not enumerate other history, and returns no history for missing or ambiguous records. A recorded Undo includes its replacement Issue, which must be queried separately after a new chase is recorded.

The result separates the current native despatch manifest and timestamps (even when you select a historical Issue), the requested arrival and operator-reported reply, any exact reconciled receipt with accepted/rejected/short counts, and any explicitly supplied UBL amendment for the same shipment. The UBL link means only “same shipment”, not that the UBL caused the Issue or receipt. Its native ETA fields are shown as stored; the dated audit and shipment events are UTC. A native arrival without a matching local reconciliation remains a separate fact. The view never implies that an estimate or a shipment's status alone means that goods were received.

The administrator view does not expose operator names, notes, document hashes, authorizations, XML or receipt keys in its output. It reads only; it is not available over HTTP or in the public cloud demo. No partner is contacted.
