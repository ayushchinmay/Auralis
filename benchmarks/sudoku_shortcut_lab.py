"""Drive the real Quick bar on two script-free sheets in one private browser process."""
from contextlib import closing, nullcontext
import os
from pathlib import Path
import subprocess
from time import monotonic, sleep
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from benchmarks.sudoku_lab import PRACTICE, SECOND, SOLUTION, observe
from benchmarks.voice_here_lab import CASES, browser_pair, private_run
from benchmarks.voice_lab import chunks, synthesize
from benchmarks.voice_shortcut_lab import Shortcut
from skyfall import interruption, launch, named_window, panel as ui, quick_voice, voice, voice_popup
from skyfall.config import load_config
from skyfall.session import Session
from skyfall.windows import compiled_helper


def exercise(name, home, job, task):
    app = task.rsplit("-", 1)[-1]
    desk, run = private_run(name, home, app)
    audio = None
    if task.startswith("sudoku-voice-"):
        with compiled_helper(run, "SpeechSample") as sample:
            audio = synthesize(sample, "solve sudoku here", "Zira")
    with browser_pair(desk, name, home, job, app, boards=(PRACTICE, SECOND)) as pair:
        first, sibling, original, windows, _ = pair
        return _turns(desk, name, app, run, first, sibling, original, windows, audio)


def _turns(desk, name, app, run, first, sibling, original, windows, audio):
    config = load_config(Path("config.yaml"))
    config["ollama"].update(auto_pull=False, panel_inventory=False, prepare_on_enable=False,
                            prepare_after_idle=False, prepare_on_voice=False)
    config["overlay"]["task_badge"] = False
    config["voice"]["vosk"] = False
    desktop, key = named_window.Desktop(), Shortcut()
    tick, foreground = 70, first
    activations, errors = [], []
    draft = "Keep this draft"

    def read(hwnd):
        check(windows() == original, "browser pair changed")
        try:
            return observe(hwnd)
        except subprocess.CalledProcessError as exc:
            which = "original" if hwnd == first else "sibling"
            raise RuntimeError(f"{which} UIA read failed after {len(outcomes())} actions") from exc

    def boards(expected):
        # UIA readback runs outside the app, independent of its receipt and solver.
        check(read(first) == expected, "unexpected original board")
        check(read(sibling) == SECOND, "changed sibling board")

    def activate(hwnd):
        nonlocal foreground
        activations.append(hwnd)
        check(hwnd == first and windows() == original, "wrong browser handoff")
        foreground = hwnd
        return True

    def prompt_focus(hwnd):
        nonlocal foreground
        lab.isolated(desk, name)
        popup = panel.shortcut_popup
        check(popup.visible() and hwnd == popup.hwnd() and hwnd in dict(lab.windows(desk, os.getpid())),
              "unknown Quick bar")
        popup.win.focus_force()
        foreground = hwnd
        return True

    def pump(until=lambda: True):
        deadline = monotonic() + 35
        while True:
            lab.isolated(desk, name)
            root.update()
            check(not errors, "Tk callback " + str(errors))
            if until():
                return
            check(monotonic() < deadline, "timeout " + panel.summary.cget("text"))
            sleep(.01)

    def outcomes():
        return [event["status"] for event in run.events if event["event"] == "sudoku"]

    def synthetic(device, hwnd, stop, update, badge=None):
        lab.isolated(desk, name)
        check(audio and hwnd == foreground and hwnd in dict(lab.windows(desk, os.getpid())) and not stop.is_set(),
              "invalid speech grant")
        update("listening")
        return nullcontext(chunks(audio, False))

    def prompt():
        nonlocal foreground, tick
        root.iconify()
        pump()
        check(windows() == original and not panel.work.pid and key.active, "shortcut scope")
        foreground = key.posted = first
        tick += 1
        pump(lambda: key.posted is None and panel.shortcut_release is None)
        popup, target = panel.shortcut_popup, panel.shortcut_target
        check(popup and foreground == popup.hwnd(), "prompt focus")
        check(target and (target.app, target.pid, target.handle) == (app, original[first][0], first),
              "wrong browser lease")
        return popup

    def spoken():
        nonlocal tick, draft
        panel.offer_voice()
        panel.shortcut_toggle.invoke()
        check(panel.shortcut_kind == "voice" and not panel.auto_sudoku.get() and not panel.allow_start.get(),
              "voice permissions")
        for cancel in (True, False):
            panel.text.set("")
            check(not panel.work.sudoku_target and not panel.work.sudoku_receipt, "stale board")
            popup = prompt()
            pump(lambda: not panel.busy or popup._stage == "review" and popup._open.winfo_viewable())
            check(panel.busy and foreground == popup.hwnd() and panel.text.get() == "Solve Sudoku here",
                  "speech review " + panel.summary.cget("text"))
            check(popup._title.cget("text") == f"Solve Sudoku in {CASES[app][0]}?"
                  and "The site may see edits" in popup._detail.cget("text")
                  and popup._open.cget("text") == "Fill", "missing approval details")
            check(not activations and not outcomes() and not panel.work.sudoku_receipt, "premature voice action")
            boards(PRACTICE)
            tick += 1
            if cancel:
                popup.win.event_generate("<KeyPress-Escape>")
            else:
                popup._open.invoke()
            pump(lambda: not panel.busy)
            check(not panel.shortcut_popup and not panel.shortcut_target and not panel.work.pid,
                  "stale voice prompt")
            if cancel:
                check(not activations and not outcomes(), "voice Escape dispatched")
                boards(PRACTICE)
        check(activations == [first] and outcomes() == ["solved"] and panel.work.sudoku_receipt,
              "approved voice solve " + str(outcomes()) + " " + panel.summary.cget("text"))
        boards(SOLUTION)
        # Change shortcut modes in the UI. Undo must still need a deliberate click.
        root.deiconify()
        pump()
        panel.offer_voice()
        panel.shortcut_toggle.invoke()
        check(not key.active, "voice shortcut stayed active")
        draft = panel.text.get()
        panel.tool_toggle.invoke()
        turn("Undo Sudoku", click=True)

    def turn(query, *, click=False, escape=False):
        nonlocal tick
        before = list(activations), outcomes()
        popup = prompt()
        check(root.focus_get() == popup.entry, "entry focus")
        popup.entry.insert(0, query)
        tick += 1
        pump()
        row = popup.rows[0]
        check(row.winfo_viewable() and row.cget("text").startswith(query), "missing row " + query)

        def pending():
            pump()
            check(panel.shortcut_popup is popup and popup.visible() and popup.entry.get() == query
                  and popup._stage == "ready" and before == (activations, outcomes()),
                  "early dispatch " + query)

        popup.entry.event_generate("<KeyPress-Return>")
        pending()
        tick += 1
        if escape:
            popup.entry.event_generate("<KeyPress-Escape>")
        else:
            popup.entry.event_generate("<KeyRelease-Return>")
            if click:
                pending()
                check(read(first) == (SOLUTION if query == "Undo Sudoku" else PRACTICE),
                      "Enter acted without approval")
                row.event_generate("<ButtonPress-1>", x=10, y=10)
                pending()
                tick += 1
                row.event_generate("<ButtonRelease-1>", x=10, y=10)
        pump(lambda: not panel.busy)
        check(panel.shortcut_popup is None and panel.shortcut_target is None and not panel.work.pid
              and panel.text.get() == draft, "stale popup or altered Ask draft")
        if escape:
            check(before == (activations, outcomes()), "Escape dispatched")
            boards(PRACTICE)
            return
        expected = {"Check Sudoku": "checked", "Solve Sudoku": "solved", "Undo Sudoku": "undone"}[query]
        check(activations == before[0] + [first] and outcomes() == before[1] + [expected],
              query + " " + str(outcomes()) + " " + panel.summary.cget("text"))
        check(bool(panel.work.sudoku_receipt) == (expected == "solved"), "wrong undo state")
        boards(SOLUTION if expected == "solved" else PRACTICE)

    # Shortcut delivery, the physical input clock, audio and focus transfer are simulated.
    # Real Tk events, window leases, BrowserNav and the Sudoku solver remain in use.
    desktop.activate = activate
    with (closing(Session(config, run)) as session,
          patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")) as infer,
          patch.object(named_window, "Desktop", return_value=desktop),
          patch.object(interruption, "input_reader", return_value=lambda: (tick, foreground)),
          patch.object(quick_voice, "VoiceShortcut", return_value=key),
          patch.object(quick_voice, "bring_forward", side_effect=prompt_focus),
          patch.object(quick_voice, "ready_for_voice", return_value=True),
          patch.object(voice_popup, "_work_area", return_value=(0, 0, 1920, 1040)),
          patch.object(launch, "start", side_effect=AssertionError("unexpected launch")) as start,
          patch.object(launch, "_spawn", side_effect=AssertionError("unexpected spawn")) as spawn,
          patch.object(voice, "microphone", side_effect=synthetic) as device,
          patch.object(ui, "listen", wraps=ui.listen) as listen):
        root = tk.Tk()
        root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)
        panel = ui.Panel(root, session, start_in_ask=True)
        try:
            pump()
            boards(PRACTICE)
            if audio:
                spoken()
                check(device.call_count == listen.call_count == 2, "unexpected speech count")
                verified = dict(synthetic_speech=True, microphone=False, reviewed=True, approved_solve=True)
            else:
                panel.text.set(draft)
                panel.tool_toggle.invoke()
                check(panel.shortcut_kind == "type" and not panel.auto_sudoku.get()
                      and not panel.allow_start.get() and not panel.auto_open.get(), "unexpected grant")
                turn("Check Sudoku")
                turn("Solve Sudoku", click=True)
                turn("Undo Sudoku", click=True)
                root.deiconify()
                pump()
                check(panel.sudoku_toggle.winfo_viewable(), "missing Sudoku opt-in")
                panel.sudoku_toggle.invoke()
                check(panel.auto_sudoku.get(), "Sudoku opt-in failed")
                turn("Solve Sudoku", escape=True)
                turn("Solve Sudoku")
                turn("Undo Sudoku", click=True)
                device.assert_not_called()
                listen.assert_not_called()
                verified = dict(checked_without_edits=True, enter_requires_opt_in=True, click_solved=True,
                                enter_solved=True, draft_preserved=True)
            for blocked in (infer, start, spawn):
                blocked.assert_not_called()
            check(not session.router and all(grid not in str(run.events) for grid in (PRACTICE, SECOND, SOLUTION)),
                  "unexpected inference or board in audit log")
        finally:
            panel.close()
        check(not key.active, "shortcut survived close")
    run.finish(False)
    return dict(app=app, same_process=True, sibling_unchanged=True, escape=True,
                undo_click_only=True, restored=True, model_calls=0, **verified)
