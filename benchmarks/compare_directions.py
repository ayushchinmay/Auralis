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


def compare(data):
    check(data["fixture_commit"] == REVISION and data["fixture_sha256"] == DIGEST
          and data["results_blob"] == RESULTS_BLOB, "source mismatch")
    summary = {}
    for name in ("first_direct", "first_ai", "direct", "ai"):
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
    parser.add_argument("--reference", type=Path, help="upstream bench/results/everyday.json")
    args = parser.parse_args()
    data = json.loads(REPORT.read_text(encoding="utf-8"))
    if args.reference:
        check(reference(args.reference.read_bytes()) == data["reference_ms"], "incorrect reference times")
    print(json.dumps(compare(data), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
