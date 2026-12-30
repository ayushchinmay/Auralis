"""Recompute timing from the last voiced frame through native Windows guide completion."""
import json
from math import isfinite
from pathlib import Path
from statistics import median

from benchmarks.kicad_speech import CASES, ORDER
from benchmarks.linux_lab import check

DOCS = Path(__file__).resolve().parents[1]/"docs"
EVIDENCE = DOCS/"kicad-speech-evidence.json"
STARTUP = DOCS/"guide-startup-evidence.json"


def score(data, version="0.74.1"):
    check(version in ("0.74.1", "0.75.0"), "unexpected version")
    manifest = (DOCS/f"SHA256SUMS-{version}.txt").read_text().splitlines()
    check(len(data) == len(ORDER), "missing session")
    timings = {"instant": [], "standard": []}
    initial = {mode: [] for mode in timings}
    warm = {mode: [] for mode in timings}
    frames = {}
    for report, (editor, motion) in zip(data, ORDER, strict=True):
        check(report["installer_sha256"]+f"  Open-Computer-Use-{version}-Windows-x64-Setup.exe" in manifest
              and report["editor"] == editor and report["motion"] == motion
              and report["checked_bindings"] is report["wrong_app_declined"] is True, "unexpected session")
        sequence = [(speaker, index) for speaker in ("David", "Zira") for index in range(len(CASES[editor]))]
        check(len(report["rows"]) == len(sequence), "missing speech trial")
        for position, (row, (speaker, index)) in enumerate(zip(report["rows"], sequence, strict=True)):
            check(row["speaker"] == speaker and type(row["case"]) is int and row["case"] == index,
                  "wrong question order")
            last, count = row["last"], row["frames"]
            check(type(last) is type(count) is int and 1 < last < count <= 350
                  and 20 <= count-last <= 35, "invalid endpoint")
            key = editor, speaker, index
            check(frames.setdefault(key, (last, count)) == (last, count), "changed speech length")
            marks = row["ms"]
            check(len(marks) == 8 and all(type(t) in (int, float) and isfinite(t) and 0 < t < 20000 for t in marks)
                  and marks == sorted(marks), "invalid clock")
            first, voice, end, draft, review, scheduled, drawn, cleared = marks
            check(abs(end-first-20*(count-1)) < 100 and abs(voice-first-20*(last-1)) < 100, "not paced")
            (initial if position == 0 else warm)[motion].append(drawn-voice)
            timings[motion].append(dict(endpoint=end-voice, finalize=draft-end, review=review-draft,
                                        schedule=scheduled-review, render=drawn-scheduled, clear=cleared-drawn,
                                        after_voice=drawn-voice, through_draw=drawn))
    result = {}
    for mode, rows in timings.items():
        result[mode] = dict(n=len(rows), median_ms={
            key: round(median(r[key] for r in rows), 3) for key in rows[0]},
            first_after_voice_ms=[round(t, 3) for t in initial[mode]],
            warm_median_ms=round(median(warm[mode]), 3),
            warm_max_ms=round(max(warm[mode]), 3),
            subsecond=sum(r["after_voice"] < 1000 for r in rows))
    return result


def compare_startup(data):
    check(set(data) == {"0.74.1", "0.75.0"}, "missing build")
    results = {}
    reference = None
    for version in ("0.74.1", "0.75.0"):
        runs = data[version]
        modes = score(runs, version)
        frames = [(r["last"], r["frames"]) for run in runs for r in run["rows"]]
        check(reference is None or reference == frames, "unpaired audio")
        reference = frames
        connected, first, combined = [], [], []
        for run in runs:
            delay = run["connect_ms"]
            check(type(delay) in (int, float) and isfinite(delay) and 0 < delay < 10000
                  and run["prepared"] is (version == "0.75.0"), "invalid connection")
            connected.append(delay)
            marks = run["rows"][0]["ms"]
            first.append(marks[6]-marks[1])
            combined.append(delay+marks[6]-marks[1])
        results[version] = dict(modes=modes, connect_ms=round(median(connected), 3),
                                max_connect_ms=max(connected),
                                first_ms=round(median(first), 3),
                                max_first_plus_connect_ms=round(max(combined), 3),
                                first_plus_connect_ms=round(median(combined), 3))
    return results


if __name__ == "__main__":
    print(json.dumps(score(json.loads(EVIDENCE.read_bytes())), indent=2, allow_nan=False))
    print(json.dumps(compare_startup(json.loads(STARTUP.read_bytes())), indent=2, allow_nan=False))
