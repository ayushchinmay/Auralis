"""Recompute the interruption decisions and the independent X11 dismissal measurements."""

import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median

from benchmarks.linux_lab import check
from benchmarks.takeover_lab import compare

DOCS = Path(__file__).resolve().parents[1] / "docs"


def timings(report):
    check(set(report) == {"wheel_sha256", "mapped_ms", "stops", "no_action"}
          and report["no_action"] is True and len(report["stops"]) == 36, "incomplete tour data")
    times = report["mapped_ms"]
    check(len(times) == 3 and all(type(t) in (int, float) and isfinite(t) and 0 < t < 25000 for t in times)
          and all(b-a >= 1549 for a, b in zip(times, times[1:])), "invalid mapping order")
    labels = ("motion", "escape", "button")
    samples = {label: [] for label in (*labels, "all")}
    for i, row in enumerate(report["stops"]):
        check(set(row) == {"event", "dismiss_ms"} and row["event"] == labels[i%3], "wrong trial order")
        value = row["dismiss_ms"]
        check(type(value) in (int, float) and isfinite(value) and value > 0, "invalid dismissal")
        samples[row["event"]].append(value)
        samples["all"].append(value)
    return {k: {"n": len(v), "median_ms": round(median(v), 4),
                "p95_ms": sorted(v)[ceil(len(v)*.95)-1]} for k, v in samples.items()}


if __name__ == "__main__":
    decisions = compare(json.loads((DOCS/"takeover-evidence.json").read_bytes()))
    dismissal = timings(json.loads((DOCS/"tour-evidence.json").read_bytes()))
    print(json.dumps({"policy": decisions, "dismissal": dismissal}, indent=2, allow_nan=False))
