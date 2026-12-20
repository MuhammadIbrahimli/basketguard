# Local staged supplier despatch inbox

This is a **default-off, local administrator option** on an existing SCO installation. It is not installed as a recurring job, is not used in the demo, and has no public routes, file watcher, remote transport or outgoing acknowledgement. It revises the estimated arrival of an exact existing dispatched, unreceived shipment. It never creates a shipment or records a physical arrival.

1. Configure and enable the two existing [local SCO Production hosts](partner-intake.md#optional-process-confirmed-files-inside-local-sco-production). Use a named authenticated local administrator who can run IRIS tasks in namespace `SC` and has `%All`; use that same account throughout. For normal warehouse operation, keep this disabled unless authorized by your local operating procedure.
2. For the configured owner, run `python3 scripts/staged_despatch.py enable`, or in the authenticated named operator terminal in `SC` run:
   ```objectscript
   set r=##class(BasketGuard.PartnerProduction.Inbox).Configure(1) write !,r.%ToJSON(),!
   ```
3. In IRIS Task Manager, manually schedule **BasketGuard local staged despatch inbox** in `SC`, using the same named administrator as **Run task as this user**. Once per minute is enough. Do not configure output email or an external destination. BasketGuard does not create, change or remove the task.
4. Use the [ordinary local UBL preview](partner-intake.md) with the official local OASIS UBL 2.1 schema. Review the ETA, exact truck and manifest. If approved, send those same bytes to the staged CLI on standard input:
   ```sh
   python3 scripts/staged_despatch.py stage --schema "$UBL_SCHEMA" --confirm <reviewed-preview-fingerprint> < APPROVED.xml
   ```
   Use the same local authenticated operator as the scheduled task. If the Compose terminal is not authenticated as that account, `--terminal-command` prepares the checked command for a controlled input stream of an already authenticated named IRIS session. It refuses interactive output. The command contains approved document bytes: do not paste or store it in terminal history, tickets, shared logs or messages. Prefer the default CLI workflow. The supplied CLI performs the XSD check; the privileged terminal method itself verifies the strict native document profile and matching preview, not an independent XSD copy in IRIS.
5. The next wake revalidates the exact preview before applying. Use `python3 scripts/staged_despatch.py show <inbox-id>` (same owner), or `BasketGuard.PartnerProduction.Inbox.Read` in that owner's terminal. The result includes a durable correlation, the native receipt reference and, when applied and verified, a local Visual Trace session. Open **Interoperability → View → Messages** to check that session. The local Production reply is not a supplier response.

One notice can wait for up to five minutes; each wake handles at most one. There is a limit of 128 retained metadata receipts, after which the inbox stops accepting notices; arrange local audit retention before enabling a recurring SOP. Only the authorized queued notice is stored, in the local journaled warehouse database, until dispatch, expiry or cancellation. Manage database and journal access/retention as you would for partner data; clearing the row is not erasure from backups. XML and confirmation are not stored in Visual Trace bodies. Native receipt replay prevents duplicate writes even after an Undo.

An uncertain or interrupted dispatch is **never retried automatically**. Use the durable correlation and native receipt to verify what happened before a new review. Expired, changed or rejected notices need a new preview and explicit approval. To stop, disable the inbox as that same owner and suspend/delete your named task in IRIS. The app's disable operation revokes pending approval without changing Production configuration or native records.

See [the IRIS Task Manager documentation](https://docs.intersystems.com/irislatest/csp/docbook/DocBook.UI.Page.cls?KEY=GSA_manage_taskmgr).
