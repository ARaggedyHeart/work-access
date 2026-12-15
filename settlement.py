"""Reconcile a single-asset payout export. Offline accounting only."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


def unique_object(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return record


def load_rows(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def label(x):
    return isinstance(x, str) and bool(x) and x == x.strip()


def positive(x):
    return type(x) is int and x > 0


def reconcile(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a non-empty list of attempts")
    asset = None
    history = defaultdict(list)
    by_job = Counter()
    held = defaultdict(Counter)
    cancelled = {}
    retried = set()
    seen = set()
    receipts = set()
    required = {"attempt", "asset", "units", "state", "jobs", "origin"}

    for index, row in enumerate(rows, 1):
        def check(ok, message):
            if not ok:
                raise ValueError(f"Row {index}: {message}")

        check(isinstance(row, dict) and required <= row.keys(), "missing field")
        attempt, state, origin = row["attempt"], row["state"], row["origin"]
        check(label(attempt) and attempt not in seen, "missing or repeated attempt")
        seen.add(attempt)
        check(label(row["asset"]), "missing unit")
        asset = asset or row["asset"]
        check(asset == row["asset"], "mixed currencies or units")
        check(state in ("cancelled", "pending", "received"), "unknown state")
        check(origin in ("work", "gift", "operator", "internal", "refund", "unknown"), "unknown origin")
        expected = required | ({"replaces"} if "replaces" in row else set())
        if state == "received":
            expected |= {"settlement", "custody"}
        check(row.keys() == expected, "fields do not match state")

        jobs, units = row["jobs"], row["units"]
        check(isinstance(jobs, dict) and positive(units), "expected positive integer units and a jobs object")
        check(bool(jobs) == (origin == "work"), "only work payments have job allocations")
        check(all(label(job) and positive(n) for job, n in jobs.items()), "bad allocation")
        if jobs:
            check(sum(jobs.values()) == units, "allocations do not add up")
        if "replaces" in row:
            old = row["replaces"]
            check(label(old) and old in cancelled and old not in retried, "invalid retry")
            check(bool(jobs.keys() & cancelled[old]), "retry must name a job from its cancelled predecessor")
            retried.add(old)
        for job in jobs:
            history[job].append(attempt)
            by_job.setdefault(job, 0)
        if state == "cancelled":
            cancelled[attempt] = set(jobs)
        if state != "received":
            continue

        settlement, custody = row["settlement"], row["custody"]
        check(label(settlement) and settlement not in receipts, "missing or repeated settlement")
        receipts.add(settlement)
        check(custody in ("own_key", "mint", "hosted"), "unknown custody")
        held[custody][origin] += units
        if custody == "own_key":
            by_job.update(jobs)

    return {
        "asset": asset,
        "history": dict(history),
        "cancelled": list(cancelled),
        "by_job": dict(by_job),
        "own_key": dict(held.pop("own_key", {})),
        "other_custody": {k: dict(v) for k, v in held.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    try:
        print(json.dumps(reconcile(load_rows(parser.parse_args().export)), indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
