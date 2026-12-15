"""Count job IDs and their audiences in one Jobs NYC Postings snapshot."""
import argparse
from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path
import re
from urllib.request import urlopen

SOURCE = ("https://data.cityofnewyork.us/resource/kpav-sd4t.json?"
          "%24select=job_id,posting_type,post_until,process_date"
          "&%24order=job_id,posting_type,post_until&%24limit=10000")
ARCHIVE = Path(__file__).with_name("nyc-2026-12-08.json")
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def deadline(text):
    if text in (None, ""):
        return "until_filled"
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{2}-[A-Z]{3}-[0-9]{4}", text):
        raise ValueError("Unexpected post_until format")
    day, month, year = text.split("-")
    return date(int(year), MONTHS.index(month) + 1, int(day)).isoformat()


def group(rows):
    """Preserve repeated rows. Replace IDs with counts of identical patterns."""
    if not isinstance(rows, list) or not 0 < len(rows) < 10000:
        raise ValueError("Empty or possibly truncated response")
    batches, internal, external = set(), Counter(), defaultdict(list)
    for row in rows:
        key = row["job_id"]
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Missing job ID")
        batches.add(row["process_date"])
        if row["posting_type"] == "Internal":
            internal[key] += 1
        elif row["posting_type"] == "External":
            external[key].append(deadline(row.get("post_until")))
        else:
            raise ValueError("Unknown posting type")
    if len(batches) != 1:
        raise ValueError("Multiple process dates")
    batch = date.fromisoformat(batches.pop().split("T")[0]).isoformat()
    patterns = Counter((internal[k], tuple(sorted(external[k])))
                       for k in internal.keys() | external.keys())
    return {"process_date": batch,
            "patterns": [[n, i, list(e)] for (i, e), n in sorted(patterns.items())]}


def summarize(data, as_of):
    totals = Counter(external_only=0, internal_only=0, both=0)
    dates = Counter(earlier=0, same_day=0, later=0, until_filled=0, conflicting=0)
    for n, internal, ends in data["patterns"]:
        if (type(n) is not int or n < 1 or type(internal) is not int or internal < 0
                or not isinstance(ends, list) or not (internal or ends)):
            raise ValueError("Bad pattern counts")
        unique = {None if v == "until_filled" else date.fromisoformat(v) for v in ends}
        totals["rows"] += n * (internal + len(ends))
        totals["internal_rows"] += n * internal
        totals["ids"] += n
        if not ends:
            totals["internal_only"] += n
            continue
        totals["both" if internal else "external_only"] += n
        if len(unique) > 1:
            dates["conflicting"] += n
        elif None in unique:
            dates["until_filled"] += n
        else:
            end, = unique
            dates["earlier" if end < as_of else "later" if end > as_of else "same_day"] += n
    return {"process_date": data["process_date"], "as_of": as_of.isoformat(),
            **totals, "external_ids": sum(dates.values()), "external_dates": dict(dates)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true", help="read four public fields from NYC Open Data")
    cli.add_argument("--as-of", type=date.fromisoformat, help="date to compare with post_until")
    cli.add_argument("--patterns", action="store_true", help="print the grouped data instead of totals")
    args = cli.parse_args()
    if args.live:
        with urlopen(SOURCE, timeout=30) as reply:
            data = group(json.load(reply))
    else:
        data = json.loads(ARCHIVE.read_text(encoding="utf-8"))
    day = args.as_of or (date.today() if args.live else date(2026, 12, 15))
    print(json.dumps(data if args.patterns else summarize(data, day), indent=2))
