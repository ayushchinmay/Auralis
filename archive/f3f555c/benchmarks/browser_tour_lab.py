"""Shared read-only browser tour tests. All fixtures run on private desktops."""
from contextlib import nullcontext
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

from benchmarks.linux_lab import check
from skyfall.audit import branch
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


TASK = "Underline the URL bar then circle Back then point to Forward then draw an arrow to Reload then highlight Downloads then underline History"


def exercise(work, compact, inspect, empty, unchanged, motion=None):
    # An inactive Windows desktop cannot be foreground. Simulate only the
    # foreground handle and last input time, keeping the native stop event.
    tick = 100
    sample = patch("skyfall.interruption.input_reader", return_value=lambda: (tick, 1))
    trials = []
    with sample if sys.platform == "win32" else nullcontext():
        for cancel in ((0,) if compact else (2, 3, 0)):
            seen = []
            stop = ApprovalStop()
            started = monotonic()
            stopped = None

            def progress(index, count):
                nonlocal stopped, tick
                check(not compact and count == 6 and index == len(seen)+1, "wrong tour step")
                check(stopped is None, "step after stop")
                end = monotonic()+1.3
                while not work.session.backend.showing():
                    check(monotonic() < end, "unfinished overlay")
                    sleep(.005)
                layer = inspect(index)
                seen.append([index, round(1000*(monotonic()-started), 3), layer])
                unchanged()
                if index == cancel:
                    stopped = monotonic()
                    if cancel == 2:
                        stop.set()
                    elif motion is not None:
                        motion()
                    else:
                        tick += 1

            try:
                result = work.preview(TASK, True, stop=stop, progress=progress)
            except ProbeError as exc:
                check(cancel and str(exc) == "tabs_cancelled" and len(seen) == cancel
                      and stop.is_set() and stopped is not None, "failed cancellation")
                state = "cancelled"
            else:
                state = result.outcome
                check(not cancel and state == ("missing" if compact else "verified"), "tour outcome "+state)
                check(len(seen) == (0 if compact else 6), "missing step")
            while not empty():
                check(monotonic()-started < 13 and (not stopped or monotonic()-stopped < .8), "uncleared hint")
                sleep(.002)
            elapsed = round((monotonic()-(stopped or started))*1000, 3)
            check(not work.ticket and not work.pending and not work.session.router and not work.session.pending,
                  "unexpected proposal or model")
            unchanged()
            trials.append(dict(outcome=state, steps=seen, elapsed_ms=elapsed))
    return trials


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    from benchmarks.browser_guide_lab import lab, trial
    from benchmarks.installed_menu_lab import install
    check(sys.argv[1:] in ([], ["--installed"]), "arguments")
    lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        package = install(Path(tmp)/"private", "0.83.1") if len(sys.argv) == 2 else None
        for app, compact in (("Chrome", False), ("Edge", False), ("Chrome", True)):
            report = trial(app, package, compact, tour=True)
            print(json.dumps(dict(installer=package[1] if package else None, **report)), flush=True)


if __name__ == "__main__":
    main()
