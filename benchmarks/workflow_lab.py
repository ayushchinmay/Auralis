"""Mixed-request grounding and guarded changes on one owned offscreen WPF app."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
from threading import Event, Timer
import time
from unittest.mock import patch

from benchmarks.view_lab import check, fixture, refuse, verify
from skyfall.ask import Workspace
from skyfall.audit import Run, branch, public_row, timings
from skyfall.config import load_config
from skyfall.interruption import input_boundary
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.windows import compiled_helper


TASK = "Next tab, then last tab, then show gridlines and hide the ruler"
# Independent expected order, destinations, native setting keys and hint.
GRID = ("show_gridlines", True)
RULER = ("ruler", False)
LINES = ("line_numbers", True)
WRAP = ("word_wrap", True)
TOOLBAR = ("toolbar", True)
PREVIEWS = (
    (TASK, "tabs", (2, 3), (GRID, RULER), ""),
    ("Show line numbers then next tab", "views", (2,), (LINES,), ""),
    ("Last tab then enable word wrap", "tabs", (3,), (WRAP,), ""),
    ("Show the sidebar and toolbar then next tab", "views", (2,), (("sidebar", True), TOOLBAR), ""),
    ("Show gridlines then hide the ruler then next tab then last tab", "views", (2, 3), (GRID, RULER), ""),
    ("Next tab then turn on the minimap", "tabs", (2,), (("minimap", True),), ""),
    ("Last tab then hide status bar then underline the Show gridlines button",
     "tabs", (3,), (("status_bar", False),), "underline the Show gridlines button"),
    ("Show line numbers then next tab then circle the Ruler checkbox",
     "views", (2,), (LINES,), "circle the Ruler checkbox"),
)
AI_PREVIEWS = (
    ("Move ahead by a single tab then show line numbers", "tabs", (2,), (LINES,), ""),
    ("I need to visit the tab at the very end then hide the ruler", "tabs", (3,), (RULER,), ""),
    ("Next tab then make long lines fit inside the editor window", "tabs", (2,), (WRAP,), ""),
    ("I need boundaries between the spreadsheet cells then last tab", "views", (3,), (GRID,), ""),
    ("Go to the tab to the right then get rid of the measuring scale at the top", "tabs", (2,), (RULER,), ""),
    ("Bring back the strip with all the tool icons then move ahead by a single tab", "views", (2,), (TOOLBAR,), ""),
)


def preview(work, run, send, ai):
    if ai:
        work.session._infer(lambda router: router.row["status"])
    for number, (task, first, path, expected, hint) in enumerate(AI_PREVIEWS if ai else PREVIEWS, 1):
        start = time.perf_counter_ns()
        result = work.preview(task, ai)
        ms = elapsed(start)
        check(work.pending is None, "preview issued an approval")
        passed = result.kind == "workflow" and result.inferred == ai
        if passed:
            clients = work.flow.clients
            tabs = clients["tabs"].pending
            changes = clients["views"].pending.changes
            actual = tabs["targets"] if "targets" in tabs else (tabs["target"],)
            passed = (tabs["active"] == 1 and actual == path and changes == expected
                      and result.detail.startswith("Tab ") == (first == "tabs")
                      and ("find" in clients) == bool(hint) and hint in result.detail)
        verify(send, 0)
        check(send("mixed") == "mixed 1 0", "tab changed during preview")
        run.emit(dict(event="ask_ground", case=number, ground_ms=ms, ai=ai,
                      status="verified" if passed else "wrong", abstained=result.outcome == "abstain"))
        print(number, "pass" if passed else "miss", result.outcome, ms, flush=True)


def actions(work, send):
    for task, toggles, selected, count in ((TASK, 2, 3, 2), ("undo", 4, 1, 3),
                                            ("replay", 6, 3, 5), ("undo", 8, 1, 6)):
        ticket = work.preview(task)
        check(work.pending is ticket, "missing mixed review")
        check(work.confirm(ticket, input_boundary()) == (3 if task == "undo" else 4), "wrong step count")
        verify(send, toggles, "01001000000000" if selected == 1 else "10001000000000")
        check(send("mixed") == f"mixed {selected} {count}", "wrong tab or count")
        print("Verified changes", work.completed, flush=True)


def interrupt(work, send):
    """Request a stop during the real pause. Native physical-input checks stay active."""
    mixed = "Next tab then show gridlines and hide the ruler then circle the Ruler checkbox"
    reverse = "Show gridlines then next tab then circle the Ruler checkbox"
    selections = toggles = 0
    for text, pause_after in ((mixed, 1), (mixed, 2), (reverse, 1)):
        stop = Event()
        timer = Timer(.035, stop.set)
        review = work.preview(text)

        def progress(index, total):
            check(index <= pause_after, "extra step")
            if index == pause_after:
                timer.start()

        try:
            refuse(lambda: work.confirm(review, input_boundary(), stop=stop, progress=progress), "tabs_cancelled")
            check(timer.ident is not None and timer.finished.is_set(), "physical interruption during this trial")
        finally:
            timer.cancel()
            if timer.ident is not None:
                timer.join()
        check(work.completed == pause_after and work.can_undo and not work.can_replay and not work.hint_result,
              "partial approval or lost undo")
        moved, changed = int(text == mixed), int(text == reverse or pause_after == 2)
        selections += moved
        toggles += changed
        verify(send, toggles, "11001000000000" if changed else "01001000000000")
        check(send("mixed") == f"mixed {1 + moved} {selections}", "extra tab change")
        undo = work.preview("undo")
        check(work.confirm(undo, input_boundary()) == pause_after, "partial undo")
        selections += moved
        toggles += changed
        verify(send, toggles)
        check(send("mixed") == f"mixed 1 {selections}", "starting tab not restored")
        print(f"Verified stop and recovery at step {pause_after}", flush=True)


def final_stop(work, send):
    """Stop exactly when the last native acknowledgement reaches the desktop."""
    for task, count, kind in (("Next tab then last tab", 2, "tabs"),
                              ("Show gridlines and hide the ruler", 2, "views")):
        for attempt in range(1, 4):
            stop = Event()
            ticket = work.preview(task)
            check(work.kind == kind and work.pending is ticket, "wrong adapter")
            observed = []

            def progress(index, total):
                observed.append((index, total))
                if index == total:
                    stop.set()

            refuse(lambda: work.confirm(ticket, input_boundary(), stop=stop, progress=progress), "tabs_cancelled")
            check(observed == [(1, count), (2, count)] and work.completed == count and work.can_undo
                  and not work.can_replay and work.pending is None, "final interruption")
            selections = 3 * attempt if kind == "tabs" else 9
            toggles = 4 * attempt if kind == "views" else 0
            verify(send, toggles - 2 if toggles else 0, "10001000000000" if toggles else "01001000000000")
            check(send("mixed") == (f"mixed 3 {selections-1}" if kind == "tabs" else "mixed 1 9"), "changed tab")
            undo = work.preview("undo")
            check(work.confirm(undo, input_boundary()) == (1 if kind == "tabs" else count), "undo count")
            verify(send, toggles)
            check(send("mixed") == f"mixed 1 {selections}" and not work.can_replay, "restore")
            print("Verified final stop and reviewed undo", kind, attempt, flush=True)


def hint_stop(work, send):
    """Inject cancellation just as the real offscreen UIA lookup returns."""
    for attempt in range(1, 4):
        stop = Event()
        review = work.preview("Next tab then circle the Ruler checkbox")
        finder = work.flow.clients["find"].backend
        lookup = finder.find

        def interrupted_lookup(*args, **kwargs):
            hit = lookup(*args, **kwargs)
            check(hit.state in ("hidden", "found"), "unexpected control result")
            stop.set()
            return hit

        with (patch.object(finder, "find", side_effect=interrupted_lookup) as search,
              patch.object(finder, "show", wraps=finder.show) as draw):
            refuse(lambda: work.confirm(review, input_boundary(), stop=stop), "tabs_cancelled")
            search.assert_called_once()
            draw.assert_not_called()
        check(work.completed == 1 and work.can_undo and not work.can_replay
              and not work.hint_result and work.pending is None, "retained interrupted hint")
        verify(send, 0)
        check(send("mixed") == f"mixed 2 {2*attempt-1}", "selection")
        work.confirm(work.preview("undo"), input_boundary())
        verify(send, 0)
        check(send("mixed") == f"mixed 1 {2*attempt}", "restore")
        print("Verified stop during UIA lookup and reviewed undo", attempt, flush=True)


def stale(work, send):
    for change, expected in (("move", "view_stale"), ("switch", "tabs_stale")):
        work.preview(TASK)
        ticket = work.ticket
        check(ticket and not work.completed, "missing review")
        send(change)
        refuse(lambda: work.flow._validate(ticket, 0, None), expected)
        work.discard()
        verify(send, 0)
        check(send("mixed") == ("mixed 1 0" if change == "move" else "mixed 3 1"), "unexpected tab change")
        print("Rejected changed fixture", expected, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--ai", action="store_true")
    modes.add_argument("--actions", action="store_true")
    modes.add_argument("--interrupt", action="store_true")
    modes.add_argument("--final-stop", action="store_true")
    modes.add_argument("--hint-stop", action="store_true")
    modes.add_argument("--stale", action="store_true", help="invalidate reviews without approving them")
    parser.add_argument("--evidence", action="store_true")
    args = parser.parse_args()
    if os.name != "nt" or not branch().startswith("lab/"):
        raise SystemExit("Use a Windows lab/* branch.")
    config, run, status = load_config(Path("config.yaml")), Run(), "failed"
    try:
        with (compiled_helper(run, "ViewFixture") as exe, fixture(exe) as (pid, send),
              closing(Session(config, run)) as session, closing(Workspace(session)) as work):
            work.connect(pid, writable=args.actions or args.stale or args.interrupt or args.final_stop or args.hint_stop)
            if args.hint_stop:
                hint_stop(work, send)
            elif args.final_stop:
                final_stop(work, send)
            elif args.actions:
                actions(work, send)
            elif args.interrupt:
                interrupt(work, send)
            elif args.stale:
                stale(work, send)
            else:
                preview(work, run, send, args.ai)
        status = "complete"
    finally:
        run.emit(dict(event="summary", status=status))
        run.finish(False)
        print(status, timings(run.events), run.directory, flush=True)
        if args.evidence:
            print(json.dumps([public_row(r) for r in run.events if r["event"] in ("probe", "ask_ground", "workflow")]))


if __name__ == "__main__":
    main()
