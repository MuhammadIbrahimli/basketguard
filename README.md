# BasketGuard

[![Clean install and tests](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml/badge.svg)](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml)

BasketGuard is Sam's warehouse shift sheet inside InterSystems Supply Chain Orchestrator (SCO).

- **What changed:** The Cocoa Ridge truck due December 8 still hasn't arrived in the Monday, December 14 snapshot. It carries 440 Candy Canes.
- **Do now:** [Open the live demo](https://basketguard.developer.iris-cloud.app/api/basketguard/), then **Review first decision**. Ask the supplier for December 14, not the estimated December 15. SCO records the request; it does not contact the supplier or confirm delivery.
- **Orders affected:** 23 store orders worth **$1,994.58** are waiting for 50 more Candy Canes. These are contest-sample order values, not measured savings.

SCO shows the options and records the chosen action. **Undo** puts the changed fields back.

## Judge Verification

**Try it live.** [Open the demo](https://basketguard.developer.iris-cloud.app/api/basketguard/) (no login).

1. Select **Review first decision**. Keep **Chase Cocoa Ridge Chocolatiers' late truck**, enter a reason, and select **Decide and close the issue**.
2. Under **Done today → Changed fields**, check that SCO recorded a **requested** arrival of December 14. The **estimated** arrival stays December 15.
3. Select **Undo** to restore the previous requested arrival value. When finished, select **Reset demo**.

**No free demo seat?** The [SCO decision and Undo test for 1.6.1](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/native-decision-proof.md#verified-161-runtime-december-20-2026-1907-utc) shows the same Workflow decision, field write and Undo in a fresh install. If all three writable demo copies are busy, the [read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) shows the sheet.

[Demo video](https://youtu.be/1RyYjA4O750) · [Project page](https://muhammadibrahimli.github.io/basketguard/home/) · [Read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) · [API docs](https://basketguard.developer.iris-cloud.app/api/basketguard/docs) · [Run it locally](#run-it-locally)

**Three more ways to verify the contest build** (use the December 14 sample after Reset demo):

- **Supplier alternatives, delay forecast and order value at risk.** Open the [supplier scorecard](https://basketguard.developer.iris-cloud.app/api/basketguard/suppliers/ontime) and [Monday plan](https://basketguard.developer.iris-cloud.app/api/basketguard/monday). Check `expectedSlipDays`, `shortages[].valueAtRisk`, `partSuppliers` and the suggested action. The planner uses historical delivery delays, ranks shortages by order value and if the best supplier is the one whose truck is late, selects the best known alternative by on-time performance when available. [Historical delay calculation](https://github.com/MuhammadIbrahimli/basketguard/blob/b099d1ac40525b2a04ae4c0bb9df4302071d4461/python/basketguard_logic.py#L85-L140) · [Order-value ranking](https://github.com/MuhammadIbrahimli/basketguard/blob/b099d1ac40525b2a04ae4c0bb9df4302071d4461/python/basketguard_logic.py#L302-L352) · [Alternative supplier selection](https://github.com/MuhammadIbrahimli/basketguard/blob/b099d1ac40525b2a04ae4c0bb9df4302071d4461/python/basketguard_decisions.py#L168-L183). A likely date is an estimate, not supplier-confirmed capacity or delivery.
- **Crew capacity and deadline.** Compare the [6-person, 8-hour plan](https://basketguard.developer.iris-cloud.app/api/basketguard/shift?crew=6&hours=8) with the [2-person, 4-hour plan](https://basketguard.developer.iris-cloud.app/api/basketguard/shift?crew=2&hours=4): inspect today's work, next-shift work and modeled value exposed by waiting. The scheduler sorts by deadline, then dollars protected per crew-hour; the full one-hour supplier call reserves one worker. [Scheduler](https://github.com/MuhammadIbrahimli/basketguard/blob/b099d1ac40525b2a04ae4c0bb9df4302071d4461/python/basketguard_shift.py#L82-L159) · [Native work-order and capacity tests](https://github.com/MuhammadIbrahimli/basketguard/blob/b099d1ac40525b2a04ae4c0bb9df4302071d4461/tests/test_api.py#L164-L196).
- **Purchase, planned dispatch and Undo.** On a fresh shortage issue, choose a Buy option, then check **Done today → Changed fields** and **Documents**. The Workflow creates a native Open purchase order and line with an unsent 850-style JSON / UBL Order draft. When a planning change makes an order newly ready today, it creates native Planned sales shipment records and unsent dispatch drafts (no actual shipped units). Guarded Undo removes the generated records and cancels the drafts if downstream records are still safe to reverse. [Purchase and Undo test](https://github.com/MuhammadIbrahimli/basketguard/blob/b099d1ac40525b2a04ae4c0bb9df4302071d4461/tests/test_api.py#L805-L842) · [Planned dispatch readback and Undo test](https://github.com/MuhammadIbrahimli/basketguard/blob/b099d1ac40525b2a04ae4c0bb9df4302071d4461/tests/test_api.py#L733-L801). These tests use a disposable SCO install, not a real purchase or dispatch.

## The four contest tasks

| Task | Where to see it | How it uses SCO |
|---|---|---|
| 1. Supplier KPIs | Dashboard **Suppliers** panel; [`GET /suppliers/ontime`](https://basketguard.developer.iris-cloud.app/api/basketguard/suppliers/ontime) | Cube over `SC_Data.SupplyShipment`; SCO Business KPI **BG_SupplierOnTime** (on time against the committed date, and against the date CrunchCo asked for) |
| 2. Next lot to pick | Dashboard **Next lot** finder; [`GET /lots/next/PART003`](https://basketguard.developer.iris-cloud.app/api/basketguard/lots/next/PART003) | Reads `SC_Data.ProductInventory`; skips expired lots and lots with fewer than 21 days left (exactly 21 ships), lists every skipped lot with its reason, the last ship day and the zones the item is in |
| 3. Humidity alerts as SCO issues | The damp-air card; [`GET /humidity`](https://basketguard.developer.iris-cloud.app/api/basketguard/humidity), [`GET /zones`](https://basketguard.developer.iris-cloud.app/api/basketguard/zones) | A business service in SCO's production stores the Open-Meteo forecast; an SCO issue KPI raises the issue; SCO issue analysis prices the zone moves |
| 4. Warehouse dashboard | [The live demo](https://basketguard.developer.iris-cloud.app/api/basketguard/) | Five SCO Business KPIs on four analytics cubes; every card is an SCO issue in SCO Workflow; [Power BI report](https://github.com/MuhammadIbrahimli/basketguard/tree/main/bi) |

Dollar figures are estimates from the contest data, and each option says what it assumes. The damp-air figures also rest on a **synthetic** zone logger dataset made for this demo ([`data/own`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/data/own/README.md)); the outside weather is real Open-Meteo data for the replayed days. The [zone accuracy report](https://basketguard.developer.iris-cloud.app/api/basketguard/zones/accuracy) checks the last 48 hours of synthetic logger data that were not used to fit the model. It reports a mean absolute error of 1.4 relative-humidity percentage points over 192 readings across four zones, plus alert misses and false alarms. This is a synthetic backtest, not measured forecast accuracy in a real warehouse.

## What runs in SCO

- **KPIs and issues.** [GetKpiValue](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Util.cls) reads SCO Business KPIs. [UpdateKpiIssues](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Problems.cls) raises native `SC_Data.Issue` records from custom `BGProblem` objects.
- **Analysis and approval.** [RunIssueAnalysis](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Decisions.cls) starts SCO Production’s [DecisionAnalysis BPL](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/BP/DecisionAnalysis.cls) to save `ActionScenarios` and open a task in the Workflow Inbox for BasketGuard Planner. [completeissueworkflow](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Workflow.cls) submits the choice; [CloseIssue](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Decisions.cls) is used only after an explicit administrator opt-out and only for an issue that has not started required Workflow. A missing or failed required task does not authorize a write.
- **Operational records.** The [SCO Data Model API](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/DataApi.cls) writes `ProductInventory`, `PurchaseOrder`, `SupplyShipment` and `SalesShipment` records as applicable. The [change log and Undo](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Decisions.cls) show and reverse recorded changes.
- **Next shift.** The [shift queue](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/live-demo.md#crew-and-supplier-follow-up) fits work to the available crew-hours and can save it as planned SCO work orders. BasketGuard records the expected result in SCO and checks it when the plan reaches the next shift. If the result did not hold, the same issue KPI raises a new issue with fresh options. [The test also checks that a second read does not raise a duplicate](https://github.com/MuhammadIbrahimli/basketguard/blob/ccaa57317969158fc3cde95ad138c57eb07c6371/tests/test_api.py#L854-L877).

**Local operator tools.** On their own SCO install, an administrator can turn on despatch intake, a staged despatch inbox, ReceiptAdvice drafts and a read-only truck timeline. They are off by default and not part of the live demo; see [the guide](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#local-operator-tools-not-in-the-live-demo).

## More verification details

[![One decision in five steps: open the live demo with no login, SCO raised the issue through an issue KPI and prices the options, decide in SCO, one field written to SC_Data, Undo](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/one-decision.png)](https://basketguard.developer.iris-cloud.app/api/basketguard/)

- **Build evidence:** [Public build record](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info) ([compare it with this source](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/build-provenance.md)) · [Passing 1.6.1 CI](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50665600825). CI also [recomputes supplier on-time counts, lot picks and unshippable stock from the original CSVs](https://github.com/MuhammadIbrahimli/basketguard/blob/main/tests/test_oracle.py) and compares them with the API.
- **Saved SCO comparison:** In the demo, open **Check the SCO comparison for this truck**, then **Check this decision**. It checks a [recorded native SCO run](https://github.com/MuhammadIbrahimli/basketguard/blob/main/dashboard/native-sam-current.v1.json) for one Candy Canes case against the current inputs; it does not run a new comparison. The figures estimate packing readiness and purchase cost, not actual dispatches. [Reproduce the case](https://github.com/MuhammadIbrahimli/basketguard/tree/main/examples/native-sam). The [archived run](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/native-sam-receipt.v1.json) is for a different truck.
- **Expiry options in native SCO:** [SCO compared three options in separate snapshots](https://github.com/MuhammadIbrahimli/basketguard/blob/main/dashboard/native-expiry-sam.v1.json): pull expired lots and route near-expiry lots to local sale, pull only expired lots, or leave them. The [test](https://github.com/MuhammadIbrahimli/basketguard/blob/main/examples/native-sam/replay_expiry.py) then applied the recommended option through SCO Workflow, checked the lot changes, and verified that Undo restored them. In the demo, **Check expiry decision** compares that saved result with the current issue and lots; it records no sale.
- **Supplier follow-up:** [The shift queue](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/live-demo.md#crew-and-supplier-follow-up) links tasks to their SCO context. The demo can replay a fictional supplier reply; recording a call alone does not change the ETA. **Preview a sample supplier despatch** uses a different shipment and writes nothing until recorded; **Paste your own UBL despatch** runs your own UBL 2.1 DespatchAdvice (the standard supplier shipping notice) through the same checks ([details](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/live-demo.md#crew-and-supplier-follow-up)).
- **Local receiving proof:** In the [1.6.1 same-truck test](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/native-scheduled-truck-proof.md), SCO Production applied a scheduled UBL notice. Partial receiving then recorded the actual arrival and added 420 accepted units to SCO stock once (440 dispatched, 430 observed, 10 rejected, 10 short). SCO Production produced one unsent UBL ReceiptAdvice draft. This is a synthetic test on a local install, not a live delivery. [Earlier manual-route test](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/native-truck-chain-proof.md).
- **Extra demo checks:** Select **Check everything** to run the server self-checks, then **Reset demo** when finished.

## Run it locally

You need Docker (with Compose) and Git. Clean-install CI runs on Linux (Ubuntu). The same Compose commands are documented for Docker Desktop on Windows and macOS, but those hosts are not covered by that CI.

**Version:** this source, the [Open Exchange listing](https://openexchange.intersystems.com/package/basketguard) and the [public IPM registry](https://pm.community.intersystems.com/packages/basketguard) are all **1.6.1**. The [source at the contest cutoff](https://github.com/MuhammadIbrahimli/basketguard/tree/b099d1ac40525b2a04ae4c0bb9df4302071d4461) is commit `b099d1a`.

```
git clone https://github.com/MuhammadIbrahimli/basketguard
cd basketguard
docker compose up -d --wait
```

The last command pulls the free SCO Community image and, on the first start, compiles BasketGuard, loads the contest data and sets everything up. It returns when BasketGuard is ready (the image download plus about a minute). Then open **http://localhost:42773/api/basketguard/** and log in as `superuser` / `SYS` (a local install is a normal SCO instance, so it asks for the login; only the live demo is open without one). If port 42773 is taken, set `BASKETGUARD_PORT` before the command.

Run the tests inside the container, so you need no Python on your computer. CI runs these exact commands on every push:

```
docker compose exec -T sco /usr/irissys/bin/irispython /opt/basketguard/tests/test_api.py http://localhost:52773
docker compose exec -T sco bash /opt/basketguard/scripts/unit_tests.sh
```

BasketGuard needs Supply Chain Orchestrator, not plain IRIS: it reads SCO's tables, adds SCO custom objects and KPIs, and SCO raises its issues. Other ways to install (IPM, the live demo's image) are in [docs/guide.md](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#install-with-ipm).

## More

- **Articles** on the Developer Community: [Sam's Monday in Supply Chain Orchestrator](https://community.intersystems.com/node/591573), [From a to-do list to a closed issue](https://community.intersystems.com/post/do-list-closed-issue-letting-sam-decide-inside-supply-chain-orchestrator) and [We let strangers paste XML into a live Supply Chain Orchestrator](https://community.intersystems.com/post/we-let-strangers-paste-xml-live-supply-chain-orchestrator-five-gates-keep-it-honest).
- **[docs/guide.md](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md)**: [what Sam sees](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#what-sam-sees-on-monday-morning), [how each task maps to SCO](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#how-each-task-maps-to-sco), [how SCO raises the issues](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#sco-raises-the-issues), [every write, field by field](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#every-write-field-by-field-and-how-sco-reads-it-back), [local operator tools](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#local-operator-tools-not-in-the-live-demo), [tests](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#tests), [the API](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#api), [design notes](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#design-notes), [project layout](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#project-layout) and [how to add a problem kind](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#add-a-problem-kind).
- What changed, version by version: [CHANGELOG.md](https://github.com/MuhammadIbrahimli/basketguard/blob/main/CHANGELOG.md).

## Bonus table

| Bonus | Proof | Added |
|---|---|---|
| Build Your Own Dataset | [`data/own/`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/data/own/README.md): warehouse zones, slotting, humidity limits and 1,344 logger readings, made by [`scripts/make_zone_dataset.py`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/scripts/make_zone_dataset.py); used by [`BasketGuard.Zones`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Zones.cls) and the "Move before the damp spell" panel | + |
| Business Intelligence Visualization | [Power BI supplier report](https://github.com/MuhammadIbrahimli/basketguard/tree/main/bi) | + |
| Embedded Python | [`BasketGuard.Zones`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Zones.cls) (zone fits and move plan), [`BasketGuard.OpenAPI`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/OpenAPI.cls) (spec generator), [`Installer.LoadData`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Installer.cls) with [`scripts/load_data.py`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/scripts/load_data.py), and [`python/basketguard_logic.py`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/python/basketguard_logic.py) for the plan, all run inside IRIS | + |
| Docker Container Usage | [`docker-compose.yml`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docker-compose.yml) with a healthcheck: `docker compose up -d --wait` installs everything from an empty folder and returns when it is ready; tests run inside the container ([Tests](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#tests)). The root [`Dockerfile`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/Dockerfile) builds the one-container image that runs the [live demo](https://basketguard.developer.iris-cloud.app/) | + |
| IPM Package Deployment | [`basketguard` in the public IPM registry](https://pm.community.intersystems.com/packages/basketguard), from [`module.xml`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/module.xml): `zpm "install basketguard"` on an SCO instance, with checks in [Install with IPM](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#install-with-ipm) | + |
| Online Demo | Live on InterSystems Developer Cloud: https://basketguard.developer.iris-cloud.app/ (no login; see [Live demo](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#live-demo-on-intersystems-developer-cloud)), plus a read-only snapshot at https://muhammadibrahimli.github.io/basketguard/ | + |
| Implement an InterSystems Community Idea | [DPI-I-767](https://ideas.intersystems.com/ideas/DPI-I-767): `/api/basketguard/docs` and `/openapi.json`, see [Interactive API docs](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/guide.md#interactive-api-docs-community-idea-dpi-i-767) | + |
| Find a Bug in Supply Chain Orchestrator | [#65](https://github.com/intersystems-community/sco-bug-reports/issues/65) (KPI PUT renames the KPI, 200 on a refused update) and [#66](https://github.com/intersystems-community/sco-bug-reports/issues/66) (KPI with no spec or a missing cube is accepted, then values calls fail with 500) | + |
| Complete the Survey | Survey submitted | + |
| First Article on Developer Community | [Sam's Monday in Supply Chain Orchestrator: KPIs, an issue from the weather, and a plan you can act on](https://community.intersystems.com/node/591573) | + |
| Second Article on Developer Community | [From a to-do list to a closed issue: letting Sam decide inside Supply Chain Orchestrator](https://community.intersystems.com/post/do-list-closed-issue-letting-sam-decide-inside-supply-chain-orchestrator), an English follow-up on SCO issue analysis and workflow (the first article also has a [Spanish translation](https://es.community.intersystems.com/post/el-lunes-de-sam-en-supply-chain-orchestrator-kpi-una-incidencia-por-el-tiempo-y-un-plan-para)) | + |
| Video | [BasketGuard: Chasing a Late Holiday Truck](https://youtu.be/1RyYjA4O750) (YouTube, a screen recording of the live demo) | + |

## Use of AI

This project was built with the help of an AI coding assistant, as the contest rules allow. The design, code and documentation were written with AI assistance. Every number quoted above was checked against the running system by the tests in `tests/`.

## License

MIT. The CrunchCo dataset in `data/` is © InterSystems Corporation under the MIT License.
