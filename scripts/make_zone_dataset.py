"""Build BasketGuard's own warehouse-zone dataset (data/own/*.csv).

The contest data has one humidity number for the whole warehouse. Real warehouses
are not that even: the dock bays breathe outside air every time a door opens, while
a mezzanine with a dehumidifier barely moves. This script writes a small, authored
dataset that describes four storage zones of the CrunchCo Distribution Center
(LOC-WARE-001), where each component is slotted, the humidity limit of each product
family, and two weeks of hourly indoor readings from one logger per zone, next to a
rooftop logger for outside air.

The readings are synthetic: a seeded random walk for outside air and a per-zone
response (indoor = base + gain * outdoor + noise) that BasketGuard has to learn back
from the data. Run it again and you get byte-identical files.

    python3 scripts/make_zone_dataset.py            # writes data/own/
"""
import csv
import math
import os
import random
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "data", "own")
SEED = 20261214
START = datetime(2026, 11, 30, 0, 0)   # warehouse local time (America/New_York)
HOURS = 14 * 24

# zone id, name, near dock doors, dehumidifier, free capacity (units), base, gain, noise
ZONES = [
    ("Z-DOCK-A", "Dock A, beside bay doors 1-4", "Y", "N", 2000, 12.0, 0.75, 2.5),
    ("Z-AISLE-B", "Aisle B, middle racking", "N", "N", 8000, 22.0, 0.40, 2.0),
    ("Z-MEZZ-C", "Mezzanine C, dehumidified cage", "N", "Y", 15000, 30.0, 0.20, 1.2),
    ("Z-PACK-D", "Packing area D, near the kitting tables", "N", "N", 3000, 18.0, 0.55, 2.2),
]

# Where each component sits (share of its warehouse stock per zone).
SLOTTING = {
    "PART001": [("Z-AISLE-B", 1.0)],
    "PART002": [("Z-AISLE-B", 0.5), ("Z-MEZZ-C", 0.5)],
    "PART003": [("Z-MEZZ-C", 0.5), ("Z-AISLE-B", 0.5)],
    "PART004": [("Z-DOCK-A", 0.5), ("Z-AISLE-B", 0.5)],
    "PART005": [("Z-PACK-D", 1.0)],
    "PART006": [("Z-DOCK-A", 1.0)],
    "PART007": [("Z-MEZZ-C", 1.0)],
    "PART008": [("Z-MEZZ-C", 0.7), ("Z-AISLE-B", 0.3)],
    "PART009": [("Z-AISLE-B", 1.0)],
    "PART010": [("Z-PACK-D", 0.5), ("Z-AISLE-B", 0.5)],
    "PART011": [("Z-AISLE-B", 1.0)],
    "PART012": [("Z-AISLE-B", 1.0)],
    "PART013": [("Z-DOCK-A", 1.0)],
    "PART014": [("Z-PACK-D", 1.0)],
    "PART015": [("Z-DOCK-A", 0.3), ("Z-PACK-D", 0.2), ("Z-AISLE-B", 0.5)],
    "PART016": [("Z-DOCK-A", 1.0)],
}

# Product family (products.csv "Family") -> highest indoor relative humidity (%) it
# should sit in for more than a few hours, and why. These are BasketGuard's own
# working limits for this demo, not food-safety rules.
LIMITS = [
    ("Popcorn", 60, "Caramel coating turns sticky"),
    ("Pretzels", 65, "Pretzels go soft, chocolate coating blooms"),
    ("Peppermint", 65, "Candy canes absorb water and turn tacky"),
    ("Baked", 68, "Cookies and gingerbread lose their snap"),
    ("Cocoa", 70, "Powder cakes in the sachets"),
    ("Roasted", 70, "Nuts lose crunch"),
    ("Confection", 72, "Sugar bloom on chocolate"),
    ("Bars", 75, "Bars soften"),
    ("Packaging", 80, "Cardboard boxes lose stiffness, ribbons curl"),
]


def outdoor_series(rng):
    """Hourly outside relative humidity: daily cycle plus two damp fronts."""
    values, drift = [], 0.0
    for h in range(HOURS):
        t = START + timedelta(hours=h)
        daily = 9 * math.cos((t.hour - 5) / 24 * 2 * math.pi)   # dampest before dawn
        front = 0.0
        for centre, width, height in ((3.5 * 24, 30, 22), (10 * 24, 40, 26)):
            front += height * math.exp(-((h - centre) / width) ** 2)
        drift = max(-8, min(8, drift + rng.gauss(0, 0.8)))
        values.append(max(25.0, min(99.0, 62 + daily + front + drift)))
    return values


def main():
    rng = random.Random(SEED)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "zones.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ZoneId", "LocationId", "Name", "NearDockDoors", "Dehumidifier", "FreeCapacityUnits"])
        for z in ZONES:
            w.writerow([z[0], "LOC-WARE-001", z[1], z[2], z[3], z[4]])
    with open(os.path.join(OUT, "zoneSlotting.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ProductId", "ZoneId", "ShareOfStock"])
        for pid, slots in SLOTTING.items():
            for zone, share in slots:
                w.writerow([pid, zone, f"{share:.2f}"])
    with open(os.path.join(OUT, "humidityLimits.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Family", "MaxIndoorRH", "WhatGoesWrong"])
        w.writerows(LIMITS)
    outdoor = outdoor_series(rng)
    with open(os.path.join(OUT, "zoneReadings.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ReadingTime", "ZoneId", "IndoorRH", "OutdoorRH"])
        for h, out in enumerate(outdoor):
            t = (START + timedelta(hours=h)).strftime("%Y-%m-%d %H:%M:%S")
            for zone, _, _, _, _, base, gain, noise in ZONES:
                indoor = max(20.0, min(99.0, base + gain * out + rng.gauss(0, noise)))
                w.writerow([t, zone, f"{indoor:.1f}", f"{out:.1f}"])
    print(f"wrote {len(ZONES)} zones, {sum(len(s) for s in SLOTTING.values())} slots, "
          f"{len(LIMITS)} limits, {HOURS * len(ZONES)} readings to {OUT}")


if __name__ == "__main__":
    main()
