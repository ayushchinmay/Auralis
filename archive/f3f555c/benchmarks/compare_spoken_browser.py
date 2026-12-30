"""Rescore recorded, paced voice-to-hint trials without desktop or audio access."""
import json
from math import isfinite
from pathlib import Path
from statistics import median

from benchmarks.linux_lab import check

DOCS = Path(__file__).resolve().parents[1]/"docs"
REPORT = DOCS/"spoken-browser-evidence.json"


def score(trials, version, *, address=False):
    name = f"Open-Computer-Use-{version}-Windows-x64-Setup.exe"
    sums = (DOCS/f"SHA256SUMS-{version}.txt").read_text().splitlines()
    check([(r["app"], r["compact"]) for r in trials] == [
        ("Chrome", False), ("Edge", False), ("Chrome", True)], "missing browser configuration")
    commands = ("Address bar",) if address else ("Back", "Forward", "Reload")
    clears = []
    groups = {key: [] for key in (520, 320)}
    text = []
    for trial in trials:
        check(trial["installer_sha256"]+"  "+name in sums, "unexpected installer")
        compact, targets = trial["compact"], trial["targets"]
        check(len(targets) == (0 if compact else len(commands)), "target count")
        for x, y, right, bottom in targets:
            check(all(type(n) is int for n in (x, y, right, bottom)) and
                  (200 < right-x < 700 if address else 0 < right-x < 60)
                  and 0 < bottom-y < 60, "invalid target")
        check(all(a[2] < b[0] for a, b in zip(targets, targets[1:])), "overlapping targets")
        expected = {(speaker, cmd, pause) for cmd in commands for pause in groups
                    for speaker in (("David",) if compact else ("David", "Zira"))}
        for row in trial["rows"]:
            key = row["speaker"], row["command"], row["silence_ms"]
            check(key in expected, "duplicate or unexpected voice case")
            expected.remove(key)
            check(row["status"] == ("text" if compact else "hint"), "unexpected voice result")
            for metric in ("audio_ms", "draft_ms", "finish_ms", "response_ms", "total_ms", "clear_ms"):
                value = row[metric]
                check(type(value) in (int, float) and isfinite(value) and 0 < value < 30000, "invalid timing")
            check(row["finish_ms"] <= row["draft_ms"] <= row["response_ms"] < row["total_ms"]
                  and row["audio_ms"] <= row["total_ms"] and row["clear_ms"] < 500, "invalid timeline")
            if compact:
                check("layer" not in row, "unexpected layer")
                text.append(row["response_ms"])
                continue
            x, y, right, bottom = targets[commands.index(row["command"])]
            left, top, end, base = row["layer"]
            # These toolbar hints hit the 560 px caption-padding cap at 1.12x.
            # Their right and bottom edges are unclipped on this fixture.
            # Ring padding adds 4 horizontal and 3 vertical pixels. Allow for
            # UIA rounding independently of the bridge's integer truncation.
            check(left <= x < end and top <= y < base and abs(end-right-631) <= 2
                  and abs(base-bottom-143) <= 2, "wrong control geometry")
            groups[row["silence_ms"]].append(row["response_ms"])
        check(not expected, "missing voice case")
        check([d for d, _ in trial["interrupted"]] == ([] if compact else [30, 80, 140]),
              "missing interruption")
        for _, ms in trial["interrupted"]:
            check(type(ms) in (int, float) and 0 < ms < 500, "interruption timing")
            clears.append(ms)
    return dict(hints=sum(map(len, groups.values())), text=len(text),
                median_ms={str(p):round(median(times), 2) for p, times in groups.items()},
                interrupted=len(clears), max_discard_ms=max(clears))


if __name__ == "__main__":
    for build, data in json.loads(REPORT.read_bytes()).items():
        print(build, json.dumps(score(data, build), allow_nan=False))
