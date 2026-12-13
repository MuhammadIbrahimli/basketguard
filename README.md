# BasketGuard

**TL;DR:** BasketGuard turns CrunchCo's supply chain data into a Monday-morning plan for Sam, the warehouse manager. One command sets up InterSystems Supply Chain Orchestrator with the contest data. It then adds four SCO analytics cubes, five SCO Business KPIs, a next-lot REST API, an hourly humidity feed that opens SCO issues, and a one-page dashboard that starts with **"Do this first"**.

```bash
./scripts/install.sh          # about 3 minutes on the first run (image pull not counted)
# then open http://localhost:52773/api/basketguard/   (login superuser / SYS)
```

## What Sam sees on Monday morning

As of Monday, December 14, 2026 (the contest snapshot), the dashboard opens with:

1. **Do this first.** *Candy Canes (12 ct): 50 units short for 23 store orders worth $1,994.58. Ask Golden Oven Bakery to speed up the open PO due 2026-12-15 (290 units). For extra units, Cocoa Ridge Chocolatiers has the best on-time record.* After that come 127 store orders already past their ship date ($8,008.39), with the store that has the most waiting, and the lots that can no longer ship.
2. **Five KPI tiles** from SCO Business KPIs: supplier on-time %, % of stock that can no longer ship, late store orders, value of those orders, and peak humidity over the next 48 hours.
3. **Humidity** for the next 72 hours with the alert line. The SCO issue the feed opened is shown under the chart.
4. **Baskets at risk.** Each short part, the orders and dollars it blocks, and the next delivery. Delivery dates are *likely* dates: the supplier's promise plus that supplier's average delay so far.
5. **Supplier scorecard** with on-time bars and shipments in transit past their promised date.
6. **Next lot to pick.** Choose an item and get the lot to pack first, plus the lots that were skipped and why.
7. **Revenue by basket**, shipped and still open, and the **lots that cannot ship** because they are expired or expire within 21 days.

An **As of** date at the top lets Sam replay any day. Changing it rebuilds the cubes, so the KPIs and the plan always agree.

## How each task maps to SCO

| Task | What BasketGuard adds | SCO / IRIS features used |
|---|---|---|
| 1. Supplier performance KPI | Cube `BGSupplierDelivery` over `SC_Data.SupplyShipment` (on time = arrived on or before the committed day). KPI **BG_SupplierOnTime** (percentage, breaks down by `supplier`). `GET /api/basketguard/suppliers/ontime` adds average days late, shipments in transit past their promise, and open POs per supplier. | Analytics cube, Business KPI (`/api/SC/scbi/v1/kpi`) |
| 2. Next-expiring lot API | `GET /api/basketguard/lots/next/{item}?location=&asOf=&windowDays=21` returns the in-stock lot that expires next. It skips expired lots and lots expiring within the ship window, and lists each skipped lot with its reason. It returns 404 when there is no stock. | SCO inventory data (`SC_Data.ProductInventory`), IRIS REST (`%CSP.REST`) |
| 3. Humidity alerts | Business service **BasketGuard.Weather** is added to SCO's production and runs every hour. It pulls the Open-Meteo hourly forecast for the warehouse's coordinates, stores readings in `BasketGuard_Data.HumidityReading` and feeds cube `BGHumidity`. When the 48-hour peak reaches the threshold (80%), it opens one SCO **Issue** (category *Humidity*, severity by peak level, urgency by hours to peak) with the soft-goods stock at risk. It never opens duplicates. KPI **BG_WarehouseHumidity** has watch and warning thresholds. | Data Integration (interoperability production), Business KPI, Issue Management (`SC_Data.Issue`, visible in `/api/SC/scdata/v1/issues`) |
| 4. Warehouse dashboard | Cubes `BGLotFreshness` and `BGOrderService`. KPIs **BG_UnshippableStock**, **BG_LateStoreOrders** (by store) and **BG_LateOrderValue**. `GET /api/basketguard/monday` returns the plan. The dashboard page is served by the same REST app. | Analytics cubes, Business KPIs, dashboard |

The five KPIs are ordinary SCO Business KPIs, so they also appear in SCO's own KPI list and can be used by SCO's issue and workflow tools.

## Install

You need Docker with Compose. The script uses the same images as the contest setup:
`intersystems/supplychainorchestrator-community:2026.1-1.7.3` and `intersystems/webgateway:2026.1`.

```bash
git clone https://github.com/MuhammadIbrahimli/basketguard && cd basketguard
./scripts/install.sh
python3 tests/test_api.py      # 22 end-to-end checks, standard library only
node tests/dashboard_smoke.js  # optional: runs the dashboard script against the live API
```

`install.sh` starts the containers, waits for IRIS, and compiles the classes in `src/`. It then loads the 17 contest CSVs into `SC_Data` (row counts are checked against the files), builds the cubes, creates the `/api/basketguard` web app, adds the weather service to the running production, and creates the KPIs. Re-running it is safe.

Ports: 52773 (web) and 1972 (IRIS). Data is kept in `./.iris-data`.

## API

All routes are under `/api/basketguard` and use IRIS password authentication.

| Route | Returns |
|---|---|
| `GET /` | the dashboard |
| `GET /monday` | the plan: headline numbers, actions, shortages, orders at risk, late orders by store, expiring lots, suppliers |
| `GET /lots/next/{item}` | next lot to pick, with the skipped lots |
| `GET /suppliers/ontime` | supplier scorecard |
| `GET /humidity` · `POST /humidity/poll` | readings and open issues · fetch now (`?source=file` uses the sample) |
| `GET /kpi/{name}` | value of a `BG_` KPI from SCO (`?expandDimension=`) |
| `GET /revenue` · `GET /items` | revenue by basket · items for the lot finder |
| `GET /asof` · `PUT /asof` | the as-of date (`{"asOf":"2026-12-14"}`), which rebuilds the cubes |

## Design notes

- **Dates.** The contest data is a snapshot from Friday, December 11, 2026, so the default as-of date is the following Monday, December 14. "Late" compares whole days: an order due today is not late yet.
- **Ship window.** A lot is shippable only if it expires more than 21 days after the as-of date. The same rule is used by the lot API, the unshippable-stock KPI, and the plan.
- **Shortages.** Basket orders are exploded through the bill of materials. Shippable stock is then given to open store orders in ship-date order, and an order is at risk if any part is short. Inbound stock counts at its likely arrival date: the shipment's ETA, or for an open PO, the requested date plus that supplier's average delay.
- **Weather.** Readings are stored in UTC. The dashboard shows warehouse time (America/New_York). If the weather service can't be reached, the feed uses `weather/sample-open-meteo.json`. That file is **made-up sample data** in Open-Meteo's format with a damp spell that peaks at 93%, so the issue flow can be shown offline. It is marked as a sample in the file and on the dashboard.

## Project layout

```
src/BasketGuard/   ObjectScript: cubes, REST API, lot logic, weather service, installer
python/            plan and scorecard logic (embedded Python)
scripts/           install.sh, load_data.py, dev_sync.sh
kpi/               SCO Business KPI definitions (JSON)
dashboard/         single-page dashboard (plain HTML, JS and SVG; nothing loaded from outside)
weather/           sample weather file (made-up data, see above)
data/              contest dataset (MIT, InterSystems; see data/LICENSE-dataset)
tests/             end-to-end API tests and a dashboard smoke test
```

## Use of AI

This project was built with the help of an AI coding assistant, as the contest rules allow. The design, code and documentation were written with AI assistance. Every number quoted above was checked against the running system by the tests in `tests/`.

## License

MIT. The CrunchCo dataset in `data/` is © InterSystems Corporation under the MIT License.
