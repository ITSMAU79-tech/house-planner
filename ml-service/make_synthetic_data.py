"""Create INVENTED project records so the Random Forest pipeline can be demonstrated.

    python make_synthetic_data.py

Writes datasets/synthetic_projects_DEMO.csv (3000 rows).

IMPORTANT - read this before you present it
  * Every row is made up by a formula plus random noise. None of it is a real project.
  * A model trained on it learns that formula back. Its MAE / R2 therefore show that
    the training PIPELINE works. They say nothing about accuracy on real houses.
  * Replace it with real completed-project records (see README_DATA.txt) and train
    with --confirm-real-data to get a model whose scores mean something.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "datasets" / "synthetic_projects_DEMO.csv"
REGIONS = HERE / "datasets" / "demo_region_factors.csv"

N_ROWS = 3000
SEED = 2026

# Approximate all-in INR per sq ft (demo guesses, same spirit as the demo price list).
RATE = {"economy": 1650, "standard": 2200, "premium": 2700}
TYPE_FACTOR = {"framed_rcc": 1.0, "load_bearing": 0.93}
FLOOR_FACTOR = {1: 1.0, 2: 1.03, 3: 1.06}
BATH_EXTRA_INR = 60000
ROOM_EXTRA_INR = 15000
INFLATION_PER_YEAR = 0.03  # prices relative to 2026
NOISE_SIGMA = 0.07  # about +/-7% random variation


# (3-digit PIN start, place) - only used to make the file readable.
PLACES = {
    "56": [("560", "Bengaluru"), ("562", "Bengaluru Rural")],
    "57": [("570", "Mysuru"), ("573", "Hassan"), ("575", "Mangaluru"), ("576", "Udupi"), ("577", "Shivamogga")],
    "58": [("580", "Hubballi"), ("581", "Karwar"), ("583", "Ballari"), ("585", "Kalaburagi"), ("587", "Bagalkot")],
    "59": [("590", "Belagavi"), ("591", "Belagavi")],
}


def _regions() -> list[tuple[str, float, str]]:
    with REGIONS.open(newline="", encoding="utf-8") as f:
        return [(r["pin_prefix"], float(r["price_factor"]), r["region"]) for r in csv.DictReader(f)]


def make_rows(n: int = N_ROWS, seed: int = SEED) -> list[dict]:
    rng = random.Random(seed)
    regions = _regions()
    rows = []
    for _ in range(n):
        area = round(rng.uniform(600, 4000))
        floors = rng.choices([1, 2, 3], weights=[5, 4, 1])[0]
        rooms = max(2, min(14, round(area / 330 + rng.uniform(-1, 1.5))))
        baths = max(1, min(8, round(rooms / 2.2 + rng.uniform(-0.6, 0.8))))
        quality = rng.choices(["economy", "standard", "premium"], weights=[3, 5, 2])[0]
        ctype = rng.choices(["framed_rcc", "load_bearing"], weights=[7, 3])[0]
        # Karnataka gets extra weight because that is where the project is demonstrated.
        prefix, factor, region = rng.choices(regions, weights=[3 if r[0] in PLACES else 1 for r in regions])[0]
        start, place = rng.choice(PLACES[prefix]) if prefix in PLACES else (prefix + "0", region.split(" / ")[0])
        pin = start + f"{rng.randint(0, 999):03d}"[: 6 - len(start)]
        pin = pin + "0" * (6 - len(pin))
        year = rng.randint(2021, 2026)
        base = area * RATE[quality] * TYPE_FACTOR[ctype] * FLOOR_FACTOR[floors] * factor
        base += baths * BATH_EXTRA_INR + rooms * ROOM_EXTRA_INR
        base *= (1 + INFLATION_PER_YEAR) ** (year - 2026)
        total = base * rng.lognormvariate(0, NOISE_SIGMA)
        labour_share = {"economy": 0.60, "standard": 0.65, "premium": 0.70}[quality]
        material = round(total / (1 + labour_share), -3)
        rows.append({
            "project_id": f"SYN-{len(rows) + 1:04d}", "data_origin": "synthetic_demo", "place": place,
            "built_up_area_sqft": area, "floors": floors, "rooms": rooms, "baths": baths,
            "quality": quality, "construction_type": ctype, "pin_code": pin,
            "completion_year": year, "total_cost_inr": round(total, -3),
            "material_cost_inr": material, "labour_cost_inr": round(total, -3) - material,
        })
    return rows


def main() -> None:
    rows = make_rows()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} INVENTED rows to {OUT}")
    print("Next:  python train_model.py --data datasets/synthetic_projects_DEMO.csv --synthetic-demo")


if __name__ == "__main__":
    main()
