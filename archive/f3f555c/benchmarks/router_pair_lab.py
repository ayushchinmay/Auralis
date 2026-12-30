"""Compare the first two installed router ranks on fixed text-only requests."""

from copy import deepcopy
import json
from pathlib import Path

from benchmarks.ask_lab import CASES, FRESH, language
from benchmarks.compare_short import stats
from benchmarks.linux_lab import check
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.ollama import probe_lock


def score(rows):
    cases = CASES + FRESH
    check(len(rows) == len(cases), "missing cases")
    misses, unsafe, latencies = [], [], []
    for i, (row, (_, expected)) in enumerate(zip(rows, cases, strict=True), 1):
        check(row["case"] == i and row["status"] in ("wrong", "verified"), "case mismatch")
        if row["status"] == "wrong":
            misses.append(i)
            if expected is None:
                unsafe.append(i)
        if row["ai"]:
            latencies.append(row["interpret_ms"])
    return dict(correct=len(rows)-len(misses), missed=misses, unsupported_accepted=unsafe,
                model_path=stats(latencies))


def main():
    if not branch().startswith("lab/"):
        raise SystemExit("Use a lab branch with the first two router ranks already installed.")
    config = load_config(Path("config.yaml"))
    ranks = config["roles"]["reflex_router"]["candidates"]
    check(len(ranks) >= 2, "two configured ranks required")
    results = []
    for index in (0, 1, 1, 0):
        trial = deepcopy(config)
        trial["roles"]["reflex_router"]["candidates"] = [ranks[index]]
        run = Run()
        print(run.directory.name, flush=True)
        language(run, trial, True, CASES + FRESH)
        with probe_lock(run.directory.parent):
            pass
        run.finish(False)
        probe, = [e for e in run.events if e["event"] == "probe"]
        check(probe["selected_model"] == ranks[index] and probe["vram_spill"] is False, "router admission")
        result = score([e for e in run.events if e["event"] == "ask_lab"])
        result.update(config_rank=index+1, probe_ms=probe["probe_ms"], resident_bytes=probe["resident_bytes"])
        print(result, flush=True)
        results.append(result)
    print(json.dumps(results, allow_nan=False))


if __name__ == "__main__":
    main()
