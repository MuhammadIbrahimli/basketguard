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
