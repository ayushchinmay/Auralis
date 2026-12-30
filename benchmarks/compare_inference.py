"""Offline comparison of desktop return, model unload and X11 takeover times."""

import json
from pathlib import Path
import re

from benchmarks.compare_meaning import probe, untouched, walkthrough
from benchmarks.compare_phrases import EVIDENCE as PREVIOUS
from benchmarks.compare_short import elapsed, stats
from benchmarks.linux_lab import check

EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "interruption-evidence.json"


def windows(run, model, *, current):
    untouched(run)
    check(run["resumed"] is True and len(run["probes"]) == 7 and len(run["rows"]) == 6,
          "missing stop or follow-up")
    for index, row in enumerate(run["probes"]):
        check(row["event"] == "probe" and row["candidate"] == model, "different model")
        if current and index == 0:
            check(row["status"] == "control_cancelled" and row["selected_model"] is None
                  and row["probe_ms"] is row["schema_ok"] is None and row["rank"] == 1
                  and row["role"] == "reflex_router" and row["num_ctx"] == 2048
                  and row["vram_spill"] is False and 0 < row["resident_bytes"] == row["vram_bytes"] <= 6*1024**3,
                  "unsafe or completed cold probe")
            elapsed(row["cold_ms"])
            elapsed(row["load_ms"])
        else:
            probe({"probes": [row]})

    cold, *warm = run["rows"]
    expected = dict(probe=1, user=0, unload=1) if current else dict(probe=2, user=1, unload=1)
    for i, row in enumerate(run["rows"]):
        calls = row["calls"]
        check(row["phase"] == ("user" if i else "probe") and all(type(v) is int for v in calls.values())
              and calls == (dict(probe=0, user=1, unload=1) if i else expected), "unexpected requests")
        check(59 <= elapsed(row["offset_ms"]) <= 100, "different stop window")
        for key in ("return_ms", "empty_ms", "direct_ms"):
            elapsed(row[key])
    return dict(cold_return_ms=cold["return_ms"], cold_empty_ms=cold["empty_ms"],
                warm_return=stats([r["return_ms"] for r in warm]),
                warm_empty=stats([r["empty_ms"] for r in warm]))


def score(data):
    previous = json.loads(PREVIOUS.read_bytes())
    check(data["prior_sha256"] == previous["wheel_sha256"] != data["wheel_sha256"]
          and re.fullmatch("[0-9a-f]{64}", data["wheel_sha256"]), "wrong package")
    model = probe(previous["tour"])
    check(probe(data["tour"]) == model, "different router")
    out = {}
    for arm, tour in (("prior", previous["tour"]), ("current", data["tour"])):
        row = windows(data[arm], model, current=arm == "current")
        row["waiting_ms"], row["visible_ms"] = walkthrough(tour)["cancel_return_ms"]
        out[arm] = row
    return out


if __name__ == "__main__":
    print(json.dumps(score(json.loads(EVIDENCE.read_bytes())), indent=2, allow_nan=False))
