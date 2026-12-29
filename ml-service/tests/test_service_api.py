import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import service_api  # noqa: E402

SAMPLE = {
    "footprint_m2": 150, "floors": 1, "rooms": 6, "baths": 2, "bedrooms": 3,
    "exterior_perimeter_m": 50, "partitions_length_m": 40, "wall_height_m": 3,
    "doors": 8, "windows": 10, "glazing_m2": 15, "room_floor_area_m2": 130,
    "quality": "standard", "construction_type": "framed_rcc", "pin_code": "400001",
}


class ServiceApiTests(unittest.TestCase):
    def test_materials_ok_and_json_ready(self):
        out = service_api.handle_materials(dict(SAMPLE))
        json.dumps(out)
        self.assertTrue(out["result"]["is_demo"])
        self.assertGreater(out["result"]["total_material_cost_inr"], 0)

    def test_cost_ok(self):
        out = service_api.handle_cost(dict(SAMPLE))
        json.dumps(out)
        self.assertIn(out["result"]["method"], ("rate_based_demo", "random_forest"))
        self.assertLess(out["result"]["range_low_inr"], out["result"]["range_high_inr"])

    def test_by_service_adds_up_and_electrical_is_smaller_than_full(self):
        out = service_api.handle_cost(dict(SAMPLE))
        by = out["by_service"]
        self.assertEqual(by["full_construction"]["total_inr"], out["result"]["total_cost_inr"])
        for s in ("civil_work", "interior_finishing", "electrical", "plumbing", "painting", "flooring_tiling"):
            self.assertGreaterEqual(by[s]["total_inr"], 0)
        self.assertGreater(by["electrical"]["total_inr"], 0)
        self.assertLess(by["electrical"]["total_inr"], by["full_construction"]["total_inr"])
        trades = sum(by[s]["total_inr"] for s in ("civil_work", "interior_finishing", "electrical", "plumbing", "painting", "flooring_tiling"))
        self.assertEqual(trades + by["unlisted_allowance"]["total_inr"], by["full_construction"]["total_inr"])

    def test_every_material_line_gets_a_service(self):
        out = service_api.handle_materials(dict(SAMPLE))
        services = {l["service"] for l in out["result"]["lines"]}
        self.assertNotIn("other", services)

    def test_contractors_ok(self):
        out = service_api.handle_contractors({"pin_code": "400001", "service": "full_construction"})
        json.dumps(out)
        self.assertTrue(out["result"]["is_demo"])

    def test_bad_input_becomes_request_error(self):
        bad = dict(SAMPLE, quality="gold")
        with self.assertRaises(service_api.RequestError):
            service_api.handle_cost(bad)
        with self.assertRaises(service_api.RequestError):
            service_api.handle_materials({})
        with self.assertRaises(service_api.RequestError):
            service_api.handle_contractors({"pin_code": "abc", "service": "painting"})

    def test_bad_limit_rejected(self):
        with self.assertRaises(service_api.RequestError):
            service_api.handle_contractors({"pin_code": "400001", "service": "painting", "limit": 0})

    def test_non_object_body_rejected(self):
        with self.assertRaises(service_api.RequestError):
            service_api.handle_materials([1, 2])
        with self.assertRaises(service_api.RequestError):
            service_api.handle_contractors("x")


if __name__ == "__main__":
    unittest.main()
