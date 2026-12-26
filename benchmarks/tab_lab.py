"""Check the tab CLI, stale-state protection and the comparison corpus on a child app."""

import json
import subprocess
import sys
import time

from benchmarks.compare_tabs import FAMILIES, NEGATIVES, PREFIXES
from skyfall.audit import Run, branch, timings
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.tabs import Strip, WinTabs, execute
from skyfall.windows import compiled_helper, helper_process


def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def exercise(run):
    if not branch().startswith("lab/"):
        raise ProbeError("native_blocked")
    with (compiled_helper(run, "TabBridge") as program,
          helper_process(program, "fixture") as (app, ready)):
        check(ready() == "ready", "fixture startup")
        pid = str(app.pid)
        base = [sys.executable, "-m", "skyfall", "tabs", "--pid", pid, "--task", "tab 2 then last tab then first tab"]
        for args, expected, observed in ((base, "sequence", "state 1 0"), (base + ["--apply"], "verified", "state 1 3")):
            result = subprocess.run(args, capture_output=True, text=True, check=True, timeout=25)
            check(json.loads(result.stdout.splitlines()[0])["result"] == expected, "batch command mode")
            app.stdin.write(b"state\n")
            app.stdin.flush()
            check(ready() == observed, "CLI step count")
        with helper_process(program, pid, "apply") as primary:
            bridge = WinTabs(*primary)
            check(bridge.read() == Strip(5, 1), "unexpected initial state")
            base = [sys.executable, "-m", "skyfall", "tabs", "--pid", pid, "--task", "tab 3"]
            for args, outcome, active in ((base, "preview", 1), (base + ["--apply"], "verified", 3)):
                result = subprocess.run(args, capture_output=True, text=True, check=True, timeout=25)
                check(json.loads(result.stdout.splitlines()[0])["result"] == outcome, "command mode")
                if active == 3:
                    # The first helper still has its snapshot of tab 1 from before the other process acted.
                    bridge.select(4)
                    raise RuntimeError("stale tab selection executed")
                else:
                    check(bridge.read() == Strip(5, active), "preview changed selection")


def corpus(run):
    with (compiled_helper(run, "TabBridge") as program,
          helper_process(program, "fixture") as (app, ready)):
        check(ready() == "ready", "fixture startup")
        with helper_process(program, str(app.pid), "apply") as primary:
            bridge = WinTabs(*primary)
            count = 0
            for phrase, key in FAMILIES:
                for prefix in PREFIXES:
                    # Begin each case away from its goal so a no-op cannot count.
                    initial, expected = {"first": (2, 1), "last": (2, 5), 3: (2, 3),
                                         "next": (3, 4), "previous": (3, 2)}[key]
                    if bridge.read().active != initial:
                        bridge.select(initial)
                    start = time.perf_counter_ns()
                    result = execute(bridge, prefix + phrase, apply=True)
                    spent = elapsed(start)
                    check(result["result"] == "verified" and result["target"] == expected,
                          "incorrect selection")
                    check(bridge.read().active == expected, "wrong observed selection")
                    count += 1
                    run.emit(dict(event="tabs", status="verified", case=count, tab_ms=spent))
            before = bridge.read()
            for text in NEGATIVES:
                check(execute(bridge, text, apply=True)["result"] == "abstain", "negative dispatched")
                check(bridge.read() == before, "negative changed state")
                run.emit(dict(event="tabs", status="abstain"))


if __name__ == "__main__":
    if not branch().startswith("lab/"):
        raise SystemExit("Use a lab/* branch.")
    run = Run()
    # A concurrent change must lead to this specific guard, never a generic failure.
    try:
        exercise(run)
    except ProbeError as exc:
        if str(exc) != "tabs_stale":
            raise
    else:
        raise RuntimeError("stale guard did not run")
    corpus(run)
    run.emit(dict(event="summary", status="complete"))
    run.finish(False)
    print(run.directory, timings(run.events))
