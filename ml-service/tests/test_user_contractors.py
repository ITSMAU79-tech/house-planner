import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from contractor_matcher import (  # noqa: E402
    SERVICES,
    ValidationError,
    add_contractor,
    list_user_contractors,
    match_contractors,
    remove_user_contractor,
)

GOOD = dict(
    name="Ravi Kumar Interiors", services=["furniture_carpentry"], base_pin="570001",
    phone="+91 98765 43210", email="", experience_years=8, availability="available",
    how_you_know="family friend", agreed_to_be_listed=True,
)


class UserContractorTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_furniture_is_a_service(self):
        self.assertIn("furniture_carpentry", SERVICES)

    def test_add_then_match_by_pin_and_service(self):
        add_contractor(dict(GOOD), self.dir)
        add_contractor(dict(GOOD, name="Far Away Electricals", services=["electrical"], base_pin="400001"), self.dir)
        r = match_contractors("570001", "furniture_carpentry", dataset_dir=self.dir)
        self.assertFalse(r.is_demo)
        self.assertEqual([m.name for m in r.matches], ["Ravi Kumar Interiors"])
        self.assertEqual(match_contractors("570001", "electrical", dataset_dir=self.dir).matches, [])

    def test_closer_pin_ranks_first(self):
        add_contractor(dict(GOOD, name="Same Area Carpenter", base_pin="570002"), self.dir)
        add_contractor(dict(GOOD, name="Same Region Carpenter", base_pin="571999"), self.dir)
        r = match_contractors("570001", "furniture_carpentry", dataset_dir=self.dir)
        self.assertEqual(r.matches[0].name, "Same Area Carpenter")

    def test_consent_is_required(self):
        with self.assertRaises(ValidationError):
            add_contractor(dict(GOOD, agreed_to_be_listed=False), self.dir)
        with self.assertRaises(ValidationError):
            add_contractor({k: v for k, v in GOOD.items() if k != "agreed_to_be_listed"}, self.dir)

    def test_bad_input_rejected(self):
        for bad in (
            dict(name=""), dict(name="=cmd()"), dict(services=[]), dict(services=["magic"]),
            dict(base_pin="12"), dict(base_pin="070001"), dict(phone="abc", email=""),
            dict(phone="", email=""), dict(email="nope"), dict(experience_years=-1),
            dict(availability="maybe"),
        ):
            with self.assertRaises(ValidationError, msg=str(bad)):
                add_contractor(dict(GOOD, **bad), self.dir)

    def test_duplicate_rejected(self):
        add_contractor(dict(GOOD), self.dir)
        with self.assertRaises(ValidationError):
            add_contractor(dict(GOOD), self.dir)

    def test_list_and_remove(self):
        a = add_contractor(dict(GOOD), self.dir)
        self.assertEqual(len(list_user_contractors(self.dir)), 1)
        remove_user_contractor(a["contractor_id"], self.dir)
        self.assertEqual(list_user_contractors(self.dir), [])
        with self.assertRaises(ValidationError):
            remove_user_contractor("DEMO-001", self.dir)

    def test_csv_round_trip_keeps_commas_and_quotes(self):
        add_contractor(dict(GOOD, name='Shah, "Best" Works', how_you_know="met at site, Mysuru"), self.dir)
        r = match_contractors("570001", "furniture_carpentry", dataset_dir=self.dir)
        self.assertEqual(r.matches[0].name, 'Shah, "Best" Works')


if __name__ == "__main__":
    unittest.main()
