from datetime import date
import json
import unittest

from nyc import ARCHIVE, group, summarize


DAY = date(2026, 12, 15)


def row(key, audience="External", end=None):
    return {"job_id": key, "posting_type": audience, "post_until": end,
            "process_date": "2026-12-08T00:00:00.000"}


class JobsNYC(unittest.TestCase):
    def test_count_ids_after_matching_audiences(self):
        rows = [row("a", "Internal"), row("a"), row("b"), row("b"), row("c", "Internal")]
        d = summarize(group(rows), DAY)
        self.assertEqual((d["rows"], d["internal_rows"], d["ids"]), (5, 2, 3))
        self.assertEqual((d["both"], d["internal_only"], d["external_only"]), (1, 1, 1))
        self.assertEqual(d["external_ids"], 2)
        self.assertEqual(group(rows), group(rows[::-1]))

    def test_external_dates_only(self):
        rows = [row("a", end="14-DEC-2026"), row("a", "Internal", "17-DEC-2026"),
                row("b", end="15-DEC-2026"), row("b", end="15-DEC-2026"),
                row("c", end="01-JAN-2027"), row("d"), row("e"), row("e", end="01-JAN-2027"),
                row("f", end="17-DEC-2026"), row("f", end="18-DEC-2026")]
        self.assertEqual(summarize(group(rows), DAY)["external_dates"],
                         dict(earlier=1, same_day=1, later=1, until_filled=1, conflicting=2))

    def test_unreliable_source(self):
        for rows in [[], [row("a")] * 10000, [row("")], [row("a", "unknown")],
                     [row("a", end="31-FEB-2026")], [row("a", end="today")],
                     [row("x"), row("a") | {"process_date": "2026-11-30"}]]:
            with self.subTest(count=len(rows)), self.assertRaises(ValueError):
                group(rows)

    def test_bad_pattern(self):
        for fields in [[True, 1, []], [1, -1, []], [1, 0, []], [1, 0, ["bad date"]]]:
            with self.assertRaises(ValueError):
                summarize({"patterns": [fields]}, DAY)

    def test_archive(self):
        sample = json.loads(ARCHIVE.read_bytes())
        d = summarize(sample, DAY)
        self.assertEqual((d["rows"], d["internal_rows"], d["ids"]), (2756, 1341, 1426))
        self.assertEqual((d["both"], d["internal_only"], d["external_only"]), (1320, 16, 90))
        self.assertEqual(d["external_ids"], 1410)
        self.assertEqual(d["external_dates"],
                         dict(earlier=150, same_day=28, later=1227, until_filled=3, conflicting=2))
