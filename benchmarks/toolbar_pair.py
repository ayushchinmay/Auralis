"""Compare the same private Windows browsers with two source builds."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from benchmarks.compare_browser_marks import DOCS, windows_box
from benchmarks.linux_lab import check
from skyfall.audit import branch


BASE = "96055effa9e2c9d916522972dcab8770c59b5448"
REPORT = DOCS/"toolbar-pair-evidence.json"
ORDER = [("Chrome", False), ("Edge", False), ("Chrome", True)]


def measure():
    from benchmarks.browser_guide_lab import lab, trial

    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    raw = subprocess.check_output(["git", "archive", "--format=zip", BASE, "skyfall"])
    report = {"base": BASE, "runs": []}
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        with ZipFile(BytesIO(raw)) as archive:
            archive.extractall(tmp)
        sources = [Path(tmp), Path.cwd()]
        report["sources"] = [{file: sha256((root/"skyfall"/file).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                              for file in ("ControlBridge.cs", "finder.py", "tours.py")} for root in sources]
        for n, (app, compact) in enumerate(ORDER):
            for index in (n % 2, 1 - n % 2):
                row = trial(app, compact=compact, tour=True, source=sources[index])
                report["runs"].append(dict(build=index, **row))
    score(report)
    print(json.dumps(report))


def score(report):
    check(report["base"] == BASE and len(report["sources"]) == 2, "baseline")
    for name in ("ControlBridge.cs", "finder.py", "tours.py"):
        a, b = [source[name] for source in report["sources"]]
        check(a != b and len(a) == len(b) == 64, "identical or missing source")
    warm, cold, stops = [[], []], [[], []], [[], []]
    expected = [(app, compact, index) for n, (app, compact) in enumerate(ORDER)
                for index in (n % 2, 1 - n % 2)]
    for (app, compact, idx), row in zip(expected, report["runs"], strict=True):
        check((row["app"], row["compact"], row["build"]) == (app, compact, idx), "order")
        trials = row["trials"]
        if compact:
            check(len(trials) == 1 and trials[0]["outcome"] == "missing" and not trials[0]["steps"], "decoy")
            continue
        for count, trial in zip((2, 3, 6), trials, strict=True):
            steps = trial["steps"]
            full = count == 6
            check(len(steps) == count and trial["outcome"] == ("verified" if full else "cancelled"), "prefix")
            last = 0
            for i, (number, ms, layer) in enumerate(steps):
                check(number == i+1 and last < ms < 25000, "timeline")
                windows_box(row, i, layer)
                last = ms
            elapsed = trial["elapsed_ms"]
            if full:
                check(last < elapsed < 25000, "completion")
            else:
                check(0 < elapsed < 800, "stop")
                stops[idx].append(elapsed)
            (cold if count == 2 else warm)[idx].append(steps[0][1])
    return {key: dict(warm_ms=median(warm[i]), cold_ms=median(cold[i]), max_cancel_ms=max(stops[i]))
            for i, key in enumerate(("prior", "shared"))}


if __name__ == "__main__":
    if sys.argv[1:] == ["--measure"]:
        measure()
    else:
        print(json.dumps(score(json.loads(REPORT.read_bytes())), indent=2))
