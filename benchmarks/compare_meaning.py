"""Offline scoring of fixed Windows, X11, and prompt-only checks. No model or app access."""

from collections import Counter
import json
from pathlib import Path
import re

from benchmarks.compare_short import elapsed, stats
from benchmarks.control_lab import SEMANTIC, FRESH
from benchmarks.grounding_lab import COMMIT, FIXTURE, RESOLVER
from benchmarks.linux_lab import check
from benchmarks.meaning_cases import STUDIO, BATCHES, ADDITIONAL
from benchmarks.short_lab import CASES, LABELS

EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "meaning-evidence.json"


def probe(run):
    selected, = run["probes"]
    check(selected["status"] == "ok" and selected["schema_ok"] is True and selected["rank"] == 1
          and selected["role"] == "reflex_router" and selected["selected_model"] == selected["candidate"]
          and selected["num_ctx"] == 2048 and selected["vram_spill"] is False
          and 0 < selected["resident_bytes"] == selected["vram_bytes"] <= 6*1024**3,
          "invalid residency")
    for name in ("probe_ms", "cold_ms", "load_ms"):
        elapsed(selected[name])
    return selected["selected_model"]


def untouched(data):
    check(type(data["activations"]) is int and not data["activations"], "activation")


def windows(run, *, phrases=False):
    untouched(run)
    out = {"first_ms": elapsed(run["first_ms"])}
    initial, replay, verified, direct = [], [], [], []
    for key, cases in (("standard", SEMANTIC+FRESH), ("studio", STUDIO)):
        counts = Counter()
        for case, row in zip(cases, run[key], strict=True):
            status, ms, *repeat = row
            elapsed(ms)
            positive = ("miss", "verified", "wrong", "direct") if phrases else ("miss", "verified", "wrong")
            check(status in (positive if case[1] else ("refused", "wrong")), "invalid decision")
            counts[status] += 1
            if status == "verified":
                verified.append(ms)
            if status == "direct":
                direct.append(ms)
            check(len(repeat) == int(status == "verified" and key == "studio"), "missing replay")
            if repeat:
                initial.append(ms)
                replay.append(elapsed(repeat[0]))
        out[key] = counts
    out["verified"] = stats(verified)
    if direct:
        out["direct"] = stats(direct)
    out["initial"], out["replay"] = stats(initial), stats(replay)
    out["faster_replays"] = sum(a > b for a, b in zip(initial, replay, strict=True))
    for arm in ("joint", "separate"):
        samples, correct, complete = [], 0, 0
        for row, slots in zip(run["batches"], BATCHES, strict=True):
            flags, ms = row[arm]
            check(len(flags) == len(slots) and all(type(v) is bool for v in flags), "invalid decisions")
            correct += sum(flags)
            complete += all(flags)
            samples.append(elapsed(ms))
        out[arm] = dict(stats(samples), correct=correct, complete=complete)
    out["faster_batches"] = sum(r["joint"][1] < r["separate"][1] for r in run["batches"])
    return out


def pairs(run, suite, labels=LABELS):
    check((run["commit"], run["resolver"], run["fixture"]) == (COMMIT, RESOLVER, FIXTURE), "reference")
    result = {side: Counter() for side in ("skyfall", "freefall")}
    timed = {"direct": [], "model": []}
    for key, cases in suite.items():
        data = run[key]
        untouched(data)
        order = data["order"]
        check(all(type(n) is int for n in order) and sorted(order) == list(range(len(labels[key]))), "order")
        for (category, _, label), (sky, other, ai, ms) in zip(cases, data["rows"], strict=True):
            check(type(ai) is bool, "model flag")
            timed["model" if ai else "direct"].append(elapsed(ms))
            expected = labels[key].index(label) if label else None
            for side, actual in (("skyfall", sky), ("freefall", other)):
                check(actual is None or type(actual) is int and actual in order, "invalid index")
                if label is None:
                    verdict = "refused" if actual is None else "false_target"
                else:
                    verdict = "hit" if actual == expected else "miss" if actual is None else "wrong"
                counts = result[side]
                counts[verdict] += 1
                counts["informal"] += int(category == "informal" and verdict == "hit")
                counts["correct"] += int(expected == actual)
    return {**result, **{k: stats(v) if v else {"n": 0} for k, v in timed.items()}}


def walkthrough(tour):
    untouched(tour)
    check(tour["duplicate"] == "stale" and len(tour["relay_ms"]) == 5
          and len(tour["cancel_return_ms"]) == 2, "incomplete takeover evidence")
    for ms in tour["relay_ms"] + tour["cancel_return_ms"]:
        elapsed(ms)
    for sequence, n in zip(tour["mapped_ms"], (3, 4), strict=True):
        check(len(sequence) == n and all(elapsed(a) < elapsed(b) for a, b in zip(sequence, sequence[1:])),
              "wrong hint sequence")
    return {k: v for k, v in tour.items() if k != "probes"}


def score(data):
    check(re.fullmatch("[0-9a-f]{64}", data["wheel_sha256"]), "missing wheel")
    check(len({probe(data[k]) for k in ("release", "development", "tour", "pairs", "additional")}) == 1,
          "model changed")
    return {"development": windows(data["development"]), "release": windows(data["release"]),
            "pairs": pairs(data["pairs"], CASES), "additional": pairs(data["additional"], ADDITIONAL),
            "tour": walkthrough(data["tour"])}


if __name__ == "__main__":
    print(json.dumps(score(json.loads(EVIDENCE.read_bytes())), indent=2))
