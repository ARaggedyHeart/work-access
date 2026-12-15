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


def breakdown(row, check):
    """Normalize flat and itemized inputs without duplicating a receipt."""
    keys = {"origin", "jobs", "units"}
    parts = row["components"] if "components" in row else [{k: row[k] for k in keys}]
    check(isinstance(parts, list) and parts, "expected a non-empty component list")
    check(positive(row["units"]), "expected positive integer units")
    sources, allocation = Counter(), Counter()
    for part in parts:
        check(isinstance(part, dict) and part.keys() == keys, "invalid component fields")
        origin, jobs, units = part["origin"], part["jobs"], part["units"]
        check(origin in ("work", "gift", "operator", "internal", "refund", "unknown"), "unknown origin")
        check(isinstance(jobs, dict) and positive(units), "expected positive integer units and a jobs object")
        check(bool(jobs) == (origin == "work"), "only work payments have job allocations")
        check(all(label(job) and positive(n) for job, n in jobs.items()), "bad allocation")
        if jobs:
            check(sum(jobs.values()) == units, "allocations do not add up")
            allocation.update(jobs)
        sources[origin] += units
    check(sum(sources.values()) == row["units"], "components do not add up")
    return sources, allocation


def compare_prices(asset, by_job, sheet):
    if not isinstance(sheet, dict) or sheet.keys() != {"asset", "jobs"} or sheet["asset"] != asset:
        raise ValueError("Expected a price sheet with the same asset and unit")
    prices = sheet["jobs"]
    if not isinstance(prices, dict) or not all(label(k) and type(n) is int and n >= 0 for k, n in prices.items()):
        raise ValueError("Expected nonnegative integer prices by job")
    return {
        job: {
            "received": by_job[job],
            "agreed": prices.get(job),
            "difference": by_job[job] - prices[job] if job in prices else None,
        }
        for job in sorted(by_job.keys() | prices.keys())
    }


def reconcile(rows, agreed=None):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a non-empty list of attempts")
    asset = None
    history = defaultdict(list)
    by_job = Counter()
    held = defaultdict(Counter)
    cancelled = {}
    retried = set()
    seen = set()
    remaining = {}
    reversals = {}
    required = {"attempt", "asset", "units", "state"}

    for index, row in enumerate(rows, 1):
        def check(ok, message):
            if not ok:
                raise ValueError(f"Row {index}: {message}")

        check(isinstance(row, dict) and required <= row.keys(), "missing field")
        attempt, state = row["attempt"], row["state"]
        check(label(attempt) and attempt not in seen, "missing or repeated attempt")
        seen.add(attempt)
        check(label(row["asset"]), "missing unit")
        asset = asset or row["asset"]
        check(asset == row["asset"], "mixed currencies or units")
        check(state in ("cancelled", "pending", "received", "reversal"), "unknown state")
        expected = required | ({"replaces"} if "replaces" in row else set())
        settled = state in ("received", "reversal")
        if settled:
            expected |= {"settlement", "custody"}
        if state == "reversal":
            check("replaces" not in row, "a reversal is not a retry")
            expected |= {"reverses"}
        if "components" in row:
            check(settled, "only settled rows can be itemized")
            expected |= {"components"}
        else:
            expected |= {"origin", "jobs"}
        check(row.keys() == expected, "fields do not match state")
        sources, jobs = breakdown(row, check)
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
        if not settled:
            continue

        settlement, custody = row["settlement"], row["custody"]
        check(label(settlement) and settlement not in remaining and settlement not in reversals,
              "missing or repeated settlement")
        check(custody in ("own_key", "mint", "hosted"), "unknown custody")
        if state == "received":
            remaining[settlement] = (custody, sources, jobs)
            held[custody].update(sources)
            if custody == "own_key":
                by_job.update(jobs)
            continue

        original = row["reverses"]
        check(label(original) and original in remaining, "expected an earlier receipt")
        bucket, available, allocations = remaining[original]
        check(custody == bucket, "reversal changes custody")
        check(sources <= available and jobs <= allocations, "reversal exceeds the remaining allocation")
        available.subtract(sources)
        allocations.subtract(jobs)
        held[custody].subtract(sources)
        if custody == "own_key":
            by_job.subtract(jobs)
        reversals[settlement] = {"reverses": original, "units": row["units"]}

    result = {
        "asset": asset,
        "history": dict(history),
        "cancelled": list(cancelled),
        "by_job": dict(by_job),
        "own_key": dict(held.pop("own_key", {})),
        "other_custody": {k: dict(v) for k, v in held.items()},
    }
    if reversals:
        result["reversals"] = reversals
    if agreed is not None:
        result["price_check"] = compare_prices(asset, by_job, agreed)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--agreed", type=Path, help="Local JSON file with asset and agreed prices by job")
    args = parser.parse_args()
    try:
        prices = load_rows(args.agreed) if args.agreed else None
        if args.agreed and prices is None:
            raise ValueError("Empty price sheet")
        print(json.dumps(reconcile(load_rows(args.export), prices), indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
