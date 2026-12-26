"""Score the retained synthetic trials and optionally verify the published competitor data."""

import argparse
from hashlib import sha1
import json
from math import isfinite
from pathlib import Path
from statistics import median

from benchmarks.compare_directions import RESULTS_BLOB
from benchmarks.linux_lab import check
from benchmarks.photo_lab import NAMES, REVISION, TASK

REPORT = Path(__file__).resolve().parents[1] / "docs" / "photo-evidence.json"


def reference(raw):
    blob = b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw
    check(sha1(blob).hexdigest() == RESULTS_BLOB, "unexpected results file")
    data = json.loads(raw)
    check(data["method"]["readback_interval_ms"] == 250, "polling interval")
    results = {}
    for row in data["results"]:
        tool = row["tool"]
        if row["scenario_id"] != "rename-files" or tool not in ("skydive", "freefall"):
            continue
        check(tool not in results and row["instruction"] == TASK, "unexpected task")
        if tool == "freefall":
            check(row["confirmations"] == "off" and row["would_confirm_count"] == 8, "permission policy")
        results[tool] = {"passed": row["pass"], "ms": row["ms"], "mode": row["input_mode"]}
    check(set(results) == {"skydive", "freefall"}, "missing competitor")
    return results


def score(row, ai):
    check(row["ai"] is ai and set(row) == {"ai", "status", "vote_ms", "verified_ms", "polls",
                                           "final", "completed", "restored"}, "invalid fields")
    prev, passed = 0, False
    for tick, success in row["polls"]:
        check(not passed and type(success) is bool and type(tick) in (int, float)
              and isfinite(tick) and 249 <= tick-prev and tick <= 180000, "unexpected poll")
        prev, passed = tick, success
    if row["status"] != "verified" or not passed:
        return None
    verified, vote = row["verified_ms"], row["vote_ms"]
    check((0 < vote <= verified if ai else vote is None) and 3200 + (vote or 0) <= verified < 180000
          and prev >= 3200 + (vote or 0), "invalid time")
    files = row["final"]
    check(row["completed"] == len(files) == 5 and all(type(v) is int for v in files.values())
          and sorted(files.values()) == list(range(5)), "not five different originals")
    numbers = set()
    for name, index in files.items():
        path = Path(name)
        check(str(path) == name == path.name and path.suffix == Path(NAMES[index]).suffix, "wrong extension")
        numbers.add(path.stem)
    check(numbers == {f"trip-{i}" for i in range(1, 6)}, "missing numbers")
    return prev


def compare(data):
    check(data["results_blob"] == RESULTS_BLOB and data["reference"] == {
        "skydive": {"passed": False, "ms": 180160, "mode": "voice"},
        "freefall": {"passed": True, "ms": 22301, "mode": "typed"}}, "reference mismatch")
    summary = {}
    for key, platform in (("windows", "win32"), ("linux", "linux")):
        result = data[key]
        check(result["platform"] == platform and result["fixture_commit"] == REVISION
              and result["instruction"] == TASK and result["pause_ms"] == 800, "unexpected fixture")
        if key == "windows":
            selected = [p for p in result["probes"] if p.get("selected_model")]
            check(len(selected) == 1 and selected[0]["vram_spill"] is False
                  and selected[0]["schema_ok"] is True and selected[0]["num_ctx"] == 2048
                  and 0 < selected[0]["vram_bytes"] <= (6144-512)*1024**2, "missing local model evidence")
        for mode in (("direct", "ai") if key == "windows" else ("direct",)):
            batch = result[mode]
            check(len(batch) == 3, "expected three trials")
            times = [score(row, mode == "ai") for row in batch]
            successes = [t for t in times if t is not None]
            summary[f"{key}_{mode}"] = dict(passed=len(successes), n=len(times),
                restored=sum(row["restored"] is True for row in batch),
                median_ms=median(successes) if successes else None)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, help="pinned bench/results/everyday.json")
    args = parser.parse_args()
    data = json.loads(REPORT.read_bytes())
    if args.reference:
        check(reference(args.reference.read_bytes()) == data["reference"], "competitor results")
    print(json.dumps(compare(data), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
