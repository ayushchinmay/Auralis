"""Shortcut turns on an inactive desktop with a blank VS Code profile."""
from contextlib import closing, nullcontext
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, perf_counter, sleep
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab, code_menu_lab
from benchmarks.edge_page_lab import owned
from benchmarks.editor_navigation_lab import check_code
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from benchmarks.voice_shortcut_lab import Shortcut
from skyfall import goal_views, interruption, named_window, quick_voice, tool_choices, voice, voice_popup
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.windows import compiled_helper


WORDS = "open source control then open problems here"
EXPECTED = ["scm", "problems"]
QUERY = "Show me which files I changed then show me the files that have errors"
LABEL = "Source Control → Problems"


def exercise(name, home, job, task, *, typed=False):
    lab.isolated(lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId()), name)
    ai = typed and task in ("code-ai", "code-ai-auto", "code-ai-ready")
    auto = ai and task == "code-ai-auto"
    ready = ai and task == "code-ai-ready"
    check((task == "code" or ai) and branch().startswith("lab/") and job and home.name == name and home.resolve() == home
          and home.parent.parent == Path("artifacts/runs").resolve() and not any(home.iterdir()), "blank lab required")
    if ai:
        groups = goal_views.groups(QUERY, picked="code")
        check(not tool_choices.choices("code", QUERY) and len(groups) == 1 and len(groups[0]) == 2 and
              all(not p.exact and key in dict(p.choices) and len(p.choices) > 1
                  for p, key in zip(groups[0], EXPECTED)), "need two descriptive choices")
    # Synthesize before starting the isolated editor with a restricted PATH.
    audio = None
    if not typed:
        with TemporaryDirectory(dir=home) as tmp, compiled_helper(Run(Path(tmp)), "SpeechSample") as sample:
            audio = synthesize(sample, "show me my uncommitted changes then show me compiler warnings here", "Zira")

    def turn(desk, marker, pid, hwnd):
        exe = Path(os.environ["LOCALAPPDATA"])/"Programs/Microsoft VS Code/Code.exe"

        def verify_fixture():
            lab.isolated(desk, marker)
            check(owned(desk, job, exe) == [(hwnd, pid, marker)], "marked editor changed")

        verify_fixture()
        run = Run(home)
        proposal_ms, reuse_ms, prep_ms = _shortcut(run, audio, desk, name, pid, hwnd, verify_fixture,
                                                   ai=ai, auto=auto, ready=ready)
        _observe(verify_fixture, pid, hwnd)
        run.finish(False)
        result = dict(verified=EXPECTED, same_window=True, speech=not typed, keyboard=typed,
                      microphone=False, inference=ai)
        if ai:
            selected = [e for e in run.events if e["event"] == "probe" and e.get("selected_model")]
            check(len(selected) == 1 + int(ready) and all(e["role"] == "reflex_router" and
                  e["vram_spill"] is False for e in selected), "unexpected router admission")
            row = selected[-1]
            result.update(model=row["selected_model"], inferences=1, reviewed=not auto, draft_preserved=True,
                          probe_ms=row["probe_ms"], load_ms=row["load_ms"], vram_spill=row["vram_spill"])
            if auto:
                result.update(automatic=True, enter_presses=1)
            else:
                result.update(proposal_ms=proposal_ms, reuse_display_ms=reuse_ms, reused_after_unload=True,
                              recombined=["scm", "output"], restored_after_change=True)
                if ready:
                    result.update(after_idle=True, background_preparation_ms=prep_ms)
        return result

    return code_menu_lab.measure(name, home, "nested", exercise=turn)


def _observe(verify_fixture, pid, hwnd, expected=EXPECTED):
    # Opening the bottom panel must leave Source Control selected in the same editor.
    for key in expected:
        verify_fixture()
        check_code(hwnd, pid, key)
    verify_fixture()


def _shortcut(run, audio, desk, name, pid, hwnd, verify_fixture, *, ai, auto, ready):
    config = load_config(Path("config.yaml"))
    config["ollama"].update(auto_pull=False, panel_inventory=False, prepare_on_enable=ready,
                            prepare_after_idle=ready, prepare_on_voice=False)
    config["overlay"]["task_badge"] = False
    if ai:
        check(config["ollama"]["url"] == "http://127.0.0.1:11434" and config["hardware"]["vram_mib"] <= 6144
              and config["hardware"]["max_loaded_models"] == 1, "local one-router policy")
        for policy in config["roles"].values():
            policy["allow_pull"] = False
    desktop, key = named_window.Desktop(), Shortcut()
    tick, foreground = 70, hwnd
    listening, release = Event(), Event()
    transfers, errors, heard = [], [], []
    proposal_ms = reuse_ms = prep_ms = None
    transcribe = voice.transcribe

    def recognize(*args, **kwargs):
        draft = transcribe(*args, **kwargs)
        heard.append(bool(draft.text and draft.text.lower() == WORDS and not draft.review_only))
        return draft

    def prompt(handle):
        nonlocal foreground
        lab.isolated(desk, name)
        popup = panel.shortcut_popup
        check(popup.visible() and popup.hwnd() == handle and handle in dict(lab.windows(desk, os.getpid())),
              "unknown prompt")
        popup.win.focus_force()
        foreground = handle
        return True

    def activate(handle):
        nonlocal foreground
        verify_fixture()
        check(handle == hwnd and not transfers, "unexpected focus transfer")
        transfers.append(handle)
        foreground = handle
        return True

    def synthetic(device, handle, stop, update, badge=None):
        lab.isolated(desk, name)
        check(audio is not None, "microphone requested in typing mode")
        check(handle == foreground and handle in dict(lab.windows(desk, os.getpid())) and not stop.is_set(),
              "invalid speech grant")
        update("listening")
        listening.set()
        check(release.wait(7), "synthetic speech stalled")
        return nullcontext(chunks(audio, False))

    def wait(until):
        deadline = monotonic() + (75 if ai else 30)
        while True:
            lab.isolated(desk, name)
            root.update()
            check(not errors, "Tk callback " + str(errors))
            if until():
                return
            check(monotonic() < deadline, "timeout " + panel.summary.cget("text"))
            sleep(.01)

    def open_prompt():
        verify_fixture()
        check(key.active and foreground == hwnd and panel.voice_shortcut is key, "wrong shortcut origin")
        key.posted = hwnd
        if audio is None:
            wait(lambda: key.posted is None and panel.shortcut_release is None)
        else:
            wait(lambda: listening.is_set() or (key.posted is None and not panel.busy))
            check(listening.is_set(), "voice prompt not listening")
        popup, target = panel.shortcut_popup, panel.shortcut_target
        check(popup and foreground == popup.hwnd(), "prompt not focused")
        check(target and (target.app, target.pid, target.handle) == ("code", pid, hwnd), "wrong origin")
        if audio is None:
            check(root.focus_get() == popup.entry, "bar focus")
        return popup, target

    def enter():
        nonlocal tick
        check(root.focus_get() == popup.entry and foreground == popup.hwnd(), "lost keyboard focus")
        tick += 1
        popup.entry.event_generate("<KeyPress-Return>")
        root.update()
        check(not transfers and popup.visible() and not (auto and infer.called), "acted on key press")
        tick += 1
        popup.entry.event_generate("<KeyRelease-Return>")
        root.update()

    def actions():
        return [(e.get("editor"), e.get("action"), e["status"]) for e in run.events
                if e["event"] in ("application", "browser_navigation", "editor_navigation")]

    def proposal(previous=None, label=LABEL):
        statuses = [e["status"] for e in run.events if e["event"] == "probe"]
        check(not transfers and panel.shortcut_popup is popup and panel.shortcut_target is target
              and actions() == (previous or []),
              "acted before confirmation")
        check(panel.text.get() == "Open Output in VS Code" and root.state() == "iconic", "changed Ask draft")
        check([row.cget("text") for row in popup.rows if row.winfo_ismapped()] == [label]
              and popup._selected == 0, "wrong proposal, router statuses " + str(statuses))
        verify_fixture()
        if previous is None:
            check(popup._proposal and not popup._reused, "first request reused an unverified result")
            check_code(hwnd, pid, "scm-tab", absent=EXPECTED)
        else:
            check(popup._reused is True and session.router is None and infer.call_count == choose.call_count == 1,
                  "expected verified reuse without loading the model")

    def completed():
        wait(lambda: not panel.busy or (auto and popup._stage == "ready" and infer.called))
        check(not panel.busy, "automatic request waited for another selection")
        if audio is None:
            device.assert_not_called()
            check(not heard and panel.text.get() == "Open Output in VS Code", "changed Ask draft")
        else:
            device.assert_called_once()
            check(heard == [True], "wrong local transcript")
        check(prepare.call_count == (2 if ready else 0), "wrong preparation count")
        check(infer.call_count == choose.call_count == int(ai), "unexpected inference count")
        check(transfers == [hwnd] and foreground == hwnd and root.state() == "iconic", "wrong handoff")
        check(not panel.shortcut_popup and not panel.shortcut_target and not panel.work.pid
              and not panel.work.pending and not panel.work.ticket and (ai or not session.router), "stale session")

    desktop.activate = activate
    with (closing(Session(config, run)) as session,
          patch.object(session, "model_call", wraps=session.model_call,
                       side_effect=None if ai else AssertionError("unexpected inference")) as infer,
          patch.object(goal_views, "_choose", wraps=goal_views._choose) as choose,
          patch.object(session, "prepare_model", wraps=session.prepare_model,
                       side_effect=None if ready else AssertionError("unexpected prewarm")) as prepare,
          patch.object(named_window, "Desktop", return_value=desktop),
          patch.object(interruption, "input_reader", return_value=lambda: (tick, foreground)),
          patch.object(quick_voice, "VoiceShortcut", return_value=key),
          patch.object(quick_voice, "bring_forward", side_effect=prompt),
          patch.object(quick_voice, "ready_for_voice", return_value=True),
          patch.object(voice_popup, "_work_area", return_value=(0, 0, 1920, 1040)),
          patch.object(voice, "transcribe", side_effect=recognize),
          patch.object(voice, "await_wake", side_effect=AssertionError("unexpected wake listener")),
          patch.object(voice, "microphone", side_effect=synthetic) as device):
        root = tk.Tk()
        root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)
        panel = Panel(root, session, start_in_ask=True)
        try:
            root.update()
            if audio is None:
                panel.text.set("Open Output in VS Code")
                if ready:
                    panel.checkbox.invoke()
                    wait(lambda: session.router is not None and not session.models.busy)
                    check(panel.ai.get() and prepare.call_count == 1, "missing initial load")
                    # Advance only the idle deadline. Let the real panel evict
                    # and release the previous router before any new request.
                    session.release_at = monotonic() - 1
                    wait(lambda: panel.resume_on_insert and panel.release_job is None
                         and not session.router and not session.models.busy)
                elif ai:
                    panel.ai.set(True)
                if auto:
                    panel.auto_toggle.invoke()
                panel.tool_toggle.invoke()
                check(panel.shortcut_kind == "type" and panel.auto_open.get() is auto, "keyboard permission")
            else:
                panel.auto_toggle.invoke()
                panel.offer_voice()
                panel.shortcut_toggle.invoke()
                check(panel.auto_open.get(), "auto-open permission")
            check(key.active and not panel.allow_start.get(), "shortcut permission")
            root.iconify()
            root.update()
            popup, target = open_prompt()
            if audio is None:
                if ready:
                    prefix = QUERY.split(" then ")[0]
                    start = perf_counter()
                    popup.entry.insert(0, prefix)
                    wait(lambda: prepare.call_count == 2 and session.router is not None and not session.models.busy)
                    prep_ms = round(1000 * (perf_counter() - start), 1)
                    check(not choose.called and not infer.called and not transfers, "premature request")
                    prepare.assert_called_with(allow_wait=True)
                    popup.entry.insert("end", QUERY[len(prefix):])
                else:
                    popup.entry.insert(0, QUERY if ai else "git then errors")
                root.update()
                row = popup.rows[0]
                if ai:
                    label = "Find and open with local AI" if auto else "Find with local AI"
                    check(row.winfo_ismapped() and row.cget("text") == label and not infer.called
                          and not transfers and not actions() and bool(session.router) == ready, "unexpected AI request")
                    if auto:
                        check_code(hwnd, pid, "scm-tab", absent=EXPECTED)
                        enter()  # A single press and release must complete both steps.
                    else:
                        start = perf_counter()
                        enter()
                        wait(lambda: not panel.busy or (popup._stage == "ready" and infer.called))
                        proposal_ms = round(1000 * (perf_counter() - start), 1)
                        check(infer.call_count == 1, "no single planning call")
                        proposal()
                        enter()
                else:
                    check(row.winfo_ismapped() and row.cget("text") == LABEL, "wrong preview")
                    check_code(hwnd, pid, "scm-tab", absent=EXPECTED)
                    row.event_generate("<ButtonPress-1>", x=10, y=10)
                    root.update()
                    check(not transfers and popup.visible(), "acted before release")
                    row.event_generate("<ButtonRelease-1>", x=10, y=10)
            else:
                release.set()
            completed()
            first = actions()
            check(first == [("code", key, "opened") for key in EXPECTED],
                  str(first) + " " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
            if ai:
                check(len(choose.call_args.args[1]) == 2, "expected a single two-clause model request")
            if ai and not auto:
                _observe(verify_fixture, pid, hwnd)
                if ready:
                    session.release_at = monotonic() - 1
                    wait(lambda: panel.resume_on_insert and panel.release_job is None
                         and not session.router and not session.models.busy)
                else:
                    session.release_model()
                check(session.router is None and panel.ai.get(), "release changed AI permission")
                infer.side_effect = choose.side_effect = AssertionError("repeat inference")
                transfers.clear()
                tick += 1
                previous_popup, previous_target = popup, target
                popup, target = open_prompt()
                check(popup is not previous_popup and target is not previous_target, "reused old approval")
                tick += 1
                start = perf_counter()
                popup.entry.insert(0, QUERY)
                root.update()
                reuse_ms = round(1000 * (perf_counter() - start), 1)
                proposal(first)
                enter()
                completed()
                repeat = actions()[len(first):]
                check([(app, action) for app, action, _ in repeat] == [("code", key) for key in EXPECTED]
                      and all(status in ("present", "opened") for _, _, status in repeat)
                      and session.router is None, "unverified repeat " + str(repeat))
                _observe(verify_fixture, pid, hwnd)
                # Only the first meaning is common. A different ending must
                # neither reopen Problems nor require another model load.
                transfers.clear()
                tick += 1
                popup, target = open_prompt()
                tick += 1
                for char in QUERY.split(" then ")[0] + " then output":
                    tick += 1
                    popup.entry.insert("end", char)
                    root.update()
                    check(not session.models.busy and prepare.call_count == (2 if ready else 0),
                          "typing a reusable phrase started a synthetic reload")
                proposal(first + repeat, "Source Control → Output")
                enter()
                completed()
                revised = actions()[len(first)+len(repeat):]
                check([(a, k) for a, k, _ in revised] == [("code", "scm"), ("code", "output")]
                      and all(status in ("present", "opened") for _, _, status in revised)
                      and session.router is None, "wrong recombination " + str(revised))
                _observe(verify_fixture, pid, hwnd, ("scm", "output"))
                # The intervening request must not erase the meaning of the
                # earlier Problems question. Verify the actual panel change.
                transfers.clear()
                tick += 1
                popup, target = open_prompt()
                tick += 1
                popup.entry.insert(0, QUERY.split(" then ")[1])
                root.update()
                previous = first + repeat + revised
                proposal(previous, "Problems")
                enter()
                completed()
                check(actions()[len(previous):] == [("code", "problems", "opened")]
                      and session.router is None, "earlier question was lost")
        finally:
            release.set()
            panel.close()
    check(session.router is None, "router retained on close")
    return proposal_ms, reuse_ms, prep_ms
