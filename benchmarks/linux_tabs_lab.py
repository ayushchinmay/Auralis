"""End-to-end AT-SPI selection on our own GTK app, private bus and authenticated Xvfb."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

from benchmarks.linux_lab import check, desktop, owned_server, reply
from skyfall.ask import Workspace
from skyfall.audit import Run, branch, public_row, timings
from skyfall.config import load_config
from skyfall.linux_input import X11Boundary
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.tabs import Strip


MIXED = "next tab, then last tab, then draw an arrow to the Print button"


def refused(call, *codes):
    try:
        call()
    except ProbeError as error:
        if str(error) in codes:
            return
        raise
    raise RuntimeError("expected refusal")


def observed(app, active, *history):
    check(reply(app, "state") == f"state {active} 0", "GTK state or click count")
    check(reply(app, "history") == " ".join(["history", *map(str, history)]), "unexpected selection history")


def apply(session, **options):
    check(session.pending is not None, "no approval")
    with closing(X11Boundary()) as boundary:
        return session.confirm(session.pending, boundary, **options)


def restore(session, app):
    check(session.can_undo, "lost undo")
    session.preview("undo", False)
    check(apply(session) == Strip(3, 1), "undo failed")
    observed(app, 1, 1)


def check_panel(run, app):
    import tkinter as tk
    from benchmarks.panel_lab import pump
    from skyfall.panel import Panel

    window = tk.Tk()
    # Keep the panel clear of the GTK tab strip after the fixture moves to x=530.
    window.geometry("500x610+0+0")
    session = Session(load_config(Path("config.yaml")), run)
    panel = Panel(window, session)
    try:
        window.update()
        window.focus_force()
        window.update()
        panel.pid_text.set(str(app.pid))
        panel.connect()
        pump(panel)
        panel.quick("next tab")
        pump(panel)
        check(not panel.plan and panel.apply["state"] == "disabled", "unexpected grant")
        panel.move_button.invoke()
        pump(panel)
        check(not session.linux_actions and session.pid is None, "grant carried across modes")
        panel.pid_text.set(str(app.pid))
        panel.connect()
        pump(panel)
        check(session.linux_actions, ("opt-in failed", panel.summary["text"], window.geometry()))
        panel.quick("next tab")
        pump(panel)
        check(panel.plan and panel.apply["state"] == "normal", "no panel review")
        panel.cancel()
        panel.confirm()
        pump(panel)
        observed(app, 1)
        panel.quick("next tab")
        pump(panel)
        panel.apply.invoke()
        pump(panel)
        observed(app, 2, 2)
        panel.undo.invoke()
        pump(panel)
        panel.apply.invoke()
        pump(panel)
        observed(app, 1, 1)
        panel.mode_button.invoke()
        pump(panel)
        check(session.finding and not panel.move_mode.get() and not session.linux_actions
              and session.pid is None and not session.can_undo, "grant leaked into finder")
        panel.ask_button.invoke()
        pump(panel)
        panel.pid_text.set(str(app.pid))
        panel.connect()
        pump(panel)
        panel.quick("next tab")
        pump(panel)
        check(panel.work.kind == "tabs" and not panel.plan and not panel.work.writable, "Ask preview")
        panel.quick(MIXED)
        pump(panel)
        check(panel.work.kind == "workflow" and not panel.plan and "hint only" in panel.detail["text"],
              "mixed preview")
        panel.quick("circle the Print button")
        pump(panel)
        check(panel.work.kind == "find" and panel.summary["text"] == "Found button"
              and not panel.plan and session.guiding, "Ask finder")
        panel.quick("Circle Print then underline the Grid checkbox")
        labels = set()
        deadline = time.monotonic() + 10
        while panel.busy:
            window.update()
            labels.add(panel.summary["text"])
            check(time.monotonic() < deadline, "walkthrough timeout")
            time.sleep(.01)
        check({"Hint 1 of 2", "Hint 2 of 2", "Finished 2 hints"} <= labels
              and not panel.plan and panel.apply["state"] == "disabled", "walkthrough progress")
        observed(app, 1)
        print("Panel showed two numbered hints, with no approval or action.", flush=True)
        panel.move_button.invoke()
        pump(panel)
        check(panel.ask_mode.get() and panel.work.pid is None and not session.guiding, "Ask grant")
        panel.pid_text.set(str(app.pid))
        panel.connect()
        pump(panel)
        panel.quick("Press right twice on the tab strip then draw an arrow to the Print button")
        pump(panel)
        check(panel.plan is not None and "1 → 2 → 3" in panel.detail["text"], "Ask route")
        observed(app, 1)
        panel.apply.invoke()
        pump(panel)
        observed(app, 3, 2, 3)
        check(panel.work.hint_result == "scheduled", "final AT-SPI hint")
        for button, active, history in ((panel.undo, 1, (1,)), (panel.replay, 3, (2, 3)), (panel.undo, 1, (1,))):
            button.invoke()
            pump(panel)
            check(panel.plan is not None, "missing Ask replay or undo preview")
            panel.apply.invoke()
            pump(panel)
            observed(app, active, *history)
            check(panel.work.hint_result == ("scheduled" if active == 3 else ""), "hint on replay only")
        panel.practice()
        pump(panel)
        check(not panel.ask_mode.get() and not panel.work.pid and not session.linux_actions, "Ask disconnect")
        print("Ask panel verified opt-in, navigation with a final arrow, replay and undo.", flush=True)
    finally:
        panel.close()
        session.close()


def exercise(run, server, display, app, xid, trials):
    from Xlib import X, XK
    from Xlib.ext import xtest  # register the extension on this connection
    from skyfall.linux_ink import visible_owner

    owned_server(display, server)
    window = display.create_resource_object("window", xid)
    window.set_input_focus(X.RevertToParent, X.CurrentTime)
    display.sync()
    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        end = time.monotonic() + 6
        while True:
            try:
                session.attach(app.pid)
                break
            except ProbeError:
                if time.monotonic() >= end:
                    raise
                time.sleep(.08)
        session.preview("next tab", False)
        check(session.pending is None, "preview allowed a change")
        with patch.dict(os.environ, {"XDG_SESSION_TYPE": "wayland"}):
            refused(lambda: session.attach(app.pid, writable=True), "tabs_preview_only")
        check(not session.linux_actions and session.backend is None, "failed opt-in")
        check(session.attach(app.pid, writable=True) == Strip(3, 1), "attach")
        with patch.object(session, "_suggest", return_value="next"):
            result = session.preview("one step over", True)
            check(result["result"] == "suggestion" and session.pending is not None, "AI review")
            session.discard()
        observed(app, 1)

        def interrupt(kind, source=session):
            # Even synthetic interference is forbidden on a shared or unknown display.
            owned_server(display, server)
            box = source.backend.observed.boxes[0]
            check(app.poll() is None and visible_owner(display, box, None, app.pid) == xid
                  and display.get_input_focus().focus == window, "lost fixture")
            key = display.keysym_to_keycode(XK.XK_Escape)
            x = 320 if window.query_pointer().root_x != 320 else 325
            start = time.perf_counter_ns()
            if kind == "motion":
                display.xtest_fake_input(X.MotionNotify, x=x, y=180)
            elif kind == "escape":
                display.xtest_fake_input(X.KeyPress, key)
                display.xtest_fake_input(X.KeyRelease, key)
            elif kind == "focus":
                display.screen().root.set_input_focus(X.RevertToParent, X.CurrentTime)
                window.set_input_focus(X.RevertToParent, X.CurrentTime)
            else:
                raise RuntimeError("unknown test")
            display.sync()
            return start

        session.preview("next tab then last tab", False)
        with closing(X11Boundary()) as boundary:
            interrupt("motion")
            refused(lambda: session.confirm(session.pending, boundary), "tabs_cancelled")
        observed(app, 1)
        for _ in range(trials):
            sample = dict(event="linux_tabs_lab", status="verified")
            for kind in ("motion", "escape", "focus"):
                session.preview("next tab then last tab", False)
                starts = []

                def stop_after_one(view, i, total):
                    check(i == 1 and total == 2 and view.active == 2, "extra step")
                    starts.append(interrupt(kind))

                refused(lambda: apply(session, progress=stop_after_one), "tabs_cancelled")
                sample[f"linux_{kind}_ms"] = elapsed(starts[0])
                check(session.completed == 1 and session.last_route is None, "partial retained a replay")
                observed(app, 2, 2)
                restore(session, app)

                def stop_at_end(view, i, total):
                    check(total == 2 and view.active == i + 1, "unexpected selection")
                    if i == total:
                        starts.append(interrupt(kind))

                session.preview("next tab then last tab", False)
                refused(lambda: apply(session, progress=stop_at_end), "tabs_cancelled")
                check(len(starts) == 2 and session.completed == 2 and session.last_route is None
                      and session.pending is None, "final stop retained a replay")
                observed(app, 3, 2, 3)
                restore(session, app)
                refused(lambda: session.preview("replay", False), "tabs_replay_stale")
                print("Verified final stop, undo and replay refusal", kind, flush=True)
            start = time.perf_counter_ns()
            session.preview("next tab", False)
            ticket = session.pending
            check(apply(session) == Strip(3, 2), "single step")
            sample["linux_tab_ms"] = elapsed(start)
            refused(lambda: session.confirm(ticket), "tabs_stale")
            observed(app, 2, 2)
            restore(session, app)
            start = time.perf_counter_ns()
            session.preview("next tab then last tab", False)
            check(apply(session) == Strip(3, 3), "batch")
            sample["linux_batch_ms"] = elapsed(start)
            observed(app, 3, 2, 3)
            refused(lambda: session.preview("replay", False), "tabs_replay_stale")
            restore(session, app)
            check(session.preview("replay", False)["replayed"], "no replay")
            check(apply(session) == Strip(3, 3), "replay")
            observed(app, 3, 2, 3)
            restore(session, app)
            run.emit(sample)
        print("Selection, replay, motion, Escape, transient focus and partial undo verified.", flush=True)
        with (closing(Session({"safety": {"max_batch": 8}}, run)) as parent,
              closing(Workspace(parent)) as work):
            work.connect(app.pid, writable=True)
            for number in (1, 2):
                work.preview(MIXED)
                def cancel(i, n):
                    if i == number:
                        interrupt("motion", work.flow.clients["tabs"])
                refused(lambda: apply(work, progress=cancel), "tabs_cancelled")
                check(work.completed == number and not work.hint_result and not work.can_replay
                      and work.can_undo and not work.flow.clients["find"].guiding, "interrupted sequence")
                observed(app, number + 1, *range(2, number + 2))
                work.preview("undo")
                apply(work)
                observed(app, 1, 1)
            for kind in ("motion", "escape", "focus"):
                work.preview("next tab then circle the Print button")
                finder = work.flow.clients["find"].backend
                lookup = finder.find

                def interrupted_lookup(*args, **kwargs):
                    hit = lookup(*args, **kwargs)
                    check(hit.state == "found", "missing takeover target")
                    interrupt(kind, work.flow.clients["tabs"])
                    return hit

                with (patch.object(finder, "find", side_effect=interrupted_lookup) as search,
                      patch.object(finder, "show", wraps=finder.show) as draw):
                    refused(lambda: apply(work), "tabs_cancelled")
                    search.assert_called_once()
                    draw.assert_not_called()
                check(work.completed == 1 and not work.hint_result and not work.can_replay
                      and work.can_undo, "interrupted lookup retained replay or lost undo")
                observed(app, 2, 2)
                work.preview("undo")
                apply(work)
                observed(app, 1, 1)
                print("Verified takeover before drawing", kind, flush=True)
            work.preview("next tab then circle the Absent button")
            apply(work)
            check(work.hint_result == "missing" and not work.can_replay and work.can_undo, "missing hint")
            observed(app, 2, 2)
            work.preview("undo")
            apply(work)
            observed(app, 1, 1)
            work.preview("next tab then underline the Print button")
            for task, active in ((None, 2), ("undo", 1), ("replay", 2), ("undo", 1)):
                if task:
                    work.preview(task)
                apply(work)
                check(work.hint_result == ("scheduled" if active == 2 else ""), "single-tab hint")
                observed(app, active, active)
            print("Mixed requests verified motion stops, no clicks, missing control, replay and recovery.", flush=True)
        session.preview("next tab then last tab", False)
        check(reply(app, "replace-tab") == "ok", "fixture replacement")
        time.sleep(.15)
        refused(lambda: apply(session), "tabs_stale")
        refused(lambda: session.preview("replay", False), "tabs_replay_stale")
        observed(app, 1)
        session.preview("next tab then last tab", False)
        check(reply(app, "move") == "ok", "fixture movement")
        time.sleep(.15)
        refused(lambda: apply(session), "tabs_stale")
        observed(app, 1)
    dry = subprocess.run([sys.executable, "-m", "skyfall", "ask", "--pid", str(app.pid),
                          "--task", MIXED], capture_output=True, text=True, timeout=12)
    check(dry.returncode == 0 and "1 -> 2 -> 3" in dry.stdout and "hint only" in dry.stdout, "Ask CLI preview")
    observed(app, 1)
    for task, number in (("next tab", 2), ("first tab", 1)):
        cli = subprocess.run([sys.executable, "-m", "skyfall", "tabs", "--pid", str(app.pid),
                              "--task", task, "--apply"], capture_output=True, text=True, timeout=12)
        check(cli.returncode == 0 and json.loads(cli.stdout.splitlines()[0])["result"] == "verified",
              "CLI selection failed")
        observed(app, number, number)
    check_panel(run, app)
    print("Replacement, movement, CLI, panel confirmation and revocation verified.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=10)
    parser.add_argument("--evidence", action="store_true")
    args = parser.parse_args()
    if (sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/")
            or not 1 <= args.trials <= 100):
        raise SystemExit("Use a Linux lab/* checkout, non-root user and 1 to 100 trials.")
    run, status = Run(), "failed"
    try:
        with desktop() as lab:
            exercise(run, *lab, args.trials)
        status = "complete"
    finally:
        run.emit(dict(event="summary", status=status))
        run.finish(False)
    samples = [public_row(row) for row in run.events if row["event"] == "linux_tabs_lab"]
    if args.evidence:
        workflows = [public_row(row) for row in run.events if row["event"] == "workflow"]
        print(json.dumps({"metrics": timings(samples), "samples": samples, "workflows": workflows}, allow_nan=False))
    else:
        print(timings(samples))


if __name__ == "__main__":
    main()
