"""Score retained toolbar trials. Use matched requests for timing changes."""
from collections import Counter
import json
from pathlib import Path

from benchmarks import mixer_cases, transport_cases
from benchmarks.audio_controls import NEGATIVE, POSITIVE
from benchmarks.compare_meaning import pairs, probe, untouched
from benchmarks.compare_phrases import comparison
from benchmarks.compare_short import elapsed, stats
from benchmarks.linux_lab import check

REPORT = Path(__file__).resolve().parents[1] / "docs" / "audio-controls-evidence.json"


def score(data):
    before, after = "0.70.0", "0.71.1"
    check(set(data["versions"]) == {before, after}, "releases")
    for version in (before, after):
        filename = f"open_computer_use-{version}-py3-none-any.whl"
        checksums = REPORT.with_name(f"SHA256SUMS-{version}.txt").read_text().splitlines()
        check(data["versions"][version] + "  " + filename in checksums, "wheel mismatch")

    windows = data["windows"]
    untouched(windows)
    check(len(windows["verified_ms"]) == len(POSITIVE) and windows["declined"] == len(NEGATIVE)
          and windows["wheel"] == after, "Windows coverage")
    for run in data["transport"]:
        check(not any(row[2] for row in run["transport"]["rows"]), "unexpected model call")
    old, new = data["transport"]
    check([old["wheel"], new["wheel"]] == [before, after], "transport order")
    transport = comparison(old, new, transport_cases.CASES, transport_cases.LABELS)
    mixer = data["mixer"]
    check([r["wheel"] for r in mixer] == [before, after, after, before], "mixer order")
    check(len({probe(r) for r in mixer}) == 1, "model changed")
    counts = {key: Counter() for key in (before, after, "freefall")}
    calls = Counter()
    baseline, updated, prior_hits, revised_hits = [], [], [], []
    all_times = {before: [], after: []}
    for a, b in ((mixer[0], mixer[1]), (mixer[3], mixer[2])):
        for run in (a, b):
            result = pairs(run, mixer_cases.CASES, mixer_cases.LABELS)
            counts[run["wheel"]].update(result["skyfall"])
            calls[run["wheel"]] += result["model"]["n"]
            all_times[run["wheel"]].extend(row[3] for row in run["mixer"]["rows"])
            if run is a:
                counts["freefall"].update(result["freefall"])
            check(run["mixer"]["order"] == mixer[0]["mixer"]["order"], "changed layout")
            check([r[1] for r in run["mixer"]["rows"]] == [r[1] for r in mixer[0]["mixer"]["rows"]],
                  "changed reference")
        for index, (prior, revised) in enumerate(zip(a["mixer"]["rows"], b["mixer"]["rows"], strict=True)):
            expected = mixer_cases.CASES["mixer"][index][2]
            if prior[2] and not revised[2] and expected and revised[0] == mixer_cases.LABELS["mixer"].index(expected):
                baseline.append(prior[3])
                updated.append(revised[3])
                if prior[0] == revised[0]:
                    prior_hits.append(prior[3])
                    revised_hits.append(revised[3])
    check(prior_hits, "no matched successes")
    return dict(mixer=counts, calls=calls, avoided_before=stats(baseline), avoided_after=stats(updated),
                all_ms={key: stats(times) for key, times in all_times.items()},
                matched_before=stats(prior_hits), matched_after=stats(revised_hits),
                faster=sum(b < a for a, b in zip(baseline, updated, strict=True)), transport=transport,
                windows_ms=stats([elapsed(ms) for ms in windows["verified_ms"]]))


if __name__ == "__main__":
    print(json.dumps(score(json.loads(REPORT.read_bytes())), indent=2, allow_nan=False))
