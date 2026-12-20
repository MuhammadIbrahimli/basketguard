# Changelog

What changed in BasketGuard, newest first. The README describes the current `main`.

## 1.6.1

- An authorized local operator can stage an approved despatch notice for a scheduled IRIS task to apply through SCO Production. The route is opt-in; it applies an estimate, not a physical receipt.
- An explicit local request can create one schema-checked ReceiptAdvice draft from the exact despatch and recorded receipt. A retry returns the existing draft. Nothing is sent.
- The local read-only truck timeline shows the selected audited Issue, operator-reported reply, native shipment and any matching receiving audit. It does not infer missing links or expose a public endpoint.
- Zone decision receipts distinguish modeled dry-zone allocation changes from physical movement, which is not confirmed. Native lot IDs, site locations and quantities remain unchanged, and Undo restores allocation.

## 1.6.0 (Dec 20)

- **A clearer opening shift.** The demo first renders a dated, labeled saved example, then replaces it with a matching live decision and warehouse plan. The requested arrival and the estimate are separate. Stalled reads time out; stale decision and Undo controls are removed until a valid response returns.
- **Two verified, saved native SCO comparisons.** Check the exact Candy Canes truck case (wait, earlier arrival or buy) and the exact expiry case (leave lots, pull expired only, or also mark eligible lots for local sale). SCO ran each set in separate snapshots. A saved comparison appears only when the current case inputs match. Its projections are not purchases, sales or shipments, and the check starts no live calculation.
- **Shift tasks and the exact truck.** The shift queue links to native records; an operator can record a call they already made. The isolated demo can replay a clearly fictional reply on the chased truck and show the native field changes. Undo restores the original request and estimate when the current record still matches the saved state.
- **Local supplier notice and receiving.** An authorized local operator can route a schema-checked UBL DespatchAdvice through explicitly configured native SCO Production and inspect its local Visual Trace. Separately, receiving a confirmed truck reconciles every line, enters only accepted units as native inventory and preserves the original shipment and PO. An identical retry adds no stock; rejected and short units create no replenishment. Old ETA and chase Undo refuse after receipt. Both local features are off by default and unavailable in the public demo. No message or acknowledgment is sent to a partner. [One tested synthetic truck chain](docs/native-truck-chain-proof.md).
- **Consistent sellable stock.** BasketGuard's pulled and local-sale lot statuses are excluded from store picks and available-stock calculations. The contest's inclusive 21-day eligibility rule is unchanged.
- **Workflow approval does not silently fall back.** A missing, pending or failed required planner task no longer allows a direct decision write. Direct close is reserved for new issues on an explicitly opted-out installation.
- **Unknown lead time is not zero.** When the product has no positive SCO lead-time default, a buy option says the ETA and deadline are unverified. Its draft date is only for planning. Purchase cost shown here is estimated from the contest data, not money paid.
- **Read-only proof.** The static replay keeps its original data and capture timestamp. Read the native Workflow/Undo evidence without a writable demo copy, and compare both packaged-input fingerprints against the live build record. Humidity figures are modeled exposure, not confirmed spoilage or savings.

### Other changes carried forward from 1.5.0

- `GET /suppliers/ontime` ranks the suppliers best first and rates each against the average of all six (every supplier misses its own promise often, so a fixed bar called them all "poor"); its definition explains `expectedSlipDays`. The dashboard shows the rank.
- The damp-air card leads with when and how many items go above their limit; its first option says it moves the items that fit in the dry zones, and the protected and at-risk dollars add up to the headline. The spoiling-stock card gives one total and what selling locally would win back.
- `GET /humidity` calls an issue's time `raisedAt` and says it is the real clock time SCO raised it, while the warehouse is replayed at `now`.
- `GET /lots/next/{item}` says why a lot is its stock row id (`lotIs`: the dataset has no lot numbers).
- The dashboard and the API docs page are readable without JavaScript: the open decisions and the route table are in the page itself, ahead of the bundled fonts. The docs page's openapi.json link works.
- Decision options longer than SCO's 512 characters lose whole sentences, never half of one; the late-truck option is shorter.
- The live demo's image build waits and retries when SCO's master task is busy (a random CI failure).
- The dashboard source is split into `dashboard/index.html` (markup), `dashboard/app.css` and four script files in `dashboard/js/`; the server puts them together into the same single page as before.
- The README leads with Sam's Monday and a table of the four contest tasks; one way to run it locally, and CI runs the README's install and test commands word for word.
- Data loads through SCO's own loader (`SC.Core.Util.DataLoader.LoadData`); the BOM rows and the fields it leaves out (coordinates, lot numbers, shipment transport mode and last position) are written through SCO's Data API, not SQL.
- `GET /lots/next/{item}` lists every shippable lot (`shippable`), not only the next one.
- `GET /decisions` says what `pending` counts and adds `readyForSam`; the damp-air card says its dollars rest on sample zone data; the humidity issue's data names the outside peak and the zone peak separately, in UTC.
- The dashboard's first screen: date and weather controls folded away, no judge path; the read-only snapshot shows the saved decisions as plain text when JavaScript is off.
- Live demo: SCO's every-minute master task now runs in the three warehouse copies one after another (task "BasketGuard warehouse copies"). When each copy ran its own at the same minute, SCO closed open issues as "no longer valid" a few minutes after they were analysed and raised empty KPI issues, so visitors often found cards still being prepared. The cloud CI test now checks that this no longer happens.
- `GET /christmas` adds `wantedBefore`: the orders whose asked date had already passed on the as-of date, so they plus the per-day counts add up to the total; the dashboard shows them as an "Earlier" column.
- A late truck's likely date says why (the supplier's usual slip, counted from the as-of day), and the Monday sheet no longer suggests buying extra from the supplier whose truck is late; it names the best other supplier, as the decision card does.
- `GET /humidity` gives each hour in warehouse time too (`warehouseTime`, with its offset); `GET /zones` adds `peakAtWarehouse` and `forecast.atWarehouse`.
- The damp-air root cause is shorter, so SCO stores it whole (it was cut at 512 characters).
- `GET /openapi.json` reports the installed IPM version; the dashboard and the API docs page say where the plain JSON is when JavaScript is off.
- The read-only snapshot is saved only after SCO has analysed every card, and includes `/suppliers/ontime`.
- SCO's "Queue Issue Analysis" item checks for new analysis requests every 5 seconds instead of 30 (a production setting set by the installer), so after a reset or a new as-of date the cards get their options about twice as fast.
- One humidity story: the chart, the damp-air issue and the zone table all name the highest outside humidity with its hour, and say that each zone peaks at its own hour (the zone that goes highest is named on the issue).
- `GET /lots/next/{item}` states its day rule (`shipRule`: a lot with exactly 21 days left ships) and gives `lastShipDate` only for lots that can still ship.
- **Print shift sheet** prints the decisions, the crew plan and what was decided on one page.
- The README is about 1,500 words; the details are in [docs/guide.md](docs/guide.md), with a short guide to adding a problem kind.
- The crew plan counts a supplier call as 1 hour, the same as the decision card.
- While SCO's issue analysis runs (about a minute after a reset), each card already shows the options BasketGuard handed to SCO, greyed out until SCO has stored them.
- `GET /lots/next/{item}` gives each lot's last ship day (`lastShipDate`), says "expires today" for a lot that expires on the as-of day, and lists the zones the item is stored in (`pickZones`, from the SCO custom objects `BGZoneSlot` and `BGZone`).
- The spoiling-stock card says its share is by value (the KPI tile counts units); a skipped self-check reports `pass: null`; the headline is a short heading plus the next step.

## 1.5.0 (Dec 19)

- **Follow-up checks**: each decision saves what it promises for the next shift (SCO custom object `BGExpectation`); when the plan date reaches that shift BasketGuard checks it, and a promise that did not hold comes back as a follow-up issue that SCO raises through the same issue KPI, with fresh options. **Done today** shows held, did not hold or pending, with a button that moves the plan date to the check.
- **Your crew today**: the recommended options fitted into the crew and the shift (`GET /shift?crew=6&hours=8`), timed by deadline and dollars per crew-hour, with what waits for the next shift and what waiting costs; **Save** writes today's tasks as SCO work orders (custom object `BGWorkOrder`), **Remove** deletes them, Reset demo clears them.
- SCO raises BasketGuard's issues itself: three issue KPIs over the SCO custom object `BGProblem`; SCO's `UpdateKpiIssues` raises and closes them.
- The zone dataset, the weather readings and the humidity limits are SCO custom objects, written through SCO's Data Model API.
- One-command install: `docker compose up -d --wait`; tests run inside the container.
- On the live demo, `/api/basketguard/sco/{entity}` shows SCO's own Data API answer without a login, and a read on a copy in use is sent to a free copy.
- The chase writes only the truck's requested arrival; each option's dollars say spent, still at risk or lost.

## Earlier on `main` since 1.4.2 (Dec 19)

- Every write to SCO's business records goes through SCO's Data Model API (`datamodelAPI.impl`), not SQL; the guard test fails on any SQL write to `SC_Data`.
- Response schemas in the API docs, checked against the live answers; an independent oracle test recomputes key answers from the CSVs.
- The shortage card says what each option really does: chasing the late truck records only CrunchCo's requested arrival on it (the supplier's expected date and the store orders stay as they are until the supplier confirms); waiting is a one-day delay, not a loss. The truck's last reported distance is shown.
- Each option's dollars say what they are (spent, still at risk, lost); no summed savings figure anywhere, the API included. The spoiling-stock card puts its total against the stock on hand.
- One headline line reconciles the open, late and blocked store orders.
- Zone humidity follows the physics: each zone's temperature and the moisture it takes in from outside (outside dew point), learned from the loggers, give its humidity for every hour ahead. The humidity issue opens when some stock will sit above its own limit in its zone; severity follows the money at stake, like the other issues.
- The weather follows the replayed day: while the as-of date is in the past, the humidity chart, issue, KPI and zone plan use Open-Meteo's data for that day (December 14 to 16 by default), so the whole sheet shows one Monday. Issue texts give warehouse time.

## Earlier on `main` after 1.4.2

- **One decision on the first screen**, with the cards in the same order: chase the Cocoa Ridge truck that was due December 8 and carries the 440 missing Candy Canes. The option says plainly that it buys nothing and needs the supplier to confirm.
- **One ship-window rule** in whole calendar days for the lot API, the KPI, the plan and the zone plan; the lot API counts from the app's as-of date.
- **Honest labels**: dollar figures marked as estimates, synthetic zone data marked as sample data, KPI targets on every tile, one rounding everywhere.
- **A decision can no longer hang** on "carrying out" when the server is busy, and **Reset demo** clears any choice that never finished.

## 1.4.2

- **Christmas Eve countdown.** For every store order that asked for delivery by December 24: the day it ships, the day it lands at the store (truck time from that store's past deliveries), and, when it lands after the day the store asked for, the reason: the date is closer than a truck can make it, a missing part, or waiting its turn for stock. Decide in SCO and the countdown changes with the plan. API: `GET /christmas`.
- **Where each number comes from.** Under every dashboard section, a link opens the exact API answer it was drawn from and names the SCO tables behind it.
- The live demo holds three separate SCO warehouses, so visitors who come at the same time each get their own; a visitor whose copy is busy is sent to a free one.
- [Every write, field by field](#every-write-field-by-field-and-how-sco-reads-it-back): each write a decision makes, the change log it keeps, and the SCO Data API calls that show the result.

## 1.4.0

- Buy and Expedite also plan the store dispatch the new stock frees up, as a Planned SCO sales shipment with nothing shipped yet.
- Buy saves an unsent 850-style purchase draft and a planned dispatch saves an unsent 856-style draft, both downloadable under **Done today**.
- Undo removes the planned records and cancels the drafts, along with the original change.
- The shared live demo reserves a warehouse for one visitor for 20 minutes.
- The README opens with **Try it in 60 seconds** for judges.

## 1.3.0

- Choose a priced option on the dashboard or in the SCO Workflow Inbox.
- See the planner, the reason and the exact fields that changed.
- Undo a recent decision and get a new SCO issue linked to the original.
- Update an inbound arrival or create an unsent purchase order for the missing part.
- Reset the demo to restore its original data, including supplier orders.
- Check zone forecast errors and limit warnings on the last 48 hours of synthetic logger readings.
