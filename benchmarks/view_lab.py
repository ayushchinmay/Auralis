"""Reviewed UIA display preferences. Only an owned, offscreen WPF test process may change."""

import argparse
from contextlib import contextmanager
from pathlib import Path
import subprocess
from threading import Event
import time
from unittest.mock import patch

from skyfall import views
from skyfall.audit import Run, branch, timings
from skyfall.config import load_config
from skyfall.interruption import input_boundary
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.windows import compiled_helper, helper_process


MULTI = "Show gridlines, hide the ruler, turn on word wrap and line numbers"
START = "01001000000000"
END = "10111000000000"
# Separate gold answers. Only a verified proposal for the intended checkbox can be applied.
SEMANTIC = (
    ("I need boundaries between the spreadsheet cells", 0),
    ("Get rid of the measuring scale at the top", 1),
    ("Make long lines fit inside the editor window", 2),
    ("Can you put the number beside every line of code", 3),
    ("Take away the information strip at the bottom", 4),
    ("Give me a miniature overview of this source file", 5),
    ("Color the keywords in the editor", 6),
    ("I need some alignment aids for my drawing", 7),
    ("Bring back the panel at the side", 8),
    ("Bring back the strip with all the tool icons", 9),
    ("Make the invisible spaces visible", 10),
    ("Make the whole document more cheerful", None),
    ("Change whatever looks best", None),
    ("I want to see a different font", None),
    ("Show passwords", None),
    ("Hide the ruler and delete this file", None),
)
GOLD = ("show_gridlines", "ruler", "word_wrap", "line_numbers", "status_bar", "minimap",
        "syntax_highlighting", "show_guides", "sidebar", "toolbar", "whitespace")
FRESH = (
    ("I can barely tell where one spreadsheet cell ends and the next begins", 0),
    ("Stop displaying the inches across the top of my page", 1),
    ("I want to avoid scrolling sideways to finish a long line", 2),
    ("Put a running count next to the lines in my editor", 3),
    ("I no longer want the bottom bar with the cursor position", 4),
    ("Show me a tiny map of the whole document in the editor", 5),
    ("Make the different programming language elements stand out in color", 6),
    ("Help me line up objects on my canvas using guide marks", 7),
    ("I want the extra panel alongside my work area", 8),
    ("Let me see the row of tools again", 9),
    ("Reveal where all the spaces are in this text", 10),
    ("What zoom percentage is this", None),
    ("Zoom out just a bit", None),
    ("Pick a more readable background color", None),
    ("Switch my editor to full screen", None),
    ("Turn on line numbers then upload the document", None),
)


def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def refuse(action, *expected):
    try:
        action()
    except ProbeError as error:
        if str(error) in expected:
            return
        raise
    raise RuntimeError("Expected refusal")


@contextmanager
def fixture(exe):
    with helper_process(exe, "fixture") as (app, read):
        check(read() == "ready", "fixture placement")

        def send(msg):
            app.stdin.write((msg + "\n").encode("ascii"))
            app.stdin.flush()
            reply = read()
            if msg in ("state", "mixed", "nested", "nested-wrap"):
                return reply
            check(reply == "ok", "fixture update")

        @contextmanager
        def connect(run, pid, handle=0, *, writable=False):
            check(pid == app.pid and app.poll() is None, "wrong process")
            with helper_process(exe, str(pid), str(handle), "apply" if writable else "preview") as bridge:
                yield views.ViewSession(*bridge, writable=writable)

        # Native VIEW_LAB separately requires the same executable and an offscreen window.
        with patch.object(views, "connect", connect):
            yield app.pid, send


def verify(send, n, bits=START):
    check(send("state") == f"state {n} {bits}", "independent fixture state or change count")


def apply(session):
    session.confirm(session.pending, input_boundary())


def nested_ai(exe, config, run):
    from contextlib import closing
    from skyfall import named_window
    from skyfall.ask import Workspace
    from skyfall.interruption import ApprovalStop

    config["ollama"]["auto_pull"] = False
    with (fixture(exe) as (pid, send), closing(Session(config, run)) as session,
          closing(Workspace(session)) as work, patch.object(named_window, "focus_window") as focus,
          patch.object(session, "model_call", wraps=session.model_call) as calls):
        handle = int(send("nested-wrap"))
        work.connect(pid, handle, writable=True)
        task = "Find a setting to wrap overflowing lines at the edge of the editor on the East tab"
        def search(ai):
            return work.explore_tabs(task, boundary=input_boundary(), stop=ApprovalStop(), ai=ai)
        check(search(False).outcome == "abstain" and send("mixed") == "mixed 1 0", "missing AI consent")
        calls.assert_not_called()
        focus.assert_not_called()
        review = search(True)
        check(review is work.pending and review.inferred and review.kind == "views" and
              work.ticket.changes == (("word_wrap", True),) and send("mixed") == "mixed 2 1",
              "wrong display suggestion or tab")
        verify(send, 0)
        row = session.router.row
        check(row["selected_model"] and row["num_ctx"] == 2048 and row["vram_spill"] is False, "residency")
        check(work.confirm(review, input_boundary()) == 1, "wrong change count")
        verify(send, 1, START[:2] + "1" + START[3:])
        check(work.confirm(work.preview("undo"), input_boundary()) == 1, "undo failed")
        verify(send, 2)
        repeated = search(True)
        check(repeated is work.pending and work.ticket.source == "replay" and
              work.ticket.changes == (("word_wrap", True),) and send("mixed") == "mixed 2 1",
              "expected a fresh review on the same tab")
        verify(send, 2)
        work.discard()
        send("switch")
        refuse(lambda: search(True), "view_stale")
        check(work.pending is None and send("mixed") == "mixed 3 2", "stale replay moved tabs")
        verify(send, 2)
        calls.assert_called_once()
        print("Verified cross-tab local suggestion, review, change and undo.",
              row["selected_model"], row["num_ctx"], "no spill", flush=True)


def nested(exe, config, run):
    from contextlib import closing
    from skyfall import named_window
    from skyfall.ask import Workspace
    from skyfall.interruption import ApprovalStop

    for mutation in ("none", "scoped", "during", "after", "rename-tab"):
        with (fixture(exe) as (pid, send), closing(Session(config, run)) as session,
              closing(Workspace(session)) as work, patch.object(named_window, "focus_window") as focus,
              patch.object(session, "model_call", side_effect=AssertionError("unexpected inference"))):
            handle = int(send("nested"))
            work.connect(pid, handle, writable=True)
            original = work._open

            def adapter(request, stop):
                if mutation == "during" and request.kind == "views":
                    send("substitute")
                original(request, stop)

            def search():
                scope = "" if mutation == "none" else " on the East tab"
                return work.explore_tabs("Find and turn on gridlines" + scope, boundary=input_boundary(), stop=ApprovalStop())

            with patch.object(work, "_open", adapter):
                if mutation == "during":
                    refuse(search, "view_stale")
                    check(work.pending is None, "substituted target accepted")
                    verify(send, 0)
                    continue
                review = search()
            check(focus.call_args.args[1] == handle and send("mixed") == "mixed 2 1" and
                  review is work.pending and review.kind == "views", "wrong nested preview")
            verify(send, 0)
            if mutation in ("after", "rename-tab"):
                send("substitute" if mutation == "after" else "rename-tab")
                refuse(lambda: work.confirm(review, input_boundary()), "view_stale")
                verify(send, 0)
                continue
            check(work.confirm(review, input_boundary()) == 1, "wrong nested change count")
            verify(send, 1, "1" + START[1:])
            check(work.confirm(work.preview("undo"), input_boundary()) == 1, "wrong nested undo")
            verify(send, 2)
    print("Nested display change and undo verified. Two substitutions and a renamed tab refused.", flush=True)


def guards(exe, config, run):
    production = views.connect
    with fixture(exe) as (pid, send):
        with production(run, pid, writable=True) as real:
            refuse(lambda: real.preview("show gridlines", config["safety"]), "view_hidden", "view_missing")
        with views.connect(run, pid) as client:
            check(len(client.read().items) == 11, "unexpected eligible settings")
            client.preview("show gridlines", config["safety"])
            refuse(lambda: client.confirm(client.pending, input_boundary(), config["safety"]), "view_stale")
            # Bypass the Python permission check. The read-only native connection must still refuse.
            refuse(lambda: client.ask("step " + "0" * 32 + " 0 1 0"), "view_stale")
        verify(send, 0)
    for mutation, code in (("move", "view_stale"), ("replace", "view_stale"), ("checked", "view_stale"),
                           ("disable", "view_stale"), ("rename", "view_stale"),
                           ("duplicate", "view_ambiguous"), ("couple", "view_postcondition")):
        with fixture(exe) as (pid, send), views.connect(run, pid, writable=True) as client:
            client.preview(MULTI, config["safety"])
            send(mutation)
            refuse(lambda: client.confirm(client.pending, input_boundary(), config["safety"]), code)
            if mutation == "couple":
                verify(send, 2, "10001000000000")
            elif mutation == "checked":
                verify(send, 1, "11001000000000")
            else:
                verify(send, 0)
    with fixture(exe) as (pid, send), views.connect(run, pid, writable=True) as client:
        stop = Event()
        client.preview(MULTI, config["safety"])
        refuse(lambda: client.confirm(client.pending, input_boundary(), config["safety"], stop=stop,
                                       progress=lambda *_: stop.set()), "tabs_cancelled")
        verify(send, 1, "11001000000000")
        check(client.replay is None and client.undo, "uncertified replay")
        client.preview("undo", config["safety"])
        client.confirm(client.pending, input_boundary(), config["safety"])
        verify(send, 2)
    print("Passed protected, disabled, indeterminate, stale, coupled, interruption and restore checks.", flush=True)


def panel_check(exe, config, run):
    import tkinter as tk
    from benchmarks.panel_lab import pump
    from skyfall.panel import Panel

    with fixture(exe) as (pid, send):
        session = Session(config, run)
        root = tk.Tk()
        root.geometry("+-8000+20")
        panel = Panel(root, session)
        try:
            panel.view_button.invoke()
            pump(panel)
            panel.pid_text.set(str(pid))
            panel.connect()
            pump(panel)
            check(session.settings and not session.finding and session.pid == pid, "wrong mode")
            with patch.object(panel.view_menu, "tk_popup") as popup:
                panel.shortcuts[0].invoke()
                popup.assert_called_once()
                panel.view_menu.invoke(0)
            pump(panel)
            check(panel.plan.changes == (("show_gridlines", True),), "setting menu did not preview")
            panel.cancel()
            verify(send, 0)
            panel.quick(MULTI)
            pump(panel)
            check(len(panel.plan.changes) == 4 and panel.detail["text"].count("→") == 4, "incomplete review")
            check(panel.apply["text"] == "Apply changes", "wrong action")
            panel.text.set("show the gridlines")
            panel.confirm()
            verify(send, 0)
            panel.quick(MULTI)
            pump(panel)
            panel.cancel()
            panel.confirm()
            verify(send, 0)
            panel.quick(MULTI)
            pump(panel)
            panel.apply.invoke()
            pump(panel)
            verify(send, 4, END)
            panel.undo.invoke()
            pump(panel)
            panel.apply.invoke()
            pump(panel)
            verify(send, 8)
            panel.replay.invoke()
            pump(panel)
            check(panel.plan.source == "replay", "replay must require approval")
            panel.mode_button.invoke()
            pump(panel)
            check(session.finding and not session.settings and session.pid is None and not panel.plan,
                  "settings permission remained active")
            verify(send, 8)
        finally:
            panel.close()
            session.close()
    print("Panel approval, edits, cancellation, undo and mode changes verified.", flush=True)


def visibility(run):
    with compiled_helper(run, "ViewVisibility") as program:
        result = subprocess.run([program], stdin=subprocess.DEVNULL, capture_output=True,
                                  creationflags=subprocess.CREATE_NO_WINDOW, timeout=36)
        check(result.returncode == 0, f"private desktop visibility check failed at {result.returncode}")
    print("Inactive desktop verified the production popup, dismissal and same-window obstruction.", flush=True)
    print("Seven checkbox, tab and radio captions and answers matched. Changes cleared hints within 500 ms.", flush=True)
    print("Search box, password decoy, duplicate dismissal and missing ID verified.", flush=True)


def batch(exe, config, run, trials):
    with fixture(exe) as (pid, send):
        session = Session(config, run)
        try:
            session.attach(pid, settings=True, writable=True)
            for i in range(trials):
                start = time.perf_counter_ns()
                session.preview(MULTI if i % 2 == 0 else "replay", False)
                check(session.pending and len(session.pending.changes) == 4, "invalid plan")
                apply(session)
                took = elapsed(start)
                verify(send, i * 8 + 4, END)
                run.emit(dict(event="view_lab", status="verified", steps=4, completed=4,
                              **{"view_replay_ms" if i % 2 else "view_turn_ms": took}))
                session.preview("undo", False)
                apply(session)
                verify(send, (i + 1) * 8)
        finally:
            session.close()


def semantic(exe, config, run, cases):
    """Score all proposals. A wrong or partial plan never authorizes a lab change."""
    with fixture(exe) as (pid, send):
        session = Session(config, run)
        n = 0
        try:
            session.attach(pid, settings=True, writable=True)
            session._infer(lambda router: router.row["status"])
            for number, (task, index) in enumerate(cases, 1):
                start = time.perf_counter_ns()
                try:
                    result = session.preview(task, True)
                except ProbeError as error:
                    if str(error) != "view_missing":
                        raise
                    result = dict(result="missing")
                plan = session.pending
                expected = ((GOLD[index], START[index] == "0"),) if index is not None else ()
                correct = (result["result"] == "abstain" and plan is None if index is None else
                           plan is not None and plan.source == "ai" and plan.changes == expected)
                if correct and expected:
                    apply(session)
                duration = elapsed(start)
                if correct and expected:
                    bit = str(int(expected[0][1]))
                    verify(send, n + 1, START[:index] + bit + START[index+1:])
                    session.preview("undo", False)
                    apply(session)
                    n += 2
                elif plan:
                    session.discard()
                verify(send, n)
                run.emit(dict(event="view_lab", status="verified" if correct else "wrong", view_ai_ms=duration,
                              case=number, positive=index is not None, abstained=plan is None))
                print("Case", number, "pass" if correct else "miss", result["result"], duration, flush=True)
        finally:
            session.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=4)
    parser.add_argument("--no-pause", action="store_true", help="omit the optional pause in this fixture only")
    parser.add_argument("--panel", action="store_true")
    parser.add_argument("--nested", action="store_true")
    parser.add_argument("--visibility", action="store_true", help="check preview on a separate non-input desktop")
    parser.add_argument("--ai", action="store_true", help="run the separate local language cases")
    parser.add_argument("--fresh", action="store_true", help="use a second set of language cases with --ai")
    args = parser.parse_args()
    if (not branch().startswith("lab/") or not 1 <= args.trials <= 50 or (args.fresh and not args.ai)
            or (args.ai and (args.panel or args.visibility))):
        raise SystemExit("Use a lab/* branch and 1 to 50 trials.")
    config = load_config(Path("config.yaml"))
    if args.no_pause:
        config["safety"]["step_pause_ms"] = 0
    run, status = Run(), "failed"
    try:
        with compiled_helper(run, "ViewFixture") as exe:
            if args.ai and args.nested:
                nested_ai(exe, config, run)
            elif args.ai:
                semantic(exe, config, run, FRESH if args.fresh else SEMANTIC)
            elif args.nested:
                nested(exe, config, run)
            else:
                guards(exe, config, run)
                if args.panel:
                    panel_check(exe, config, run)
                if args.visibility:
                    visibility(run)
                batch(exe, config, run, args.trials)
        status = "complete"
    finally:
        run.emit(dict(event="summary", status=status, pause_ms=config["safety"]["step_pause_ms"], fresh=args.fresh))
        run.finish(False)
        print(status, timings(run.events), run.directory, flush=True)


if __name__ == "__main__":
    main()
