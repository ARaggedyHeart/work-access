import unittest

from competition import extract, summary


def sample(code="TSK-00000001", **changes):
    return dict(dict(chainId=8453, status="completed", mode="bounty", referenceCode=code,
                     reward="2000000", submissionCount=10, awardCount=1, description="omit"), **changes)


class CompetitionTests(unittest.TestCase):
    def test_selects_bounties_and_only_counts(self):
        rows = list(extract({"tasks": [sample(), sample(mode="campaign")]}))
        self.assertEqual(len(rows), 1)
        self.assertEqual(set(rows[0]), {"referenceCode", "reward", "submissionCount", "awardCount"})

    def test_pooling_weights_each_submission(self):
        result = summary([sample(), sample("TSK-00000002", reward="1000000",
                                           submissionCount=50, awardCount=3)])
        self.assertEqual(result["at_least_50_submissions"], 1)
        self.assertEqual(result["overall_gross_per_submission_USDC"], "0.050000")
        self.assertEqual(result["median_listing_gross_per_submission_USDC"], "0.110000")
        self.assertEqual(result["indexed_awards"], 4)
        self.assertEqual(result["median_submissions"], 30)

    def test_rejects_ambiguous_data(self):
        for rows in ([], [sample()] * 2, [sample(submissionCount=0)], [sample(reward="1.5")],
                     [sample(awardCount=-1)], [sample(submissionCount=True)], [sample("=open")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                summary(rows)

    def test_checks_feed(self):
        for row in (sample(chainId=4217), sample(status="open")):
            with self.assertRaises(ValueError):
                list(extract({"tasks": [row]}))
