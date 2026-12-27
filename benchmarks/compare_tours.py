"""Recompute interruption decisions and independent X11 and Windows dismissal times."""

import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median

from benchmarks.linux_lab import check
from benchmarks.takeover_lab import compare

DOCS = Path(__file__).resolve().parents[1] / "docs"
CASES = tuple((step, event, delay) for event, delay in
              (("input", 45), ("focus", 105), ("focus", 180), ("input", 230))
              for step in (1, 2, 3))


def windows_stops(data):
    manifest = (DOCS/"SHA256SUMS-0.72.0.txt").read_text().splitlines()
    check(data["wheel_sha256"] + "  open_computer_use-0.72.0-py3-none-any.whl" in manifest
          and data["chrome"] == "159.0.8154.113" and len(data["runs"]) == 2, "wrong build")
    results = {}
    for mode, run in zip(("standard", "instant"), data["runs"], strict=True):
        check(run["motion"] == mode and run["quiet_steps"] == run["resumed_steps"] == 3
              and len(run["stops"]) == len(CASES), "incomplete run")
        values = []
        for expected, row in zip(CASES, run["stops"], strict=True):
            check((row["step"], row["event"], row["delay_ms"]) == expected
                  and type(row["step"]) is int and type(row["delay_ms"]) is int, "wrong interruption")
            ms = row["native_ms"]
            check(type(ms) in (float, int) and isfinite(ms) and 0 < ms < 600, "invalid elapsed time")
            values.append(ms)
        results[mode] = dict(n=len(values), median_ms=round(median(values), 4), max_ms=max(values))
    return results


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
    windows = windows_stops(json.loads((DOCS/"chrome-stop-evidence.json").read_bytes()))
    print(json.dumps({"policy": decisions, "dismissal": dismissal, "windows": windows}, indent=2, allow_nan=False))
