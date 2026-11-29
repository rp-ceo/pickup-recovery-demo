"""Measure collections against the original cohort of scheduled home returns."""
import argparse
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path


def instant(text):
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.utcoffset() is None:
        raise ValueError("Use timestamps with a time zone.")
    return value.astimezone(timezone.utc)


def collection_rates(data):
    as_of = instant(data["as_of"]) if "as_of" in data else None
    cases = {}
    for row in data["scheduled"]:
        key = row["return_id"]
        start, end = instant(row["start"]), instant(row["end"])
        if not key or key in cases or end <= start:
            raise ValueError("Each scheduled return needs one original window.")
        cases[key] = (row["group"], start, end, row.get("visits_complete") is True)
    visits = defaultdict(dict)
    scans = defaultdict(set)
    for row in data["arrivals"]:
        key, visit = row["return_id"], row["visit_id"]
        at = instant(row["at"])
        if key not in cases or not visit or visits[key].get(visit, at) != at:
            raise ValueError("A carrier arrival could not be matched to one return and visit.")
        visits[key][visit] = at
    for row in data["scans"]:
        key, visit = row["return_id"], row["visit_id"]
        if key not in cases:
            raise ValueError("A collection scan refers to an unknown return.")
        scans[key].add((visit, instant(row["at"])))

    misses = defaultdict(set)
    for row in data.get("first_visit_misses", []):
        key = row["return_id"]
        if key not in cases:
            raise ValueError("A carrier-confirmed first-visit miss refers to an unknown return.")
        misses[key].add(instant(row["at"]))

    groups = {}
    for key, (group, start, end, visits_complete) in cases.items():
        totals = groups.setdefault(group, dict.fromkeys(
            ("assigned", "pending", "scheduled", "first_visit", "confirmed_first_misses", "first_visit_unknown",
             "original_window", "unverified"), 0))
        totals["assigned"] += 1
        cutoff = start + timedelta(days=7)
        if as_of is not None and as_of < cutoff:
            totals["pending"] += 1
            continue
        totals["scheduled"] += 1
        recorded = {(visit, at) for visit, at in scans[key] if start <= at < cutoff}
        arrivals = {visit: at for visit, at in visits[key].items() if start <= at < cutoff}
        miss = any(start <= at < cutoff for at in misses[key])
        outcome = "confirmed_first_misses" if miss else "first_visit_unknown"
        verified = False
        if len(recorded) == 1:
            visit, collected = recorded.pop()
            arrived = arrivals.get(visit)
            if arrived is not None and arrived <= collected:
                verified = True
                totals["original_window"] += int(collected < end)
                first = min(arrivals.values())
                if visits_complete and list(arrivals.values()).count(first) == 1:
                    if arrived > first:
                        outcome = "confirmed_first_misses"
                    else:
                        outcome = "first_visit_unknown" if miss else "first_visit"
        totals["unverified"] += int(not verified)
        totals[outcome] += 1
    for totals in groups.values():
        for metric in ("first_visit", "confirmed_first_misses", "first_visit_unknown", "original_window"):
            totals[metric + "_per_100"] = (round(100 * totals[metric] / totals["scheduled"], 2)
                                           if totals["scheduled"] else None)
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    print(json.dumps(collection_rates(json.loads(parser.parse_args().file.read_text(encoding="utf-8"))), indent=2))
