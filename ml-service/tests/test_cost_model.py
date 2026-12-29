"""Tests for cost_model.py (rate-based fallback) and train_model.py (plumbing only).

IMPORTANT: the training tests below generate throwaway random rows in a
temporary folder purely to check that the code RUNS and refuses bad input.
That data is never saved to the project and its "accuracy" means nothing.
Real accuracy only exists when train_model.py is run on real project records.
"""

import csv
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cost_model import predict_cost  # noqa: E402
from material_estimator import parse_features  # noqa: E402
from test_material_estimator import SAMPLE  # noqa: E402


class RateBasedTests(unittest.TestCase):
    def predict(self, **change):
        return predict_cost(parse_features({**SAMPLE, **change}), use_trained_model=False)

    def test_is_labelled_as_demo_rate_based(self):
        p = self.predict()
        self.assertEqual(p.method, "rate_based_demo")
        self.assertTrue(p.is_demo)
        self.assertIsNone(p.model_metrics)
        self.assertTrue(any("NOT machine learning" in a for a in p.assumptions))

    def test_total_is_material_plus_labour(self):
        p = self.predict()
        self.assertEqual(p.total_cost_inr, p.material_cost_inr + p.labour_cost_inr)

    def test_cost_per_sqft_matches_total_and_area(self):
        p = self.predict()
        self.assertAlmostEqual(p.cost_per_sqft_inr, p.total_cost_inr / p.built_up_area_sqft, delta=1)

    def test_range_brackets_the_total(self):
        p = self.predict()
        self.assertLess(p.range_low_inr, p.total_cost_inr)
        self.assertGreater(p.range_high_inr, p.total_cost_inr)

    def test_quality_orders_cost(self):
        eco = self.predict(quality="economy").total_cost_inr
        std = self.predict(quality="standard").total_cost_inr
        prem = self.predict(quality="premium").total_cost_inr
        self.assertLess(eco, std)
        self.assertLess(std, prem)

    def test_more_floors_cost_more(self):
        self.assertGreater(self.predict(floors=2).total_cost_inr, self.predict(floors=1).total_cost_inr)

    def test_falls_back_to_rates_when_no_model_in_folder(self):
        with tempfile.TemporaryDirectory() as empty:
            p = predict_cost(parse_features(SAMPLE), model_dir=Path(empty))
        self.assertEqual(p.method, "rate_based_demo")


def _plumbing_rows(n, seed=0):
    """Throwaway rows for plumbing tests ONLY. Not realistic, not saved."""
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        area = rng.randint(600, 4000)
        quality = rng.choice(["economy", "standard", "premium"])
        rate = {"economy": 1500, "standard": 2000, "premium": 2800}[quality] * rng.uniform(0.9, 1.1)
        rows.append({
            "built_up_area_sqft": area,
            "floors": rng.randint(1, 3),
            "rooms": rng.randint(3, 12),
            "baths": rng.randint(1, 5),
            "quality": quality,
            "construction_type": rng.choice(["framed_rcc", "load_bearing"]),
            "pin_code": rng.choice(["400001", "411001", "110001", "560001"]),
            "completion_year": rng.randint(2020, 2026),
            "total_cost_inr": round(area * rate),
        })
    return rows


def _write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


try:
    import pandas  # noqa: F401
    import sklearn  # noqa: F401
    HAVE_ML = True
except ImportError:
    HAVE_ML = False


@unittest.skipUnless(HAVE_ML, "pandas and scikit-learn are not installed")
class TrainingPlumbingTests(unittest.TestCase):
    def setUp(self):
        import train_model
        self.tm = train_model
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_refuses_without_real_data_confirmation(self):
        _write_csv(self.dir / "d.csv", _plumbing_rows(150))
        with self.assertRaises(self.tm.TrainingError) as ctx:
            self.tm.train(self.dir / "d.csv", self.dir / "m", confirm_real_data=False)
        self.assertIn("confirm-real-data", str(ctx.exception))

    def test_refuses_too_few_rows(self):
        _write_csv(self.dir / "d.csv", _plumbing_rows(20))
        with self.assertRaises(self.tm.TrainingError) as ctx:
            self.tm.train(self.dir / "d.csv", self.dir / "m", confirm_real_data=True)
        self.assertIn("At least", str(ctx.exception))

    def test_refuses_missing_column(self):
        rows = [{k: v for k, v in r.items() if k != "baths"} for r in _plumbing_rows(150)]
        _write_csv(self.dir / "d.csv", rows)
        with self.assertRaises(self.tm.TrainingError) as ctx:
            self.tm.train(self.dir / "d.csv", self.dir / "m", confirm_real_data=True)
        self.assertIn("baths", str(ctx.exception))

    def test_refuses_missing_file(self):
        with self.assertRaises(self.tm.TrainingError):
            self.tm.train(self.dir / "nope.csv", self.dir / "m", confirm_real_data=True)

    def test_invalid_rows_are_dropped_not_trained_on(self):
        rows = _plumbing_rows(150)
        rows[0]["pin_code"] = "ABC"
        rows[1]["quality"] = "gold"
        rows[2]["total_cost_inr"] = -5
        _write_csv(self.dir / "d.csv", rows)
        m = self.tm.train(self.dir / "d.csv", self.dir / "m", confirm_real_data=True)
        self.assertEqual(m["rows_dropped_invalid_or_duplicate"], 3)
        self.assertEqual(m["n_rows"], 147)

    def test_trains_saves_and_predicts_with_all_metrics(self):
        _write_csv(self.dir / "d.csv", _plumbing_rows(200))
        m = self.tm.train(self.dir / "d.csv", self.dir / "m", confirm_real_data=True)
        for key in ("mae_inr", "rmse_inr", "r2", "mape_pct"):
            self.assertIn(key, m["holdout"])
            self.assertIn(key, m["baseline_median_rate_holdout"])
        self.assertEqual(m["n_train"] + m["n_holdout"], 200)
        self.assertTrue((self.dir / "m" / "cost_model.joblib").is_file())

        p = predict_cost(parse_features(SAMPLE), model_dir=self.dir / "m")
        self.assertEqual(p.method, "random_forest")
        self.assertFalse(p.is_demo)
        self.assertEqual(p.total_cost_inr, p.material_cost_inr + p.labour_cost_inr)
        self.assertLessEqual(p.range_low_inr, p.range_high_inr)
        self.assertIsNotNone(p.model_metrics)


if __name__ == "__main__":
    unittest.main()
