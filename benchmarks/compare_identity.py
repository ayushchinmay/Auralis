"""Compare paired private-server runs without opening Ollama or a desktop."""
from collections import defaultdict
import json
from pathlib import Path

from benchmarks.compare_short import elapsed, stats
from benchmarks.linux_lab import check
from skyfall.router import CASES

REPORT = Path(__file__).resolve().parents[1] / "docs" / "identity-evidence.json"
REUSE = REPORT.with_name("connection-evidence.json")


def score(trials, *, reuse=False):
    versions = (("0.67.0", "0.68.0", "0.68.0", "0.67.0") if reuse else
                ("0.66.0", "0.67.0", "0.67.0", "0.66.0"))
    timings = defaultdict(list)
    starts = defaultdict(int)
    models = set()
    for version, trial in zip(versions, trials, strict=True):
        name = f"open_computer_use-{version}-py3-none-any.whl"
        sums = REPORT.with_name(f"SHA256SUMS-{version}.txt").read_text().splitlines()
        check(trial["version"] == version and trial["wheel_sha256"]+"  "+name in sums
              and trial["empty"] is True, "package or release mismatch")
        selected = [p for p in trial["probes"] if p["selected_model"]]
        starts[version] += 1
        if not selected:
            check(not trial["rows"] and trial["probes"]
                  and all(p["status"] != "ok" and p.get("evicted", True) is True for p in trial["probes"]),
                  "unsafe rejection")
            continue
        probe, = selected
        models.add(probe["selected_model"])
        check(probe["status"] == "ok" and probe["candidate"] == probe["selected_model"]
              and probe["schema_ok"] is True and probe["vram_spill"] is False
              and probe["role"] == "reflex_router" and probe["num_ctx"] == 2048
              and 0 < probe["resident_bytes"] == probe["vram_bytes"] <= 5632*1024**2
              and trial["min_free_bytes"] >= 512*1024**2 and elapsed(probe["probe_ms"]) < 1000,
              "admission mismatch")
        check(len(trial["rows"]) == len(CASES), "incomplete requests")
        if reuse:
            check(trial["calls_per_decision"] == ["tags", "ps", "generate", "tags", "ps"]
                  and type(trial["new_connections"]) is int
                  and trial["new_connections"] == (0 if version == "0.68.0" else 5 * len(CASES)),
                  "different request sequence or connection count")
        for total, generation, correct in trial["rows"]:
            check(elapsed(total) >= elapsed(generation) and type(correct) is bool, "invalid row")
            timings[version].append((total, generation, correct))
    check(len(models) == 1 and len(timings) == 2, "different or missing models")
    return {version: dict(starts=starts[version], admitted=len(rows)//len(CASES),
                          correct=sum(r[2] for r in rows), total=stats([r[0] for r in rows]),
                          outside_generation=stats([round(r[0]-r[1], 3) for r in rows]))
            for version, rows in timings.items()}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse", action="store_true")
    args = parser.parse_args()
    data = json.loads((REUSE if args.reuse else REPORT).read_bytes())
    print(json.dumps(score(data, reuse=args.reuse), allow_nan=False))
