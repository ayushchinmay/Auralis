"""Numbered walkthroughs in a disposable private GTK application and X server."""

import argparse
from contextlib import closing
import json
import os
import sys
import time

from benchmarks.linux_lab import check, desktop, overlay, owned_server, reply, vanished
from benchmarks.takeover_lab import inject
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.tours import monitor, parse, play


TASK = "Circle the Print button, then draw an arrow to the Grid checkbox then underline the Third tab"


def exercise(run, server, display, app, xid, trials):
    from Xlib import X
    from Xlib.ext import shape

    owned_server(display, server)
    target = display.create_resource_object("window", xid)
    target.set_input_focus(X.RevertToParent, X.CurrentTime)
    display.sync()
    rows = []
    with closing(Session({"safety": {"max_batch": 8}}, run)) as session, closing(Workspace(session)) as work:
        end = time.monotonic() + 6
        while True:
            try:
                work.connect(app.pid)
                result = work.preview("Circle Print then underline the Export button")
                break
            except ProbeError as error:
                if time.monotonic() >= end or str(error) not in ("tabs_window", "control_provider"):
                    raise
                time.sleep(.08)
        check(result.outcome == "ambiguous" and work.pending is None, "ambiguous preflight")
        finder = session.backend
        check(not overlay(display, finder.guide.child), "premature overlay")
        check(work.preview("Circle Grid then point to the Absent button").outcome == "missing", "missing")
        check(work.preview("Circle Print then underline Password").outcome == "abstain", "password")
        steps = parse(TASK, 8)

        def untouched():
            check(display.get_input_focus().focus == target, "focus changed")
            check(reply(app, "state") == "state 1 0", "unexpected selection or click")
            vanished(display, finder.guide.child)

        def shown(i, total):
            check(total == 3, "sequence size")
            layer = overlay(display, finder.guide.child)
            check(layer and not layer.shape_get_rectangles(shape.SK.Input).rectangles, "input shape or mapping")
            check(display.get_input_focus().focus == target, "overlay took focus")
            return layer.id

        start = time.perf_counter_ns()
        trace = []
        def observe(i, total):
            trace.append((i, shown(i, total), elapsed(start)))
        with monitor(None) as guard:
            result = play(finder, steps, guard, progress=observe)
        check(result["result"] == "verified" and [i for i, _, _ in trace] == [1, 2, 3]
              and len({layer for _, layer, _ in trace}) == 3, "three independent hints")
        untouched()
        review = work.preview(TASK, ai=True)
        check(review.outcome == "verified" and review.kind == "find" and work.pending is None
              and session.router is None, "Ask walkthrough")
        untouched()
        print("Three click-through layers, Ask, focus, missing, duplicate and sensitive targets verified.", flush=True)
        for n in range(trials):
            for kind in ("motion", "escape", "button"):
                starts = []
                def interrupt(i, total):
                    check(i == 1, "a later hint was drawn")
                    shown(i, total)
                    time.sleep(.055)
                    starts.append(time.perf_counter_ns())
                    inject(server, display, kind, n+1)
                with monitor(None) as guard:
                    try:
                        play(finder, steps, guard, progress=interrupt)
                        raise RuntimeError("input ignored")
                    except ProbeError as error:
                        check(str(error) == "tabs_cancelled" and guard.stop.is_set(), "wrong cancellation")
                vanished(display, finder.guide.child)
                check(len(starts) == 1, "wrong number of calls")
                rows.append({"event": kind, "dismiss_ms": elapsed(starts[0])})
                untouched()
        print("Motion, Escape and button each stopped the remaining hints.", flush=True)

        def replace(i, total):
            check(i == 1 and reply(app, "rename") == "ok", "fixture replacement")
        with monitor(None) as guard:
            changed = play(finder, steps, guard, progress=replace)
        check(changed["result"] == "stale" and changed["shown"] == 0, "label changed under a live hint")
        untouched()
        print("The current label changing removed the hint and cancelled the rest.", flush=True)
    return {"mapped_ms": [ms for _, _, ms in trace], "stops": rows, "no_action": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=10)
    args = parser.parse_args()
    if (not branch().startswith("lab/") or sys.platform != "linux" or os.getuid() == 0
            or not 1 <= args.trials <= 40):
        raise SystemExit("Run on a lab/* Linux guest unprivileged with 1 to 40 trials.")
    run = Run()
    with desktop() as lab:
        result = exercise(run, *lab, args.trials)
    run.finish(False)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
