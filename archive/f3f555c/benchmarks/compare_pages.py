"""Validate each browser and file observation before aggregating times."""
import argparse
from hashlib import sha1
import json
from pathlib import Path
import re

from benchmarks.compare_directions import RESULTS_BLOB
from benchmarks.compare_meaning import probe
from benchmarks.compare_short import elapsed, stats
from benchmarks.linux_lab import check
from benchmarks.page_lab import CASES, TASK

REPORT = Path(__file__).resolve().parents[1] / "docs" / "page-evidence.json"


def reference(raw):
    check(sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == RESULTS_BLOB, "wrong dataset")
    data = json.loads(raw)
    check(data["method"]["readback_interval_ms"] == 250, "polling interval")
    rows = {}
    for row in data["results"]:
        tool = row["tool"]
        if row["scenario_id"] == "html-page" and tool in ("skydive", "freefall"):
            check(tool not in rows and row["instruction"] == TASK, "task mismatch")
            rows[tool] = [row["pass"], row["ms"], row["input_mode"]]
    return rows


def score(data):
    check(data["results_blob"] == RESULTS_BLOB and re.fullmatch("[a-f0-9]{64}", data["wheel_sha256"])
          and data["reference"] == dict(skydive=[True, 30356, "voice"], freefall=[False, 180006, "typed"]),
          "wrong reference")
    ui = data["windows"]
    check(ui["launched"] is False and ui["ai"] is ui["collision"] is ui["exact"] is True
          and ui["revocations"] == ui["items"] == 3, "Windows review")
    model = probe(ui)
    return browser_sessions(data["sessions"], model)


def browser_sessions(sessions, model):
    groups = dict(cold=[], warm=[], additional=[])
    check(len(sessions) == 3, "incomplete runs")
    for run in sessions:
        check(probe(run) == model, "different model")
        for i, (row, case, host) in enumerate(zip(run["rows"], CASES, run["brief_ms"], strict=True)):
            check(row.get("declined") is None and row["items"] == case[3]
                  and row["heading"] is row["uri"] is row["visible"] is row["exact"] is True, "missing result")
            times = row["polls"]
            check(elapsed(host) <= elapsed(row["draft_ms"]) < elapsed(row["panel_ms"])
                  and row["draft_ms"] < elapsed(row["observed_ms"]) <= elapsed(row["read_ms"]) < 180000,
                  "impossible clock")
            check(elapsed(times[0]) < 250 and times[-1] == row["observed_ms"]
                  and all(elapsed(b)-a >= 249.999 for a,b in zip(times, times[1:]))
                  and all(t in times[:-1] for t in row["unavailable"]), "invalid poll")
            groups["cold" if i == 0 else "warm" if i < 4 else "additional"].append(row)
    return {name: {k: stats([row[k] for row in rows]) for k in ("draft_ms", "observed_ms", "read_ms")}
            for name, rows in groups.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    data = json.loads(REPORT.read_bytes())
    if args.reference:
        check(reference(args.reference.read_bytes()) == data["reference"], "reference mismatch")
    print(json.dumps(score(data), allow_nan=False))
