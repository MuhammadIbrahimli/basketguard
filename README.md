# BasketGuard

[![Clean install and tests](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml/badge.svg)](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml) A clean install and all tests run on every push.

**TL;DR:** BasketGuard turns InterSystems Supply Chain Orchestrator into Sam's Monday-morning shipping sheet. Each problem becomes a real SCO issue, SCO's issue analysis prices the options, and Sam's choice is carried out field by field with **Undo**. The first decision on Monday, December 14: 23 store orders wait for 50 more Candy Canes, and a Cocoa Ridge Chocolatiers truck with 440 of them was expected on December 8 and has not arrived. Sam chases that truck.

[![One decision in five steps: open the live demo with no login, SCO raised the issue through an issue KPI and prices the options, decide in SCO, one field written to SC_Data, Undo](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/one-decision.png)](https://basketguard.developer.iris-cloud.app/api/basketguard/)

**Try it in 60 seconds** on the [live demo](https://basketguard.developer.iris-cloud.app/) (no login, every button works):

1. Under **Do this first**, on the **Candy Canes (12 ct) short** card, keep **Chase Cocoa Ridge Chocolatiers' late truck**, write why, and press **Decide and close the issue**.
2. Under **Done today**, open **Changed fields** to see what SCO recorded. Press **Undo**: the request is removed and SCO opens a linked issue again.
3. Press **Check everything** to see every check pass, then **Reset demo**.

[Project page](https://muhammadibrahimli.github.io/basketguard/home/) · [Demo video](https://youtu.be/S-8VVTNGVic) · [Read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) · [Install with one command](#run-it-locally) · [Where to look, by what judges check](#where-to-look-by-what-judges-check)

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

**Needs Supply Chain Orchestrator, not plain IRIS.** BasketGuard reads SCO's own tables (`SC_Data`), adds SCO custom objects and KPIs, and SCO raises its issues, so it does not run on a plain InterSystems IRIS instance. IPM install also needs an SCO instance, see [Install with IPM](docs/guide.md#install-with-ipm). `./scripts/install.sh` does the same as the compose command with friendlier messages, and `BASKETGUARD_REINSTALL=1 ./scripts/install.sh` runs the setup again after a `git pull`.

**Quickest look without Git** (about 10 minutes to build): `docker build -t basketguard https://github.com/MuhammadIbrahimli/basketguard.git && docker run -p 42773:52773 basketguard`, then open http://localhost:42773/ (no login, the same image as the live demo).

**Planning boundary.** The contest SCO image has requested and committed store ship dates, not a separate planned ship date. BasketGuard does not overwrite a customer's request or promise. The contest dataset has no local-sales customer/destination, so lots marked for local sales are not turned into a native shipment with invented data. Draft JSON is for review, not a standards-validated X12 envelope; nothing is sent.

**Articles** on the InterSystems Developer Community: [Sam's Monday in Supply Chain Orchestrator: KPIs, an issue from the weather, and a plan you can act on](https://community.intersystems.com/node/591573) ([Spanish translation](https://es.community.intersystems.com/post/el-lunes-de-sam-en-supply-chain-orchestrator-kpi-una-incidencia-por-el-tiempo-y-un-plan-para)), [From a to-do list to a closed issue: letting Sam decide inside Supply Chain Orchestrator](https://community.intersystems.com/post/do-list-closed-issue-letting-sam-decide-inside-supply-chain-orchestrator) and [We let strangers paste XML into a live Supply Chain Orchestrator. Five gates keep it honest.](https://community.intersystems.com/post/we-let-strangers-paste-xml-live-supply-chain-orchestrator-five-gates-keep-it-honest)

## Where to look, by what judges check

| What you are judging | Where to see it | How long |
|---|---|---|
| **Uses SCO itself, not a copy of its data** | Live demo, **Do this first**: each card is a real SCO issue that SCO raised itself, through an issue KPI, and that waits in SCO workflow ([how](docs/guide.md#sco-raises-the-issues)). Decide, then open **Changed fields** to see the native SCO records it wrote; **Undo** restores them and SCO reopens a linked issue. Field-by-field list: [Every write](docs/guide.md#every-write-field-by-field-and-how-sco-reads-it-back); SCO's own records without a login: [`/api/basketguard/sco/issues`](https://basketguard.developer.iris-cloud.app/api/basketguard/sco/issues) | 1 min |
| **Supplier documents in, native SCO records out** | Live demo, **Preview a new supplier despatch**: preview the UBL 2.1 sample, record it, Undo. Then **Paste your own UBL despatch** and edit the quantity or dates: the same strict checks run on your document | 2 min |
| **What happens after the decision** | Live demo, **Your crew today**: the recommended work fitted into 6 people × 8 hours, saved as SCO work orders. Under **Done today**: what each decision promised for the next shift; choose *Move only the worst items*, press **Move the plan date … and check**, and SCO raises a follow-up issue ([how](docs/guide.md#after-the-decision-the-crew-plan-and-the-follow-up-check)) | 2 min |
| **Analytics and KPIs** | The five tiles under **Do this first** are SCO Business KPIs (names under each tile); four SCO analytics cubes back them; [Power BI report](https://github.com/MuhammadIbrahimli/basketguard/tree/main/bi) | 1 min |
| **Real problem, real decision** | The first line of the dashboard: one decision in Sam's words, then three priced options per problem; the humidity forecast is turned into a zone-by-zone move plan using our synthetic sample [logger dataset](https://github.com/MuhammadIbrahimli/basketguard/blob/main/data/own/README.md) | 30 s |
| **Easy to install and verify** | [One command](#run-it-locally) with Docker, then `tests/test_api.py`; the badge above runs the same clean install on every push. On the live demo, **Check everything** runs the checks on the server | 3 min |
| **Developer experience** | [Interactive API docs](https://basketguard.developer.iris-cloud.app/api/basketguard/docs) generated from the code (Community idea DPI-I-767), `zpm "install basketguard"`, embedded Python inside IRIS | 1 min |
| **Safe to try** | Three separate SCO warehouses on the live demo, **Undo** on every write, **Reset demo**, and a [read-only snapshot](https://muhammadibrahimli.github.io/basketguard/) when all three are busy | — |

![Judge path at the top of the live dashboard](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/judge-path.png)

![A pasted UBL despatch with 40 units, recorded in SCO and ready to undo](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/own-despatch.png)

What changed, version by version: [CHANGELOG.md](https://github.com/MuhammadIbrahimli/basketguard/blob/main/CHANGELOG.md).

## More

Everything else is in **[docs/guide.md](docs/guide.md)**:

- [What Sam sees on Monday morning](docs/guide.md#what-sam-sees-on-monday-morning) and [after the decision](docs/guide.md#after-the-decision-the-crew-plan-and-the-follow-up-check)
- [How each task maps to SCO](docs/guide.md#how-each-task-maps-to-sco) and [how SCO raises the issues](docs/guide.md#sco-raises-the-issues)
- [Every write, field by field](docs/guide.md#every-write-field-by-field-and-how-sco-reads-it-back) ([docs/sco-writes.md](docs/sco-writes.md))
- [The zone-by-zone humidity plan](docs/guide.md#zone-by-zone-humidity-plan-our-own-synthetic-sample-dataset), [Power BI](docs/guide.md#power-bi-report), [partner despatch intake](docs/guide.md#partner-despatch-advice-intake-local-operator)
- [Tests](docs/guide.md#tests), [install with IPM](docs/guide.md#install-with-ipm), [the API](docs/guide.md#api) ([docs/api.md](docs/api.md)), [design notes](docs/guide.md#design-notes), [project layout](docs/guide.md#project-layout)
- [Add a problem kind](docs/guide.md#add-a-problem-kind): the five files a new kind touches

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
