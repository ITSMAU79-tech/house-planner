"""Tests for contractor_matcher.py. Run from the ml-service folder:

    python -m unittest discover -s tests -v

Contractor rows built inside these tests are invented placeholders used only
to check the ranking logic. They are never saved to the project.
"""

import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from contractor_matcher import (  # noqa: E402
    NOT_AVAILABLE,
    ValidationError,
    match_contractors,
)

FIELDS = ["contractor_id", "name", "services", "base_pin", "service_pin_prefixes", "experience_years",
          "availability", "rating", "rating_verified", "rating_count", "price_min_inr_per_sqft",
          "price_max_inr_per_sqft", "phone", "email", "source", "is_demo", "last_verified_date"]


def row(**kw):
    base = dict(contractor_id="T1", name="Test Co", services="full_construction", base_pin="400001",
                service_pin_prefixes="400", experience_years="10", availability="available",
                rating="", rating_verified="FALSE", rating_count="0", price_min_inr_per_sqft="",
                price_max_inr_per_sqft="", phone="", email="", source="test", is_demo="FALSE",
                last_verified_date="")
    base.update(kw)
    return base


class DemoFileTests(unittest.TestCase):
    def test_demo_file_is_flagged_and_has_no_fake_ratings_or_prices(self):
        r = match_contractors("400001", "full_construction")
        self.assertTrue(r.is_demo)
        self.assertIsNotNone(r.notice)
        self.assertGreater(len(r.matches), 0)
        for m in r.matches:
            self.assertTrue(m.is_demo)
            self.assertEqual(m.verified_rating, NOT_AVAILABLE)
            self.assertEqual(m.quoted_price_range, NOT_AVAILABLE)
            self.assertIn("DEMO", m.name)

    def test_service_filter(self):
        names = {m.contractor_id for m in match_contractors("400001", "electrical").matches}
        self.assertEqual(names, {"DEMO-003"})

    def test_unavailable_hidden_by_default_but_can_be_included(self):
        hidden = {m.contractor_id for m in match_contractors("411001", "civil_work").matches}
        self.assertNotIn("DEMO-005", hidden)
        shown = {m.contractor_id for m in match_contractors("411001", "civil_work", include_unavailable=True).matches}
        self.assertIn("DEMO-005", shown)

    def test_far_pin_gets_no_matches_with_warning(self):
        r = match_contractors("700001", "full_construction")
        self.assertEqual(r.matches, [])
        self.assertTrue(r.warnings)

    def test_local_contractor_ranks_above_nearby_region_only(self):
        r = match_contractors("400001", "full_construction")
        self.assertEqual(r.matches[0].contractor_id, "DEMO-001")

    def test_limit(self):
        self.assertLessEqual(len(match_contractors("400001", "full_construction", limit=1).matches), 1)


class RankingTests(unittest.TestCase):
    def run_with(self, rows, **kw):
        with tempfile.TemporaryDirectory() as d:
            with open(Path(d) / "contractors.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=FIELDS)
                w.writeheader()
                w.writerows(rows)
            return match_contractors("400001", "full_construction", dataset_dir=Path(d), **kw)

    def test_real_file_is_preferred_and_not_flagged_demo(self):
        r = self.run_with([row()])
        self.assertEqual(r.data_file, "contractors.csv")
        self.assertFalse(r.is_demo)
        self.assertIsNone(r.notice)

    def test_unverified_rating_is_shown_but_not_used(self):
        a = self.run_with([row(rating="5", rating_verified="FALSE", rating_count="50")]).matches[0]
        b = self.run_with([row()]).matches[0]
        self.assertEqual(a.match_score, b.match_score)
        self.assertIn("UNVERIFIED", a.verified_rating)

    def test_rating_with_too_few_reviews_is_not_used(self):
        a = self.run_with([row(rating="5", rating_verified="TRUE", rating_count="2")]).matches[0]
        b = self.run_with([row()]).matches[0]
        self.assertEqual(a.match_score, b.match_score)

    def test_verified_rating_raises_ranking(self):
        rows = [
            row(contractor_id="LOW", rating="2", rating_verified="TRUE", rating_count="40"),
            row(contractor_id="HIGH", rating="4.8", rating_verified="TRUE", rating_count="40"),
        ]
        r = self.run_with(rows)
        self.assertEqual([m.contractor_id for m in r.matches], ["HIGH", "LOW"])
        self.assertIn("verified rating", " ".join(r.matches[0].reasons))

    def test_budget_below_quote_lowers_score(self):
        rows = [row(price_min_inr_per_sqft="3000", price_max_inr_per_sqft="3500")]
        within = self.run_with(rows, budget_inr_per_sqft=3200).matches[0].match_score
        above = self.run_with(rows, budget_inr_per_sqft=2000).matches[0].match_score
        self.assertLess(above, within)

    def test_invalid_rows_are_skipped_and_counted(self):
        r = self.run_with([row(), row(contractor_id="BAD", base_pin="12"), row(contractor_id="BAD2", rating="9")])
        self.assertEqual(r.skipped_records, 2)
        self.assertEqual(len(r.matches), 1)

    def test_missing_contact_is_reported_not_invented(self):
        m = self.run_with([row()]).matches[0]
        self.assertEqual(m.phone, NOT_AVAILABLE)
        self.assertEqual(m.email, NOT_AVAILABLE)


class ValidationTests(unittest.TestCase):
    def test_bad_inputs(self):
        for kwargs in (
            dict(pin_code="123", service="plumbing"),
            dict(pin_code=400001, service="plumbing"),
            dict(pin_code="400001", service="rocket_science"),
            dict(pin_code="400001", service="plumbing", budget_inr_per_sqft=-1),
            dict(pin_code="400001", service="plumbing", budget_inr_per_sqft=True),
            dict(pin_code="400001", service="plumbing", limit=0),
        ):
            with self.assertRaises(ValidationError, msg=str(kwargs)):
                match_contractors(**kwargs)


if __name__ == "__main__":
    unittest.main()
