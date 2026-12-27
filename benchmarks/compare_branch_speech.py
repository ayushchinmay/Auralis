"""Re-score menu speech decisions without loading audio or starting any native helpers."""
import json
from math import isfinite
from pathlib import Path
from statistics import median

from benchmarks.branch_speech import CASES, REFUSE
from benchmarks.linux_lab import check


REPORT = Path(__file__).resolve().parents[1]/"docs"/"branch-speech-evidence.json"
VERSIONS = ("0.76.0", "0.77.0", "0.77.1")


def score(data):
    result = {}
    for run, version in zip(data["windows"], VERSIONS, strict=True):
        filename = f"open_computer_use-{version}-py3-none-any.whl"
        manifest = REPORT.with_name(f"SHA256SUMS-{version}.txt").read_text().splitlines()
        check(run["version"] == version and run["wheel_sha256"]+"  "+filename in manifest
              and run["entries"] == (1238 if version == VERSIONS[0] else 1524), "unexpected build")
        check(run["activations"] == run["popups"] == 0, "unexpected activation")
        n = len(CASES) + len(REFUSE)
        check(len(run["speech"]) == 2*n, "missing samples")
        times = []
        declined = wrong = missed = 0
        for i, (speaker, index, status, ms) in enumerate(run["speech"]):
            check(speaker == ("David", "Zira")[i//n] and type(index) is int and index == i%n, "sample order")
            positive = index < len(CASES)
            check(status == "wrong" or status in (("verified", "miss") if positive else ("declined",)),
                  "unexpected decision")
            if status == "verified":
                check(type(ms) in (int, float) and isfinite(ms) and 0 < ms < 5000, "invalid time")
                times.append(ms)
            else:
                check(ms is None, "unexpected drawing")
                declined += status == "declined"
                missed += status == "miss"
                wrong += status == "wrong"
        result[version] = dict(verified=len(times), declined=declined, wrong=wrong, missed=missed,
                               median_preview_ms=median(times) if times else None)
    installed = data["installed"]
    manifest = REPORT.with_name("SHA256SUMS-0.77.1.txt").read_text().splitlines()
    check(installed["installer_sha256"]+"  Open-Computer-Use-0.77.1-Windows-x64-Setup.exe" in manifest
          and installed["version"] == "0.77.1" and installed["entries"] == 1524
          and installed["payload_bytes"] == 60027 and installed["invalid_refused"] == 10
          and installed["drafts"] == (["correct"]*12 + ["declined"]*6)*2, "installed grammar")
    times = installed["ready_ms"]
    check(len(times) == 4 and all(type(x) in (int, float) and 0 < x < 16000 for x in times), "readiness")
    result["median_ready_ms"] = median(times)
    for editor in ("geany", "mousepad"):
        rows = data[editor]
        check(len(rows) == 5 and all(len(row) == 4 and all(type(t) in (float, int) and 0 < t < 8000
                                                         for t in row) for row in rows), "menu follow")
        result[editor] = dict(scoped_first_ms=median(rows[i][0] for i in (1, 2, 4)),
                              median_escape_ms=median(row[3] for row in rows))
    return result


if __name__ == "__main__":
    print(json.dumps(score(json.loads(REPORT.read_bytes())), indent=2))
