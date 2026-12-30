"""Offline scoring for the repeated controls and the newly authored mixer."""

import json
from pathlib import Path
import re

from benchmarks import mixer_cases
from benchmarks.compare_meaning import EVIDENCE as PREVIOUS, pairs, probe, walkthrough, windows
from benchmarks.compare_short import stats
from benchmarks.linux_lab import check
from benchmarks.meaning_cases import ADDITIONAL
from benchmarks.short_lab import CASES, LABELS

EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "phrasing-evidence.json"


def comparison(before, after, suite, labels):
    old, new = (pairs(data, suite, labels) for data in (before, after))
    first, second, saved, gained, dropped = [], [], [], [], []
    for name, queries in suite.items():
        check(before[name]["order"] == after[name]["order"], "different control order")
        for i, ((_, _, title), a, b) in enumerate(zip(queries, before[name]["rows"], after[name]["rows"],
                                                    strict=True)):
            check(a[1] == b[1], "different reference result")
            expected = labels[name].index(title) if title else None
            if a[0] != expected and b[0] == expected:
                gained.append([name, i])
            if a[0] == expected and b[0] != expected:
                dropped.append([name, i])
            first.append(a[3])
            second.append(b[3])
            if a[2] and not b[2]:
                saved.append((a[3], b[3]))
    result = dict(prior=old["skyfall"], current=new["skyfall"], reference=new["freefall"],
                  prior_ms=stats(first), current_ms=stats(second),
                  calls=[old["model"]["n"], new["model"]["n"]], gained=gained, dropped=dropped)
    if saved:
        result.update(avoided_before=stats([a for a, _ in saved]), avoided_after=stats([b for _, b in saved]),
                      avoided_faster=sum(a > b for a, b in saved))
    return result


def score(data):
    prior = json.loads(PREVIOUS.read_bytes())
    check(data["prior_sha256"] == prior["wheel_sha256"] != data["wheel_sha256"]
          and re.fullmatch("[0-9a-f]{64}", data["wheel_sha256"]), "wheel mismatch")
    model = probe(prior["release"])
    for row in (data["windows"], data["pairs"], data["additional"], data["tour"], data["mixer"],
                data["mixer_prior"], prior["pairs"], prior["additional"]):
        check(probe(row) == model, "different model")
    return dict(windows=windows(data["windows"], phrases=True),
                original=comparison(prior["pairs"], data["pairs"], CASES, LABELS),
                additional=comparison(prior["additional"], data["additional"], ADDITIONAL, LABELS),
                mixer=comparison(data["mixer_prior"], data["mixer"], mixer_cases.CASES, mixer_cases.LABELS),
                tour=walkthrough(data["tour"]))


if __name__ == "__main__":
    print(json.dumps(score(json.loads(EVIDENCE.read_bytes())), indent=2))
