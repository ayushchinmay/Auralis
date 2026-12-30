"""Exercise tab discovery and reviewed undo on disposable WPF and native fixtures."""

import argparse
from contextlib import closing, contextmanager, ExitStack, nullcontext
from functools import partial
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.view_lab import check, refuse
from skyfall import named_window
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.interruption import ApprovalStop, input_boundary
from skyfall.session import Session
from skyfall.windows import bundled_helpers, compiled_helper, helper_process


DIRECT = "Open the Playback tab"
MONITOR = "Open the tab with the Monitor button"
ZOOM = "Open the tab with the Zoom in button"
BIGGER = "Open the tab where I can make things bigger"
MAGNIFY = "Open the tab where I can magnify the active illustration"


@contextmanager
def fixture(program, config, run, *, ai=False, painted=False, private=False):
    with helper_process(program, "painted" if painted else "fixture") as (app, receive):
        ready = re.fullmatch(r"ready ([1-9][0-9]{0,18})", receive())
        check(ready, "fixture placement")
        handle = int(ready[1])

        def send(command):
            check(app.poll() is None, "fixture stopped")
            app.stdin.write((command + "\n").encode("ascii"))
            app.stdin.flush()
            response = receive()
            if command == "renders" and painted:
                return int(response)
            if command != "state":
                check(response == "ok", "fixture update")
                return
            state = re.fullmatch(r"state ([1-4]) ([0-9]+) 0", response)
            check(state, "unexpected control activation, edit or foreground change")
            return int(state[1]), int(state[2])

        def no_focus(desktop, hwnd, stop, guard, **kwargs):
            # Never activate the fixture. Keep the real tick, provider and
            # native cancellation event. Only the inactive desktop lacks focus.
            check(hwnd == handle and app.poll() is None, "wrong focus target")
            guard.check()

        with (ExitStack() as mocks, closing(Session(config, run)) as session, closing(Workspace(session)) as work,
              patch.object(session, "model_call", wraps=session.model_call) as calls,
              patch.object(named_window, "focus_window", no_focus)):
            if painted or private:
                from skyfall.interruption import session_tick_reader
                tick = session_tick_reader()
                mocks.enter_context(patch("skyfall.interruption.input_reader", return_value=lambda: (tick(), handle)))
            if not ai:
                calls.side_effect = AssertionError("unexpected model inference")
            work.connect(app.pid, handle, writable=True)
            check(send("state") == (1, 0), "fixture initialization")
            yield work, send
            check(calls.call_count == int(ai) and (ai or session.router is None), "unexpected model inference")


def explore(work, text, *, stop=None, progress=None, ai=False):
    return work.explore_tabs(text, boundary=input_boundary(), stop=stop if stop is not None else ApprovalStop(),
                             ai=ai, progress=progress)


@contextmanager
def private_bridge(name, run):
    from benchmarks import chrome_lab as lab
    lab.isolated(lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId()), name)
    # Compile the lab helper once and start a new process for each session.
    def offscreen(owner, helper):
        check(owner is run and helper == "TabBridge", "wrong test helper")
        return nullcontext(bridge)

    with (compiled_helper(run, "TabBridge", offscreen_controls=True) as bridge,
          patch("skyfall.tabs.compiled_helper", side_effect=offscreen)):
        yield


def painted(name):
    config, run = load_config(Path("config.yaml")), Run()
    config["ollama"]["auto_pull"] = False
    command = DIRECT + " using Windows OCR"
    find = "Find the Monitor button on the Playback tab"
    question = "Is the Mute checkbox checked on the Playback tab"
    pair = "Compare the Mute checkbox on the Playback and Recording tabs"
    suffix = " using Windows OCR"

    def approved(work, text=command, *, stop=None, **kwargs):
        return work.explore_tabs(text, boundary=input_boundary(), stop=stop or ApprovalStop(),
                                 ocr_approved=True, **kwargs)

    with private_bridge(name, run), compiled_helper(run, "TabExploreFixture") as program:
        with fixture(program, config, run, painted=True) as (work, send):
            before = send("renders")
            for phrase in (find, question, pair):
                check(explore(work, phrase).outcome == "offer_ocr", "missing manual OCR offer")
                refuse(lambda: explore(work, phrase + suffix), "tabs_invalid_request")
            check(send("state") == (1, 0) and send("renders") == before, "unapproved OCR")
            result = approved(work, find + suffix)
            check(result.outcome == "opened" and "monitor" in result.detail and not work.can_replay, "button")
            restore(work, send, 2, 1)
            result = approved(work, question + suffix)
            check(result.outcome == "opened" and "No, it's unchecked" in result.detail, "checkbox")
            restore(work, send, 2, 3)
            result = approved(work, pair + suffix)
            check(result.outcome == "compared" and "Playback: unchecked" in result.detail
                  and "Recording: checked" in result.detail and send("state") == (1, 7)
                  and not work.can_undo and not work.can_replay, "comparison")
            result = approved(work, pair.replace("Mute checkbox", "Stereo radio button") + suffix)
            check(result.outcome == "compared" and "Playback: selected" in result.detail
                  and "Recording: not selected" in result.detail and send("state") == (1, 10), "radio")
            result = approved(work, find.replace("Playback", "Recording") + suffix)
            check(result.outcome == "missing" and send("state") == (1, 12), "wrong page or failed return")
            with patch.dict(work.session.config["safety"], max_batch=2):
                check(approved(work, pair + suffix).outcome == "limit" and send("state") == (1, 12),
                      "comparison without return budget")
            send("duplicatecontrol")
            check(approved(work, find + suffix).outcome == "ambiguous" and send("state") == (1, 14),
                  "duplicate control or failed return")
            send("duplicate")
            duplicate = pair.replace("Playback and Recording", "General and Playback")
            check(approved(work, duplicate + suffix).outcome == "ambiguous" and send("state") == (1, 14),
                  "duplicate second header")
        for mutation, error, expected in (("twopages", "tabs_protected", (1, 0)), ("freeze", "tabs_stale", (2, 1))):
            with fixture(program, config, run, painted=True) as (work, send):
                send(mutation)
                refuse(lambda: approved(work, question + suffix), error)
                check(send("state") == expected, "unverified native page")
        with fixture(program, config, run, painted=True) as (work, send):
            stop = ApprovalStop()
            def cancel_second(n, *_):
                if n == 2:
                    stop.set()
            refuse(lambda: approved(work, pair + suffix, stop=stop, progress=cancel_second), "tabs_cancelled")
            check(stop.is_set() and send("state") == (2, 1), "continued comparison after interruption")
        with fixture(program, config, run, painted=True) as (work, send):
            before = send("renders")
            refuse(lambda: explore(work, command), "tabs_invalid_request")
            check(explore(work, DIRECT).outcome == "offer_ocr", "missing OCR offer")
            check(send("state") == (1, 0) and send("renders") == before, "unapproved render or move")
            result = approved(work)
            check(send("renders") > before, "did not exercise Windows OCR")
            check(result.outcome == "opened" and send("state") == (2, 1), "wrong selection")
            check(not work.can_replay, "unexpected OCR replay")
            restore(work, send, 2, 1)
            check(approved(work, command.replace("Playback", "General")).outcome == "present"
                  and send("state") == (1, 2), "moved on present")
            check(approved(work, command.replace("Playback", "Play")).outcome == "missing"
                  and send("state") == (1, 2), "partial header match")
            check(approved(work).outcome == "opened", "second selection")
            undo = work.preview("undo")
            send("rename")
            refuse(lambda: work.confirm(undo, input_boundary()), "tabs_stale")
            check(send("state") == (2, 3) and not work.can_undo, "stale undo accepted")
        for mutation, error in (("duplicate", "ambiguous"), ("blank", "tabs_ocr"), ("protected", "tabs_protected")):
            with fixture(program, config, run, painted=True) as (work, send):
                send(mutation)
                before = send("renders")
                if error == "ambiguous":
                    check(approved(work).outcome == "ambiguous", "duplicate label")
                else:
                    refuse(lambda: approved(work), error)
                check(send("state") == (1, 0), "unexpected selection on " + mutation)
                if mutation == "protected":
                    check(send("renders") == before, "rendered protected strip")
        with fixture(program, config, run, painted=True) as (work, send):
            refuse(lambda: approved(work, progress=lambda *_: send("rename")), "tabs_stale")
            check(send("state") == (1, 0), "selection after rename")
        with fixture(program, config, run, painted=True) as (work, send):
            stop = ApprovalStop()
            refuse(lambda: approved(work, stop=stop, progress=lambda *_: stop.set()), "tabs_cancelled")
            check(stop.is_set() and send("state") == (1, 0), "selection after stop")
    run.finish(False)
    check(not re.search("playback|general|recording|advanced|monitor|mute|stereo", json.dumps(run.events), re.I),
          "header or control in log")
    return dict(selected=2, restored=1, checked=["button", "checkbox", "compare checkbox", "compare radio"],
                refused=["no approval", "partial", "duplicate", "blank", "protected", "rename", "stale undo",
                         "cancel", "wrong page", "limit", "duplicate control", "two pages", "unchanged page",
                         "interrupted comparison"],
                model_calls=0)


def restore(work, send, active, selections):
    check(work.can_undo, "missing restore")
    undo = work.preview("undo")
    check(work.pending is undo and send("state") == (active, selections), "unreviewed restore")
    check(work.confirm(undo, input_boundary()) == 1 and send("state") == (1, selections + 1),
          "undo did not return to initial tab")


def replay(work, send, *, repeat_intent=False):
    active, prior = send("state")
    check(active == 1 and work.can_replay and work.tab_replay == ZOOM.lower(), "wrong replay label")
    review = work.preview("replay")
    check(review.detail == work.tab_replay and work.pending is None and send("state") == (1, prior),
          "replay changed the tab during preview")
    send("reorder")
    check(send("state") == (1, prior), "unexpected tab change while reordering")
    check(explore(work, work.tab_replay).outcome == "opened" and send("state") == (2, prior + 1),
          "replay did not follow the control to its new position")
    if repeat_intent:
        restore(work, send, 2, prior + 1)
        prior += 2
        reply = explore(work, BIGGER, ai=True)
        check(not reply.inferred and reply.outcome == "opened" and send("state") == (2, prior + 1),
              "direct intent should follow the control after reorder even with AI enabled")
    check(explore(work, ZOOM).outcome == "present" and send("state") == (2, prior + 1),
          "changed tabs for an already active target")


MATCH_MUTE = "Open the tab where Mute is checked"


def state_routes(work, send):
    with patch.dict(work.session.config["safety"], max_batch=3):
        check(explore(work, MATCH_MUTE).outcome == "limit" and send("state") == (1, 0),
              "search started without return budget")
    check(explore(work, MATCH_MUTE).outcome == "missing" and send("state") == (1, 4)
          and not work.can_undo and not work.tab_replay, "wrong state accepted or return failed")
    send("secondmute")
    reply = explore(work, MATCH_MUTE)
    check(reply.outcome == "opened" and "Mute is checked" in reply.detail and send("state") == (3, 6),
          "did not skip unchecked control")
    replay = work.tab_replay
    restore(work, send, 3, 6)
    send("mixed")
    check(explore(work, replay).outcome == "opened" and send("state") == (3, 9), "mixed treated as checked")
    restore(work, send, 3, 9)
    send("checked")
    check(explore(work, replay).outcome == "opened" and send("state") == (2, 11), "reused stale destination")
    check(explore(work, replay).outcome == "present" and send("state") == (2, 11), "moved from current match")
    check(explore(work, "Open the tab where the Landscape radio button is not selected").outcome == "opened"
          and send("state") == (3, 13), "radio search failed")
    send("secondmute")
    check(explore(work, MATCH_MUTE).outcome == "ambiguous" and send("state") == (3, 13),
          "duplicate controls accepted")


def compare_routes(work, send):
    question = "Compare the Mute checkbox on the Playback and Recording tabs"
    with patch.dict(work.session.config["safety"], max_batch=2):
        check(explore(work, question).outcome == "limit" and send("state") == (1, 0), "return not reserved")
    check(explore(work, question.replace("Playback and Recording", "Recording and Playback")).outcome == "missing"
          and send("state") == (1, 2), "failed to return after missing first control")
    send("secondmute")
    reply = explore(work, question)
    check(reply.outcome == "compared" and "Playback: unchecked" in reply.detail and "Recording: checked" in reply.detail
          and not work.can_undo and send("state") == (1, 5), "incorrect comparison")
    send("mixed")
    check("Playback: partly checked" in explore(work, work.tab_replay).detail and send("state") == (1, 8),
          "cached answer")
    check(explore(work, "Open the Recording tab").outcome == "opened", "second page")
    with patch.dict(work.session.config["safety"], max_batch=2):
        reply = explore(work, question)
        check("Playback: partly checked" in reply.detail and "Recording: checked" in reply.detail
              and send("state") == (3, 11), "second page origin")
    send("duplicate")
    check(explore(work, question).outcome == "ambiguous" and send("state") == (3, 11), "duplicate heading")


def scoped_routes(work, send):
    send("secondmute")
    inquiry = "Is Mute checked on the Recording tab?"
    with patch.dict(work.session.config["safety"], max_batch=1):
        check(explore(work, inquiry).outcome == "limit" and send("state") == (1, 0), "no return reserved")
    with patch.dict(work.session.config["safety"], max_batch=2):
        answer = explore(work, inquiry)
        check("Yes, it's checked." in answer.detail and send("state") == (3, 1), "wrong Mute")
        check(explore(work, work.tab_replay).outcome == "present" and send("state") == (3, 1), "replay moved")
        answer = explore(work, inquiry.replace("Recording", "Playback"))
        check("No, it's unchecked." in answer.detail and send("state") == (2, 2), "ignored new tab scope")
        for text, outcome, moves in (("Find the Monitor button on the Advanced tab", "missing", 4),
                                     ("Find the Channels button on the Advanced tab", "ambiguous", 6),
                                     ("Find the Monitor button on the Video tab", "missing", 6)):
            check(explore(work, text).outcome == outcome and send("state") == (2, moves), "wrong rollback")
        check(explore(work, "Where is the Zoom in button on the Advanced tab?").outcome == "opened" and
              send("state") == (4, 7), "indirect selection")
        send("duplicate")
        check(explore(work, inquiry.replace("Recording", "Playback")).outcome == "ambiguous" and
              send("state") == (4, 7), "duplicate heading selected")


def routes(work, send):
    # Selection counts come from WPF's SelectionChanged event, never the UIA observer.
    with patch.dict(work.session.config["safety"], max_batch=3):
        check(explore(work, MONITOR).outcome == "limit" and send("state") == (1, 0), "partial exploration")
    check(explore(work, "Open the tab with the Private button").outcome == "abstain" and
          send("state") == (1, 0), "private request")
    for name, outcome in (("Channels", "ambiguous"), ("Missing", "missing"), ("Balance", "missing"),
                          ("Width", "missing"), ("Dormant", "missing")):
        _, prior = send("state")
        reply = explore(work, "Open the tab with the " + name + " button")
        active, selections = send("state")
        check(reply.outcome == outcome and active == 1 and selections - prior == 4,
              "failed to restore after " + name + " " + reply.outcome)
    for text, target, answer in (
            ("Find out if the Mute checkbox is checked", 2, "No, it's unchecked."),
            ("Find out whether the Landscape radio button is not selected", 3, "Yes, it's not selected.")):
        _, prior = send("state")
        reply = explore(work, text)
        check(reply.outcome == "opened" and answer in reply.detail and
              send("state") == (target, prior + target - 1), "wrong indicator or tab")
        changes = (("checked", "Yes, it's checked."), ("mixed", "Partly checked.")) if target == 2 else ((None, answer),)
        for change, expected in changes:
            if change:
                send(change)
            again = explore(work, work.tab_replay)
            check(again.outcome == "present" and expected in again.detail and
                  send("state") == (target, prior + target - 1), "repeat inquiry moved tabs or reused state")
        check(explore(work, "Open the General tab").outcome == "opened" and
              send("state") == (1, prior + target), "return from inquiry")
    for text, target in ((DIRECT, 2), (MONITOR, 3), ("Open the tab with the Mute checkbox", 2),
                         ("Open the tab with the Landscape radio button", 3), (ZOOM, 4), (BIGGER, 4)):
        _, prior = send("state")
        reply = explore(work, text)
        active, selections = send("state")
        expected = 1 if text == BIGGER else target - 1
        check(not reply.inferred and reply.outcome == "opened" and active == target and selections - prior == expected,
              f"expected tab {target}, got {active} after {selections - prior} selections ({reply.outcome})")
        restore(work, send, active, selections)
    replay(work, send, repeat_intent=True)


def delayed_page(work, send, mutation):
    prior = 0
    text = "Find the Monitor button on the Recording tab"
    if mutation == "hint":
        check(explore(work, MONITOR).outcome == "opened", "could not learn shortcut")
        restore(work, send, 3, 2)
        prior = 3
        text = MONITOR
    elif mutation == "delayedempty":
        text = MONITOR
    send("delayed" if mutation == "hint" else mutation)
    with patch.dict(work.session.config["safety"], max_batch=4 if mutation == "delayedempty" else 2):
        result = explore(work, text)
    if mutation == "delayedduplicate":
        check(result.outcome == "ambiguous" and send("state") == (1, 2), "late duplicate did not restore")
    else:
        moves = 2 if mutation == "delayedempty" else 1
        check(result.outcome == "opened" and send("state") == (3, prior + moves),
              f"late control {mutation} {result.outcome}")
        restore(work, send, 3, prior + moves)


def learned_route(work, send, mutation):
    check(explore(work, ZOOM).outcome == "opened" and send("state") == (4, 3), "first route")
    restore(work, send, 4, 3)
    if mutation == "forget":
        work.clear_tab_hints()
    else:
        send("renameadvanced" if mutation == "rename" else "movezoom")
    if mutation == "fallback":
        check(explore(work, ZOOM).outcome == "opened" and send("state") == (2, 6),
              "moved control did not trigger a fresh search")
        restore(work, send, 2, 6)
        return
    with patch.dict(work.session.config["safety"], max_batch=2):
        expected = 6 if mutation == "move" else 4
        check(explore(work, ZOOM).outcome == "limit" and send("state") == (1, expected),
              "invalidated route or rollback failed")
        check(explore(work, ZOOM).outcome == "limit" and send("state") == (1, expected),
              "missed route was retried")


def semantic(work, send):
    check(explore(work, MAGNIFY).outcome == "abstain" and send("state") == (1, 0), "missing AI consent")
    work.session.model_call.assert_not_called()
    reply = explore(work, MAGNIFY, ai=True)
    check(reply.inferred and reply.outcome == "opened" and send("state") == (4, 3),
          "could not resolve the intended control")
    row = work.session.router.row
    check(row["selected_model"] and row["vram_spill"] is False and row["num_ctx"] == 2048, "model residency")
    restore(work, send, 4, 3)
    with patch.dict(work.session.config["safety"], max_batch=2):
        again = explore(work, MAGNIFY, ai=True)
        check(again.outcome == "opened" and "without a model call" in again.detail and send("state") == (4, 5),
              "repeat used an unnecessary selection or inference")
        work.session.model_call.assert_called_once()
        restore(work, send, 4, 5)
    replay(work, send)
    return dict(model=row["selected_model"], vram_spill=row["vram_spill"], num_ctx=row["num_ctx"],
                opened=2, undo=2, repeat_moves=1)


def interrupted(work, send, command=ZOOM):
    stop = ApprovalStop()
    before = []

    def progress(index, total, label):
        before.append(send("state"))
        if len(before) == 2:
            stop.set()

    refuse(lambda: explore(work, command, stop=stop, progress=progress), "tabs_cancelled")
    check(before == [(1, 0), (2, 1)] and send("state") == before[1],
          "selection after interruption")


def stale(work, send, mutation):
    def progress(index, total, label):
        send(mutation)

    refuse(lambda: explore(work, DIRECT, progress=progress), "tabs_stale")
    check(send("state") == (1, 0), "selected a changed tab")


def stale_undo(work, send):
    check(explore(work, DIRECT).outcome == "opened" and send("state") == (2, 1), "undo setup")
    undo = work.preview("undo")
    check(work.pending is undo, "undo not armed")
    send("rename")
    refuse(lambda: work.confirm(undo, input_boundary()), "tabs_stale")
    check(send("state") == (2, 1) and work.pending is None and not work.can_undo, "stale undo accepted")


def exercise(*, installed=False, ai=False, desktop=None):
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab branch required")
    check(bundled_helpers() == installed, "unexpected helper source")
    config, run = load_config(Path("config.yaml")), Run()
    config["ollama"]["auto_pull"] = False
    try:
        with compiled_helper(run, "TabExploreFixture") as program, ExitStack() as stack:
            case = partial(fixture, program, config, run, private=desktop is not None)
            if desktop is not None:
                from benchmarks import chrome_lab as lab
                lab.isolated(lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId()), desktop)
                # The production binary must reject the simulated foreground
                # even when Python trusts it. Test this before using the adapter.
                with case() as (work, send):
                    refuse(lambda: explore(work, DIRECT), "tabs_cancelled")
                    check(send("state") == (1, 0), "selection on inactive desktop")
                stack.enter_context(private_bridge(desktop, run))
            if ai:
                with case(ai=True) as (work, send):
                    report = semantic(work, send)
            else:
                # Same four tabs, three moves and first active request as the 0.102.0 AI trial.
                with case() as (work, send):
                    reply = explore(work, BIGGER, ai=True)
                    check(not reply.inferred and reply.outcome == "opened" and send("state") == (4, 3),
                          "cold navigation")
                    first, = [row["tab_ms"] for row in run.events if row["event"] == "tabs"]
                    restore(work, send, 4, 3)
                with case() as (work, send):
                    routes(work, send)
                with case() as (work, send):
                    # WPF has no owner-drawn native tab handle. Even an OCR
                    # request must use UIA exclusively when all names exist.
                    result = work.explore_tabs(DIRECT + " using Windows OCR", boundary=input_boundary(),
                                               stop=ApprovalStop(), ocr_approved=True)
                    check(result.outcome == "opened" and send("state") == (2, 1)
                          and not work.can_replay, "accessible headers bypassed")
                    restore(work, send, 2, 1)
                with case() as (work, send):
                    scoped_routes(work, send)
                with case() as (work, send):
                    compare_routes(work, send)
                with case() as (work, send):
                    state_routes(work, send)
                with case() as (work, send):
                    send("secondmute")
                    interrupted(work, send, MATCH_MUTE)
                    check(not work.tab_replay and not work.can_undo, "partial state search retained")
                for mutation in ("delayed", "delayedempty", "delayedduplicate", "hint"):
                    with case() as (work, send):
                        delayed_page(work, send, mutation)
                for mutation in ("forget", "rename", "move", "fallback"):
                    with case() as (work, send):
                        learned_route(work, send, mutation)
                with case() as (work, send):
                    interrupted(work, send)
                with case() as (work, send):
                    send("secondmute")
                    interrupted(work, send, "Compare Mute checkbox on Playback and Recording tabs")
                    check(not work.tab_replay and not work.can_undo, "partial comparison retained")
                for mutation in ("rename", "replace"):
                    with case() as (work, send):
                        stale(work, send, mutation)
                with case() as (work, send):
                    stale_undo(work, send)
                report = dict(state_searches=8, comparisons=3, delayed_checks=4, shortcut_checks=4, scoped=True, opened=12, inquiries=5, undo=8, restored=5, stop=True, stale=2, stale_undo=True, first_ms=first)
        check(run.events and not any(term in str(run.events).lower() for term in (
            "general", "playback", "recording", "advanced", "monitor", "mute", "channels", "zoom in",
            "private", "balance", "width", "synthetic entry", "dormant", "landscape", "things bigger",
            "active illustration")),
              "fixture data in run events")
        result = dict(installed=installed, replay=True, already_open=True, control_actions=0,
                      model_calls=int(ai), **report)
        if desktop is not None:
            return dict(result, production_refused_inactive=True, simulated_focus=True)
        print(json.dumps(result), flush=True)
    finally:
        run.finish(False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", action="store_true")
    parser.add_argument("--ai", action="store_true", help="Run the local AI navigation and exact replay trial only.")
    args = parser.parse_args()
    if not args.installed:
        exercise(ai=args.ai)
        return
    from benchmarks.installed_menu_lab import install
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab branch required")
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as folder:
        app, _ = install(Path(folder)/"private", "0.227.0")
        command = ("import sys, pathlib; sys.path[:0]=[sys.argv[1], str(pathlib.Path.cwd())]; "
                   "import skyfall; assert pathlib.Path(skyfall.__file__).resolve().parent == "
                   "pathlib.Path(sys.argv[1]) / 'skyfall'; "
                   f"from benchmarks.tab_explore_lab import exercise; exercise(installed=True, ai={args.ai!r})")
        trial = subprocess.run([app/"runtime/python.exe", "-I", "-B", "-S", "-c", command, app],
                               check=True, stdout=subprocess.PIPE, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
        report = json.loads(trial.stdout)
        check(report["installed"] and report["model_calls"] == int(args.ai), "installed report")
        print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
