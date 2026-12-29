"""Construction material quantity estimator (Phase 4).

Takes a small set of numbers taken from the house plan (areas, wall lengths,
doors, windows ...) plus the user's choices (floors, quality, construction
type, PIN code) and returns a list of materials with quantity, unit,
specification and an approximate price in INR.

Only the Python standard library is used, so it runs without installing
anything. Quantities come from published *rules of thumb* used in Indian
residential construction (listed in RULES below). They are approximate
planning figures, not a bill of quantities from an engineer.

Prices come from datasets/demo_material_prices.csv. Those are DEMO values:
approximate and NOT taken from any real price list. Every output line carries
``is_demo`` so the UI can say so.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path

DATASET_DIR = Path(__file__).parent / "datasets"

SQFT_PER_M2 = 10.7639
CFT_PER_M3 = 35.3147

QUALITIES = ("economy", "standard", "premium")
CONSTRUCTION_TYPES = ("framed_rcc", "load_bearing")

# Approximate rules of thumb. Each is a named constant so it can be reviewed
# and changed in one place. "per sq ft" means per sq ft of total built-up area
# (footprint x floors).
RULES = {
    # Structure, per sq ft of built-up area, by construction type.
    "cement_bags_per_sqft": {"framed_rcc": 0.40, "load_bearing": 0.35},
    "steel_kg_per_sqft": {"framed_rcc": 4.0, "load_bearing": 3.0},
    "sand_cft_per_sqft": {"framed_rcc": 1.20, "load_bearing": 1.10},
    "aggregate_cft_per_sqft": {"framed_rcc": 1.35, "load_bearing": 1.20},
    # Masonry: pieces per m3 of finished wall (includes mortar joints).
    "pieces_per_m3": {"economy": 500, "standard": 500, "premium": 40},
    "exterior_wall_thickness_m": 0.23,
    "interior_wall_thickness_m": 0.115,
    "masonry_waste": 0.05,
    # Finishes.
    "tile_waste": 0.10,
    "bath_wall_tile_m2": 14.0,  # wall tiling per bathroom, floor to ~2.1 m
    "kitchen_wall_tile_m2": 8.0,  # kitchen dado, once per plan
    "paint_coats": 2,
    "paint_coverage_m2_per_litre_per_coat": 12.0,
    "primer_coverage_m2_per_litre": 10.0,
    # Openings.
    "default_door_area_m2": 0.9 * 2.1,
    # Services (used only if the plan has no counted points).
    "electrical_points_per_sqft": 1 / 15,
    "plumbing_points_per_bath": 5,
    "plumbing_points_kitchen": 2,
}


class ValidationError(ValueError):
    """Raised when the input is missing, malformed or out of range."""


@dataclass
class PlanFeatures:
    """Numbers derived from the house plan plus the user's choices."""

    footprint_m2: float
    floors: int
    rooms: int
    baths: int
    exterior_perimeter_m: float
    partitions_length_m: float
    wall_height_m: float
    doors: int
    windows: int
    glazing_m2: float
    room_floor_area_m2: float  # sum of room areas on ONE floor
    quality: str
    construction_type: str
    pin_code: str
    bedrooms: int = 0
    has_kitchen: bool = True
    electric_points: int | None = None  # from the plan's electric layer, if drawn
    plumbing_points: int | None = None  # from the plan's water layer, if drawn

    @property
    def built_up_area_m2(self) -> float:
        return self.footprint_m2 * self.floors

    @property
    def built_up_area_sqft(self) -> float:
        return self.built_up_area_m2 * SQFT_PER_M2


@dataclass
class MaterialLine:
    category: str
    item: str
    specification: str
    quantity: float
    unit: str
    unit_price_inr: float
    line_total_inr: int
    basis: str  # how the quantity was worked out, in plain words
    is_demo: bool = True


@dataclass
class MaterialEstimate:
    lines: list[MaterialLine]
    total_material_cost_inr: int
    region: str
    region_price_factor: float
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    is_demo: bool = True


# ---------------------------------------------------------------- validation

def _number(data: dict, key: str, *, minimum: float, maximum: float, integer: bool = False):
    if key not in data:
        raise ValidationError(f"Missing field: {key}")
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{key} must be a number")
    if not math.isfinite(value):
        raise ValidationError(f"{key} must be a finite number")
    if integer and int(value) != value:
        raise ValidationError(f"{key} must be a whole number")
    if not minimum <= value <= maximum:
        raise ValidationError(f"{key} must be between {minimum} and {maximum}")
    return int(value) if integer else float(value)


def parse_features(data: dict) -> PlanFeatures:
    """Validate a plain dict (e.g. decoded JSON) and build PlanFeatures."""
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object")

    quality = data.get("quality")
    if quality not in QUALITIES:
        raise ValidationError(f"quality must be one of {', '.join(QUALITIES)}")
    construction_type = data.get("construction_type")
    if construction_type not in CONSTRUCTION_TYPES:
        raise ValidationError(f"construction_type must be one of {', '.join(CONSTRUCTION_TYPES)}")

    pin = data.get("pin_code")
    if not isinstance(pin, str) or not (len(pin) == 6 and pin.isdigit() and pin[0] != "0"):
        raise ValidationError("pin_code must be a 6-digit Indian PIN code, e.g. '400001'")

    features = PlanFeatures(
        footprint_m2=_number(data, "footprint_m2", minimum=10, maximum=5000),
        floors=_number(data, "floors", minimum=1, maximum=10, integer=True),
        rooms=_number(data, "rooms", minimum=1, maximum=100, integer=True),
        baths=_number(data, "baths", minimum=0, maximum=50, integer=True),
        exterior_perimeter_m=_number(data, "exterior_perimeter_m", minimum=3, maximum=2000),
        partitions_length_m=_number(data, "partitions_length_m", minimum=0, maximum=5000),
        wall_height_m=_number(data, "wall_height_m", minimum=2, maximum=6),
        doors=_number(data, "doors", minimum=0, maximum=200, integer=True),
        windows=_number(data, "windows", minimum=0, maximum=200, integer=True),
        glazing_m2=_number(data, "glazing_m2", minimum=0, maximum=1000),
        room_floor_area_m2=_number(data, "room_floor_area_m2", minimum=5, maximum=5000),
        quality=quality,
        construction_type=construction_type,
        pin_code=pin,
        bedrooms=_number(data, "bedrooms", minimum=0, maximum=50, integer=True) if "bedrooms" in data else 0,
        has_kitchen=bool(data.get("has_kitchen", True)),
        electric_points=(
            _number(data, "electric_points", minimum=0, maximum=2000, integer=True)
            if data.get("electric_points") is not None
            else None
        ),
        plumbing_points=(
            _number(data, "plumbing_points", minimum=0, maximum=2000, integer=True)
            if data.get("plumbing_points") is not None
            else None
        ),
    )
    if features.room_floor_area_m2 > features.footprint_m2 * 1.05:
        raise ValidationError("room_floor_area_m2 cannot be larger than footprint_m2")
    return features


# ------------------------------------------------------------- data loading

def _read_csv(name: str) -> list[dict]:
    path = DATASET_DIR / name
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Dataset file not found: {path}") from exc


def load_prices() -> dict[str, dict]:
    return {row["item_id"]: row for row in _read_csv("demo_material_prices.csv")}


def region_for_pin(pin_code: str) -> tuple[str, float]:
    """Return (region name, price factor). Unknown PINs get factor 1.0."""
    for row in _read_csv("demo_region_factors.csv"):
        if pin_code.startswith(row["pin_prefix"]):
            return row["region"], float(row["price_factor"])
    return "Other / not in demo table", 1.0


# ----------------------------------------------------------- the estimation

def estimate_materials(features: PlanFeatures) -> MaterialEstimate:
    prices = load_prices()
    region, factor = region_for_pin(features.pin_code)
    q = features.quality
    ctype = features.construction_type
    area_sqft = features.built_up_area_sqft
    floors = features.floors
    h = features.wall_height_m
    lines: list[MaterialLine] = []
    warnings: list[str] = []

    def add(item_id: str, quantity: float, basis: str, *, decimals: int = 0, ceil: bool = True):
        row = prices[item_id]
        qty = math.ceil(quantity - 1e-9) if ceil else round(quantity, decimals)
        unit_price = round(float(row[f"price_{q}"]) * factor, 2)
        lines.append(
            MaterialLine(
                category=row["category"],
                item=item_id,
                specification=row[f"spec_{q}"],
                quantity=qty,
                unit=row["unit"],
                unit_price_inr=unit_price,
                line_total_inr=round(unit_price * qty),
                basis=basis,
                is_demo=row["is_demo"].upper() == "TRUE",
            )
        )

    # --- structure: rules of thumb per sq ft of built-up area
    add("cement", area_sqft * RULES["cement_bags_per_sqft"][ctype],
        f"{RULES['cement_bags_per_sqft'][ctype]} bags per sq ft of built-up area ({ctype})")
    add("steel", area_sqft * RULES["steel_kg_per_sqft"][ctype],
        f"{RULES['steel_kg_per_sqft'][ctype]} kg per sq ft of built-up area ({ctype})")
    add("sand", area_sqft * RULES["sand_cft_per_sqft"][ctype],
        f"{RULES['sand_cft_per_sqft'][ctype]} cft per sq ft of built-up area ({ctype})")
    add("aggregate", area_sqft * RULES["aggregate_cft_per_sqft"][ctype],
        f"{RULES['aggregate_cft_per_sqft'][ctype]} cft per sq ft of built-up area ({ctype})")

    # --- openings
    door_area = features.doors * RULES["default_door_area_m2"]
    opening_area = door_area + features.glazing_m2

    # --- masonry from the actual wall lengths in the plan
    ext_gross = features.exterior_perimeter_m * h * floors
    # The plan has no storeys, so upper floors are assumed to repeat the drawn plan.
    ext_net = max(0.0, ext_gross - opening_area * floors)
    int_gross = features.partitions_length_m * h * floors
    wall_volume = (
        ext_net * RULES["exterior_wall_thickness_m"]
        + int_gross * RULES["interior_wall_thickness_m"]
    )
    pieces = wall_volume * RULES["pieces_per_m3"][q] * (1 + RULES["masonry_waste"])
    add("walling", pieces,
        f"{wall_volume:.1f} m3 of wall (230 mm exterior, 115 mm interior) x "
        f"{RULES['pieces_per_m3'][q]} pieces/m3 + {int(RULES['masonry_waste'] * 100)}% waste")

    # --- tiles
    floor_area = features.room_floor_area_m2 * floors
    floor_tile_sqft = floor_area * (1 + RULES["tile_waste"]) * SQFT_PER_M2
    add("floor_tiles", floor_tile_sqft,
        f"{floor_area:.1f} m2 of room floor + {int(RULES['tile_waste'] * 100)}% waste")
    wall_tile_m2 = features.baths * RULES["bath_wall_tile_m2"] + (
        RULES["kitchen_wall_tile_m2"] if features.has_kitchen else 0
    )
    if wall_tile_m2 > 0:
        add("wall_tiles", wall_tile_m2 * (1 + RULES["tile_waste"]) * SQFT_PER_M2,
            f"{features.baths} bathroom(s) x {RULES['bath_wall_tile_m2']} m2"
            + (f" + kitchen {RULES['kitchen_wall_tile_m2']} m2" if features.has_kitchen else ""))

    # --- paint: interior = both faces of partitions + interior face of exterior walls + ceilings
    interior_area = int_gross * 2 + ext_net + floor_area
    exterior_area = ext_net
    coats = RULES["paint_coats"]
    cover = RULES["paint_coverage_m2_per_litre_per_coat"]
    add("paint_interior", interior_area * coats / cover,
        f"{interior_area:.0f} m2 (walls + ceilings) x {coats} coats / {cover:.0f} m2 per litre")
    add("paint_exterior", exterior_area * coats / cover,
        f"{exterior_area:.0f} m2 exterior x {coats} coats / {cover:.0f} m2 per litre")
    add("primer_putty", (interior_area + exterior_area) / RULES["primer_coverage_m2_per_litre"],
        f"{interior_area + exterior_area:.0f} m2 / {RULES['primer_coverage_m2_per_litre']:.0f} m2 per litre")

    # --- doors and windows come straight from the plan
    if features.doors:
        add("doors", features.doors * floors, f"{features.doors} in the plan x {floors} floor(s)")
    if features.windows:
        add("windows", features.windows * floors, f"{features.windows} in the plan x {floors} floor(s)")

    # --- services: use the plan's drawn points if present, otherwise a rule of thumb
    if features.electric_points is not None:
        add("electrical", features.electric_points * floors,
            f"{features.electric_points} points in the plan's electric layer x {floors} floor(s)")
    else:
        add("electrical", area_sqft * RULES["electrical_points_per_sqft"],
            "no electric layer drawn: about 1 point per 15 sq ft of built-up area")
        warnings.append("Electrical quantity is a rule of thumb because no electric layer was drawn in the plan.")
    if features.plumbing_points is not None:
        add("plumbing", features.plumbing_points * floors,
            f"{features.plumbing_points} points in the plan's water layer x {floors} floor(s)")
    else:
        pts = features.baths * RULES["plumbing_points_per_bath"] + (
            RULES["plumbing_points_kitchen"] if features.has_kitchen else 0
        )
        add("plumbing", pts,
            f"no water layer drawn: {RULES['plumbing_points_per_bath']} points per bathroom"
            + (f" + {RULES['plumbing_points_kitchen']} for the kitchen" if features.has_kitchen else ""))
        warnings.append("Plumbing quantity is a rule of thumb because no water layer was drawn in the plan.")

    if ext_net == 0:
        warnings.append("Openings are larger than the exterior wall area; check the plan.")
    if region.startswith("Other"):
        warnings.append("PIN code is not in the demo region table, so no regional price adjustment was applied.")

    assumptions = [
        "Quantities use approximate Indian rules of thumb, not a structural design.",
        "Prices are DEMO values, not from a real price list. Replace datasets/demo_material_prices.csv with dated quotes.",
        "Upper floors are assumed to repeat the drawn plan (the planner has no storeys).",
        "Foundation depth, basement, roof type and site conditions are not modelled.",
        "Labour, transport, GST and contractor margin are not included in this material estimate.",
    ]
    return MaterialEstimate(
        lines=lines,
        total_material_cost_inr=sum(line.line_total_inr for line in lines),
        region=region,
        region_price_factor=factor,
        assumptions=assumptions,
        warnings=warnings,
    )


def estimate_from_dict(data: dict) -> MaterialEstimate:
    """Convenience wrapper used by the API: validate, then estimate."""
    return estimate_materials(parse_features(data))
