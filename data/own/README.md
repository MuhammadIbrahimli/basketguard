# BasketGuard's own dataset: warehouse zones

The contest data gives one humidity number for the whole CrunchCo Distribution Center
(`LOC-WARE-001`). Inside a real warehouse the dock bays breathe outside air every time a
door opens, while a dehumidified mezzanine barely moves. This dataset describes the
warehouse at zone level so BasketGuard can tell Sam *which* stock to move, not just that
the air will be damp.

It was authored for BasketGuard and is **synthetic**: no real warehouse or sensor produced
it. `scripts/make_zone_dataset.py` writes it from a fixed seed, so running the script again
gives byte-identical files.

| File | Rows | What it holds |
|---|---|---|
| `zones.csv` | 4 | Storage zones of `LOC-WARE-001`: name, near dock doors, dehumidifier, free capacity in units |
| `zoneSlotting.csv` | 23 | Share of each component's (`PART001`–`PART016`) warehouse stock that sits in each zone |
| `humidityLimits.csv` | 9 | Highest indoor relative humidity (%) for each product family in `products.csv`, and what goes wrong above it |
| `zoneReadings.csv` | 1,344 | Hourly readings, Nov 30 – Dec 13 2026, warehouse local time: indoor RH of each zone's logger and outside RH from a rooftop logger |

How the readings were made: outside humidity is a daily cycle (dampest before dawn), two
damp weather fronts and a bounded random drift. Each zone's indoor value is
`base + gain × outside + noise`, with a different base and gain per zone. BasketGuard does
not read those parameters: it learns them back from the readings with a least-squares fit
(`BasketGuard.Zones`, Embedded Python) and reports the fit quality (R²) next to each zone.

The humidity limits are BasketGuard's working limits for this demo, not food-safety rules.

Where it is used:

- `BasketGuard.Zones.Load()` loads the files into `BasketGuard_Data.Zone`, `ZoneSlot`,
  `ZoneReading` and `HumidityLimit` during setup.
- `GET /api/basketguard/zones` applies each zone's fitted line to the forecast peak outside
  humidity for the next 48 hours, joins the result with SCO's `ProductInventory` and
  `Product` tables, and lists the stock that will sit above its limit with where to move it
  (driest zone first, within free capacity). `?outdoorPeak=95` answers "what if".
- The SCO humidity Issue that BasketGuard opens carries the move as `zonePlan` in its
  `issueData`.
- The dashboard's "Move before the damp spell" panel shows the plan.

License: MIT, same as the rest of BasketGuard.
