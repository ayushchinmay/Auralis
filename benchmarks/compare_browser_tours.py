"""Validate recorded native target geometry, interruption prefixes and timing."""
import json
from math import isfinite
from statistics import median

from benchmarks.compare_browser_marks import DOCS, windows_box
from benchmarks.linux_lab import check


REPORT = DOCS/"browser-tour-evidence.json"
SHARED = DOCS/"browser-tour-831-evidence.json"


def score(data, version="0.83.0"):
    check(version in ("0.83.0", "0.83.1"), "unknown version")
    sums = (DOCS/f"SHA256SUMS-{version}.txt").read_text().splitlines()
    check([(r["app"], r["compact"]) for r in data["windows"]] ==
          [("Chrome", False), ("Edge", False), ("Chrome", True)], "browser coverage")
    platforms = ["windows"]
    if version == "0.83.0":
        check(data["wheel"]+f"  open_computer_use-{version}-py3-none-any.whl" in sums, "wrong wheel")
        check([(r["wide"], r["compact"]) for r in data["linux"]] ==
              [(False, False), (True, False), (False, True)], "layout coverage")
        platforms.append("linux")
    results = {}
    for platform in platforms:
        first, stop, takeover = [], [], []
        for trial in data[platform]:
            windows = platform == "windows"
            if windows:
                check(trial["installer"]+f"  Open-Computer-Use-{version}-Windows-x64-Setup.exe" in sums, "installer")
            runs = trial["trials"]
            if trial["compact"]:
                check(len(runs) == 1 and runs[0]["outcome"] == "missing" and runs[0]["steps"] == [],
                      "ink on page")
                continue
            if not windows:
                check(runs[-1]["outcome"] == "stale" and runs[-1]["moved_at"] == 1, "window move")
                runs = runs[:-1]
                wide = trial["wide"]
                menu = [1635, 0, 1920, 186] if wide else [835, 0, 1024, 186]
                boxes = [[0, 0, 1866 if wide else 1024, 186], [0, 0, 189, 186],
                         [0, 0, 225, 186], [0, 0, 261, 186], menu, menu]
            for count, run in zip((2, 3, 6), runs, strict=True):
                expected = "verified" if count == 6 else "cancelled"
                check(run["outcome"] == expected and len(run["steps"]) == count, "wrong stopping point")
                last = 0
                for i, (index, elapsed, layer) in enumerate(run["steps"]):
                    check(index == i+1 and last < elapsed < 25000, "timeline")
                    last = elapsed
                    if windows:
                        windows_box(trial, i, layer)
                    else:
                        check(layer == boxes[i], "wrong toolbar control")
                ms = run["elapsed_ms"]
                check(isfinite(ms) and ms > 0, "invalid time")
                if count == 6:
                    check(ms >= last, "premature completion")
                    first.append(run["steps"][0][1])
                else:
                    check(ms < 800, "slow cancellation")
                    (stop if count == 2 else takeover).append(ms)
        results[platform] = dict(verified=len(first), warm_first_ms=round(median(first), 3),
                                 stop_max_ms=max(stop), input_max_ms=max(takeover))
    return results


if __name__ == "__main__":
    print(json.dumps({version: score(json.loads(path.read_bytes()), version)
                      for version, path in (("0.83.0", REPORT), ("0.83.1", SHARED))}, indent=2))
