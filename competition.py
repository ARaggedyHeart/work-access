"""Measure competition for completed Taskmarket Base bounties, using public counts."""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import re
from statistics import median
from urllib.request import Request, urlopen

URL = "https://taskmarket.dev/api/tasks?status=completed&limit=100&chainId=8453"
FIELDS = ("referenceCode", "reward", "submissionCount", "awardCount")
SCALE = Decimal(1_000_000)


def extract(page):
    """Omit free text, identities and all non-bounty modes from the public sample."""
    tasks = page["tasks"]
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= 100:
        raise ValueError("Expected one nonempty page")
    for row in tasks:
        if row["chainId"] != 8453 or row["status"] != "completed":
            raise ValueError("Unexpected network or task status")
        if row["mode"] == "bounty":
            yield {name: row[name] for name in FIELDS}


def number(n):
    if type(n) not in (int, str) or not re.fullmatch(r"[0-9]{1,24}", str(n)):
        raise ValueError("Expected a nonnegative integer")
    return int(n)


def summary(rows):
    seen = set()
    submissions, rewards, awards = [], [], []
    for row in rows:
        code = row["referenceCode"]
        if not re.fullmatch(r"TSK-[A-Z0-9]{8}", code) or code in seen:
            raise ValueError("Duplicate or invalid reference code")
        seen.add(code)
        count = number(row["submissionCount"])
        if not count:
            raise ValueError("Cannot divide by zero submissions")
        submissions.append(count)
        rewards.append(number(row["reward"]))
        awards.append(number(row["awardCount"]))
    if not seen:
        raise ValueError("No completed bounties on page")
    gross = sum(rewards) / SCALE
    per_listing = [Decimal(r) / SCALE / n for r, n in zip(rewards, submissions)]
    return {
        "bounties": len(seen),
        "submissions": sum(submissions),
        "indexed_awards": sum(awards),
        "median_submissions": median(submissions),
        "at_least_50_submissions": sum(n >= 50 for n in submissions),
        "gross_USDC": f"{gross:.6f}",
        "overall_gross_per_submission_USDC": f"{gross / sum(submissions):.6f}",
        "median_listing_gross_per_submission_USDC": f"{median(per_listing):.6f}",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--csv", type=Path, help="Four-column data, reward in millionths of USDC")
    source.add_argument("--live", action="store_true", help="Read one new public Base page")
    args = parser.parse_args()
    if args.live:
        request = Request(URL, headers={"User-Agent": "work-access/1.0 (public counts)"})
        with urlopen(request, timeout=20) as response:
            raw = response.read(8_000_001)
        if len(raw) > 8_000_000:
            raise ValueError("Oversized response")
        result = summary(extract(json.loads(raw)))
    else:
        with args.csv.open(newline="", encoding="utf-8") as file:
            table = csv.DictReader(file)
            if table.fieldnames != list(FIELDS):
                raise ValueError("Unexpected CSV header")
            result = summary(table)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
