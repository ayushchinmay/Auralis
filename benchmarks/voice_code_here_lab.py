"""One synthetic shortcut turn on an inactive desktop with a blank VS Code profile."""
from contextlib import closing, nullcontext
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab, code_menu_lab
from benchmarks.edge_page_lab import owned
from benchmarks.editor_navigation_lab import check_code
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from benchmarks.voice_shortcut_lab import Shortcut
from skyfall import interruption, named_window, quick_voice, voice, voice_popup
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.windows import compiled_helper


WORDS = "open source control then open problems here"
EXPECTED = ["scm", "problems"]


def exercise(name, home, job, task, *, typed=False):
    lab.isolated(lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId()), name)
    check(task == "code" and branch().startswith("lab/") and job and home.name == name and home.resolve() == home
          and home.parent.parent == Path("artifacts/runs").resolve() and not any(home.iterdir()), "blank lab required")
    # Synthesize before starting the isolated editor with a restricted PATH.
    audio = None
    if not typed:
        with TemporaryDirectory(dir=home) as tmp, compiled_helper(Run(Path(tmp)), "SpeechSample") as sample:
            audio = synthesize(sample, WORDS, "Zira")

    def turn(desk, marker, pid, hwnd):
        exe = Path(os.environ["LOCALAPPDATA"])/"Programs/Microsoft VS Code/Code.exe"

        def verify_fixture():
            lab.isolated(desk, marker)
            check(owned(desk, job, exe) == [(hwnd, pid, marker)], "marked editor changed")

        verify_fixture()
        run = Run(home)
        _shortcut(run, audio, desk, name, pid, hwnd, verify_fixture)
        # Check each visible destination with a separate UIA observer after
        # both steps. Opening Problems must leave Source Control selected.
        for key in EXPECTED:
            verify_fixture()
            check_code(hwnd, pid, key)
        verify_fixture()
        run.finish(False)
        return dict(verified=EXPECTED, same_window=True, speech=not typed, keyboard=typed,
                    microphone=False, inference=False)

    return code_menu_lab.measure(name, home, "nested", exercise=turn)


def _shortcut(run, audio, desk, name, pid, hwnd, verify_fixture):
    config = load_config(Path("config.yaml"))
    config["ollama"].update(auto_pull=False, panel_inventory=False, prepare_on_enable=False, prepare_after_idle=False)
    config["overlay"]["task_badge"] = False
    desktop, key = named_window.Desktop(), Shortcut()
    foreground = hwnd
    listening, release = Event(), Event()
    transfers, errors, heard = [], [], []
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
        deadline = monotonic() + 30
        while True:
            lab.isolated(desk, name)
            root.update()
            check(not errors, "Tk callback " + str(errors))
            if until():
                return
            check(monotonic() < deadline, "timeout " + panel.summary.cget("text"))
            sleep(.01)

    desktop.activate = activate
    with (closing(Session(config, run)) as session,
          patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")) as infer,
          patch.object(named_window, "Desktop", return_value=desktop),
          patch.object(interruption, "input_reader", return_value=lambda: (70, foreground)),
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
                panel.tool_toggle.invoke()
                check(panel.shortcut_kind == "type" and not panel.auto_open.get(), "keyboard permission")
            else:
                panel.auto_toggle.invoke()
                panel.offer_voice()
                panel.shortcut_toggle.invoke()
                check(panel.auto_open.get(), "auto-open permission")
            check(key.active and not panel.allow_start.get(), "shortcut permission")
            root.iconify()
            root.update()
            verify_fixture()
            key.posted = hwnd
            if audio is None:
                wait(lambda: key.posted is None and panel.shortcut_release is None)
            else:
                wait(lambda: listening.is_set() or (key.posted is None and not panel.busy))
                check(listening.is_set(), "voice prompt not listening")
            check(panel.shortcut_popup and foreground == panel.shortcut_popup.hwnd(), "prompt not focused")
            target = panel.shortcut_target
            check(target and (target.app, target.pid, target.handle) == ("code", pid, hwnd), "wrong origin")
            if audio is None:
                popup = panel.shortcut_popup
                check(root.focus_get() == popup.entry, "bar focus")
                popup.entry.insert(0, "git then errors")
                root.update()
                row = popup.rows[0]
                check(row.winfo_ismapped() and row.cget("text") == "Source Control → Problems", "wrong preview")
                row.event_generate("<ButtonPress-1>", x=10, y=10)
                root.update()
                check(not transfers and popup.visible(), "acted before release")
                row.event_generate("<ButtonRelease-1>", x=10, y=10)
            else:
                release.set()
            wait(lambda: not panel.busy)
            if audio is None:
                device.assert_not_called()
                check(not heard and panel.text.get() == "Open Output in VS Code", "changed Ask draft")
            else:
                device.assert_called_once()
                check(heard == [True], "wrong local transcript")
            infer.assert_not_called()
            actions = [(e.get("editor"), e.get("action"), e["status"]) for e in run.events
                       if e["event"] in ("application", "browser_navigation", "editor_navigation")]
            check(actions == [("code", key, "opened") for key in EXPECTED],
                  str(actions) + " " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
            check(transfers == [hwnd] and foreground == hwnd and root.state() == "iconic", "wrong handoff")
            check(not panel.shortcut_popup and not panel.shortcut_target and not panel.work.pid
                  and not panel.work.pending and not panel.work.ticket and not session.router, "stale session")
        finally:
            release.set()
            panel.close()
