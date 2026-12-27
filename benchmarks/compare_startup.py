"""Score complete traces. Separate model preparation, draft and application readback."""

import json
from pathlib import Path
import re

from benchmarks.compare_letters import REPORT as PREVIOUS, writer
from benchmarks.compare_meaning import probe
from benchmarks.compare_short import elapsed, stats
from benchmarks.linux_lab import check

REPORT = Path(__file__).resolve().parents[1] / "docs" / "startup-evidence.json"
STEPS = "tags show ps probe ps probe ps ps draft ps ps draft ps release ps".split()


def trials(run, fast, model):
    rows = run["rows"]
    check(len(rows) == len(run["probes"]) == 3, "missing startup")
    refusals, readiness = [], []
    for row, measurement in zip(rows, run["probes"], strict=True):
        check(row["verified"] is True and probe({"probes": [measurement]}) == model, "unverified run")
        phases = row["phases"]
        for _, ms, ok in phases:
            elapsed(ms)
            check(type(ok) is bool, "unknown status")
        n = len(phases) - len(STEPS)
        check(n >= 2 and [k for k, _, _ in phases] == ["refusal"] + ["version"]*(n-1) + STEPS
              and [ok for _, _, ok in phases] == [True] + [False]*(n-2) + [True]*(1+len(STEPS)),
              "missing readiness or incomplete release")
        refusals.append(phases[0][1])
        ready = sum(ms for _, ms, _ in phases[:n])
        if fast:
            check(row["backend"] in ("cuda_v12", "cuda_v13") and type(row["free_bytes"]) is int
                  and measurement["vram_bytes"] + 512*1024**2 <= row["free_bytes"] <= 6*1024**3,
                  "invalid GPU admission")
            ready += elapsed(row["device_ms"])
        else:
            check("backend" not in row, "unexpected prior backend")
        readiness.append(round(ready, 3))
        for index, field in ((3, "cold_ms"), (5, "probe_ms")):
            check(abs(measurement[field]-phases[n+index][1]) < 1, "mismatched model trace")
        # Allow for rounding individual durations to the nearest microsecond.
        for key, total in (("cold_ms", ready + sum(p[1] for p in phases[n:n+10])),
                           ("warm_ms", sum(p[1] for p in phases[n+10:n+13])),
                           ("cleanup_ms", sum(p[1] for p in phases[n+13:]))):
            check(elapsed(row[key]) + .05 >= total, "impossible interval")
    out = {k: stats([r[k] for r in rows]) for k in ("cold_ms", "warm_ms", "cleanup_ms")}
    return dict(out, refusal=stats(refusals), startup_calls=stats(readiness))


def score(data):
    previous = json.loads(PREVIOUS.read_bytes())
    check(data["prior_sha256"] == previous["wheel_sha256"] != data["wheel_sha256"]
          and re.fullmatch("[0-9a-f]{64}", data["wheel_sha256"]), "invalid package")
    model = probe(previous["release"])
    prior = trials(data["prior"], False, model)
    release = trials(data["release"], True, model)
    ui = data["prepared"]
    check(probe(ui) == probe(data["writer"]) == model, "router changed")
    check(ui["preview_only"] is True and ui["ai"] is True and ui["verified"] is True
          and ui["calls"] == ["probe", "probe", "draft", "release", "empty"], "unverified UI")
    check(elapsed(ui["direct_ms"]) < elapsed(ui["ready_ms"]) and elapsed(ui["draft_ms"])
          and 3900 <= elapsed(ui["idle_ms"]) < 15000, "invalid UI timing")
    gain = 1 - release["cold_ms"]["median_ms"] / prior["cold_ms"]["median_ms"]
    return dict(prior=prior, release=release, cold_reduction_percent=round(gain*100, 2),
                prepared={k: v for k, v in ui.items() if k.endswith("_ms")},
                writer=writer(data["writer"]), prior_writer=writer(previous["release"]))


if __name__ == "__main__":
    print(json.dumps(score(json.loads(REPORT.read_bytes())), indent=2, allow_nan=False))
