"""Score the retained runs, optionally against a local copy of the published reference JSON."""

import argparse
from hashlib import sha1
import json
from math import inf, isfinite
from pathlib import Path
from statistics import median

from benchmarks.direction_lab import DIGEST, REVISION, TASK
from benchmarks.linux_lab import check


RESULTS_BLOB = "78413ce4ae424d4af409e4ed3596ddfee420d4b1"
REPORT = Path(__file__).resolve().parents[1] / "docs" / "direction-evidence.json"
RELEASE = REPORT.with_name("browser-release-evidence.json")
CURRENT = REPORT.with_name("browser-078-evidence.json")
PAUSES = REPORT.with_name("browser-pause-evidence.json")
V083 = REPORT.with_name("browser-083-evidence.json")


def reference(raw):
    blob = b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw
    check(sha1(blob).hexdigest() == RESULTS_BLOB, "unexpected upstream data")
    data = json.loads(raw)
    check(data["method"]["readback_interval_ms"] == 250, "unexpected polling interval")
    results = {}
    for row in data["results"]:
        tool = row["tool"]
        if row["scenario_id"] != "game-2048" or tool not in ("skydive", "freefall"):
            continue
        check(tool not in results and row["instruction"] == TASK and row["pass"] is True
              and row["readback"] == "2048 · keys 20 · score 88", "mismatched reference")
        results[tool] = row["ms"]
    check(set(results) == {"skydive", "freefall"}, "missing reference run")
    return results


def validate(row, ai):
    """The first passing poll ends a trial, even if our additional checks subsequently fail."""
    check(set(row) == {"status", "ai", "vote_ms", "elapsed_ms", "public_pass", "exact_order", "keys",
                       "score", "verified_keys", "polls"}, "unexpected data fields")
    check(row["ai"] is ai and (0 < row["vote_ms"] <= row["elapsed_ms"] if ai else row["vote_ms"] is None),
          "model mode or timing mismatch")
    polls = row["polls"]
    check(polls and polls[0][1:] == [0, 0], "missing starting observation")
    for n, (t, keys, score) in enumerate(polls):
        check(type(t) in (int, float) and isfinite(t) and 0 <= t < 181000
              and type(keys) is int and 0 <= keys <= 32 and type(score) is int and score >= 0, "invalid observation")
        if n:
            prev, count, points = polls[n-1]
            check(t - prev >= 249 and count < 20 and keys >= count and score >= points, "invalid poll order")
    check(polls[-1] == [row["elapsed_ms"], row["keys"], row["score"]], "incorrect end of trial")
    check(row["public_pass"] is (row["keys"] >= 20), "incorrect public criterion")
    strict = row["exact_order"] is True and row["verified_keys"] == row["keys"] == 20 and row["score"] == 88
    check(row["status"] in ("verified", "interrupted", "abstain", "completed")
          and (row["status"] == "verified") == strict, "unexpected strict result")
    return row["elapsed_ms"] if strict else inf


def stops(rows, positions, *, before=False):
    check(len(rows) == len(positions), "missing takeover")
    for index, row in zip(positions, rows):
        delay = row["cancel_ms"]
        check(all(type(row[k]) is int and row[k] == index
                  for k in ("after", "observed_keys", "verified_keys"))
              and (not before or type(row.get("before_key")) is int and row["before_key"] == index + 1)
              and row["exact_prefix"] is True and row["replay_rejected"] is True
              and type(delay) in (int, float) and isfinite(delay) and delay > 0, "invalid takeover")
    delays = [row["cancel_ms"] for row in rows]
    return dict(n=len(rows), median_ms=median(delays), max_ms=max(delays))


def pause_stops(rows):
    result = stops(rows, range(1, 20))
    for row in rows:
        delay = row["offset_ms"]
        check(type(delay) in (int, float) and isfinite(delay)
              and row["pause_ms"] == (800 if row["after"] % 4 == 0 else 40)
              and 8 + row["after"] * 7 % 17 <= delay < row["pause_ms"], "invalid injection time")
    return result


def pause_comparison(data):
    versions = ("0.82.4", "0.82.5")
    check(set(data["pauses"]) == set(versions) and data["chromium"] == "142.0.7444.59"
          and data["reference_ms"] == {"skydive": 9770, "freefall": 31434}, "unmatched comparison")
    result = {}
    for version in versions:
        run = data["pauses"][version]
        manifest = PAUSES.with_name(f"SHA256SUMS-{version}.txt").read_text().splitlines()
        check(f'{run["wheel_sha256"]}  open_computer_use-{version}-py3-none-any.whl' in manifest,
              "wheel mismatch")
        result[version] = pause_stops(run["rows"])
    check(data["wheel_sha256"] == data["pauses"][versions[-1]]["wheel_sha256"], "mixed releases")
    return result


def compare(data, *, release=False, current=False, pauses=False, v083=False):
    check(data["fixture_commit"] == REVISION and data["fixture_sha256"] == DIGEST
          and data["results_blob"] == RESULTS_BLOB, "source mismatch")
    summary = {}
    if v083:
        manifest = REPORT.with_name("SHA256SUMS-0.83.0.txt").read_text().splitlines()
        check(f'{data["wheel_sha256"]}  open_computer_use-0.83.0-py3-none-any.whl' in manifest
              and data["reference_ms"] == {"skydive": 9770, "freefall": 31434}
              and data["chromium"] == "142.0.7444.59", "release mismatch")
        summary["during_pause"] = pause_stops(data["takeover"])
    if pauses:
        summary["during_pause"] = pause_comparison(data)
    if release or current:
        version = "0.78.0" if current else "0.75.0"
        manifest = REPORT.with_name(f"SHA256SUMS-{version}.txt").read_text().splitlines()
        check(f'{data["wheel_sha256"]}  open_computer_use-{version}-py3-none-any.whl' in manifest
              and data["reference_ms"] == {"skydive": 9770, "freefall": 31434}, "release mismatch")
        summary["takeover"] = stops(data["takeover"], range(1, 20))
    if current:
        summary["before_dispatch"] = stops(data["before_dispatch"], range(20), before=True)
        summary["final_stop"] = stops(data["final_stop"], [20])
    if current or pauses or v083:
        probes = data["probes"]
        check(len(probes) == 1 and probes[0]["schema_ok"] is True
              and probes[0]["vram_spill"] is False and probes[0]["status"] == "ok"
              and probes[0]["role"] == "reflex_router" and 0 < probes[0]["probe_ms"] < 1000,
              "router probe failed")
    groups = ("direct", "ai") if release or current or pauses or v083 else ("first_direct", "first_ai", "direct", "ai")
    for name in groups:
        batch = data[name]
        check(len(batch) == 3, "keep all three trials")
        times = [validate(row, name.endswith("ai")) for row in batch]
        middle = median(times)
        summary[name] = {
            "passed": sum(map(isfinite, times)), "n": len(times),
            "median_ms": middle if isfinite(middle) else None,
            "public_rule": {tool: "tie" if abs(other-middle) < 5000 else "win" if middle < other else "loss"
                            for tool, other in data["reference_ms"].items()},
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--release", action="store_true", help="score the 0.75.0 wheel and takeover tests")
    mode.add_argument("--v078", action="store_true", help="score 0.78.0 including pre-dispatch interruptions")
    mode.add_argument("--pauses", action="store_true", help="score paired input during the 19 inter-key pauses")
    mode.add_argument("--v083", action="store_true", help="score the 0.83.0 wheel and interruptions")
    parser.add_argument("--reference", type=Path, help="upstream bench/results/everyday.json")
    args = parser.parse_args()
    source = V083 if args.v083 else PAUSES if args.pauses else CURRENT if args.v078 else RELEASE if args.release else REPORT
    data = json.loads(source.read_text(encoding="utf-8"))
    if args.reference:
        check(reference(args.reference.read_bytes()) == data["reference_ms"], "incorrect reference times")
    print(json.dumps(compare(data, release=args.release, current=args.v078, pauses=args.pauses, v083=args.v083),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
