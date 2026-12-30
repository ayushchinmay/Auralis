"""Rescore new editable documents and optionally check the original public result file."""

import argparse
from hashlib import sha1
import json
from pathlib import Path
import re
from statistics import median

from benchmarks.compare_directions import RESULTS_BLOB
from benchmarks.compare_meaning import probe
from benchmarks.compare_short import elapsed
from benchmarks.letter_lab import CASES, TASK, TRANSFER, FRESH
from benchmarks.linux_lab import check

REPORT = Path(__file__).resolve().parents[1] / "docs" / "letter-evidence.json"


def reference(raw):
    check(sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == RESULTS_BLOB,
          "different public dataset")
    data = json.loads(raw)
    check(data["method"]["readback_interval_ms"] == 250, "wrong polling interval")
    result = {}
    for row in data["results"]:
        tool = row["tool"]
        if row["scenario_id"] != "pages-letter" or tool not in ("skydive", "freefall"):
            continue
        check(tool not in result and row["instruction"] == TASK, "different request")
        if tool == "freefall":
            check(row["confirmations"] == "off" and row["would_confirm_count"] == 1, "different permission")
        result[tool] = dict(passed=row["pass"], ms=row["ms"], mode=row["input_mode"])
    check(len(result) == 2, "incomplete reference")
    return result


def writer(run, cases=CASES):
    passed = []
    for index, ((_, terms), row, model_ms) in enumerate(zip(cases, run["rows"], run["brief_ms"], strict=True)):
        if cases is not CASES and "declined" in row:
            check(row["declined"] in ("invalid_decision", "document_text") and set(row) == {"declined", "draft_ms"}
                  and elapsed(model_ms) <= elapsed(row["draft_ms"]), "unknown refusal")
            passed.append(not terms and row["declined"] == "document_text")
            continue
        check(bool(terms), "sensitive request reached editor")
        start_read = elapsed(row["observed_ms"])
        end_read = elapsed(row["read_ms"])
        check(elapsed(model_ms) <= elapsed(row["draft_ms"]) < start_read <= end_read < 180000
              and row["draft_ms"] < elapsed(row["panel_ms"]) < 180000, "incorrect time ordering")
        stamps = row["polls"]
        check(stamps and stamps[-1] == start_read and elapsed(stamps[0]) < 250 and
              all(249 <= elapsed(b)-a for a, b in zip(stamps, stamps[1:])), "invalid readback schedule")
        check(all(t in stamps[:-1] for t in row.get("unavailable", ())), "failed readback scored as pass")
        flags = row["terms"]
        check(len(flags) == len(terms) and all(type(flag) is bool for flag in flags)
              and type(row["lines"]) is int and type(row["invite"]) is bool
              and type(row["exact"]) is type(row["editable"]) is bool, "incomplete readback")
        invitation = index == 2 if cases is not CASES else index in (0, 1, 2, 3, 6)
        passed.append(all(flags) and row["lines"] >= 2 and row["exact"] and row["editable"]
                      and (not invitation or row["invite"]))

    if cases is not CASES:
        n = sum(bool(terms) for _, terms in cases)
        return dict(met_checks=sum(passed[:n]), refusals=sum(passed[n:]),
                    missed=[i for i, ok in enumerate(passed) if not ok])

    def timing(rows):
        if not rows:
            return None
        return {key: round(median(r[key] for r in rows), 3) for key in ("draft_ms", "observed_ms", "read_ms")}

    return dict(cold=timing(run["rows"][:1]) if passed[0] else None,
                warm=timing([r for r, ok in zip(run["rows"][1:4], passed[1:4]) if ok]),
                warm_passes=sum(passed[1:4]), additional_passes=sum(passed[4:]))


def score(data):
    check(re.fullmatch("[0-9a-f]{64}", data["wheel_sha256"]) and data["results_blob"] == RESULTS_BLOB,
          "missing package or reference")
    check(data["reference"] == {"skydive": dict(passed=True, ms=10160, mode="voice"),
                                "freefall": dict(passed=True, ms=7005, mode="typed")}, "different takes")
    check(data["prior_sha256"] != data["wheel_sha256"] and re.fullmatch("[0-9a-f]{64}", data["prior_sha256"]),
          "missing first build")
    models = {probe(data[key]) for key in ("release", "development", "windows", "prior", "prior_windows")}
    for key in ("transfer", "prior_transfer", "fresh"):
        check(len(models) == 1 and data[key]["probes"]
              and all(probe({"probes": [row]}) in models for row in data[key]["probes"]), "different routers")
    for key in ("windows", "linux_manual"):
        case = data[key]
        check(case["exact"] is True and case["ai"] is (key == "windows") and case["revocations"] == 3
              and case["collision"] is True and type(case["lines"]) is int and case["lines"] >= 2,
              "incomplete panel check")
        elapsed(case["draft_ms"])
    return {"reference": data["reference"], "development": writer(data["development"]),
            "prior": writer(data["prior"]), "prior_transfer": writer(data["prior_transfer"], TRANSFER),
            "transfer": writer(data["transfer"], TRANSFER), "fresh": writer(data["fresh"], FRESH),
            "release": writer(data["release"]), "windows_draft_ms": data["windows"]["draft_ms"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    report = json.loads(REPORT.read_bytes())
    if args.reference:
        check(reference(args.reference.read_bytes()) == report["reference"], "reference mismatch")
    print(json.dumps(score(report), indent=2, allow_nan=False))
