"""Measure the verified Windows installer on isolated grids and stalled handoffs."""
import json
from math import ceil, isfinite
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import tomllib
from uuid import uuid4

from benchmarks import editor_navigation_lab, windows_grounding
from benchmarks.installed_menu_lab import install
from benchmarks.linux_lab import check
from skyfall.audit import branch


def timings(samples):
    check(samples and all(type(t) in (int, float) and isfinite(t) and t > 0 for t in samples), "invalid timing")
    return dict(n=len(samples), median=round(median(samples), 3),
                p95=sorted(samples)[ceil(.95*len(samples))-1], maximum=max(samples))


def summarize(report):
    version = report["version"]
    manifest = Path(f"docs/SHA256SUMS-{version}.txt").read_text().splitlines()
    check(report["installer_sha256"] + f"  Open-Computer-Use-{version}-Windows-x64-Setup.exe" in manifest,
          "installer mismatch")
    summary = windows_grounding.summarize(report)
    rings = report["rings_ms"]
    rows = report["rows"]
    check([index for index, _ in rings] == [i for i, row in enumerate(rows) if row[2] is not None],
          "missing ring observation")
    check(all(ms >= rows[i][-1] for i, ms in rings), "ring before lookup")
    summary["ring_ms"] = timings([ms for _, ms in rings])
    stops = report["stops"]
    check([row[:3] for row in stops] == [[app, phase, cause] for app in ("settings", "explorer")
          for phase in ("result", "eof", "exit") for cause in ("stop", "input")], "missing interruption case")
    summary["stop_ms"] = timings([row[3] for row in stops])
    return summary


def main():
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    editor_navigation_lab.lab.api()
    version = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf8"))["project"]["version"]
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        package = install(Path(tmp)/"private", version)
        report = editor_navigation_lab.trial("grid", "grounding", package)
        report.update(version=version, installer_sha256=package[1],
                      stops=editor_navigation_lab.trial("grid", "interrupt", package))
        path = Path(f"artifacts/runs/windows-release-{version}-{uuid4().hex}.json")
        print(path, json.dumps(summarize(report)))
        with path.open("x") as out:
            json.dump(report, out, allow_nan=False)


if __name__ == "__main__":
    main()
