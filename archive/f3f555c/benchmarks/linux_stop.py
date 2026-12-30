"""Observe X11 walkthrough dismissal while the parent is blocked in progress()."""

from contextlib import closing
import json
import os
import sys
import time
from threading import Event

from benchmarks.linux_lab import check, desktop, overlay, owned_server, reply
from skyfall.audit import Run, branch
from skyfall.ollama import ProbeError
from skyfall.session import Session


TASK = "Circle Print then underline the Grid checkbox"
OFFSETS = (47, 102, 179, 232)
EVENTS = ("motion", "escape", "focus")


def exercise(run, server, display, app, xid, mode):
    from Xlib import X, XK
    from Xlib.ext import shape, xtest

    owned_server(display, server)
    window = display.create_resource_object("window", xid)
    window.set_input_focus(X.RevertToParent, X.CurrentTime)
    display.sync()
    escape = display.keysym_to_keycode(XK.XK_Escape)
    check(escape > 0, "missing Escape")
    run.motion = mode
    with closing(Session({"safety": {"max_batch": 8}}, run)) as session:
        deadline = time.monotonic() + 6
        while True:
            try:
                session.attach(app.pid, find=True)
                break
            except ProbeError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.08)
        guide = session.backend.guide

        def complete():
            outcome = session.preview(TASK, False)
            check(outcome["result"] == "verified" and outcome["shown"] == 2
                  and overlay(display, guide.child) is None, "walkthrough failed")

        complete()
        child = guide.child
        for step in (1, 2):
            for kind in EVENTS:
                for offset in OFFSETS:
                    stop = Event()
                    samples = []
                    seen = []

                    def interrupt(index, total):
                        seen.append(index)
                        check(total == 2 and index <= step, "unexpected next hint")
                        if index < step:
                            return
                        time.sleep(offset / 1000)
                        owned_server(display, server)
                        layer = overlay(display, child)
                        check(layer is not None and not layer.shape_get_rectangles(shape.SK.Input).rectangles
                              and layer.shape_get_rectangles(shape.SK.Bounding).rectangles, "missing ink")
                        check(guide.showing() == (mode == "instant"), "unexpected completion state")
                        check(app.poll() is None and display.get_input_focus().focus == window, "lost fixture")
                        x = 30 if window.query_pointer().root_x != 30 else 40
                        start = time.perf_counter_ns()
                        if kind == "motion":
                            display.xtest_fake_input(X.MotionNotify, x=x, y=30)
                        elif kind == "escape":
                            display.xtest_fake_input(X.KeyPress, escape)
                            display.xtest_fake_input(X.KeyRelease, escape)
                        else:
                            display.screen().root.set_input_focus(X.RevertToParent, X.CurrentTime)
                            window.set_input_focus(X.RevertToParent, X.CurrentTime)
                        display.sync()
                        while overlay(display, child) is not None:
                            check(time.perf_counter_ns()-start < 800_000_000, "overlay still visible")
                            time.sleep(.0005)
                        samples.append(round((time.perf_counter_ns()-start)/1e6, 3))
                        time.sleep(.025)
                        check(overlay(display, child) is None and child.poll() is None, "layer returned")

                    try:
                        session.preview(TASK, False, cancelled=stop, progress=interrupt)
                    except ProbeError as error:
                        check(str(error) == "tabs_cancelled" and stop.is_set(), "unexpected error")
                    else:
                        raise RuntimeError("no cancellation")
                    check(len(samples) == 1 and seen == list(range(1, step+1))
                          and reply(app, "state") == "state 1 0" and guide.child is child, "fixture changed")
                    print(json.dumps([mode, step, kind, offset, samples[0]]), flush=True)
        complete()
        check(guide.child is child and reply(app, "state") == "state 1 0", "failed recovery")


def main():
    if sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/"):
        raise SystemExit("Use a non-root Linux lab checkout.")
    run = Run()
    with desktop() as lab:
        for mode in ("standard", "instant"):
            exercise(run, *lab, mode)
    run.finish(False)
    print("Verified both recoveries.", flush=True)


if __name__ == "__main__":
    main()
