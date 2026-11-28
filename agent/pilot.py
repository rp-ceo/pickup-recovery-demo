"""Measure collections against the original cohort of scheduled home returns."""
import argparse
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path


def instant(text):
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.utcoffset() is None:
        raise ValueError("Use timestamps with a time zone.")
    return value


def collection_rates(data):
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

    groups = {}
    for key, (group, start, end, visits_complete) in cases.items():
        totals = groups.setdefault(group, {"scheduled": 0, "first_visit": 0, "original_window": 0, "unverified": 0, "first_visit_unknown": 0})
        totals["scheduled"] += 1
        if len(scans[key]) != 1:
            totals["unverified"] += 1
            totals["first_visit_unknown"] += 1
            continue
        visit, collected = next(iter(scans[key]))
        arrived = visits[key].get(visit)
        if arrived is None or arrived > collected:
            totals["unverified"] += 1
            totals["first_visit_unknown"] += 1
            continue
        first = min(visits[key].values())
        if visits_complete and list(visits[key].values()).count(first) == 1:
            totals["first_visit"] += int(arrived == first)
        else:
            totals["first_visit_unknown"] += 1
        totals["original_window"] += int(start <= collected < end)
    for totals in groups.values():
        for metric in ("first_visit", "original_window"):
            totals[metric + "_per_100"] = round(100 * totals[metric] / totals["scheduled"], 2)
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    print(json.dumps(collection_rates(json.loads(parser.parse_args().file.read_text(encoding="utf-8"))), indent=2))
