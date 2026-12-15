"""Synthetic public-feed shapes. No live requests."""
from io import BytesIO
import json
import unittest
from unittest.mock import patch

from access import classify, measure, pages


def task(**values):
    return dict({"id": "demo", "chainId": 4217, "status": "open", "mode": "bounty",
                 "identity": [], "verifiedBy": [], "stakeRequired": False,
                 "hasAccessPassword": False, "submissionWindowOpen": True,
                 "submissionCount": 0}, **values)


def response(**values):
    return BytesIO(json.dumps({"tasks": [task()], "hasMore": False, **values}).encode())


class AccessTests(unittest.TestCase):
    def test_priority_and_fee(self):
        self.assertEqual(classify(task(verifiedBy=["tap:identity:verified"], submissionCount=70)), "tap")
        self.assertEqual(classify(task(identity=["member"])), "other_identity")
        self.assertEqual(classify(task(verifiedBy=["unknown-check"])), "other_identity")
        self.assertEqual(classify(task(hasAccessPassword=True)), "restricted")
        self.assertEqual(classify(task(stakeRequired=True)), "restricted")
        self.assertEqual(classify(task(submissionWindowOpen=False)), "restricted")
        self.assertEqual(classify(task(mode="claim")), "other_mode")
        self.assertEqual(classify(task(submissionCount=49)), "review")
        self.assertEqual(classify(task(submissionCount=50, mode="benchmark")), "fee")

    def test_uncertainty(self):
        for count in (True, None, "4", -1):
            self.assertEqual(classify(task(submissionCount=count)), "unknown")
        for field in ("verifiedBy", "identity", "stakeRequired", "hasAccessPassword",
                      "submissionWindowOpen", "mode", "submissionCount"):
            row = task()
            del row[field]
            self.assertEqual(classify(row), "unknown")

    def test_unique_per_network(self):
        sample = measure([{"tasks": [task(), task(chainId=8453), task(), task(status="closed")]}])
        self.assertEqual((sample["open"], sample["duplicates"], sample["skipped"]), (2, 1, 1))
        self.assertEqual(sample["networks"]["Base"]["review"], 1)
        with self.assertRaises(ValueError):
            measure([{"tasks": [task(), task(submissionCount=50)]}])

    @patch("access.urlopen")
    def test_cursor(self, fetch):
        fetch.side_effect = [response(hasMore=True, nextCursor="time+zone"), response(tasks=[])]
        self.assertEqual(len(list(pages(4217))), 2)
        self.assertIn("cursor=time%2Bzone", fetch.call_args.args[0].full_url)
        fetch.side_effect = [response(hasMore=True, nextCursor="x") for _ in range(2)]
        with self.assertRaises(ValueError):
            list(pages(4217))

    @patch("access.urlopen")
    def test_bad_page(self, fetch):
        for invalid in [response(hasMore=True), response(tasks=[task(chainId=8453)]),
                        response(hasMore="false"), response(tasks=None)]:
            fetch.return_value = invalid
            with self.assertRaises(ValueError):
                list(pages(4217))
