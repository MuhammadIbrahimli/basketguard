# BasketGuard

[![Clean install and tests](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml/badge.svg)](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml) A clean install and all tests run on every push.

**TL;DR:** BasketGuard turns InterSystems Supply Chain Orchestrator into Sam's Monday-morning shipping sheet. Each problem becomes a real SCO issue, SCO's issue analysis prices the options, and Sam's choice is carried out field by field with **Undo**. The first decision on Monday, December 14: 23 store orders wait for 50 more Candy Canes, and a Cocoa Ridge Chocolatiers truck with 440 of them was expected on December 8 and has not arrived. Sam chases that truck.

[![One decision in five steps: open the live demo with no login, SCO prices the options, decide in SCO and 23 blocked store orders are back on track, every write field by field, Undo](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/one-decision.png)](https://basketguard.developer.iris-cloud.app/api/basketguard/)

**Try it in 60 seconds** on the [live demo](https://basketguard.developer.iris-cloud.app/) (no login, every button works):

1. Under **Do this first**, on the **Candy Canes (12 ct) short** card, keep **Chase Cocoa Ridge Chocolatiers' late truck**, write why, and press **Decide and close the issue**.
2. Under **Done today**, open **Changed fields** to see what SCO recorded. Press **Undo**: the request is removed and SCO opens a linked issue again.
3. Press **Check everything** to see every check pass, then **Reset demo**.

[Demo video](https://youtu.be/S-8VVTNGVic) · [Read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) · [Install with one command](#run-it-locally) · [Where to look, by what judges check](#where-to-look-by-what-judges-check)

Dollar figures are estimates from the contest data, not measured savings; each option says what it assumes. The zone humidity readings are a synthetic sample dataset made for this demo; the outside weather is real Open-Meteo data for the replayed days (December 14 to 16), so every panel shows the same Monday.

## Run it locally

Three commands, the same on Windows, macOS and Linux. You need Docker Desktop (or Docker with Compose) and Git; nothing else on your computer.

```
git clone https://github.com/MuhammadIbrahimli/basketguard
cd basketguard
docker compose up -d --wait
```

The last command pulls the free SCO Community image (`supplychainorchestrator-community:2026.1-1.7.3`), and on the first start the container compiles BasketGuard, loads the contest data and sets everything up ([`scripts/container-install.sh`](scripts/container-install.sh)); it returns when BasketGuard is ready, after the image download plus about a minute. Then open http://localhost:42773/api/basketguard/ (dashboard, login `superuser` / `SYS`) and http://localhost:42773/api/basketguard/docs (interactive API docs). The web port is 42773, below the port range that Windows reserves for Hyper-V and WSL; if it is taken, set `BASKETGUARD_PORT` before the command.

Run the tests inside the container, with IRIS's own Python, so you need no Python on your computer:

```
docker compose exec sco /usr/irissys/bin/irispython /opt/basketguard/tests/test_api.py http://localhost:52773
docker compose exec sco bash /opt/basketguard/scripts/unit_tests.sh
```

**Needs Supply Chain Orchestrator, not plain IRIS.** BasketGuard reads SCO's own tables (`SC_Data`), adds SCO custom objects and KPIs, and SCO raises its issues, so it does not run on a plain InterSystems IRIS instance. IPM install also needs an SCO instance, see [Install with IPM](#install-with-ipm). `./scripts/install.sh` does the same as the compose command with friendlier messages, and `BASKETGUARD_REINSTALL=1 ./scripts/install.sh` runs the setup again after a `git pull`.

**Quickest look without Git** (about 10 minutes to build): `docker build -t basketguard https://github.com/MuhammadIbrahimli/basketguard.git && docker run -p 42773:52773 basketguard`, then open http://localhost:42773/ (no login, the same image as the live demo).

**Planning boundary.** The contest SCO image has requested and committed store ship dates, not a separate planned ship date. BasketGuard does not overwrite a customer's request or promise. The contest dataset has no local-sales customer/destination, so lots marked for local sales are not turned into a native shipment with invented data. Draft JSON is for review, not a standards-validated X12 envelope; nothing is sent.

**Articles** on the InterSystems Developer Community: [Sam's Monday in Supply Chain Orchestrator: KPIs, an issue from the weather, and a plan you can act on](https://community.intersystems.com/node/591573) ([Spanish translation](https://es.community.intersystems.com/post/el-lunes-de-sam-en-supply-chain-orchestrator-kpi-una-incidencia-por-el-tiempo-y-un-plan-para)) and [From a to-do list to a closed issue: letting Sam decide inside Supply Chain Orchestrator](https://community.intersystems.com/post/do-list-closed-issue-letting-sam-decide-inside-supply-chain-orchestrator).

## Where to look, by what judges check

| What you are judging | Where to see it | How long |
|---|---|---|
| **Uses SCO itself, not a copy of its data** | Live demo, **Do this first**: each card is a real SCO issue that SCO raised itself, through an issue KPI, and that waits in SCO workflow ([how](#sco-raises-the-issues)). Decide, then open **Changed fields** to see the native SCO records it wrote; **Undo** restores them and SCO reopens a linked issue. Field-by-field list: [Every write](#every-write-field-by-field-and-how-sco-reads-it-back) | 1 min |
| **Supplier documents in, native SCO records out** | Live demo, **Preview a new supplier despatch**: preview the UBL 2.1 sample, record it, Undo. Then **Paste your own UBL despatch** and edit the quantity or dates: the same strict checks run on your document | 2 min |
| **Analytics and KPIs** | The five tiles under **Do this first** are SCO Business KPIs (names under each tile); four SCO analytics cubes back them; [Power BI report](https://github.com/MuhammadIbrahimli/basketguard/tree/main/bi) | 1 min |
| **Real problem, real decision** | The first line of the dashboard: one decision in Sam's words, then three priced options per problem; the humidity forecast is turned into a zone-by-zone move plan using our synthetic sample [logger dataset](https://github.com/MuhammadIbrahimli/basketguard/blob/main/data/own/README.md) | 30 s |
| **Easy to install and verify** | [One command](#run-it-locally) with Docker, then `tests/test_api.py`; the badge above runs the same clean install on every push. On the live demo, **Check everything** runs the checks on the server | 3 min |
| **Developer experience** | [Interactive API docs](https://basketguard.developer.iris-cloud.app/api/basketguard/docs) generated from the code (Community idea DPI-I-767), `zpm "install basketguard"`, embedded Python inside IRIS | 1 min |
| **Safe to try** | Three separate SCO warehouses on the live demo, **Undo** on every write, **Reset demo**, and a [read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) when all three are busy | — |

![Judge path at the top of the live dashboard](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/judge-path.png)

![A pasted UBL despatch with 40 units, recorded in SCO and ready to undo](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/own-despatch.png)

What changed, version by version: [CHANGELOG.md](https://github.com/MuhammadIbrahimli/basketguard/blob/main/CHANGELOG.md).

## What Sam sees on Monday morning

[![The BasketGuard dashboard: the day in one sentence and the "Do this first" block](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/dashboard.png)](https://basketguard.developer.iris-cloud.app/api/basketguard/)

As of Monday, December 14, 2026 (the contest snapshot), the dashboard opens with:

1. **One decision**, in large type: *23 store orders wait for 50 more Candy Canes (12 ct). Chase Cocoa Ridge Chocolatiers' truck that was expected Tue, Dec 8: its 440 units cover them once the supplier confirms. 2 more problems below.* Under it, one line that reconciles the counts: 304 open store orders ship by Mon, Dec 28 ($26,895); 127 of them are already past their ship date; 23 ($1,995) cannot be packed until more Candy Canes arrive.
2. **Do this first: decide in SCO**, the largest block. One card per open SCO issue, each with three options priced by SCO's issue analysis and a button that carries the choice out and closes the issue:
   - *Short part:* chase the supplier's truck that is already late (records CrunchCo's requested arrival on the truck; its expected arrival and the store orders stay as they are until the supplier confirms), buy the missing units from another listed supplier, or wait (the orders ship a day later).
   - *Damp air* (Open-Meteo weather for those days): move the stock above its limit to Mezzanine C, move only the worst item, or leave it.
   - *Spoiling lots:* pull the expired lots and sell the rest locally, pull only the expired lots, or leave them.

   Cards follow the clock, not the money: the overdue shortage first, then damp air (peaks within 48 hours), then lots that expire over days. Each option's dollars say what they are: money spent (short parts), stock still at risk (damp air) or stock lost (spoiling lots; the local-sale option assumes 50% recovery), with work time beside them. There is no summed "savings" figure. **Done today** lists what was decided, by whom and why, with **Undo**. The sheet replays Monday, December 14, and so does the weather: Open-Meteo's recorded weather for December 14 to 16 stands in for Monday's 48-hour forecast (set the as-of date to today for the live forecast).
3. **Five SCO Business KPIs** in one ruled row: supplier on-time %, % of stock that can no longer ship, late store orders, value of those orders, and peak humidity over the next 48 hours.
4. **Christmas Eve countdown:** every store order asked for by Dec 24, the day it lands (truck time from that store's past deliveries) and, when it lands after the asked day, why: the date is too close, a missing part, or waiting its turn for stock.
5. **Baskets at risk.** Each short part, the orders and dollars it blocks, and the next delivery, with how far away the truck was last reported. Delivery dates are *likely* dates: the supplier's promise plus that supplier's average delay so far. Under it, **What if more arrive?**: pick the part, how many units and the day they land, and see which store orders can then ship and which still wait. With the 50 Candy Canes the plan says are short arriving today, all 23 waiting orders ($1,995) can ship; with 20, ten of them can.
6. **Humidity** for the next 72 hours with the alert line. The SCO issue the feed opened is shown under the chart.
7. **Supplier scorecard** with on-time bars and shipments in transit past their promised date.
8. **Next lot to pick.** Choose an item and get the lot to pack first, plus the lots that were skipped and why.
9. **Move before the damp spell.** Each storage zone's expected indoor peak for the coming forecast, and the stock that will sit above its humidity limit, with where to move it: *Caramel Popcorn Tin: 2,040 units from Dock A to Mezzanine C, caramel turns sticky above 60%* (the zone peaks follow the outside weather). Only stock that can still ship is moved (the same 21-day rule as the lot API), and moves stay within each zone's free capacity.
10. The **lots that cannot ship** because they are expired or expire within 21 days.
11. **Revenue by basket**, shipped and still open.

An **As of** date at the top lets Sam replay any day. Changing it rebuilds the cubes, so the KPIs and the plan always agree.

The page is laid out like a printed shipping sheet: paper, ink, one green for what is fine and brick red only for real problems, so the eye goes to the first step. Fonts ship with the app ([SIL OFL](https://github.com/MuhammadIbrahimli/basketguard/blob/main/dashboard/fonts/README.md)).

## How each task maps to SCO

| Task | What BasketGuard adds | SCO / IRIS features used |
|---|---|---|
| 1. Supplier performance KPI | Cube `BGSupplierDelivery` over `SC_Data.SupplyShipment` (on time = arrived on or before the committed day). KPI **BG_SupplierOnTime** (percentage, breaks down by `supplier`). `GET /api/basketguard/suppliers/ontime` adds average days late, shipments in transit past their promise, and open POs per supplier. | Analytics cube, Business KPI (`/api/SC/scbi/v1/kpi`) |
| 2. Next-expiring lot API | `GET /api/basketguard/lots/next/{item}?location=&asOf=&windowDays=21` returns the in-stock lot that expires next. It skips expired lots and lots expiring within the ship window, and lists each skipped lot with its reason. It returns 404 when there is no stock. Days are whole calendar days counted from the app's as-of date, the same Monday, December 14 the dashboard uses (`asOf` changes it): a lot that expires that day or earlier is expired, and a lot with fewer than 21 days left cannot ship. | SCO inventory data (`SC_Data.ProductInventory`), IRIS REST (`%CSP.REST`) |
| 3. Humidity alerts | Business service **BasketGuard.Weather** is added to SCO's production and runs every hour. It pulls the Open-Meteo hourly forecast for the warehouse's coordinates, stores readings as records of the SCO custom object `BGWeatherReading` (through SCO's Data API) and feeds cube `BGHumidity`. When some stock will sit above its own humidity limit in its zone (the zone plan below; 80% outside is the KPI's watch line), SCO's damp-air issue KPI raises one SCO **Issue** (category *Humidity*, severity by the money at stake, urgency by hours to the peak). It never opens duplicates. KPI **BG_WarehouseHumidity** has watch and warning thresholds. | Data Integration (interoperability production), Business KPI, Issue Management (`SC_Data.Issue`, visible in `/api/SC/scdata/v1/issues`) |
| Decisions and undo | The BPL saves priced scenarios, then sends a task to **BasketGuard Planner**. A dashboard answer uses `completeissueworkflow`; the native Inbox also feeds the same decision process. The card identifies the direct SCO fallback when workflow is unavailable. Undo restores the saved fields and reruns analysis on a replacement issue linked to the original. | Issue Management, Workflow Inbox, Interoperability BPL |
| Planned store dispatch and drafts | When an earlier receipt that CrunchCo controls (a new purchase, or a faster date on its own open order line) makes a store order ready today, BasketGuard creates a `Planned` SCO sales shipment linked to the store order lines, with zero actual shipped units and no carrier notification. Buy saves an 850-style JSON purchase draft; a planned dispatch saves an 856-style JSON draft. Download them from the **Documents** line under **Done today**; **Changed fields** groups the records by type. Undo removes the planned records and cancels the downloads. | Native SalesShipment and SalesShipmentLine; IRIS decision journal |
| Shortage decisions | Chasing a truck already on the way records CrunchCo's requested arrival on it and changes nothing else until the supplier confirms; expediting an open order line moves its requested delivery date. Buy creates an open purchase order and one line for the part. Nothing is sent to any supplier. Changed fields are visible in the decision. | Native SCO purchase orders and inbound shipments, Embedded Python |
| 4. Warehouse dashboard | Cubes `BGLotFreshness` and `BGOrderService`. KPIs **BG_UnshippableStock**, **BG_LateStoreOrders** (by store) and **BG_LateOrderValue**. `GET /api/basketguard/monday` returns the plan. The dashboard page is served by the same REST app. | Analytics cubes, Business KPIs, dashboard |

The five KPIs are ordinary SCO Business KPIs, so they also appear in SCO's own KPI list.

### SCO raises the issues

BasketGuard does not open its issues itself. Each problem Sam has to decide (a short part, damp air, spoiling stock) is a record of **BGProblem**, an SCO custom object that the installer creates with SCO's own model API (`POST /api/SC/scmodel/v1/objects`, definition in [`sco/BGProblem.json`](sco/BGProblem.json)); BasketGuard writes the records through the generated Data API (`/api/SC/scdata/v1/bgproblems`). Three **issue KPIs** (`issueKpi: true`; [`kpi/BG_ShortPartIssue.json`](kpi/BG_ShortPartIssue.json), `BG_DampAirIssue`, `BG_SpoilingStockIssue`) list the open problems of their kind from cube `BGProblems`, and SCO's own `UpdateKpiIssues` (`POST /api/SC/scbi/v1/kpiissues`) raises one issue per open problem, with `triggerType` `KPI`, the KPI's name as trigger and the KPI's analysis service as its process. When a problem is decided or gone, its record leaves the list and SCO's next KPI run closes the issue. BasketGuard then adds Sam's wording (category, title, severity, urgency) to SCO's issue through the Issue API. You can see both sides in SCO: `GET /api/SC/scdata/v1/bgproblems` lists each problem with the issues SCO raised for it, and `GET /api/SC/scdata/v1/issues` shows those issues with `triggerType: "KPI"`.

## Every write, field by field, and how SCO reads it back

A decision changes only the records below, and every change goes through SCO's published Data Model API: `datamodelAPI.impl`, the code behind `/api/SC/scdata/v1`, called in-process (`CreatePurchaseOrder`, `UpdateSupplyShipment`, `DeleteSalesShipment` and so on, in `BasketGuard.DataApi`), so SCO validates every write. Issues are raised by SCO's own issue KPIs ([SCO raises the issues](#sco-raises-the-issues)), get Sam's wording through `UpdateIssue`, and are analysed, closed and completed through `scbiAPI` (`RunIssueAnalysis`, `CloseIssue`, `CompleteWorkflow`). The API calls run inside one IRIS transaction with the decision record and its change log, so a decision commits or rolls back as a whole. A test (`tests/test_sco_api_usage.py`) fails the build if any code writes an `SC_Data` table with SQL, saves an issue directly, or names an SCO class other than the published API implementations, the business-process extension points and the one exception listed below.

| Decision | SCO table | What changes |
|---|---|---|
| Chase a late truck | `SupplyShipment` | `requestedTimeOfArrival` only; the supplier's `estimatedTimeOfArrival` is left alone |
| Expedite an open order line | `PurchaseOrderLine` | `requestedDeliveryDate` |
| Buy | `PurchaseOrder` + `PurchaseOrderLine` | a new open, unsent order and its one line |
| Buy, or a faster order line, that frees a store order | `SalesShipment` + `SalesShipmentLine` | a new `Planned` dispatch, zero units shipped, `notifyCarrier` off |
| Pull or sell locally | `ProductInventory` | `status` of the chosen lots (`BG-Pulled` or `BG-LocalSale`; SCO defines this field with no predefined values, and its own `ProductInventoryCube` shows it as *Inventory Status*) |
| Move before the damp spell | BasketGuard zone tables | share of stock per zone and free capacity |

Every changed field goes into the decision's change log with its old and new value. Open **Changed fields** under **Done today**, or read `done[].changes` from `GET /api/basketguard/decisions`:

```json
[{"table": "SC_Data.SupplyShipment", "id": "79", "field": "requestedTimeOfArrival", "old": "2026-12-10 09:00:00", "new": "2026-12-14 08:00:00"}]
```

SCO's Data API then shows the same records: `GET /api/SC/scdata/v1/purchaseorders/{uid}` for a new order, `GET /api/SC/scdata/v1/salesshipments/{uid}` for a planned dispatch (status `Planned`), and `GET /api/SC/scdata/v1/issues` for the closed issue with who decided and why. The end-to-end tests read every new record back this way. **Undo** compares each field with the logged new value first and puts back the old values and removes the records it created. If a later edit exists, undo stops and says so.

**Where BasketGuard goes past SCO's published APIs**, stated plainly:

- The workflow callback moves the issue through `SC.Core.Util.IssueUtil.WorkflowActionStatus`, the same step SCO's own workflow action runs, because the Issue API has no public call for it.
- On a busy server SCO can accept a choice (the issue shows `workflow action triggered`) and then hold its workflow callback in the production queue for many minutes. If the callback has not arrived 90 seconds after SCO accepted the choice, BasketGuard carries out that accepted choice itself, through the same code the callback runs, and **Done today** says so. A saved decision blocks any second run, so a late callback changes nothing.
- BasketGuard fills SCO's issue analysis object (root cause, impact, scenarios) inside SCO's own analysis business process, the extension point SCO gives for custom analysis, and records the chosen option on it (`actionTaken`, `resolution`) when the decision is carried out.

## Zone-by-zone humidity plan (our own synthetic sample dataset)

The contest data has one humidity number for the whole warehouse, but the dock bays get damp long before a dehumidified mezzanine does. BasketGuard ships its own dataset in [`data/own/`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/data/own/README.md): four storage zones, where each part is slotted, the humidity limit of each product family, and two weeks of hourly temperature and humidity readings from a logger in each zone next to a rooftop logger outside (1,344 rows, synthetic, made by `scripts/make_zone_dataset.py` from a fixed seed with the same physics).

`BasketGuard.Zones` (Embedded Python) works from the physics, not a straight line on outside humidity: outside air carries a water-vapour pressure (its dew point), each zone has its own temperature, and a zone's relative humidity is its vapour pressure over saturation at that temperature. Per zone it fits two least-squares lines over the logger readings: zone temperature from outside temperature, and zone vapour pressure from outside vapour pressure (people, trucks and product add moisture; the mezzanine's dehumidifier takes it out). So the unheated Dock A, which follows outside temperature, stays as damp as outside, while the heated Aisle B reads drier. It works this out for every hour of the next 48, takes each zone's peak, joins SCO's `ProductInventory` and `Product` tables, and lists the stock that can still ship and will sit above its limit, with a move to the driest zone that has room. The humidity issue opens only when some stock will go above its own limit in its zone; the outside 80% stays as the KPI's watch line. Expired and soon-expiring lots are left out, because the plan already sends them to local sales or donation. The humidity Issue in SCO carries the move as `zonePlan`, and `GET /zones?outdoorPeak=95` answers "what if it gets wetter".

The accuracy check fits each zone using only readings before its final 48 hours, then scores those held-out readings. It reports average and worst errors in RH percentage points and hits, misses, false alarms and correctly below-limit readings. BasketGuard flags lower confidence when average error reaches 5 points, the worst miss reaches 10 points, or a move's dry destination is too close to the limit. These synthetic loggers test the method, not a real site or a confidence interval.

## Interactive API docs (Community Idea DPI-I-767)

BasketGuard implements [DPI-I-767, "Automatically Expose Interactive API Documentation"](https://ideas.intersystems.com/ideas/DPI-I-767): `GET /api/basketguard/openapi.json` builds OpenAPI 3.0.3 at request time from the compiled REST class (routes and path parameters from its `UrlMap`; summaries, query parameters, example bodies and example answers, with the response schema inferred from them, from each method's doc comment), and `/docs` is a self-contained explorer with **Try it**. A test checks every documented response field against the live answer, so the docs cannot drift. It works for any REST class: `?class=scbiAPI.disp` documents SCO's own KPI API and `?class=datamodelAPI.disp` SCO's Data API (81 paths); the specs pass `openapi-spec-validator`.

## Power BI report

Open [Who to call on Monday](https://github.com/MuhammadIbrahimli/basketguard/tree/main/bi) in Power BI Desktop and refresh from the running BasketGuard API. Pick a supplier to see delivery performance and the shipments that need follow-up, starting with the longest delays.

## Partner despatch advice intake (local operator)

[Preview, confirm, inspect and undo a real UBL 2.1 DespatchAdvice](docs/partner-intake.md) using the authenticated local operator CLI. It can revise a native SCO inbound ETA or record a despatched shipment against a matching PO; the comparison names the affected store orders. The live demo runs the same checks on a document you paste (see below).

## Live demo on InterSystems Developer Cloud

[The live demo](https://basketguard.developer.iris-cloud.app/api/basketguard/) (no login) runs the current `main`; every push redeploys it. It holds three separate SCO warehouses (each a whole SCO namespace), so visitors at the same time each get their own; your first change reserves your copy for 20 minutes. Reading never reserves a copy, and a GET to a copy someone else is using is redirected (307) to a free copy, so API reads are not refused while any copy is free. How the copies, the demo image and the [read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) work, and the supplier-despatch and delay-notice samples: [docs/live-demo.md](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/live-demo.md).

## Tests

After `docker compose up -d --wait` (it starts the containers; on the first start it loads the 17 contest CSVs and our zone dataset and creates the SCO custom object, cubes, web app, weather service and KPIs). Inside the container, with no Python or Node on your computer:

```
docker compose exec sco bash /opt/basketguard/scripts/unit_tests.sh          # %UnitTest classes in tests/unit, run inside IRIS
docker compose exec sco /usr/irissys/bin/irispython /opt/basketguard/tests/test_api.py http://localhost:52773   # end-to-end checks, standard library only
```

With Python 3 and Node.js on your computer you can also run, against http://localhost:42773:

```bash
python3 tests/test_api.py      # the same end-to-end checks (Windows: python)
python3 tests/test_oracle.py   # independent oracle: recomputes supplier on-time, next lots and unshippable lots from the CSVs and compares with the API
node tests/dashboard_smoke.js  # runs the dashboard script against the live API
node tests/docs_smoke.js       # the API explorer lists every route and "Try it" works
```

The same steps run on every push in [CI](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml). Ports: 42773 (web) and 1972 (IRIS). If those ports are taken (another IRIS may hold 1972, or another app 42773), set others before the command, for example `BASKETGUARD_PORT=43773 BASKETGUARD_IRIS_PORT=11972 docker compose up -d --wait` (PowerShell: `$env:BASKETGUARD_PORT=43773` first).

### Install with IPM

The public IPM registry has release 1.4.2. GitHub `main` is newer (see [CHANGELOG.md](CHANGELOG.md)); to run the newest code, use the Docker install above.

On an SCO instance: `zpm "install basketguard"` from the [public IPM registry](https://pm.community.intersystems.com/packages/basketguard) (it installs into namespace `SC`; plain IRIS lacks SCO's tables and KPI API). Steps for a fresh SCO container and how to check it worked: [docs/install-ipm.md](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/install-ipm.md).

## API

All routes are under `/api/basketguard` (local install: IRIS password; live demo: no login). The main ones: `GET /lots/next/{item}` (next lot to pick, skipping lots inside 21 days), `GET /suppliers/ontime`, `GET /humidity`, `GET /decisions` and `POST /decisions/{issue}` (SCO issues, priced options, decide, `/undo`), `GET /monday`, `GET /christmas`, `GET /zones`, `GET /selftest`. Every route, with parameters, response schemas and **Try it**: `/api/basketguard/docs` on the live demo or your install; the table is in [docs/api.md](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/api.md).

## Design notes

Dates, the 21-day ship window, how shortages are allocated, how dollars are estimated, and the offline weather sample: [docs/design-notes.md](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/design-notes.md). In short: the data is a snapshot from Friday, Dec 11, so the default as-of date is Monday, Dec 14; days are whole calendar days; a lot with fewer than 21 days left cannot ship.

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
| Docker Container Usage | [`docker-compose.yml`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docker-compose.yml) with a healthcheck: `docker compose up -d --wait` installs everything from an empty folder and returns when it is ready; tests run inside the container ([Tests](#tests)). The root [`Dockerfile`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/Dockerfile) builds the one-container image that runs the [live demo](https://basketguard.developer.iris-cloud.app/) | + |
| IPM Package Deployment | [`basketguard` in the public IPM registry](https://pm.community.intersystems.com/packages/basketguard), from [`module.xml`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/module.xml): `zpm "install basketguard"` on an SCO instance, with checks in [Install with IPM](#install-with-ipm) | + |
| Online Demo | Live on InterSystems Developer Cloud: https://basketguard.developer.iris-cloud.app/ (no login; see [Live demo](#live-demo-on-intersystems-developer-cloud)), plus a read-only snapshot at https://muhammadibrahimli.github.io/basketguard/ | + |
| Implement an InterSystems Community Idea | [DPI-I-767](https://ideas.intersystems.com/ideas/DPI-I-767): `/api/basketguard/docs` and `/openapi.json`, see [Interactive API docs](#interactive-api-docs-community-idea-dpi-i-767) | + |
| Find a Bug in Supply Chain Orchestrator | [#65](https://github.com/intersystems-community/sco-bug-reports/issues/65) (KPI PUT renames the KPI, 200 on a refused update) and [#66](https://github.com/intersystems-community/sco-bug-reports/issues/66) (KPI with no spec or a missing cube is accepted, then values calls fail with 500) | + |
| Complete the Survey | Survey submitted | + |
| First Article on Developer Community | [Sam's Monday in Supply Chain Orchestrator: KPIs, an issue from the weather, and a plan you can act on](https://community.intersystems.com/node/591573) | + |
| Second Article on Developer Community | [From a to-do list to a closed issue: letting Sam decide inside Supply Chain Orchestrator](https://community.intersystems.com/post/do-list-closed-issue-letting-sam-decide-inside-supply-chain-orchestrator), an English follow-up on SCO issue analysis and workflow (the first article also has a [Spanish translation](https://es.community.intersystems.com/post/el-lunes-de-sam-en-supply-chain-orchestrator-kpi-una-incidencia-por-el-tiempo-y-un-plan-para)) | + |
| Video | [BasketGuard: From Stock Shortage to Closed SCO Issue & Back](https://youtu.be/S-8VVTNGVic) (YouTube, a screen recording of the live demo) | + |

## Use of AI

This project was built with the help of an AI coding assistant, as the contest rules allow. The design, code and documentation were written with AI assistance. Every number quoted above was checked against the running system by the tests in `tests/`.

## License

MIT. The CrunchCo dataset in `data/` is © InterSystems Corporation under the MIT License.
