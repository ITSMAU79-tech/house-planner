"""Tests for material_estimator.py. Run from the ml-service folder:

    python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from material_estimator import (  # noqa: E402
    SQFT_PER_M2,
    ValidationError,
    estimate_from_dict,
    parse_features,
)

# A typical single-storey house of about 150 m2 (about 1,615 sq ft).
# These are SAMPLE numbers for testing, not read from a real saved plan.
SAMPLE = {
    "footprint_m2": 150,
    "floors": 1,
    "rooms": 8,
    "baths": 2,
    "bedrooms": 3,
    "exterior_perimeter_m": 50,
    "partitions_length_m": 40,
    "wall_height_m": 2.8,
    "doors": 9,
    "windows": 10,
    "glazing_m2": 16,
    "room_floor_area_m2": 125,
    "quality": "standard",
    "construction_type": "framed_rcc",
    "pin_code": "400001",
}


def lines_by_item(result):
    return {line.item: line for line in result.lines}


class EstimateTests(unittest.TestCase):
    def test_all_expected_categories_present(self):
        items = lines_by_item(estimate_from_dict(SAMPLE))
        for item in ("cement", "steel", "walling", "sand", "aggregate", "floor_tiles",
                     "wall_tiles", "paint_interior", "paint_exterior", "doors",
                     "windows", "electrical", "plumbing"):
            self.assertIn(item, items)

    def test_structure_rule_of_thumb(self):
        items = lines_by_item(estimate_from_dict(SAMPLE))
        sqft = 150 * SQFT_PER_M2
        self.assertEqual(items["cement"].quantity, int(-(-sqft * 0.40 // 1)))
        self.assertEqual(items["steel"].quantity, int(-(-sqft * 4.0 // 1)))

    def test_line_totals_and_grand_total_are_consistent(self):
        result = estimate_from_dict(SAMPLE)
        for line in result.lines:
            self.assertEqual(line.line_total_inr, round(line.unit_price_inr * line.quantity))
        self.assertEqual(result.total_material_cost_inr, sum(l.line_total_inr for l in result.lines))

    def test_two_floors_double_structure_quantities(self):
        one = lines_by_item(estimate_from_dict(SAMPLE))
        two = lines_by_item(estimate_from_dict({**SAMPLE, "floors": 2}))
        self.assertAlmostEqual(two["cement"].quantity / one["cement"].quantity, 2, delta=0.02)
        self.assertEqual(two["doors"].quantity, one["doors"].quantity * 2)

    def test_quality_changes_price_and_spec_not_structure_quantity(self):
        eco = lines_by_item(estimate_from_dict({**SAMPLE, "quality": "economy"}))
        prem = lines_by_item(estimate_from_dict({**SAMPLE, "quality": "premium"}))
        self.assertEqual(eco["cement"].quantity, prem["cement"].quantity)
        self.assertLess(eco["cement"].unit_price_inr, prem["cement"].unit_price_inr)
        self.assertNotEqual(eco["cement"].specification, prem["cement"].specification)

    def test_premium_uses_aac_blocks_so_fewer_pieces(self):
        std = lines_by_item(estimate_from_dict(SAMPLE))
        prem = lines_by_item(estimate_from_dict({**SAMPLE, "quality": "premium"}))
        self.assertLess(prem["walling"].quantity, std["walling"].quantity)

    def test_load_bearing_uses_less_steel_than_framed(self):
        framed = lines_by_item(estimate_from_dict(SAMPLE))
        wall = lines_by_item(estimate_from_dict({**SAMPLE, "construction_type": "load_bearing"}))
        self.assertLess(wall["steel"].quantity, framed["steel"].quantity)

    def test_region_factor_applied_for_mumbai_not_for_unknown_pin(self):
        mumbai = estimate_from_dict(SAMPLE)
        other = estimate_from_dict({**SAMPLE, "pin_code": "800001"})
        self.assertGreater(mumbai.region_price_factor, 1.0)
        self.assertEqual(other.region_price_factor, 1.0)
        self.assertTrue(any("PIN code" in w for w in other.warnings))
        self.assertGreater(mumbai.total_material_cost_inr, other.total_material_cost_inr)

    def test_plan_points_used_when_given_else_warning(self):
        without = estimate_from_dict(SAMPLE)
        self.assertTrue(any("Electrical" in w for w in without.warnings))
        with_points = estimate_from_dict({**SAMPLE, "electric_points": 80, "plumbing_points": 14})
        items = lines_by_item(with_points)
        self.assertEqual(items["electrical"].quantity, 80)
        self.assertEqual(items["plumbing"].quantity, 14)
        self.assertFalse(with_points.warnings and any("Electrical" in w for w in with_points.warnings))

    def test_every_line_is_labelled_demo(self):
        result = estimate_from_dict(SAMPLE)
        self.assertTrue(result.is_demo)
        self.assertTrue(all(line.is_demo for line in result.lines))

    def test_total_cost_is_in_a_plausible_order_of_magnitude(self):
        # Sanity check only: a 1,615 sq ft house's MATERIAL subtotal from this
        # demo table should be in the lakhs-to-tens-of-lakhs range, not 100x off.
        total = estimate_from_dict(SAMPLE).total_material_cost_inr
        self.assertGreater(total, 5_00_000)
        self.assertLess(total, 60_00_000)


class ValidationTests(unittest.TestCase):
    def bad(self, **change):
        with self.assertRaises(ValidationError):
            parse_features({**SAMPLE, **change})

    def test_rejects_bad_quality_and_type(self):
        self.bad(quality="gold")
        self.bad(construction_type="tent")

    def test_rejects_bad_pin_codes(self):
        for pin in ("40001", "0123456", "ABCDEF", "012345", 400001, None):
            self.bad(pin_code=pin)

    def test_rejects_bad_numbers(self):
        self.bad(floors=0)
        self.bad(floors=2.5)
        self.bad(footprint_m2=-5)
        self.bad(footprint_m2="150")
        self.bad(footprint_m2=float("nan"))
        self.bad(wall_height_m=10)
        self.bad(doors=True)

    def test_rejects_rooms_larger_than_footprint(self):
        self.bad(room_floor_area_m2=300)

    def test_rejects_missing_field_and_non_object(self):
        data = dict(SAMPLE)
        del data["floors"]
        with self.assertRaises(ValidationError):
            parse_features(data)
        with self.assertRaises(ValidationError):
            parse_features([1, 2, 3])


if __name__ == "__main__":
    unittest.main()
