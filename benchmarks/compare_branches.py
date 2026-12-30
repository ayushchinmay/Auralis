"""Score paired accessibility decisions and verify the original branch assignments."""
import json
from math import isfinite
from pathlib import Path
from statistics import median

from benchmarks.branch_lab import COMMIT, RESOLVER, PATHS
from benchmarks.linux_lab import check

REPORT = Path(__file__).resolve().parents[1] / "docs" / "branch-evidence.json"
VERSIONS = ("0.75.2", "0.76.0")


def timing(ms):
    return type(ms) in (float, int) and isfinite(ms) and 0 < ms < 10000


def score(data):
    for version in VERSIONS:
        filename = f"open_computer_use-{version}-py3-none-any.whl"
        manifest = REPORT.with_name(f"SHA256SUMS-{version}.txt").read_text().splitlines()
        check(data[version]["sha256"] + "  " + filename in manifest, "wheel mismatch")
    results = {}
    for editor, cases in PATHS.items():
        old, new = (data[v][editor] for v in VERSIONS)
        check(old["layout"] == new["layout"] and old["count"] == new["count"]
              and len(old["layout"]) == 64 and len(cases) == 12, "layout changed")
        for run in (old, new):
            check(run["commit"] == COMMIT and run["resolver"] == RESOLVER and run["editor"] == editor
                  and len(run["rows"]) == len(cases), "unexpected batch")
            for n, (key, app, full, compact, drawn, outcome, ms) in enumerate(run["rows"]):
                check(all(x is None or type(x) is int and 0 <= x < run["count"]
                          for x in (key, app, full, compact)), "index")
                check((key is not None) == (n < 8) and timing(ms)
                      and outcome in ("scheduled", "abstain", "missing", "hidden", "preview")
                      and drawn is (outcome == "scheduled"), "invalid outcome")
        for a, b in zip(old["rows"], new["rows"], strict=True):
            check(a[0] == b[0] and a[2:4] == b[2:4], "unpaired decision")
        results[editor] = {}
        for name, run, index in ((VERSIONS[0], old, 1), (VERSIONS[1], new, 1),
                                 ("freefall", new, 2), ("freefall_compact", new, 3)):
            hits = [r for r in run["rows"][:8] if r[index] == r[0] and (index != 1 or r[4])]
            declines = sum(r[index] is None and (index != 1 or r[5] in ("abstain", "missing"))
                           for r in run["rows"][8:])
            stats = dict(targets=len(hits), declined=declines, correct=len(hits)+declines)
            if index == 1 and hits:
                stats["median_draw_ms"] = median(r[-1] for r in hits)
            results[editor][name] = stats
    win = data["windows"]
    check(win["version"] == VERSIONS[1] and win["wheel_sha256"] == data[VERSIONS[1]]["sha256"]
          and len(win["branches"]) == 3 and all(map(timing, win["branches"]))
          and win["declined"] == 2 and win["activations"] == win["popups"] == 0, "Windows fixture")
    return results


if __name__ == "__main__":
    print(json.dumps(score(json.loads(REPORT.read_bytes())), indent=2))
