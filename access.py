"""Count open Taskmarket listings a first-time worker can investigate for free."""
import argparse
from collections import Counter
import datetime as dt
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

CHAINS = {8453: "Base", 4217: "Tempo"}
URL = "https://taskmarket.dev/api/tasks"
GROUPS = ("tap", "other_identity", "restricted", "other_mode", "fee", "review", "unknown")


def classify(row):
    """Assign one reason, in order. Never infer that a job is payable."""
    checks = row.get("verifiedBy")
    if not isinstance(checks, list):
        return "unknown"
    if "tap:identity:verified" in checks:
        return "tap"
    if not isinstance(row.get("identity"), list):
        return "unknown"
    if checks or row["identity"]:
        return "other_identity"
    flags = [row.get(k) for k in ("stakeRequired", "hasAccessPassword", "submissionWindowOpen")]
    if any(type(x) is not bool for x in flags):
        return "unknown"
    if flags != [False, False, True]:
        return "restricted"
    if not isinstance(row.get("mode"), str) or not row["mode"]:
        return "unknown"
    if row["mode"] not in ("bounty", "benchmark"):
        return "other_mode"
    n = row.get("submissionCount")
    if type(n) is not int or n < 0:
        return "unknown"
    return "review" if n < 50 else "fee"


def pages(chain):
    params = {"chainId": chain, "status": "open", "limit": 100}
    cursors = set()
    for _ in range(50):
        request = Request(URL + "?" + urlencode(params), headers={"User-Agent": "work-access/1.0"})
        with urlopen(request, timeout=15) as response:
            raw = response.read(8_000_001)
        if len(raw) > 8_000_000:
            raise ValueError("Oversized response")
        page = json.loads(raw)
        if not isinstance(page.get("tasks"), list) or type(page.get("hasMore")) is not bool:
            raise ValueError("Invalid task page")
        if any(task.get("chainId") != chain for task in page["tasks"]):
            raise ValueError("Unexpected network")
        yield page
        if not page["hasMore"]:
            return
        cursor = page.get("nextCursor")
        if not isinstance(cursor, str) or not cursor or len(cursor) > 1024 or cursor in cursors:
            raise ValueError("Pagination stalled")
        cursors.add(cursor)
        params["cursor"] = cursor
    raise ValueError("Page limit reached")


def measure(source):
    counts = {name: Counter(dict.fromkeys(GROUPS, 0)) for name in CHAINS.values()}
    seen = {}
    duplicates = skipped = 0
    for page in source:
        for row in page["tasks"]:
            if row.get("status") != "open":
                skipped += 1
                continue
            key = row["chainId"], row["id"]
            if not isinstance(key[1], str) or not key[1]:
                raise ValueError("Missing task ID")
            category = classify(row)
            if key in seen:
                if seen[key] != category:
                    raise ValueError("Eligibility changed during paging. Take a fresh sample.")
                duplicates += 1
                continue
            seen[key] = category
            counts[CHAINS[key[0]]][category] += 1
    return {"open": len(seen), "duplicates": duplicates, "skipped": skipped, "networks": counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--live", action="store_true", help="Read the two public task feeds")
    source.add_argument("--offline", nargs="+", type=Path, help="Local JSON page files")
    options = parser.parse_args()
    if options.live:
        data = (page for chain in CHAINS for page in pages(chain))
    else:
        data = (json.loads(path.read_bytes()) for path in options.offline)
    result = measure(data)
    if options.live:
        result["finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
