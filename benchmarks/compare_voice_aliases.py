"""Rescore installed Windows voice recognition and readiness without audio or devices."""
import json
from math import isfinite
from pathlib import Path
from statistics import median

from benchmarks.linux_lab import check
from benchmarks.voice_aliases import CASES
from benchmarks.installed_voice_lab import REFUSALS

DOCS = Path(__file__).resolve().parents[1]/"docs"
EVIDENCE = DOCS/"voice-aliases-evidence.json"


def score(runs):
    builds = (("0.73.0", 600, 21879), ("0.74.0", 1238, 46853), ("0.74.1", 1238, 46853))
    check(len(runs) == len(builds), "missing version")
    result = {}
    for row, (version, entries, size) in zip(runs, builds, strict=True):
        digest = row["installer_sha256"]
        filename = f"Open-Computer-Use-{version}-Windows-x64-Setup.exe"
        check(row["version"] == version and row["entries"] == entries and row["payload_bytes"] == size
              and digest+"  "+filename in (DOCS/f"SHA256SUMS-{version}.txt").read_text().splitlines(),
              "unexpected build or grammar")
        times = row["ready_ms"]
        check(len(times) == 4 and all(type(t) in (int, float) and isfinite(t) and 0 < t < 16000 for t in times),
              "invalid readiness")
        n, m = len(CASES), len(REFUSALS)
        drafts = row["drafts"]
        check(len(drafts) == 2*(n+m), "missing speaker")
        positives = []
        for offset in (0, n+m):
            positives.extend(drafts[offset:offset+n])
            check(drafts[offset+n:offset+n+m] == ["declined"]*m, "unexpected draft")
        check(all(v in ("correct", "miss", "wrong") for v in positives), "invalid outcome")
        if version != "0.73.0":
            check(row["invalid_refused"] == 10, "invalid grammar accepted")
        result[version] = dict(correct=positives.count("correct"), missed=positives.count("miss"),
                               wrong=positives.count("wrong"), declined=2*m, median_ready_ms=median(times))
    return result


if __name__ == "__main__":
    print(json.dumps(score(json.loads(EVIDENCE.read_bytes())), indent=2, allow_nan=False))
