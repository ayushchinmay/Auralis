"""Score the optional offline Write templates with the existing Writer readback criteria."""
import json
from pathlib import Path
from statistics import median

from benchmarks.compare_letters import CASES, REPORT, RESULTS_BLOB, writer
from benchmarks.compare_short import elapsed
from benchmarks.linux_lab import check

EVIDENCE = REPORT.with_name("quick-draft-evidence.json")


def score(data):
    historical = json.loads(REPORT.read_bytes())
    check(data["reference"] == historical["reference"] and data["results_blob"] == RESULTS_BLOB,
          "reference mismatch")
    manifest = EVIDENCE.with_name("SHA256SUMS-0.66.0.txt").read_text().splitlines()
    check(data["wheel_sha256"] + "  open_computer_use-0.66.0-py3-none-any.whl" in manifest,
          "different wheel")
    windows = data["windows"]
    check(windows["exact"] is True and windows["collision"] is True and windows["revocations"] == 3
          and windows["ai"] is False and windows["probes"] == [] and windows["lines"] == 3,
          "Windows verification missing")
    elapsed(windows["draft_ms"])
    sessions = data["sessions"]
    check(len(sessions) == 3, "missing Writer sessions")
    for rows in sessions:
        check(len(rows) == len(CASES), "missing trials")
        result = writer(dict(brief_ms=[row["template_ms"] for row in rows], rows=rows))
        check(result["cold"] and result["warm_passes"] == 3 and result["additional_passes"] == 3,
              "document failed readback")

    def summary(start, end):
        trials = [row for rows in sessions for row in rows[start:end]]
        return dict(n=len(trials), **{key: median(row[key] for row in trials)
                                      for key in ("draft_ms", "observed_ms", "read_ms")})

    return dict(cold=summary(0, 1), warm=summary(1, 4), additional=summary(4, 7),
                reference=data["reference"])


if __name__ == "__main__":
    print(json.dumps(score(json.loads(EVIDENCE.read_bytes())), allow_nan=False))
