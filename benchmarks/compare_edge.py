"""Check the Windows page workflow, including negative controls, without running a browser."""
import json
from pathlib import Path

from benchmarks.compare_directions import RESULTS_BLOB
from benchmarks.compare_meaning import probe
from benchmarks.compare_short import elapsed, stats
from benchmarks.linux_lab import check
from benchmarks.page_lab import CASES

REPORT = Path(__file__).resolve().parents[1]/"docs"/"edge-page-evidence.json"


def score(data):
    check(data["results_blob"] == RESULTS_BLOB
          and data["reference"] == dict(skydive=[True, 30356, "voice"], freefall=[False, 180006, "typed"]),
          "different reference")
    check(len(data["sessions"]) == 3, "incomplete sessions")
    hashes = REPORT.with_name("SHA256SUMS-0.56.0.txt").read_text(encoding="ascii").splitlines()
    groups = dict(cold=[], repeat=[], additional=[])
    servers, loads, models = [], [], set()
    for run in data["sessions"]:
        check(run["version"] == "0.56.0" and run["ai"] is True
              and run["wheel_sha256"]+"  open_computer_use-0.56.0-py3-none-any.whl" in hashes, "wrong package")
        models.add(probe(run))
        check(len(run["server_ms"]) == 1, "private server count")
        servers.append(elapsed(run["server_ms"][0]))
        loads.append(elapsed(run["probes"][0]["load_ms"]))
        check(len(run["rows"]) == len(run["compose_ms"]) == len(CASES), "missing case")
        for i, (row, compose, case) in enumerate(zip(run["rows"], run["compose_ms"], CASES, strict=True)):
            check(row["uri"] is row["visible"] is row["exact"] is True and row["items"] == case[3]
                  and row["rejected_mismatches"] == 2, "incomplete verification")
            polls = row["polls"]
            draft, panel, read = (elapsed(row[k]) for k in ("draft_ms", "panel_ms", "read_ms"))
            check(polls and elapsed(compose) < draft < panel <= elapsed(polls[0]) <= elapsed(polls[-1]) < read
                  and all(elapsed(b)-a >= 249.999 for a,b in zip(polls, polls[1:])), "invalid clock")
            if not i:
                check(servers[-1]+loads[-1]+compose <= draft, "overlapping phases")
            groups["cold" if i == 0 else "repeat" if i < 4 else "additional"].append(
                dict(draft_ms=draft, compose_ms=compose, review_save_ms=round(panel-draft, 3),
                     browser_check_ms=round(read-panel, 3), read_ms=read))
    check(len(models) == 1, "model changed")
    return dict(server=stats(servers), load=stats(loads),
                **{key: {field: stats([r[field] for r in rows]) for field in rows[0]}
                   for key, rows in groups.items()})


if __name__ == "__main__":
    print(json.dumps(score(json.loads(REPORT.read_bytes())), allow_nan=False))
