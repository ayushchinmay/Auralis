"""Score shortened-name trials and paired one-pass and two-pass lookup times offline."""

from collections import Counter
import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median

from benchmarks.compare_grounding import EVIDENCE as PRIOR, score as grid_score
from benchmarks.grounding_lab import COMMIT, FIXTURE, RESOLVER
from benchmarks.linux_lab import check
from benchmarks.short_lab import CASES, GUIDES, LABELS, scan_cases

EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "short-evidence.json"


def elapsed(value):
    check(type(value) in (int, float) and isfinite(value) and value > 0, "invalid latency")
    return value


def stats(values):
    return {"n": len(values), "median_ms": round(median(values), 4),
            "p95_ms": sorted(values)[ceil(len(values)*.95)-1]}


def evaluate(run, *, paired):
    check((run["commit"], run["fixture"], run["resolver"]) == (COMMIT, FIXTURE, RESOLVER), "wrong reference")
    arms = {"skyfall": {}, "freefall": {}}
    single, double, lookup = [], [], {}
    for key, titles in LABELS.items():
        fixture = run[key]
        order = fixture["order"]
        check(all(type(n) is int for n in order) and sorted(order) == list(range(len(titles))), "invalid order")
        expected = [titles.index(CASES[key][i][2]) for i in GUIDES[key]]
        check(fixture["overlays"] == expected and all(type(i) is int for i in fixture["overlays"])
              and fixture["tour"] == "verified" and fixture["collision_cleared"] is (key == "tools")
              and type(fixture["actions"]) is int and fixture["actions"] == 0, "invalid desktop evidence")
        times = []
        for (tag, _, target), row in zip(CASES[key], fixture["rows"], strict=True):
            group, expected, sky, other, ms = row
            check(group == tag and expected == (titles.index(target) if target else None)
                  and all(i is None or type(i) is int and i in order for i in (expected, sky, other)),
                  "invalid expected or observed match")
            times.append(elapsed(ms))
            for side, actual in zip(arms.values(), (sky, other), strict=True):
                if target:
                    state = "hit" if actual == expected else "miss" if actual is None else "wrong"
                else:
                    state = "refused" if actual is None else "false_target"
                for category in (key, group, "all"):
                    counts = side.setdefault(category, Counter())
                    counts["n"] += 1
                    counts["correct"] += int(actual == expected)
                    counts[state] += 1
        lookup[key] = stats(times)
        if paired:
            for spec, row in zip(scan_cases(key), fixture["paired"], strict=True):
                index, one, two, again_two, again_one = row
                check(type(index) is int and index == spec[0], "unexpected timing pair")
                single.extend([elapsed(one), elapsed(again_one)])
                double.extend([elapsed(two), elapsed(again_two)])
    report = {"decisions": arms, "lookup": lookup}
    if paired:
        report["comparison"] = {"one_scan": stats(single), "two_scans": stats(double),
                                "faster_pairs": sum(a < b for a, b in zip(single, double, strict=True))}
    return report


def score(data):
    earlier = json.loads(PRIOR.read_bytes())
    rerun = data["grids"]
    check(rerun["upstream"] == earlier["upstream"], "changed upstream decisions")
    for a, b in zip(earlier["grids"], rerun["grids"], strict=True):
        check(a["order"] == b["order"] and all(row[3] == old[3] for row, old in zip(b["rows"], a["rows"])),
              "different published baseline")
    first, final = data["development"], data["release"]
    for key in LABELS:
        check(first[key]["order"] == final[key]["order"] and all(
            a[3] == b[3] for a, b in zip(first[key]["rows"], final[key]["rows"])), "different trial baseline")
    return {"first": evaluate(first, paired=False)["decisions"]["skyfall"]["all"],
            "final": evaluate(final, paired=True), "repeated_grids": grid_score(rerun)}


if __name__ == "__main__":
    print(json.dumps(score(json.loads(EVIDENCE.read_bytes())), indent=2, allow_nan=False))
