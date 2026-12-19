# BasketGuard REST API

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
| `GET /shift` · `POST /shift` · `DELETE /shift` | the recommended work fitted into today's crew and shift (`?crew=6&hours=8`) · save it as SCO work orders (custom object `BGWorkOrder`) · remove them |
| `GET /zones/accuracy` | held-out logger errors and above/below-limit checks per zone |
| `GET /shortages/whatif` | what if more of a short part arrives: which store orders can ship, and when (`?part=PART001&units=50&arrives=2026-12-16`) |
| `GET /demo/state` | read-only shared-demo idle window and last visitor change |
| `GET /decisions` | open SCO issues, priced options, workflow status, and decisions made in the last 24 hours |
| `POST /decisions/{uid}` | select an SCO option (`{"option":1,"why":"..."}`); an asynchronous workflow submission returns 202 |
| `POST /decisions/{uid}/undo` | restore saved values, record who undid the decision, and open a linked SCO issue; optional `{"why":"..."}` |
| `GET /decisions/{uid}/documents/{docId}` | Download an active, unsent 850- or 856-style JSON draft; returns 404 after Undo or Reset. |
| `GET /selftest` | the checks behind "Check everything", with pass, fail or skipped |
| `GET /sco/{entity}` | SCO's own Data API answer for `issues`, `bgproblems`, `bgzones`, `bgzoneslots`, `bgzonereadings`, `bgweatherreadings`, `bghumiditylimits`, `bgworkorders`, `bgexpectations`, `purchaseorders`, `purchaseorderlines`, `supplyshipments` or `salesshipments`, read-only (no login on the live demo) |
| `GET /sco/{entity}/{uid}` | one record from SCO's own Data API |
| `POST /demo/reset` | put stock, zones, decisions and the date back as installed |
| `GET /asof` · `PUT /asof` | the as-of date (`{"asOf":"2026-12-14"}`), which rebuilds the cubes |
| `GET /openapi.json` · `GET /docs` | OpenAPI 3.0.3 for this API (or `?class=` any REST class) · interactive explorer |

The full, always-current list is at `/api/basketguard/docs`.
