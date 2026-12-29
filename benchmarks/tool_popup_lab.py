"""Real Tk tool selection and browser menus on a non-input Windows desktop."""
from contextlib import closing
import os
from pathlib import Path
from time import monotonic, sleep
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from benchmarks.voice_here_lab import CASES, browser_pair, private_run
from benchmarks.voice_shortcut_lab import Shortcut
from skyfall import interruption, launch, named_window, panel as ui, quick_voice, tool_choices, voice, voice_popup
from skyfall.config import load_config
from skyfall.session import Session


def exercise(name, home, job, task):
    desk, run = private_run(name, home, task)
    with browser_pair(desk, name, home, job, task) as pair:
        return _turns(desk, name, task, run, *pair)


def _turns(desk, name, task, run, first, sibling, original, windows, close):
    _, query, expected = CASES[task]
    config = load_config(Path("config.yaml"))
    config["ollama"].update(auto_pull=False, panel_inventory=False, prepare_on_enable=False, prepare_after_idle=False)
    config["overlay"]["task_badge"] = False
    desktop = named_window.Desktop()
    key = Shortcut()
    tick, foreground = 70, first
    activations, errors = [], []

    def activate(hwnd):
        nonlocal foreground
        activations.append(hwnd)
        check(hwnd == first and windows().get(first) == original[first], "unexpected focus transfer")
        foreground = hwnd
        return True

    def prompt_focus(hwnd):
        nonlocal foreground
        lab.isolated(desk, name)
        popup = panel.shortcut_popup
        check(popup.visible() and popup.hwnd() == hwnd and hwnd in dict(lab.windows(desk, os.getpid())),
              "unknown prompt")
        popup.win.focus_force()
        foreground = hwnd
        return True

    def pump(until=lambda: True):
        deadline = monotonic() + 20
        while True:
            lab.isolated(desk, name)
            root.update()
            check(not errors, "Tk callback " + str(errors))
            if until():
                return
            check(monotonic() < deadline, mode + " timeout " + panel.summary.cget("text"))
            sleep(.01)

    def actions():
        return [(e.get("action"), e["status"]) for e in run.events
                if e["event"] in ("application", "browser_navigation", "editor_navigation")]

    # The shortcut, input clock and foreground events are simulated. The Tk
    # focus, key press/release bindings, process leases and UIA routes are real.
    desktop.activate = activate
    with (closing(Session(config, run)) as session,
          patch.object(named_window, "Desktop", return_value=desktop),
          patch.object(interruption, "input_reader", return_value=lambda: (tick, foreground)),
          patch.object(quick_voice, "VoiceShortcut", return_value=key),
          patch.object(quick_voice, "bring_forward", side_effect=prompt_focus),
          patch.object(quick_voice, "ready_for_voice", return_value=True),
          patch.object(voice_popup, "_work_area", return_value=(0, 0, 1920, 1040)),
          patch.object(launch, "start", side_effect=AssertionError("unexpected launch")) as start,
          patch.object(launch, "_spawn", side_effect=AssertionError("unexpected spawn")) as spawn,
          patch.object(voice, "microphone", side_effect=AssertionError("microphone")) as device,
          patch.object(ui, "listen", side_effect=AssertionError("speech")) as listen):
        root = tk.Tk()
        root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)
        panel = ui.Panel(root, session, start_in_ask=True)
        try:
            pump()
            panel.tool_toggle.invoke()
            check(key.active and panel.shortcut_kind == "type" and not panel.auto_open.get()
                  and not panel.allow_start.get(), "typed permission")
            previous = None
            for mode, source in (("cancel", first), ("enter", first), ("stale", first), ("last", sibling)):
                if mode == "last":
                    panel.launch_toggle.invoke()
                    check(panel.allow_start.get(), "start apps unavailable")
                root.iconify()
                pump()
                foreground = source
                tick += 1
                check(source in windows() and not panel.work.pid, "missing original")
                key.posted = source
                pump(lambda: key.posted is None and panel.shortcut_release is None)
                popup, target = panel.shortcut_popup, panel.shortcut_target
                check(popup is not None and foreground == popup.hwnd() and root.state() == "iconic"
                      and root.focus_get() == popup.entry, "entry focus")
                check(target is not None and target.app == task and target.handle == source
                      and target.pid == original[source][0], "wrong window lease")
                popup.entry.insert(0, query)
                tick += 1
                pump()
                if previous is not None:
                    # A late result from a closed prompt must not act on a new one.
                    panel.choose_tool(previous, tool_choices.resolve(task, query))
                    pump()
                    check(panel.shortcut_popup is popup and panel.shortcut_target is target,
                          "stale choice reused the current prompt")
                previous = popup
                before = list(activations), actions()
                popup.entry.event_generate("<KeyPress-Return>")
                pump()
                check(before == (activations, actions()) and popup.visible(), "ran on key down")
                if mode == "cancel":
                    popup.entry.event_generate("<KeyPress-Escape>")
                else:
                    if mode in ("stale", "last"):
                        close(source)
                        pump(lambda: source not in windows())
                        check(foreground == popup.hwnd(), "focus change during window close")
                    tick += 1
                    popup.entry.event_generate("<KeyRelease-Return>")
                pump(lambda: not panel.busy)
                start.assert_not_called()
                spawn.assert_not_called()
                device.assert_not_called()
                listen.assert_not_called()
                check(not panel.shortcut_popup and not panel.shortcut_target and not panel.work.pid
                      and not session.router, "stale session")
                now = windows()
                if mode == "cancel":
                    check(not activations and not actions() and now == original, "Escape changed the windows")
                    continue
                check(activations == [first] and actions() == [(query, "opened")],
                      mode + str(actions()) + " " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
                if mode == "last":
                    check(not now, "replacement browser launched")
                elif mode == "stale":
                    check(now == {sibling: original[sibling]}, "stale request touched sibling")
                else:
                    check(set(now) == set(original) and now[sibling] == original[sibling]
                          and now[first][0] == original[first][0] and now[first][1].startswith(expected)
                          and root.state() == "iconic", "wrong destination")
        finally:
            panel.close()
        check(not key.active, "shortcut survived close")
    run.finish(False)
    return dict(verified=[query], same_process=True, sibling_unchanged=True, escape=True,
                enter_release=True, stale_prompt=True, stale_rejected=True, no_relaunch=True, microphone=False)
