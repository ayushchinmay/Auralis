"""Check the actual Windows hint location against the shared 72-question control set."""
import ctypes
import json
from math import ceil, isfinite
import os
from statistics import median
from pathlib import Path
import subprocess
import time

from benchmarks import chrome_lab as lab, grounding_lab as grids
from benchmarks.compare_grounding import EVIDENCE, score
from benchmarks.linux_lab import check
from skyfall import grounding
from skyfall.audit import Run
from skyfall.finder import WindowsFinder, lookup, parse_target
from skyfall.windows import compiled_helper, helper_process


def center(desk, pid):
    layers = [h for h, _ in lab.windows(desk, pid) if lab.user.GetWindowLongW(h, -20) & 0x8080020 == 0x8080020]
    if len(layers) != 1:
        return None
    box = lab.w.RECT()
    if lab.user.GetWindowRect(layers[0], ctypes.byref(box)):
        return ((box.left + box.right)//2, (box.top + box.bottom)//2)


def corner_cases(n):
    label, _, _, anchor, _ = grids.GRIDS[n]
    return [
        (f"top-left {label} button", 0),
        (f"{label} button at the upper right", 2),
        (f"bottom left {label} button", 6),
        (f"{label} button in the bottom-right corner", 8),
        (f"{label} button upper left of {anchor} checkbox", 0),
        (f"{label} button to the upper right of {anchor}", 2),
        (f"{label} button lower-left of {anchor}", 6),
        (f"{label} button bottom right of {anchor}", 8),
        (f"top left {label} checkbox", None),
        (f"{label} button upper left of Unlisted", None),
    ]


def exercise(name, home, *, corners=False):
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and not any(home.iterdir()), "blank grid lab required")
    check(lab.user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4)), "DPI context")
    compiler = Path(os.environ["SystemRoot"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    fixture = home/"GroundingGrid.exe"
    result = subprocess.run([compiler, "/nologo", "/out:"+str(fixture), "/r:System.Drawing.dll",
                             "/r:System.Windows.Forms.dll", Path(__file__).with_name("GroundingGrid.cs")],
                            capture_output=True, cwd=home, timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
    check(result.returncode == 0, result.stdout.decode("ascii", "replace")[-100:])
    history = json.loads(EVIDENCE.read_bytes())
    score(history)
    run = Run()
    run.motion = "instant"
    rows = []
    rings = []
    with compiled_helper(run, "ControlBridge") as program:
        for n, order in enumerate(grids.ORDERS):
            baseline = history["grids"][n]
            check(tuple(baseline["order"]) == order, "reference order")
            lab.isolated(desk, name)
            with helper_process(fixture, name, "".join(map(str, order)), *grids.layout(n)[0]) as (app, reply):
                cells = [tuple(map(int, reply().split())) for _ in order]
                check(len(set(cells)) == 9, "grid geometry")
                with helper_process(program, str(app.pid), "0", run=run) as (child, read):
                    check(read() == "ready", "bridge startup")
                    finder = WindowsFinder(child, read)
                    questions = [(group, text, expected, prior[3]) for (group, text, expected), prior
                                 in zip(grids.cases(n), baseline["rows"], strict=True)]
                    if corners:
                        questions = [("corner", text, expected, None) for text, expected in corner_cases(n)]
                    for group, text, expected, reference in questions:
                        lab.isolated(desk, name)
                        started = time.perf_counter_ns()
                        spec = grounding.parse(text)
                        kind, query = (spec.kind, spec) if spec else parse_target(text)
                        answer = lookup(finder, kind, query, lambda: None)
                        ms = round((time.perf_counter_ns()-started)/1e6, 3)
                        actual = None
                        if answer.state == "found":
                            status = finder.show("ring")
                            check(status == "scheduled", "show " + status + " " + text)
                            until = time.monotonic()+2
                            while not (point := center(desk, child.pid)):
                                check(time.monotonic() < until, "no layer " + text)
                                time.sleep(.01)
                            matches = [i for i, (x,y) in enumerate(cells)
                                       if abs(point[0]-x) <= 2 and abs(point[1]-y) <= 2]
                            check(len(matches) == 1, "unattributed layer " + str((point,cells[4])))
                            actual, = matches
                            rings.append([len(rows), round((time.perf_counter_ns()-started)/1e6, 3)])
                        else:
                            check(answer.state in ("missing", "ambiguous"), "lookup "+answer.state+" "+text)
                        finder.clear()
                        until = time.monotonic()+1
                        while lab.layers(desk, child.pid):
                            check(time.monotonic() < until, "stale layer")
                            time.sleep(.01)
                        if corners:
                            check(actual == expected, "wrong corner "+text+" got "+str(actual))
                        rows.append([group, expected, actual, reference, ms])
                app.stdin.write(b"count\n")
                app.stdin.flush()
                check(reply() == "0", "unexpected click")
    run.finish(False)
    if corners:
        return dict(verified=sum(row[2] is not None for row in rows),
                    refusals=sum(row[2] is None for row in rows), activations=0)
    return dict(rows=rows, activations=0, rings_ms=rings)

def summarize(data):
    """Validate every ordered question and the archived comparator before counting."""
    history = json.loads(EVIDENCE.read_bytes())
    score(history)
    check(data["activations"] == 0, "unexpected action")
    cases = [case for n in range(len(grids.GRIDS)) for case in grids.cases(n)]
    reference = [item for grid in history["grids"] for item in grid["rows"]]
    times, counts = [], {}
    for case, prior, row in zip(cases, reference, data["rows"], strict=True):
        group, expected, actual, other, ms = row
        check((group, expected, other) == (case[0], case[2], prior[3]), "case or reference drift")
        check(actual is None or type(actual) is int and 0 <= actual < 9, "invalid cell")
        check(type(ms) in (int, float) and isfinite(ms) and ms > 0, "invalid duration")
        times.append(ms)
        for key in (group, "all"):
            bucket = counts.setdefault(key, dict(windows=0, recorded_freefall=0, questions=0))
            bucket["questions"] += 1
            bucket["windows"] += actual == expected
            bucket["recorded_freefall"] += other == expected
    return dict(correct=counts, median_lookup_ms=round(median(times), 3),
                p95_lookup_ms=sorted(times)[ceil(.95*len(times))-1])


if __name__ == "__main__":
    docs = Path(__file__).resolve().parents[1]/"docs"
    data = json.loads((docs/"windows-grounding-0.155.0.json").read_bytes())
    check(data["version"] == "0.155.0" and
          data["installer_sha256"] + "  Open-Computer-Use-0.155.0-Windows-x64-Setup.exe"
          in (docs/"SHA256SUMS-0.155.0.txt").read_text().splitlines(), "different installer")
    print(json.dumps(summarize(data), indent=2))
