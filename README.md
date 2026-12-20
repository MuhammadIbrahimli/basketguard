# BasketGuard

[![Clean install and tests](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml/badge.svg)](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml)

BasketGuard is Sam's warehouse shift sheet inside InterSystems Supply Chain Orchestrator (SCO).

- **What changed:** The Cocoa Ridge truck due December 8 still hasn't arrived in the Monday, December 14 snapshot. It carries 440 Candy Canes.
- **Do now:** [Open the live demo](https://basketguard.developer.iris-cloud.app/api/basketguard/), then **Review first decision**. Ask the supplier for December 14, not the estimated December 15. SCO records the request; it does not contact the supplier or confirm delivery.
- **Orders affected:** 23 store orders worth **$1,994.58** are waiting for 50 more Candy Canes. These are contest-sample order values, not measured savings.

SCO shows the options and records the chosen action. **Undo** puts the changed fields back.

## Judge Verification

[Live demo](https://basketguard.developer.iris-cloud.app/api/basketguard/) · [Previous 1.6.0 decision and Undo, matched Dec 20, 2026 at 16:51 UTC](docs/native-decision-proof.md#verified-final-runtime-december-20-2026-1651-utc) · [Live build record](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info) · [1.6.0 verification CI](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50651608991) · [Separate 1.6.0 local same-truck test](docs/native-truck-chain-proof.md). No demo seat required to check the proof. The historical match is for 1.6.0, not the 1.6.1 build. The live build record is read-only; the native write and Undo in that proof ran on a fresh test install. [Separate saved SCO scenario comparison](dashboard/native-sam-current.v1.json): sampled warehouse inputs, capture time (UTC), snapshot IDs and input digest. The demo shows it only when the case matches; it is not a fresh live run. The [older comparison](docs/native-sam-receipt.v1.json) used a different truck.

[![One decision in five steps: open the live demo with no login, SCO raised the issue through an issue KPI and prices the options, decide in SCO, one field written to SC_Data, Undo](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/one-decision.png)](https://basketguard.developer.iris-cloud.app/api/basketguard/)

**Try the first decision** on the [live demo](https://basketguard.developer.iris-cloud.app/api/basketguard/) (no login; up to three visitors can make changes at a time):

1. On the **Candy Canes (12 ct) short** card, keep **Chase Cocoa Ridge Chocolatiers' late truck**, write why, and press **Decide and close the issue**.
2. Under **Done today**, open **Changed fields** to see the requested arrival. Optionally, replay a **fictional** supplier reply on that same truck. Press **Undo** to reverse the recorded changes.
3. Press **Check everything** to run every self-check, then **Reset demo**.

If all three warehouse copies are busy, visit the [read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) or use [Judge Verification](#judge-verification).

**Compare options for this shortage.** In the demo, open **Check the SCO comparison for this truck**, then press **Check this decision** to see whether a recorded native SCO run matches the current issue and warehouse inputs. It covers one measured Candy Canes case. If the issue or its inputs change, those results are not shown as current. The button checks a saved run; it does not start one, contact a supplier, or commit an order. The numbers model packing readiness and purchase cost, not actual dispatches. [Reproduce this case](examples/native-sam/) or read the [decision-keyed results](dashboard/native-sam-current.v1.json). The [earlier archived run](docs/native-sam-receipt.v1.json) covers a different truck.

The [shift queue](docs/live-demo.md#crew-and-supplier-follow-up) links each task to its SCO context. Recording a call confirms only that the operator reports making it; it does not send a message or change an ETA.

**Preview a sample supplier despatch** shows a separate shipment, not a reply to your chase request. Preview writes nothing and the demo sends nothing to a supplier. A [separate local SCO test](docs/native-truck-chain-proof.md) follows one synthetic truck through an ETA amendment, Workflow and receiving.

[Demo video](https://youtu.be/S-8VVTNGVic) · [Project page](https://muhammadibrahimli.github.io/basketguard/home/) · [Read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) · [API docs](https://basketguard.developer.iris-cloud.app/api/basketguard/docs) · [Run it locally](#run-it-locally)

## The four contest tasks

| Task | Where to see it | How it uses SCO |
|---|---|---|
| 1. Supplier KPIs | Dashboard **Suppliers** panel; [`GET /suppliers/ontime`](https://basketguard.developer.iris-cloud.app/api/basketguard/suppliers/ontime) | Cube over `SC_Data.SupplyShipment`; SCO Business KPI **BG_SupplierOnTime** (on time against the committed date, and against the date CrunchCo asked for) |
| 2. Next lot to pick | Dashboard **Next lot** finder; [`GET /lots/next/PART003`](https://basketguard.developer.iris-cloud.app/api/basketguard/lots/next/PART003) | Reads `SC_Data.ProductInventory`; skips expired lots and lots with fewer than 21 days left (exactly 21 ships), lists every skipped lot with its reason, the last ship day and the zones the item is in |
| 3. Humidity alerts as SCO issues | The damp-air card; [`GET /humidity`](https://basketguard.developer.iris-cloud.app/api/basketguard/humidity), [`GET /zones`](https://basketguard.developer.iris-cloud.app/api/basketguard/zones) | A business service in SCO's production stores the Open-Meteo forecast; an SCO issue KPI raises the issue; SCO issue analysis prices the zone moves |
| 4. Warehouse dashboard | [The live demo](https://basketguard.developer.iris-cloud.app/api/basketguard/) | Five SCO Business KPIs on four analytics cubes; every card is an SCO issue in SCO Workflow; [Power BI report](https://github.com/MuhammadIbrahimli/basketguard/tree/main/bi) |

Dollar figures are estimates from the contest data, and each option says what it assumes. The damp-air figures also rest on a **synthetic** zone logger dataset made for this demo ([`data/own`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/data/own/README.md)); the outside weather is real Open-Meteo data for the replayed days.

## What runs in SCO

- **KPIs and issues.** [GetKpiValue](src/BasketGuard/Util.cls) reads SCO Business KPIs. [UpdateKpiIssues](src/BasketGuard/Problems.cls) raises native `SC_Data.Issue` records from custom `BGProblem` objects.
- **Analysis and approval.** [RunIssueAnalysis](src/BasketGuard/Decisions.cls) starts SCO Production’s [DecisionAnalysis BPL](src/BasketGuard/BP/DecisionAnalysis.cls) to save `ActionScenarios` and open a task in the Workflow Inbox for BasketGuard Planner. [completeissueworkflow](src/BasketGuard/Workflow.cls) submits the choice; [CloseIssue](src/BasketGuard/Decisions.cls) is used only after an explicit administrator opt-out and only for an issue that has not started required Workflow. A missing or failed required task does not authorize a write.
- **Operational records.** The [SCO Data Model API](src/BasketGuard/DataApi.cls) writes `ProductInventory`, `PurchaseOrder`, `SupplyShipment` and `SalesShipment` records as applicable. The [change log and Undo](src/BasketGuard/Decisions.cls) show and reverse recorded changes.

**Local operator tools (1.6.1).** After explicit setup, an authorized operator can [approve and stage a despatch notice](docs/staged-despatch-inbox.md) for a scheduled IRIS task to apply through SCO Production. An explicit request can [prepare one local ReceiptAdvice draft](examples/receipt-advice/README.md) from the matched despatch and recorded receipt. Nothing is sent. The [read-only truck timeline](docs/partner-intake.md#read-the-history-of-one-exact-audited-truck-locally) shows one exact shipment and selected audited Issue; it does not assume that a revised ETA means stock arrived. These tools are not public demo actions.

## Run it locally

You need Docker (with Compose) and Git. Clean-install CI runs on Linux (Ubuntu). The same Compose commands are documented for Docker Desktop on Windows and macOS, but those hosts are not covered by that CI.

**Version check:** This source/Compose build is **1.6.1**. The [Open Exchange listing](https://openexchange.intersystems.com/package/basketguard) remains **1.6.0** until separately released by the owner. The [public IPM registry](https://pm.community.intersystems.com/packages/basketguard) serves **1.5.0**.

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

BasketGuard needs Supply Chain Orchestrator, not plain IRIS: it reads SCO's tables, adds SCO custom objects and KPIs, and SCO raises its issues. Other ways to install (IPM, the live demo's image) are in [docs/guide.md](docs/guide.md#install-with-ipm).

## More

- **Articles** on the Developer Community: [Sam's Monday in Supply Chain Orchestrator](https://community.intersystems.com/node/591573), [From a to-do list to a closed issue](https://community.intersystems.com/post/do-list-closed-issue-letting-sam-decide-inside-supply-chain-orchestrator) and [We let strangers paste XML into a live Supply Chain Orchestrator](https://community.intersystems.com/post/we-let-strangers-paste-xml-live-supply-chain-orchestrator-five-gates-keep-it-honest).
- **[docs/guide.md](docs/guide.md)**: [what Sam sees](docs/guide.md#what-sam-sees-on-monday-morning), [how each task maps to SCO](docs/guide.md#how-each-task-maps-to-sco), [how SCO raises the issues](docs/guide.md#sco-raises-the-issues), [every write, field by field](docs/guide.md#every-write-field-by-field-and-how-sco-reads-it-back), [supplier despatch intake](docs/guide.md#partner-despatch-advice-intake-local-operator), [tests](docs/guide.md#tests), [the API](docs/guide.md#api), [design notes](docs/guide.md#design-notes), [project layout](docs/guide.md#project-layout) and [how to add a problem kind](docs/guide.md#add-a-problem-kind).
- What changed, version by version: [CHANGELOG.md](https://github.com/MuhammadIbrahimli/basketguard/blob/main/CHANGELOG.md).

## Bonus table

| Bonus | Proof | Added |
|---|---|---|
| Build Your Own Dataset | [`data/own/`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/data/own/README.md): warehouse zones, slotting, humidity limits and 1,344 logger readings, made by [`scripts/make_zone_dataset.py`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/scripts/make_zone_dataset.py); used by [`BasketGuard.Zones`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Zones.cls) and the "Move before the damp spell" panel | + |
| Business Intelligence Visualization | [Power BI supplier report](https://github.com/MuhammadIbrahimli/basketguard/tree/main/bi) | + |
| Embedded Python | [`BasketGuard.Zones`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Zones.cls) (zone fits and move plan), [`BasketGuard.OpenAPI`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/OpenAPI.cls) (spec generator), [`Installer.LoadData`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/src/BasketGuard/Installer.cls) with [`scripts/load_data.py`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/scripts/load_data.py), and [`python/basketguard_logic.py`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/python/basketguard_logic.py) for the plan, all run inside IRIS | + |
| Docker Container Usage | [`docker-compose.yml`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/docker-compose.yml) with a healthcheck: `docker compose up -d --wait` installs everything from an empty folder and returns when it is ready; tests run inside the container ([Tests](docs/guide.md#tests)). The root [`Dockerfile`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/Dockerfile) builds the one-container image that runs the [live demo](https://basketguard.developer.iris-cloud.app/) | + |
| IPM Package Deployment | [`basketguard` in the public IPM registry](https://pm.community.intersystems.com/packages/basketguard), from [`module.xml`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/module.xml): `zpm "install basketguard"` on an SCO instance, with checks in [Install with IPM](docs/guide.md#install-with-ipm) | + |
| Online Demo | Live on InterSystems Developer Cloud: https://basketguard.developer.iris-cloud.app/ (no login; see [Live demo](docs/guide.md#live-demo-on-intersystems-developer-cloud)), plus a read-only snapshot at https://muhammadibrahimli.github.io/basketguard/ | + |
| Implement an InterSystems Community Idea | [DPI-I-767](https://ideas.intersystems.com/ideas/DPI-I-767): `/api/basketguard/docs` and `/openapi.json`, see [Interactive API docs](docs/guide.md#interactive-api-docs-community-idea-dpi-i-767) | + |
| Find a Bug in Supply Chain Orchestrator | [#65](https://github.com/intersystems-community/sco-bug-reports/issues/65) (KPI PUT renames the KPI, 200 on a refused update) and [#66](https://github.com/intersystems-community/sco-bug-reports/issues/66) (KPI with no spec or a missing cube is accepted, then values calls fail with 500) | + |
| Complete the Survey | Survey submitted | + |
| First Article on Developer Community | [Sam's Monday in Supply Chain Orchestrator: KPIs, an issue from the weather, and a plan you can act on](https://community.intersystems.com/node/591573) | + |
| Second Article on Developer Community | [From a to-do list to a closed issue: letting Sam decide inside Supply Chain Orchestrator](https://community.intersystems.com/post/do-list-closed-issue-letting-sam-decide-inside-supply-chain-orchestrator), an English follow-up on SCO issue analysis and workflow (the first article also has a [Spanish translation](https://es.community.intersystems.com/post/el-lunes-de-sam-en-supply-chain-orchestrator-kpi-una-incidencia-por-el-tiempo-y-un-plan-para)) | + |
| Video | [BasketGuard: From Stock Shortage to Closed SCO Issue & Back](https://youtu.be/S-8VVTNGVic) (YouTube, a screen recording of the live demo) | + |

## Use of AI

This project was built with the help of an AI coding assistant, as the contest rules allow. The design, code and documentation were written with AI assistance. Every number quoted above was checked against the running system by the tests in `tests/`.

## License

MIT. The CrunchCo dataset in `data/` is © InterSystems Corporation under the MIT License.
