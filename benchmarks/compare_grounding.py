"""Re-score the paired matchers without loading any upstream code or connecting to a display."""

from collections import Counter
import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median

from benchmarks.grounding_lab import COMMIT, FIXTURE, GRIDS, RESOLVER, cases
from benchmarks.linux_lab import check

EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "grounding-evidence.json"


def score(data):
    check((data["commit"], data["resolver"], data["fixture"]) == (COMMIT, RESOLVER, FIXTURE),
          "different upstream release")
    public = data["upstream"]
    check(len(public) == 6 and all(len(row) == 3 and all(type(v) is bool for v in row)
                                  and row[0] == (i < 5) and row[2] for i, row in enumerate(public)),
          "invalid upstream self-test")
    grids = data["grids"]
    check(len(grids) == len(GRIDS) == len({tuple(grid["order"]) for grid in grids}), "missing grid")
    times, result = [], {}
    for n, grid in enumerate(grids):
        order = grid["order"]
        check(all(type(v) is int for v in order) and sorted(order) == list(range(9)), "invalid provider order")
        check(grid["overlays"] == [2, 0, 8, 2] and grid["cleared"] == ["earlier", "change"]
              and grid["tour"] == "verified" and type(grid["actions"]) is int and grid["actions"] == 0,
              "overlay verification failed")
        for (group, _, key), row in zip(cases(n), grid["rows"], strict=True):
            tag, expected, sky, other, ms = row
            check(tag == group and key == expected and all(v is None or type(v) is int and v in order
                                                           for v in (expected, sky, other)), "invalid decision row")
            check(type(ms) in (float, int) and isfinite(ms) and ms > 0, "invalid timing")
            times.append(ms)
            for label, guess in (("skyfall", sky), ("freefall", other)):
                if expected is None:
                    status = "refused" if guess is None else "false_target"
                else:
                    status = "hit" if guess == expected else "miss" if guess is None else "wrong"
                counts = result.setdefault(label, {})
                for category in (group, "all"):
                    bucket = counts.setdefault(category, Counter())
                    bucket[status] += 1
                    bucket["correct"] += int(expected == guess)
                    bucket["n"] += 1
    return {"grids": result, "upstream_correct": {key: sum(row[i] for row in public)
            for i, key in enumerate(("skyfall", "freefall"), 1)},
            "skyfall_lookup_ms": {"median": round(median(times), 4), "p95": sorted(times)[ceil(.95*len(times))-1]}}


if __name__ == "__main__":
    print(json.dumps(score(json.loads(EVIDENCE.read_bytes())), indent=2, allow_nan=False))
