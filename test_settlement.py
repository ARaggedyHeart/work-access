from pathlib import Path
import unittest

from settlement import load_rows, reconcile, unique_object


def example():
    return load_rows(Path(__file__).with_name("retry.json"))


class TestSettlement(unittest.TestCase):
    def test_duplicate_job_keys_are_rejected(self):
        with self.assertRaises(ValueError):
            unique_object([("edit", 90), ("edit", 10)])

    def test_reissue_and_split(self):
        rows = example()
        out = reconcile(rows)
        self.assertEqual(out["history"], {"edit": ["p1", "p2", "p3"], "check": ["p2"]})
        self.assertEqual(out["by_job"], {"edit": 1000, "check": 600})
        self.assertEqual(out["own_key"], {"work": 1600})
        self.assertEqual(out["other_custody"], {"mint": {"gift": 100}})
        self.assertEqual(out["cancelled"], ["p1"])

    def test_cancelled_and_pending_count_zero(self):
        rows = example()[:2]
        rows[1] = {k: v for k, v in rows[1].items() if k not in ("settlement", "custody")}
        rows[1]["state"] = "pending"
        out = reconcile(rows)
        self.assertEqual(out["own_key"], {})
        self.assertEqual(out["by_job"], {"edit": 0, "check": 0})

    def test_origin_and_custody_are_independent(self):
        rows = example()
        for source in ["operator", "internal", "refund", "unknown", "gift"]:
            with self.subTest(source=source):
                rows[-1].update(origin=source, custody="own_key")
                out = reconcile(rows)
                self.assertEqual(out["own_key"], {"work": 1600, source: 100})
        rows[2]["custody"] = "hosted"
        self.assertEqual(reconcile(rows)["by_job"]["edit"], 700)

    def test_same_size_different_ids(self):
        rows = example()
        rows[2].update(units=1300, jobs={"edit": 1300})
        self.assertEqual(reconcile(rows)["own_key"]["work"], 2600)

    def test_overlap_or_inconsistent_records_fail_closed(self):
        for change in [
            {"attempt": "p1"}, {"settlement": "ln:batch"}, {"units": 300.0},
            {"units": True}, {"jobs": {"edit": 299}}, {"jobs": {"edit": -1, "check": 301}},
            {"replaces": "p2"}, {"replaces": "missing"}, {"replaces": "p1", "jobs": {"other": 300}},
            {"asset": "USD"}, {"origin": "gift"}, {"settlement": ""},
            {"state": "cancelled"}, {"custody": "unchecked"}, {"unit": "sats"},
        ]:
            with self.subTest(change=change):
                rows = example()
                rows[2].update(change)
                with self.assertRaises(ValueError):
                    reconcile(rows)

    def test_one_cancelled_attempt_has_one_successor(self):
        rows = example()
        rows[2]["replaces"] = "p1"
        with self.assertRaises(ValueError):
            reconcile(rows)

    def test_job_must_correspond_to_replaced_attempt(self):
        rows = example()
        rows[1]["jobs"] = {"unattached": 1300}
        with self.assertRaises(ValueError):
            reconcile(rows)
