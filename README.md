# BasketGuard

[![Clean install and tests](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml/badge.svg)](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml) A clean install and all tests run on every push.

**TL;DR:** BasketGuard turns InterSystems Supply Chain Orchestrator into Sam's Monday-morning shipping sheet. Each problem becomes a real SCO issue, SCO's issue analysis prices the options, and Sam's choice is carried out field by field with **Undo**. The first decision on Monday, December 14: 23 store orders wait for 50 more Candy Canes, and a Cocoa Ridge Chocolatiers truck with 440 of them was due on December 8 and has not arrived. Sam chases that truck.

[![One decision in five steps: open the live demo with no login, SCO prices the options, decide in SCO and 23 blocked store orders are back on track, every write field by field, Undo](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/one-decision.png)](https://basketguard.developer.iris-cloud.app/api/basketguard/)

**Try it in 60 seconds** on the [live demo](https://basketguard.developer.iris-cloud.app/) (no login, every button works):

1. Under **Do this first**, on the **Candy Canes (12 ct) short** card, keep **Chase Cocoa Ridge Chocolatiers' late truck**, write why, and press **Decide and close the issue**.
2. Under **Done today**, open **Changed fields** to see what SCO recorded. Press **Undo**: the date goes back and SCO opens a linked issue again.
3. Press **Check everything** to see every check pass, then **Reset demo**.

[Demo video](https://youtu.be/S-8VVTNGVic) · [Read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) · [Install with one command](#run-it-locally) · [Where to look, by what judges check](#where-to-look-by-what-judges-check)

Dollar figures are estimates from the contest data, not measured savings; each option says what it assumes. The zone humidity readings are a synthetic sample dataset made for this demo; the outside forecast is live.

## Run it locally

**Needs Supply Chain Orchestrator, not plain IRIS.** BasketGuard reads SCO's own tables (`SC_Data`), adds SCO Business KPIs and opens SCO issues, so it does not run on a plain InterSystems IRIS instance. The supported way to try it is the one-command Docker install below: `scripts/install.sh` pulls the free SCO Community image (`supplychainorchestrator-community:2026.1-1.7.3`) and sets everything up. To see it working, open the dashboard at http://localhost:42773/api/basketguard/ and run `tests/test_api.py`. IPM install also needs an SCO instance, see [Install with IPM](#install-with-ipm).

**Run it** (about 3 minutes on the first run, plus the image download). You need Docker Desktop or Docker with Compose, Git, and Python 3; Node.js only for the two optional browser-free UI tests.

macOS / Linux:

```bash
git clone https://github.com/MuhammadIbrahimli/basketguard && cd basketguard
./scripts/install.sh
python3 tests/test_api.py
```

Windows (PowerShell, with [Git for Windows](https://git-scm.com/download/win), which brings Git Bash):

```powershell
git clone https://github.com/MuhammadIbrahimli/basketguard; cd basketguard
& "$env:ProgramFiles\Git\bin\bash.exe" scripts/install.sh
python tests\test_api.py
```

On Windows use `python`, not `python3`: there `python3` is usually a Microsoft Store shortcut that only prints "Python". Plain `bash` in PowerShell starts WSL, not Git Bash, so call Git Bash by its path as above.

Then open http://localhost:42773/api/basketguard/ (dashboard, login `superuser` / `SYS`) and http://localhost:42773/api/basketguard/docs (interactive API docs). The web port is 42773, below the port range that Windows reserves for Hyper-V and WSL.

**Planning boundary.** The contest SCO image has requested and committed store ship dates, not a separate planned ship date. BasketGuard does not overwrite a customer's request or promise. The contest dataset has no local-sales customer/destination, so lots marked for local sales are not turned into a native shipment with invented data. Draft JSON is for review, not a standards-validated X12 envelope; nothing is sent.

**Articles** on the InterSystems Developer Community: [Sam's Monday in Supply Chain Orchestrator: KPIs, an issue from the weather, and a plan you can act on](https://community.intersystems.com/node/591573) ([Spanish translation](https://es.community.intersystems.com/post/el-lunes-de-sam-en-supply-chain-orchestrator-kpi-una-incidencia-por-el-tiempo-y-un-plan-para)) and [From a to-do list to a closed issue: letting Sam decide inside Supply Chain Orchestrator](https://community.intersystems.com/post/do-list-closed-issue-letting-sam-decide-inside-supply-chain-orchestrator).

## Where to look, by what judges check

| What you are judging | Where to see it | How long |
|---|---|---|
| **Uses SCO itself, not a copy of its data** | Live demo, **Do this first**: each card is a real SCO issue waiting in SCO workflow. Decide, then open **Changed fields** to see the native SCO records it wrote; **Undo** restores them and SCO reopens a linked issue. Field-by-field list: [Every write](#every-write-field-by-field-and-how-sco-reads-it-back) | 1 min |
| **Supplier documents in, native SCO records out** | Live demo, **Preview a new supplier despatch**: preview the UBL 2.1 sample, record it, Undo. Then **Paste your own UBL despatch** and edit the quantity or dates: the same strict checks run on your document | 2 min |
| **Analytics and KPIs** | The five tiles under **Do this first** are SCO Business KPIs (names under each tile); four SCO analytics cubes back them; [Power BI report](https://github.com/MuhammadIbrahimli/basketguard/tree/main/bi) | 1 min |
| **Real problem, real decision** | The first line of the dashboard: one decision in Sam's words, then three priced options per problem; the humidity forecast is turned into a zone-by-zone move plan using our synthetic sample [logger dataset](https://github.com/MuhammadIbrahimli/basketguard/blob/main/data/own/README.md) | 30 s |
| **Easy to install and verify** | [One command](#run-it-locally) with Docker, then `tests/test_api.py`; the badge above runs the same clean install on every push. On the live demo, **Check everything** runs the checks on the server | 3 min |
| **Developer experience** | [Interactive API docs](https://basketguard.developer.iris-cloud.app/api/basketguard/docs) generated from the code (Community idea DPI-I-767), `zpm "install basketguard"`, embedded Python inside IRIS | 1 min |
| **Safe to try** | Three separate SCO warehouses on the live demo, **Undo** on every write, **Reset demo**, and a [read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) when all three are busy | — |

![Judge path at the top of the live dashboard](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/judge-path.png)

![A pasted UBL despatch with 40 units, recorded in SCO and ready to undo](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/own-despatch.png)

## Since 1.4.2 (on `main` and the live demo; the IPM package is still 1.4.2)

- **One decision on the first screen**, with the cards in the same order: chase the Cocoa Ridge truck that was due December 8 and carries the 440 missing Candy Canes. The option says plainly that it buys nothing and needs the supplier to confirm.
- **One ship-window rule** in whole calendar days for the lot API, the KPI, the plan and the zone plan; the lot API counts from the app's as-of date.
- **Honest labels**: dollar figures marked as estimates, synthetic zone data marked as sample data, KPI targets on every tile, one rounding everywhere.
- **A decision can no longer hang** on "carrying out" when the server is busy, and **Reset demo** clears any choice that never finished.

## What's new in 1.4.2

- **Christmas Eve countdown.** For every store order that asked for delivery by December 24: the day it ships, the day it lands at the store (truck time from that store's past deliveries), and, when it lands after the day the store asked for, the reason: the date is closer than a truck can make it, a missing part, or waiting its turn for stock. Decide in SCO and the countdown changes with the plan. API: `GET /christmas`.
- **Where each number comes from.** Under every dashboard section, a link opens the exact API answer it was drawn from and names the SCO tables behind it.
- The live demo holds three separate SCO warehouses, so visitors who come at the same time each get their own; a visitor whose copy is busy is sent to a free one.
- [Every write, field by field](#every-write-field-by-field-and-how-sco-reads-it-back): each write a decision makes, the change log it keeps, and the SCO Data API calls that show the result.

### Added in 1.4.0

- Buy and Expedite also plan the store dispatch the new stock frees up, as a Planned SCO sales shipment with nothing shipped yet.
- Buy saves an unsent 850-style purchase draft and a planned dispatch saves an unsent 856-style draft, both downloadable under **Done today**.
- Undo removes the planned records and cancels the drafts, along with the original change.
- The shared live demo reserves a warehouse for one visitor for 20 minutes.
- The README opens with **Try it in 60 seconds** for judges.

### Added in 1.3.0

- Choose a priced option on the dashboard or in the SCO Workflow Inbox.
- See the planner, the reason and the exact fields that changed.
- Undo a recent decision and get a new SCO issue linked to the original.
- Update an inbound arrival or create an unsent purchase order for the missing part.
- Reset the demo to restore its original data, including supplier orders.
- Check zone forecast errors and limit warnings on the last 48 hours of synthetic logger readings.

## What Sam sees on Monday morning

[![The BasketGuard dashboard: the day in one sentence and the "Do this first" block](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/dashboard.png)](https://basketguard.developer.iris-cloud.app/api/basketguard/)

As of Monday, December 14, 2026 (the contest snapshot), the dashboard opens with:

1. **One decision**, in large type: *23 store orders wait for 50 more Candy Canes (12 ct). Chase Cocoa Ridge Chocolatiers' truck that was due Tue, Dec 8: its 440 units cover them. 2 more problems below.* Under it, the totals: 304 store orders ($26,895) due in the next 14 days, 23 of them ($1,995) at risk.
2. **Do this first: decide in SCO**, the largest block on the page. The page shows no summed "savings" figure (the API keeps `costOfDoingNothing` and `recommendedSaves`, labelled as estimates in `estimateNote`): each option shows its cost or loss (money spent, plus stock or orders still lost after it), and the option for lots near expiry says it assumes a local sale brings back about 50% of cost. Then one card per open SCO issue, in the same order as the headline: short parts first (those store orders are already past their due day and the fix is quick), then damp air (it peaks within 48 hours), then spoiling lots (they expire over days). On each SCO issue, severity follows the money at stake (1 for $10,000 or more) and urgency follows the clock (1 when the harm is already happening or within 48 hours); the cards follow the clock rather than the money, so the small but overdue shortage comes before the large expiry write-off. The sheet replays Monday, December 14; only the humidity parts use today's live forecast, and their cards and tile say so. each with its options and a button that carries the choice out and closes the issue. For the short part: *chase the supplier's truck that is already late* (it moves the expected date in SCO and buys nothing), or *buy the missing units from the supplier with the best on-time record*, or *wait for the regular deliveries*. For the damp spell (the units and dollars follow the live forecast): *move the stock above its limit to Mezzanine C*, *move only the worst items*, or *leave the stock where it is*. For the lots that can no longer ship: *pull the expired lots and sell the rest locally*, *pull only the expired lots*, or *leave them in the racks*. **Done today** lists what was decided, by whom and why. Under it, the store orders already past their ship date, with the store that has the most value waiting.
3. **Five SCO Business KPIs** in one ruled row: supplier on-time %, % of stock that can no longer ship, late store orders, value of those orders, and peak humidity over the next 48 hours.
4. **Baskets at risk.** Each short part, the orders and dollars it blocks, and the next delivery. Delivery dates are *likely* dates: the supplier's promise plus that supplier's average delay so far. Under it, **What if more arrive?**: pick the part, how many units and the day they land, and see which store orders can then ship and which still wait. With the 50 Candy Canes the plan says are short arriving today, all 23 waiting orders ($1,995) can ship; with 20, ten of them can.
5. **Humidity** for the next 72 hours with the alert line. The SCO issue the feed opened is shown under the chart.
6. **Supplier scorecard** with on-time bars and shipments in transit past their promised date.
7. **Next lot to pick.** Choose an item and get the lot to pack first, plus the lots that were skipped and why.
8. **Move before the damp spell.** Each storage zone's expected indoor peak for the coming forecast, and the stock that will sit above its humidity limit, with where to move it: *Caramel Popcorn Tin: 2,040 units from Dock A to Mezzanine C, caramel turns sticky above 60%* (the zone peaks follow the live forecast). Only stock that can still ship is moved (the same 21-day rule as the lot API), and moves stay within each zone's free capacity.
9. The **lots that cannot ship** because they are expired or expire within 21 days.
10. **Revenue by basket**, shipped and still open.

An **As of** date at the top lets Sam replay any day. Changing it rebuilds the cubes, so the KPIs and the plan always agree.

The page is laid out like a printed shipping sheet: paper, ink, one green for what is fine and brick red only for real problems, so the eye goes to the first step. The fonts (Source Serif 4 and IBM Plex, [SIL Open Font License](https://github.com/MuhammadIbrahimli/basketguard/blob/main/dashboard/fonts/README.md)) come with the app and are put into the page as it is served, so it looks the same offline and in the online demo.

## How each task maps to SCO

| Task | What BasketGuard adds | SCO / IRIS features used |
|---|---|---|
| 1. Supplier performance KPI | Cube `BGSupplierDelivery` over `SC_Data.SupplyShipment` (on time = arrived on or before the committed day). KPI **BG_SupplierOnTime** (percentage, breaks down by `supplier`). `GET /api/basketguard/suppliers/ontime` adds average days late, shipments in transit past their promise, and open POs per supplier. | Analytics cube, Business KPI (`/api/SC/scbi/v1/kpi`) |
| 2. Next-expiring lot API | `GET /api/basketguard/lots/next/{item}?location=&asOf=&windowDays=21` returns the in-stock lot that expires next. It skips expired lots and lots expiring within the ship window, and lists each skipped lot with its reason. It returns 404 when there is no stock. Days are whole calendar days counted from the app's as-of date, the same Monday, December 14 the dashboard uses (`asOf` changes it): a lot that expires that day or earlier is expired, and a lot with fewer than 21 days left cannot ship. | SCO inventory data (`SC_Data.ProductInventory`), IRIS REST (`%CSP.REST`) |
| 3. Humidity alerts | Business service **BasketGuard.Weather** is added to SCO's production and runs every hour. It pulls the Open-Meteo hourly forecast for the warehouse's coordinates, stores readings in `BasketGuard_Data.HumidityReading` and feeds cube `BGHumidity`. When the 48-hour peak reaches the threshold (80%), it opens one SCO **Issue** (category *Humidity*, severity by peak level, urgency by hours to peak) with the soft-goods stock at risk. It never opens duplicates. KPI **BG_WarehouseHumidity** has watch and warning thresholds. | Data Integration (interoperability production), Business KPI, Issue Management (`SC_Data.Issue`, visible in `/api/SC/scdata/v1/issues`) |
| Decisions and undo | The BPL saves priced scenarios, then sends a task to **BasketGuard Planner**. A dashboard answer uses `completeissueworkflow`; the native Inbox also feeds the same decision process. The card identifies the direct SCO fallback when workflow is unavailable. Undo restores the saved fields and reruns analysis on a replacement issue linked to the original. | Issue Management, Workflow Inbox, Interoperability BPL |
| Planned store dispatch and drafts | When an earlier receipt makes a store order ready today, BasketGuard creates a `Planned` SCO sales shipment linked to the store order lines, with zero actual shipped units and no carrier notification. Buy saves an 850-style JSON purchase draft; a planned dispatch saves an 856-style JSON draft. Download them from the **Documents** line under **Done today**; **Changed fields** groups the records by type. Undo removes the planned records and cancels the downloads. | Native SalesShipment and SalesShipmentLine; IRIS decision journal |
| Shortage decisions | Expedite updates the existing inbound planning date. Buy creates an open purchase order and one line for the part. Nothing is sent to any supplier. Changed fields are visible in the decision. | Native SCO purchase orders and inbound shipments, Embedded Python |
| 4. Warehouse dashboard | Cubes `BGLotFreshness` and `BGOrderService`. KPIs **BG_UnshippableStock**, **BG_LateStoreOrders** (by store) and **BG_LateOrderValue**. `GET /api/basketguard/monday` returns the plan. The dashboard page is served by the same REST app. | Analytics cubes, Business KPIs, dashboard |

The five KPIs are ordinary SCO Business KPIs, so they also appear in SCO's own KPI list and can be used by SCO's issue and workflow tools.

## Every write, field by field, and how SCO reads it back

A decision changes only the fields below, in SCO's own `SC_Data` tables, inside one IRIS transaction with the decision record. These are the tables behind SCO's Data API (`/api/SC/scdata/v1`), so SCO's own API and UI see the change at once. BasketGuard writes them from Embedded Python, not by REST calls to itself. SCO issues are the exception: BasketGuard creates and changes them only through SCO's own Issue API (`datamodelAPI` `CreateIssue` and `UpdateIssue`, the code behind `/api/SC/scdata/v1/issues`), and runs, closes and completes them through `scbiAPI` (`RunIssueAnalysis`, `CloseIssue`, `CompleteWorkflow`), so SCO validates every issue write. A test (`tests/test_sco_api_usage.py`) fails the build if code saves an issue directly or names an internal SCO class.

| Decision | SCO table | What changes |
|---|---|---|
| Expedite | `SupplyShipment` or `PurchaseOrderLine` | `estimatedTimeOfArrival` or `requestedDeliveryDate` of the open inbound line |
| Buy | `PurchaseOrder` + `PurchaseOrderLine` | a new open, unsent order and its one line |
| Expedite or Buy that frees a store order | `SalesShipment` + `SalesShipmentLine` | a new `Planned` dispatch, zero units shipped, `notifyCarrier` off |
| Pull or sell locally | `ProductInventory` | `status` of the chosen lots |
| Move before the damp spell | BasketGuard zone tables | share of stock per zone and free capacity |

Every changed field goes into the decision's change log with its old and new value. Open **Changed fields** under **Done today**, or read `done[].changes` from `GET /api/basketguard/decisions`:

```json
[{"table": "SC_Data.PurchaseOrderLine", "id": "342", "field": "requestedDeliveryDate", "old": "", "new": "2026-12-14 08:00:00"},
 {"table": "SC_Data.SalesShipment", "id": "4205", "field": "status", "old": null, "new": "Planned"},
 {"table": "SC_Data.SalesShipment", "id": "4205", "field": "notifyCarrier", "old": null, "new": 0}]
```

SCO's Data API then shows the same records: `GET /api/SC/scdata/v1/purchaseorders/{uid}` for a new order, `GET /api/SC/scdata/v1/salesshipments/{uid}` for a planned dispatch (status `Planned`), and `GET /api/SC/scdata/v1/issues` for the closed issue with who decided and why. The end-to-end tests read every new record back this way. **Undo** compares each field with the logged new value first and puts back the old values and removes the records it created. If a later edit exists, undo stops and says so.

**Where BasketGuard goes past SCO's published APIs**, stated plainly:

- Business records (the table above) are written with SQL in one IRIS transaction, not through the Data API's create and update calls, so that a decision and its change log commit or roll back together and **Undo** can restore exact old values. SCO's Data API and UI read them back.
- The workflow callback moves the issue through `SC.Core.Util.IssueUtil.WorkflowActionStatus`, the same step SCO's own workflow action runs, because the Issue API has no public call for it.
- On a busy server SCO can accept a choice (the issue shows `workflow action triggered`) and then hold its workflow callback in the production queue for many minutes. If the callback has not arrived 90 seconds after SCO accepted the choice, BasketGuard carries out that accepted choice itself, through the same code the callback runs, and **Done today** says so. A saved decision blocks any second run, so a late callback changes nothing.
- BasketGuard fills SCO's issue analysis object (root cause, impact, scenarios) inside SCO's own analysis business process, the extension point SCO gives for custom analysis.

## Zone-by-zone humidity plan (our own synthetic sample dataset)

The contest data has one humidity number for the whole warehouse, but the dock bays get damp long before a dehumidified mezzanine does. BasketGuard ships its own dataset in [`data/own/`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/data/own/README.md): four storage zones, where each part is slotted, the humidity limit of each product family, and two weeks of hourly indoor readings from a logger in each zone next to a rooftop logger outside (1,344 rows, synthetic, made by `scripts/make_zone_dataset.py` from a fixed seed).

`BasketGuard.Zones` (Embedded Python) fits a least-squares line per zone, *indoor = base + gain × outdoor*, so it learns that Dock A follows 73% of every change outside air while Mezzanine C follows 20% (R² 0.76–0.92). It applies each line to the forecast peak, joins SCO's `ProductInventory` and `Product` tables, and lists the stock that can still ship and will sit above its limit, with a move to the driest zone that has room. Expired and soon-expiring lots are left out, because the plan already sends them to local sales or donation. The humidity Issue in SCO carries the move as `zonePlan`, and `GET /zones?outdoorPeak=95` answers "what if it gets worse".

The accuracy check fits each zone using only readings before its final 48 hours, then scores those held-out readings. It reports average and worst errors in RH percentage points and hits, misses, false alarms and correctly below-limit readings. BasketGuard flags lower confidence when average error reaches 5 points, the worst miss reaches 10 points, or a move's dry destination is too close to the limit. These synthetic loggers test the method, not a real site or a confidence interval.

## Interactive API docs (Community Idea DPI-I-767)

BasketGuard implements the Community Opportunity idea [DPI-I-767, "Automatically Expose Interactive API Documentation"](https://ideas.intersystems.com/ideas/DPI-I-767). `GET /api/basketguard/openapi.json` builds an OpenAPI 3.0.3 document at request time from the compiled REST class: routes and path parameters from its `UrlMap`, summaries, query parameters and example bodies from each method's doc comment, and nested `Map` entries followed. `GET /api/basketguard/docs` is a self-contained explorer (no CDN) where Sam's IT team can read every endpoint and press **Try it**.

How it helps Sam: the store systems and the handheld scanners that ask "which lot do I pick next?" or "what must leave the dock before the damp spell?" are built by people who never open the class code. With the docs served by the app itself, they see each call, its parameters and a live answer, so a new integration or a scanner fix takes minutes, and the docs can't drift from the code because they are generated from it on every request.

It is not tied to BasketGuard: `openapi.json?class=scbiAPI.disp` documents SCO's own KPI API (8 paths) and `?class=datamodelAPI.disp` the SCO Data API (81 paths), each pointed at its own web application, and `docs?class=…` opens them in the explorer. The specs pass `openapi-spec-validator`.

## Power BI report

Open [Who to call on Monday](https://github.com/MuhammadIbrahimli/basketguard/tree/main/bi) in Power BI Desktop and refresh from the running BasketGuard API. Pick a supplier to see delivery performance and the shipments that need follow-up, starting with the longest delays.

## Partner despatch advice intake (local operator)

[Preview, confirm, inspect and undo a real UBL 2.1 DespatchAdvice](docs/partner-intake.md) using the authenticated local operator CLI. It can revise a native SCO inbound ETA or record a despatched shipment against a matching PO; the comparison names the affected store orders. The live demo runs the same checks on a document you paste (see below).

## Live demo on InterSystems Developer Cloud

[Open the live cloud demo](https://basketguard.developer.iris-cloud.app/api/basketguard/) (no login) runs the current `main` branch; every push redeploys it. It holds **three separate SCO warehouses**, so visitors who come at the same time each get their own. Each copy is a whole SCO namespace with its own database, production, Workflow Inbox and scheduled tasks, made from the installed SC database while IRIS is stopped during the image build ([`BasketGuard.Slots`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Slots.cls)). Your first change makes your copy yours for 20 minutes; reading the page never reserves one. After **Reset demo** the copy stays with that browser until its 20 minutes end, so the banner then says the copy is fresh. If someone else is using the copy you open, the page sends you to a free one; only when all three are in use do you see when one frees up, with the [read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) meanwhile. The next page load after a reservation ends resets that copy before sharing it again. **Start fresh** resets it early without giving up your time. Local installs do not reserve or auto-reset the warehouse.

The [`Dockerfile`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/Dockerfile) in the repo root builds one container from the SCO Community image with everything installed ([`cloud/build.sh`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/cloud/build.sh)); the SCO image's own web server answers on port 52773, so no web gateway is needed. In that image the dashboard opens without a login, so judges can decide, check and reset. Only the BasketGuard app is open: SCO's own APIs and the Management Portal keep their login with a new admin password (set it with the `BG_ADMIN_PASSWORD` variable; otherwise it is random). IRIS init method for Developer Cloud: `SC:##class(BasketGuard.Installer).CloudStart()` (fetches today's forecast and opens the issues).

To try the same image locally: `docker build -t basketguard-cloud . && docker run -p 52773:52773 basketguard-cloud`, then open http://localhost:52773/.

**Preview a new supplier despatch.** In the same panel, preview 60 Candy Canes on the Dec 14 plan without editing SCO. Review the affected store orders, then click **Record despatch in SCO** to create the matching native inbound shipment and PO line link, or **Undo despatch** to remove them. To try your own document, open **Paste your own UBL despatch**, load the sample to edit (or paste a UBL 2.1 DespatchAdvice up to 12,000 bytes), preview it and record it. It goes through the same strict profile and SCO checks: buyer, supplier, carrier, places, open PO lines and units left to ship. The API is `POST /demo/partner-despatch/preview` and `/apply/{proof}` with `{"xml": "..."}`. Modeled orders are not actual shipments.

**Try a supplier delay notice.** In the dashboard, **Apply sample notice** switches to the Dec 15 planning scenario and replays a bundled UBL 2.1 DespatchAdvice. It changes only the matched inbound shipment's estimated arrival, checks which store orders need more time to pack, and distinguishes that from missing a ship date. **Undo sample notice** restores the previous SCO estimate. Nothing is sent, and there is no upload.

[Static snapshot (read-only)](https://muhammadibrahimli.github.io/basketguard/) is the dashboard running on a read-only snapshot of a real install: `scripts/build_static_demo.py` calls every GET endpoint the dashboard uses (30 answers, including the decisions, the checks and the lot finder for all 16 items) and saves them in `docs/`. Nothing is edited by hand. The buttons that change data (date, weather, decisions, reset) need the live demo or an installed copy.

## Install in detail

You need Docker with Compose, Git (Git Bash on Windows) and Python 3. Node.js is needed only for the two optional UI tests. The script uses the same images as the contest setup:
`intersystems/supplychainorchestrator-community:2026.1-1.7.3` and `intersystems/webgateway:2026.1`.

```bash
git clone https://github.com/MuhammadIbrahimli/basketguard && cd basketguard
./scripts/install.sh
./scripts/unit_tests.sh        # %UnitTest classes in tests/unit, run inside IRIS
python3 tests/test_api.py      # 288 end-to-end checks, standard library only (Windows: python)
python3 tests/test_oracle.py   # independent oracle: recomputes supplier on-time, next lots and unshippable lots from the CSVs and compares with the API
node tests/dashboard_smoke.js  # optional: runs the dashboard script against the live API
node tests/docs_smoke.js       # optional: the API explorer lists every route and "Try it" works
```

The API tests use the bundled sample forecast to check the humidity issue flow, then fetch the live forecast again, so the dashboard shows today's weather after they run.

`install.sh` starts the containers, waits for IRIS, and compiles the classes in `src/`. It then loads the 17 contest CSVs into `SC_Data` (row counts are checked against the files) and our zone dataset into `BasketGuard_Data`, builds the cubes, creates the `/api/basketguard` web app, adds the weather service to the running production, and creates the KPIs. Re-running it is safe.

Ports: 42773 (web) and 1972 (IRIS). Data is kept in `./.iris-data`.

**Ports already in use.** Another IRIS may hold 1972, or another app 42773. Both can be changed (in Git Bash on Windows):

```bash
export BASKETGUARD_PORT=43773 BASKETGUARD_IRIS_PORT=11972
./scripts/install.sh
python3 tests/test_api.py
node tests/dashboard_smoke.js http://localhost:43773/api/basketguard
node tests/docs_smoke.js http://localhost:43773/api/basketguard
```

### Install with IPM

BasketGuard is also an IPM package ([`module.xml`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/module.xml)), published in the public IPM registry as [`basketguard`](https://pm.community.intersystems.com/packages/basketguard). It needs an SCO instance and installs into its namespace `SC`. On plain IRIS it cannot work, because SCO's tables and KPI API are missing there; use the Docker install above instead.

The SCO image has no IPM yet. Load the installer from [pm.community.intersystems.com](https://pm.community.intersystems.com/packages/zpm/latest/installer) in `%SYS`, then run `zpm "enable -map -globally"` so IPM works in `SC`. The new namespace has no registry configured, so add the public one first, then install:

```objectscript
zn "SC"
zpm "repo -reset-defaults"
zpm "install basketguard"
```

You can also install from a clone with `zpm "load /path/to/basketguard"`, which runs the same package definition.

On a brand-new SCO container the `SuperUser` account must change its password at first login, so REST calls answer 401 until you sign in to the Management Portal once, or run this in `%SYS` (the same line `install.sh` uses):

```objectscript
do ##class(Security.Users).Get("SuperUser",.p) set p("ChangePassword")=0,p("PasswordNeverExpires")=1 do ##class(Security.Users).Modify("SuperUser",.p)
```

The package compiles the classes, copies the data, KPI and dashboard files to `<mgr>/basketguard/`, and runs the same `BasketGuard.Installer.Setup` as `install.sh`.

To check that it worked:

1. `zpm "list"` shows `basketguard` (the version in `module.xml`, 1.4.2 at the time of writing), and the install log ends with `[SC|basketguard] Activate SUCCESS` after five `KPI BG_...: ok` lines.
2. `curl -u superuser:SYS http://localhost:52773/api/basketguard/health` (your SCO's own web port, 52773 in the contest image) answers 200 with `"status":"ok"`.
3. `curl -u superuser:SYS http://localhost:52773/api/SC/scbi/v1/kpi/values/BG_SupplierOnTime` returns a value (60% on the contest data).
4. http://localhost:52773/api/basketguard/ opens the dashboard.
5. `zpm "basketguard test -only"` runs the `%UnitTest` classes in `tests/unit` (the freshness window, lot choice, the zone plan and the priced decisions) and ends with `Methods: 19 total, 19 passed, 0 failed` and `Test SUCCESS`.

We tested this on a fresh `supplychainorchestrator-community:2026.1-1.7.3` container with IPM 0.10.11: `zpm "install basketguard"` from the public registry, and `zpm "load"` of version 1.2.0 from this repository with no extra settings, then `zpm "basketguard test -only"` (all passed). Then we ran the test scripts above against it (`BASKETGUARD_PORT=52773`).

## API

All routes are under `/api/basketguard`. A local install uses IRIS password authentication; the public cloud demo needs no login. An invalid date or parameter is answered with 400 and an `error` message, and nothing is changed.

| Route | Returns |
|---|---|
| `GET /` | the dashboard |
| `GET /monday` | the plan: headline numbers, actions, shortages, orders at risk, late orders by store, expiring lots, suppliers |
| `GET /christmas` | Christmas Eve countdown: each open store order asked for by Dec 24, when it ships, when it lands at the store, and why it is late against the asked date |
| `GET /lots/next/{item}` | next lot to pick, with the skipped lots |
| `GET /suppliers/ontime` | supplier scorecard |
| `GET /humidity` · `POST /humidity/poll` | readings and open issues · fetch now (`?source=file` uses the sample) |
| `GET /kpi/{name}` | value of a `BG_` KPI from SCO (`?expandDimension=`) |
| `GET /revenue` · `GET /items` | revenue by basket · items for the lot finder |
| `GET /zones` | zone-by-zone humidity plan and moves (`?outdoorPeak=` for what-if) |
| `GET /zones/accuracy` | held-out logger errors and above/below-limit checks per zone |
| `GET /shortages/whatif` | what if more of a short part arrives: which store orders can ship, and when (`?part=PART001&units=50&arrives=2026-12-16`) |
| `GET /demo/state` | read-only shared-demo idle window and last visitor change |
| `GET /decisions` | open SCO issues, priced options, workflow status, and decisions made in the last 24 hours |
| `POST /decisions/{issue}` | select an SCO option (`{"option":1,"why":"..."}`); an asynchronous workflow submission returns 202 |
| `POST /decisions/{issue}/undo` | restore saved values, record who undid the decision, and open a linked SCO issue; optional `{"why":"..."}` |
| `GET /decisions/{uid}/documents/{docId}` | Download an active, unsent 850- or 856-style JSON draft; returns 404 after Undo or Reset. |
| `GET /selftest` | the checks behind "Check everything", with pass or fail |
| `POST /demo/reset` | put stock, zones, decisions and the date back as installed |
| `GET /asof` · `PUT /asof` | the as-of date (`{"asOf":"2026-12-14"}`), which rebuilds the cubes |
| `GET /openapi.json` · `GET /docs` | OpenAPI 3.0.3 for this API (or `?class=` any REST class) · interactive explorer |

The full, always-current list is at `/api/basketguard/docs`.

## Design notes

- **Dates.** The contest data is a snapshot from Friday, December 11, 2026, so the default as-of date is the following Monday, December 14. "Late" compares whole days: an order due today is not late yet.
- **Ship window.** Days are whole calendar days from the as-of date. A lot that expires on that day or earlier is expired; a lot with fewer than 21 days left cannot ship; 21 days or more ships. The same rule is used by the lot API, the unshippable-stock KPI, the zone plan and the Monday plan.
- **Shortages.** Basket orders are exploded through the bill of materials. Shippable stock is then given to open store orders in ship-date order, and an order is at risk if any part is short. Inbound stock counts at its likely arrival date: the shipment's ETA, or for an open PO, the requested date plus that supplier's average delay. The what-if runs the same allocation day by day with the extra delivery added, so every order gets the day it can ship before and after.
- **Dollars.** A unit's value is its average purchase cost (PO line value / quantity). Lots sent to local sales are assumed to recover half their value; the option text says so. "Cost of doing nothing" is the value left at risk if Sam picks the last option on every open issue.
- **Decisions.** An option is refused if the data changed since SCO analysed the issue (the analysis is rerun), and an issue can be closed only once. Closed issues stay in SCO as the record.
- **Weather.** Readings are stored in UTC. The dashboard shows warehouse time (America/New_York). If the weather service can't be reached, the feed uses `weather/sample-open-meteo.json`. That file is **made-up sample data** in Open-Meteo's format with a damp spell that peaks at 93%, so the issue flow can be shown offline. It is marked as a sample in the file and on the dashboard.

## Project layout

```
src/BasketGuard/   cubes, REST API, lot logic, weather service, zone plan, decisions (SCO issue analysis BPL), self-test, OpenAPI generator (Embedded Python), installer
python/            plan, scorecard and decision options (Embedded Python)
cloud/             Developer Cloud build script and web server config (with the root Dockerfile)
scripts/           install.sh, load_data.py, make_zone_dataset.py, build_static_demo.py, build_fonts.py, dev_sync.sh
kpi/               SCO Business KPI definitions (JSON)
dashboard/         dashboard and API explorer (plain HTML, JS and SVG; nothing loaded from outside)
dashboard/fonts/   Source Serif 4 and IBM Plex, latin subsets (SIL OFL, licenses included)
docs/              online demo: the dashboard on a saved snapshot (GitHub Pages)
weather/           sample weather file (made-up data, see above)
data/              contest dataset (MIT, InterSystems; see data/LICENSE-dataset)
data/own/          our own warehouse-zone dataset (synthetic, see data/own/README.md)
tests/             end-to-end API tests and smoke tests for the dashboard and the API explorer
tests/unit/        %UnitTest classes: date and ship-window rules, the next-lot rule on every item, the zone plan, priced options
.github/workflows/ clean install and all tests on every push
module.xml         IPM package definition
```

## Bonus table

| Bonus | Proof | Added |
|---|---|---|
| Build Your Own Dataset | [`data/own/`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/data/own/README.md): warehouse zones, slotting, humidity limits and 1,344 logger readings, made by [`scripts/make_zone_dataset.py`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/scripts/make_zone_dataset.py); used by [`BasketGuard.Zones`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Zones.cls) and the "Move before the damp spell" panel | + |
| Business Intelligence Visualization | [Power BI supplier report](https://github.com/MuhammadIbrahimli/basketguard/tree/main/bi) | + |
| Embedded Python | [`BasketGuard.Zones`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Zones.cls) (zone fits and move plan), [`BasketGuard.OpenAPI`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/OpenAPI.cls) (spec generator), [`Installer.LoadData`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Installer.cls) with [`scripts/load_data.py`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/scripts/load_data.py), and [`python/basketguard_logic.py`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/python/basketguard_logic.py) for the plan, all run inside IRIS | + |
| Docker Container Usage | [`docker-compose.yml`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docker-compose.yml) and [`scripts/install.sh`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/scripts/install.sh): one command from an empty folder; see [Install in detail](#install-in-detail). The root [`Dockerfile`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/Dockerfile) builds the one-container image that runs the [live demo](https://basketguard.developer.iris-cloud.app/) | + |
| IPM Package Deployment | [`basketguard` in the public IPM registry](https://pm.community.intersystems.com/packages/basketguard), from [`module.xml`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/module.xml): `zpm "install basketguard"` on an SCO instance, with checks in [Install with IPM](#install-with-ipm) | + |
| Online Demo | Live on InterSystems Developer Cloud: https://basketguard.developer.iris-cloud.app/ (no login; see [Live demo](#live-demo-on-intersystems-developer-cloud)), plus a read-only snapshot at https://muhammadibrahimli.github.io/basketguard/ | + |
| Implement an InterSystems Community Idea | [DPI-I-767](https://ideas.intersystems.com/ideas/DPI-I-767): `/api/basketguard/docs` and `/openapi.json`, see [Interactive API docs](#interactive-api-docs-community-idea-dpi-i-767) | + |
| Find a Bug in Supply Chain Orchestrator | [#65](https://github.com/intersystems-community/sco-bug-reports/issues/65) (KPI PUT renames the KPI, 200 on a refused update) and [#66](https://github.com/intersystems-community/sco-bug-reports/issues/66) (KPI with no spec or a missing cube is accepted, then values calls fail with 500) | + |
| Complete the Survey | Survey submitted | + |
| First Article on Developer Community | [Sam's Monday in Supply Chain Orchestrator: KPIs, an issue from the weather, and a plan you can act on](https://community.intersystems.com/node/591573) | + |
| Second Article on Developer Community | Spanish translation of the first article: [El lunes de Sam en Supply Chain Orchestrator](https://es.community.intersystems.com/post/el-lunes-de-sam-en-supply-chain-orchestrator-kpi-una-incidencia-por-el-tiempo-y-un-plan-para). A follow-up article on SCO issue analysis is also published: [From a to-do list to a closed issue](https://community.intersystems.com/post/do-list-closed-issue-letting-sam-decide-inside-supply-chain-orchestrator) | + |
| Video | [BasketGuard: From Stock Shortage to Closed SCO Issue & Back](https://youtu.be/S-8VVTNGVic) (YouTube, a screen recording of the live demo) | + |

## Use of AI

This project was built with the help of an AI coding assistant, as the contest rules allow. The design, code and documentation were written with AI assistance. Every number quoted above was checked against the running system by the tests in `tests/`.

## License

MIT. The CrunchCo dataset in `data/` is © InterSystems Corporation under the MIT License.
