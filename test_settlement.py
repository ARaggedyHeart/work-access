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


def mixed():
    rows = example()
    row = rows[1]
    del row["origin"], row["jobs"]
    row["components"] = [
        {"origin": "work", "units": 1100, "jobs": {"edit": 700, "check": 400}},
        {"origin": "operator", "units": 200, "jobs": {}},
    ]
    return rows


class TestBreakdown(unittest.TestCase):
    def test_one_arrival_two_origins(self):
        out = reconcile(mixed())
        self.assertEqual(out["by_job"], {"edit": 1000, "check": 400})
        self.assertEqual(out["own_key"], {"work": 1400, "operator": 200})
        self.assertEqual(out["other_custody"], {"mint": {"gift": 100}})
        self.assertEqual(out["history"], reconcile(example())["history"])

    def test_split_work_records_one_attempt_per_job(self):
        rows = mixed()
        rows[1]["components"][1] = {"origin": "work", "units": 200, "jobs": {"check": 200}}
        self.assertEqual(reconcile(rows), reconcile(example()))

    def test_one_receipt_one_custodian(self):
        rows = mixed()
        rows[1]["custody"] = "mint"
        out = reconcile(rows)
        self.assertEqual(out["other_custody"]["mint"], {"work": 1100, "operator": 200, "gift": 100})
        self.assertEqual(out["by_job"], {"edit": 300, "check": 0})
        self.assertEqual(out["own_key"], {"work": 300})

    def test_ambiguous_or_unbalanced_batch_is_rejected(self):
        for change in [
            {"origin": "work"}, {"jobs": {}}, {"units": 1100}, {"components": []},
            {"components": [None]}, {"components": {}}, {"components": "work"},
            {"state": "pending"}, {"custody": None}, {"settlement": "ln:rest"},
        ]:
            with self.subTest(change=change):
                rows = mixed()
                rows[1].update(change)
                with self.assertRaises(ValueError):
                    reconcile(rows)

    def test_bad_component_is_rejected(self):
        for change in [
            {"jobs": {"edit": 200}}, {"origin": "work"}, {"origin": "unexpected"},
            {"units": True}, {"units": 200.0}, {"units": -100}, {"units": 0},
            {"custody": "own_key"}, {"settlement": "second"}, {"asset": "sat"},
        ]:
            with self.subTest(change=change):
                rows = mixed()
                rows[1]["components"][1].update(change)
                with self.assertRaises(ValueError):
                    reconcile(rows)
        for jobs in [{"edit": 700, "check": 401}, {"elsewhere": 1100}]:
            rows = mixed()
            rows[1]["components"][0]["jobs"] = jobs
            with self.assertRaises(ValueError):
                reconcile(rows)


class TestAgreedPrices(unittest.TestCase):
    def test_extra_receipt_stays_visible(self):
        rows = mixed()
        rows.append(rows[2] | {"attempt": "p5", "settlement": "ln:extra", "units": 1, "jobs": {"edit": 1}})
        report = reconcile(rows, {"asset": "sat", "jobs": {"edit": 1000, "missing": 45}})
        self.assertEqual(report["by_job"]["edit"], 1001)
        self.assertEqual(report["own_key"], {"work": 1401, "operator": 200})
        self.assertEqual(report["price_check"], {
            "edit": {"received": 1001, "agreed": 1000, "difference": 1},
            "check": {"received": 400, "agreed": None, "difference": None},
            "missing": {"received": 0, "agreed": 45, "difference": -45},
        })

    def test_bad_price_sheet(self):
        for prices in [
            {}, [], {"asset": "USD", "jobs": {}}, {"asset": "sat", "jobs": {"edit": True}},
            {"asset": "sat", "jobs": {"edit": -5}}, {"asset": "sat", "jobs": {"edit": 90.0}},
            {"asset": "sat", "jobs": {"": 3}}, {"asset": "sat", "jobs": {"edit": 10}, "unit": "cent"},
        ]:
            with self.subTest(prices=prices), self.assertRaises(ValueError):
                reconcile(mixed(), prices)


def reversal(**changes):
    return {
        "attempt": "p5", "state": "reversal", "asset": "sat", "units": 200,
        "settlement": "ln:return", "reverses": "ln:batch", "custody": "own_key",
        "origin": "work", "jobs": {"check": 200},
    } | changes


class TestReturns(unittest.TestCase):
    def test_partial_return_and_price(self):
        rows = example() + [reversal()]
        out = reconcile(rows, {"asset": "sat", "jobs": {"edit": 1000, "check": 600}})
        self.assertEqual(out["history"]["check"], ["p2", "p5"])
        self.assertEqual(out["cancelled"], ["p1"])
        self.assertEqual(out["own_key"], {"work": 1400})
        self.assertEqual(out["by_job"], {"edit": 1000, "check": 400})
        self.assertEqual(out["price_check"]["check"]["difference"], -200)
        self.assertEqual(out["reversals"], {"ln:return": {"reverses": "ln:batch", "units": 200}})
        self.assertEqual(rows[:-1], example())

    def test_two_returns_can_exhaust_a_single_payment(self):
        last = reversal(attempt="p6", settlement="ln:r2", units=1100, jobs={"edit": 700, "check": 400})
        rows = example() + [reversal(), last]
        self.assertEqual(reconcile(rows)["own_key"], {"work": 300})
        self.assertEqual(reconcile(rows)["by_job"], {"edit": 300, "check": 0})
        with self.assertRaises(ValueError):
            reconcile(rows + [reversal(attempt="p7", settlement="ln:r3", units=1, jobs={"edit": 1})])

    def test_itemized_return_preserves_sources(self):
        debit = reversal(units=300)
        del debit["origin"], debit["jobs"]
        debit["components"] = [
            {"origin": "work", "units": 100, "jobs": {"check": 100}},
            {"origin": "operator", "units": 200, "jobs": {}},
        ]
        out = reconcile(mixed() + [debit])
        self.assertEqual(out["own_key"], {"work": 1300, "operator": 0})
        self.assertEqual(out["by_job"], {"edit": 1000, "check": 300})
        with self.assertRaises(ValueError):
            reconcile(example() + [debit])

    def test_mint_debit_does_not_change_direct_work(self):
        gift = reversal(reverses="ln:tip", units=50, jobs={}, origin="gift", custody="mint")
        out = reconcile(example() + [gift])
        self.assertEqual(out["other_custody"], {"mint": {"gift": 50}})
        self.assertEqual(out["own_key"], {"work": 1600})

    def test_debit_cannot_shift_cost_or_create_another_receipt(self):
        for change in [
            {"reverses": "p2"}, {"reverses": "ln:missing"}, {"reverses": []},
            {"settlement": "ln:batch"}, {"origin": "refund", "jobs": {}},
            {"custody": "mint"}, {"units": 701, "jobs": {"edit": 701}},
            {"replaces": "p1"}, {"state": "cancelled"}, {"state": "received"},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                reconcile(example() + [reversal(**change)])
        with self.assertRaises(ValueError):
            reconcile([reversal()] + example())
        for change in [{"reverses": "ln:return", "settlement": "ln:r2"}, {}]:
            with self.assertRaises(ValueError):
                reconcile(example() + [reversal(), reversal(attempt="p6", **change)])
