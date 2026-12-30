"""Validate paired installed Windows Stop trials independently of the live lab."""
import json
from math import isfinite
from pathlib import Path
from statistics import median

from benchmarks.linux_lab import check


DOCS = Path(__file__).resolve().parents[1] / "docs"


def compare(runs):
    results = {}
    for version, run in zip(("0.82.5", "0.82.6"), runs, strict=True):
        manifest = (DOCS/f"SHA256SUMS-{version}.txt").read_text().splitlines()
        check(run["version"] == version and
              f"{run['installer_sha256']}  Open-Computer-Use-{version}-Windows-x64-Setup.exe" in manifest,
              "wrong installer")
        check(run["motion"] == "standard" and run["quiet_steps"] == run["resumed_steps"] == 3,
              "incomplete reference")
        values = {"button": [], "stalled": []}
        cases = [(kind, delay, step) for kind in values for delay in (45, 105) for step in (1, 2, 3)]
        for case, row in zip(cases, run["stops"], strict=True):
            kind = row["event"]
            check((kind, row["delay_ms"], row["step"]) == case and type(row["step"]) is int, "wrong case")
            ms = row["native_ms"]
            check(type(ms) in (float, int) and isfinite(ms) and 0 < ms < 600, "invalid duration")
            check(row["watcher_timed_out"] is (kind == "stalled" and version == "0.82.5"),
                  "unexpected watcher dependency")
            values[kind].append(ms)
        results[version] = {k: dict(n=len(v), median_ms=round(median(v), 4), max_ms=max(v))
                            for k, v in values.items()}
    return results


if __name__ == "__main__":
    print(json.dumps(compare(json.loads((DOCS/"windows-button-evidence.json").read_bytes())), indent=2))
