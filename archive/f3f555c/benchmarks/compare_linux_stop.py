"""Score paired display observations from two released wheels."""
from itertools import product
import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median

from benchmarks.linux_lab import check
from benchmarks.linux_stop import EVENTS, OFFSETS


REPORT = Path(__file__).resolve().parents[1] / "docs" / "linux-stop-evidence.json"
VERSIONS = ("0.75.1", "0.75.2")
MODES = ("standard", "instant")


def compare(data, versions=VERSIONS):
    check(set(data) == set(versions), "missing build")
    result = {}
    for version in versions:
        batch = data[version]
        name = f"open_computer_use-{version}-py3-none-any.whl"
        manifest = REPORT.with_name(f"SHA256SUMS-{version}.txt").read_text().splitlines()
        check(f'{batch["wheel_sha256"]}  {name}' in manifest, "wheel mismatch")
        rows = batch["rows"]
        expected = list(product(MODES, (1, 2), EVENTS, OFFSETS))
        check(batch["recovered"] is True and len(rows) == len(expected), "incomplete sweep")
        for row, case in zip(rows, expected):
            check(len(row) == 5 and tuple(row[:4]) == case and type(row[1]) is int
                  and type(row[3]) is int and type(row[4]) in (float, int)
                  and isfinite(row[4]) and 0 < row[4] <= 800, "invalid sample")
        result[version] = {}
        for mode in MODES:
            times = sorted(row[-1] for row in rows if row[0] == mode)
            result[version][mode] = dict(n=len(times), median_ms=round(median(times), 4),
                                         p95_ms=times[ceil(.95 * len(times)) - 1], max_ms=times[-1])
    return result


if __name__ == "__main__":
    print(json.dumps(compare(json.loads(REPORT.read_text())), indent=2))
