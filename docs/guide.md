# BasketGuard in detail

The [README](../README.md) has the 60-second path, the install and where judges look. This page has everything else: what Sam sees, how each task maps to SCO, every write, the zone plan, tests, IPM, the API and the project layout.

## What Sam sees on Monday morning

The dashboard opens with one decision in Sam's words, then **Do this first**: one card per problem (a short part, damp air, spoiling stock), each a real SCO issue that SCO raised through an issue KPI, with SCO's priced options and a button that carries the choice out and closes the issue. Below: the five KPI tiles with their targets, baskets at risk with a *What if more arrive?* check, the Christmas Eve countdown, the humidity chart and zone plan, the supplier scorecard, the next lot to pick, and **Done today** with **Changed fields** and **Undo**. Each option's dollars say what they are (spent, still at risk, lost), with work time beside them; there is no summed savings figure. The full tour, panel by panel: [docs/dashboard-tour.md](dashboard-tour.md).


## After the decision: the crew plan and the follow-up check

- **Your crew today.** The recommended options add up to about 75 crew-hours, more than one shift holds. BasketGuard fits them into the crew Sam types (6 people × 8 hours by default) by deadline, then dollars protected per crew-hour: a timed list for today, what waits for the next shift and what waiting costs. **Save as SCO work orders** writes today's list as records of the SCO custom object `BGWorkOrder` through SCO's Data Model API (`GET /shift`, `POST /shift`).
- **Follow-up check.** Each decision says what it promises for the next shift: no store order waits for the part, none of the damp items is still above its limit, none of the lots can be picked. The promise is a record of the SCO custom object `BGExpectation`. When the plan date reaches that shift, BasketGuard checks it on the data; if it did not hold, SCO raises a **follow-up issue** through the same issue KPI, with fresh options, so a decision that did not work comes back to Sam. Try it: choose *Move only the worst items*, then press **Move the plan date to Tue, Dec 15 and check** under **Done today**.

![Your crew today on the live demo: the recommended work by kind, crew-hours, people for the shift and the deadline](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/crew-plan.png)

![A decision that did not hold: Done today says what it promised and what the check found, and SCO raised the follow-up issue through the damp-air issue KPI](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/follow-up.png)

## How each task maps to SCO

| Task | What BasketGuard adds | SCO / IRIS features used |
|---|---|---|
| 1. Supplier performance KPI | Cube `BGSupplierDelivery` over `SC_Data.SupplyShipment` (on time = arrived on or before the committed day). KPI **BG_SupplierOnTime** (percentage, breaks down by `supplier`). `GET /api/basketguard/suppliers/ontime` ranks the suppliers best first and rates each against their average (all of them miss their own promise often), and adds average days late, shipments in transit past their promise, and open POs per supplier. | Analytics cube, Business KPI (`/api/SC/scbi/v1/kpi`) |
| 2. Next-expiring lot API | `GET /api/basketguard/lots/next/{item}?location=&asOf=&windowDays=21` returns the in-stock lot that expires next. It skips expired lots and lots expiring within the ship window, and lists each skipped lot with its reason. It returns 404 when there is no stock. Days are whole calendar days counted from the app's as-of date, the same Monday, December 14 the dashboard uses (`asOf` changes it): a lot that expires that day or earlier is expired, and a lot with fewer than 21 days left cannot ship. | SCO inventory data (`SC_Data.ProductInventory`), IRIS REST (`%CSP.REST`) |
| 3. Humidity alerts | Business service **BasketGuard.Weather** is added to SCO's production and runs every hour. It pulls the Open-Meteo hourly forecast for the warehouse's coordinates, stores readings as records of the SCO custom object `BGWeatherReading` (through SCO's Data API) and feeds cube `BGHumidity`. When some stock will sit above its own humidity limit in its zone (the zone plan below; 80% outside is the KPI's watch line), SCO's damp-air issue KPI raises one SCO **Issue** (category *Humidity*, severity by the money at stake, urgency by hours to the peak). It never opens duplicates. KPI **BG_WarehouseHumidity** has watch and warning thresholds. | Data Integration (interoperability production), Business KPI, Issue Management (`SC_Data.Issue`, visible in `/api/SC/scdata/v1/issues`) |
| Decisions and undo | The BPL saves priced scenarios, then sends a task to **BasketGuard Planner**. A dashboard answer uses `completeissueworkflow`; the native Inbox also feeds the same decision process. The installer always turns Workflow on (`^BasketGuard("workflowEnabled")`), so the live demo, CI and a normal install decide through SCO Workflow; only when a local administrator explicitly sets `^BasketGuard("workflowEnabled")=0` may a new issue that has not begun Workflow use SCO's direct CloseIssue. Missing configuration is not an opt-out. If a required planner task is pending, unavailable, or failed, no warehouse records are changed. A successful decision receipt says which path ran (`path`: `workflow`, or `fallback` for the direct close). Undo restores the saved fields and reruns analysis on a replacement issue linked to the original. The zone receipt confirms changes to the modeled item allocation, not physical movement or lot/bin placement. | Issue Management, Workflow Inbox, Interoperability BPL |
| Planned store dispatch and drafts | When an earlier receipt that CrunchCo controls (a new purchase, or a faster date on its own open order line) makes a store order ready today, BasketGuard creates a `Planned` SCO sales shipment linked to the store order lines, with zero actual shipped units and no carrier notification. Buy saves an 850-style JSON purchase draft; a planned dispatch saves an 856-style JSON draft. Download them from the **Documents** line under **Done today**; **Changed fields** groups the records by type. Undo removes the planned records and cancels the downloads. | Native SalesShipment and SalesShipmentLine; IRIS decision journal |
| Shortage decisions | Chasing a truck already on the way records CrunchCo's requested arrival on it and changes nothing else until the supplier confirms; expediting an open order line moves its requested delivery date. Buy creates an open purchase order and one line for the part. Nothing is sent to any supplier. Changed fields are visible in the decision. | Native SCO purchase orders and inbound shipments, Embedded Python |
| 4. Warehouse dashboard | Cubes `BGLotFreshness` and `BGOrderService`. KPIs **BG_UnshippableStock**, **BG_LateStoreOrders** (by store) and **BG_LateOrderValue**. `GET /api/basketguard/monday` returns the plan. The dashboard page is served by the same REST app. | Analytics cubes, Business KPIs, dashboard |

The five KPIs are ordinary SCO Business KPIs, so they also appear in SCO's own KPI list.

### SCO raises the issues

BasketGuard finds the problems (its own logic over SCO's data), but it does not open their issues itself. Each problem Sam has to decide (a short part, damp air, spoiling stock) is a record of **BGProblem**, an SCO custom object that the installer creates with SCO's own model API (`POST /api/SC/scmodel/v1/objects`, definition in [`sco/BGProblem.json`](../sco/BGProblem.json)); BasketGuard writes the records through the generated Data API (`/api/SC/scdata/v1/bgproblems`). Three **issue KPIs** (`issueKpi: true`; [`kpi/BG_ShortPartIssue.json`](../kpi/BG_ShortPartIssue.json), `BG_DampAirIssue`, `BG_SpoilingStockIssue`) list the open problems of their kind from cube `BGProblems`, and SCO's own `UpdateKpiIssues` (`POST /api/SC/scbi/v1/kpiissues`) raises one issue per open problem, with `triggerType` `KPI`, the KPI's name as trigger and the KPI's analysis service as its process. When a problem is decided or gone, its record leaves the list and SCO's next KPI run closes the issue. BasketGuard then adds Sam's wording (category, title, severity, urgency) to SCO's issue through the Issue API. You can see both sides in SCO: `GET /api/SC/scdata/v1/bgproblems` lists each problem with the issues SCO raised for it, and `GET /api/SC/scdata/v1/issues` shows those issues with `triggerType: "KPI"`.

## Every write, field by field, and how SCO reads it back

Every change BasketGuard makes to SCO goes through SCO's published APIs, in one IRIS transaction with its change log: business records and BasketGuard's own custom objects through the Data Model API (`datamodelAPI.impl`, the code behind `/api/SC/scdata/v1`), issues through SCO's issue KPIs and Issue API, analysis, closing and workflow through `scbiAPI`. The Candy Canes chase writes exactly one field:

```json
[{"table": "SC_Data.SupplyShipment", "id": "79", "field": "requestedTimeOfArrival", "old": "2026-12-10 09:00:00", "new": "2026-12-14 08:00:00"}]
```

On the live demo, read SCO's own answer without a login at `/api/basketguard/sco/{entity}` (for example [issues](https://basketguard.developer.iris-cloud.app/api/basketguard/sco/issues) or [bgproblems](https://basketguard.developer.iris-cloud.app/api/basketguard/sco/bgproblems)): the same JSON as `/api/SC/scdata/v1/{entity}`. The table of writes per decision, how Undo checks for later edits, the build-breaking guard test, and the three places BasketGuard goes past SCO's published APIs: [docs/sco-writes.md](sco-writes.md).


## Zone-by-zone humidity plan (our own synthetic sample dataset)

The contest data has one humidity number for the whole warehouse; BasketGuard adds a small synthetic dataset (four zones, slotting, humidity limits, two weeks of hourly zone and rooftop logger readings), stored as SCO custom objects. Per zone it learns temperature and moisture from outside, works out each zone's humidity for every hour of the next 48 (Magnus formula), and moves stock that will sit above its limit to the driest zone with room. On the replayed days Dock A reaches 99% on Tuesday at 7 AM, when outside is 97% at 14 °C; a held-out test on the loggers is off by 1.4 points on average. How it works and how far to trust it: [docs/zone-plan.md](zone-plan.md).


## Interactive API docs (Community Idea DPI-I-767)

BasketGuard implements [DPI-I-767, "Automatically Expose Interactive API Documentation"](https://ideas.intersystems.com/ideas/DPI-I-767): `GET /api/basketguard/openapi.json` builds OpenAPI 3.0.3 at request time from the compiled REST class (routes and path parameters from its `UrlMap`; summaries, query parameters, example bodies and example answers, with the response schema inferred from them, from each method's doc comment), and `/docs` is a self-contained explorer with **Try it**. A test checks every documented response field against the live answer, so the docs cannot drift. It works for any REST class: `?class=scbiAPI.disp` documents SCO's own KPI API and `?class=datamodelAPI.disp` SCO's Data API (81 paths); the specs pass `openapi-spec-validator`.

## Power BI report

Open [Who to call on Monday](https://github.com/MuhammadIbrahimli/basketguard/tree/main/bi) in Power BI Desktop and refresh from the running BasketGuard API. Pick a supplier to see delivery performance and the shipments that need follow-up, starting with the longest delays.

## Local operator tools (not in the live demo)

These 1.6.1 tools run only on your own SCO install, after a local administrator turns them on. They are off by default, have no public demo button or REST route, and send nothing to a partner.

- **Despatch intake:** preview, confirm and undo a real UBL 2.1 DespatchAdvice (next section).
- **Staged despatch inbox:** [approve and stage a despatch notice](staged-despatch-inbox.md) for a scheduled IRIS task to apply through SCO Production.
- **ReceiptAdvice draft:** [prepare one local UBL ReceiptAdvice draft](../examples/receipt-advice/README.md) from the matched despatch and the recorded receipt.
- **Truck timeline:** [read the audited history of one exact truck](partner-intake.md#read-the-history-of-one-exact-audited-truck-locally); a revised ETA is not treated as stock arriving.

## Partner despatch advice intake (local operator)

[Preview, confirm, inspect and undo a real UBL 2.1 DespatchAdvice](partner-intake.md) using the authenticated local operator CLI. It can revise a native SCO inbound ETA or record a despatched shipment against a matching PO; the comparison names the affected store orders. Authorized operators may opt in to the local SCO Production route after a local administrator configures its two hosts. The public demo's separate despatch preview does not send a message or use that local route.

[Local receiving](../examples/native-receiving/) is a separately enabled operator command for an exact confirmed truck. It records every line, enters accepted units once and retains the original dispatch and PO. Rejected or missing quantities do not create replacement orders. [Read the complete synthetic CI trace](native-truck-chain-proof.md); the product does not persist an automatic join between notice, Workflow, and receiving.

## Live demo on InterSystems Developer Cloud

[The live demo](https://basketguard.developer.iris-cloud.app/api/basketguard/) (no login) redeploys after pushes to `main`. Check the [live build record](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info) rather than assuming a revision has finished rolling out. It holds three separate SCO warehouses (each a whole SCO namespace), so visitors at the same time each get their own; your first change reserves your copy for 20 minutes. Reading never reserves a copy, and a GET to a copy someone else is using is redirected (307) to a free copy, so API reads are not refused while any copy is free. How the copies, the demo image and the [read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) work, and the supplier-despatch and delay-notice samples: [docs/live-demo.md](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/live-demo.md).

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

### The live demo's image

`docker build -t basketguard https://github.com/MuhammadIbrahimli/basketguard.git && docker run -p 42773:52773 basketguard` builds the same image as the live demo (about 10 minutes) and opens it at http://localhost:42773/ with no login, in demo mode with three warehouse copies. Use the [compose install](../README.md#run-it-locally) for development: it is a normal SCO instance and asks for `superuser` / `SYS`. `./scripts/install.sh` runs the same `docker compose up -d --wait` with friendlier messages, and `BASKETGUARD_REINSTALL=1 ./scripts/install.sh` runs the setup again after a `git pull`.

### Install with IPM

As checked on December 20, 2026, the [public IPM registry](https://pm.community.intersystems.com/packages/basketguard) serves **1.5.0**; the GitHub source and the Compose path tested in CI are **1.6.0**. An Open Exchange release and publishing an IPM package are separate. To reproduce the 1.6.0 checks, use the GitHub/Compose instructions above. See [CHANGELOG.md](../CHANGELOG.md) for the source changes. `GET /openapi.json` reports the version actually installed; the [live build record](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info) identifies the demo’s packaged inputs.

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
dashboard/app.css  the dashboard's styles; dashboard/js/ its script in four parts (core, panels,
                   decisions, demo), put together into one page by the server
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


## Add a problem kind

Each kind of problem (short part, damp air, spoiling stock) follows the same five steps, so a new kind is a copy of one of them:

1. **Find it.** A function in `python/basketguard_decisions.py` returns a case: `kind`, `title`, `root`, `options` (each with `number`, `name`, `description`, `costImpact`, `timeImpact`, `recommended`, `action`) and a `fingerprint` of the data it rests on.
2. **Raise it in SCO.** Add an issue KPI in `kpi/` (copy `BG_ShortPartIssue.json`) that lists the open `BGProblem` records of the new kind; SCO's `UpdateKpiIssues` raises one issue per record.
3. **Let SCO price it.** Nothing to add: SCO's issue analysis calls `BasketGuard.BP.DecisionAnalysis`, which writes the case's options as SCO scenarios.
4. **Carry it out.** Add the option's `action` type to `ApplyJSON` in `src/BasketGuard/Decisions.cls`, writing through `BasketGuard.DataApi` so SCO's Data Model API validates it and the journal can undo it; add what it promises for the next shift to `python/basketguard_followup.py`.
5. **Test it.** Add a block to `tests/test_api.py` (decide, read the changed fields, Undo) and run it with the command under [Tests](#tests).
