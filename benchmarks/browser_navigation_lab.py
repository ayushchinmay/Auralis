"""Exercise the product on a private desktop with a temporary offline browser profile."""
from contextlib import closing, nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks.browser_guide_lab import lab, trial
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.named_window_lab import foreground
from benchmarks.voice_lab import chunks, synthesize
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import DEFAULTS, guide_vocabulary, transcribe
from skyfall.windows import compiled_helper


def exercise(desk, name, pid, hwnd, app, compact, toolbar, decoy, window, *, speech_home=None):
    run = Run()
    rows = []
    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        root = tk.Tk()
        panel = Panel(root, session, start_in_ask=True)

        helper = None
        positions = set()

        class ObservePointer(subprocess.Popen):
            def __init__(self, args, *extra, **kwargs):
                nonlocal helper
                super().__init__(args, *extra, **kwargs)
                if isinstance(args, list) and args[4:5] == ["tasks"]:
                    helper = self

        def wait():
            deadline = time.monotonic()+15
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "panel timeout")
                root.update()
                if helper is not None and helper.poll() is None:
                    positions.update(lab.layers(desk, helper.pid))
                time.sleep(.006 if helper is not None else .015)
            root.update()

        try:
            check(panel.ask_mode.get() and not panel.work.pid, "start in Ask")
            wait()
            phrase = "where is the task manager in " + app.lower()
            prompt = guide_vocabulary()[phrase]
            with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                speech_only(engine)
                audio = synthesize(sample, phrase, "Zira")
                if speech_home is not None:
                    from benchmarks.vosk_lab import settings_turn
                    draft = settings_turn(root, session, speech_home, audio)
                else:
                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                                       ask=True, browser="named")
                check(draft.text == prompt and not draft.review_only, "task manager recognition")
                audio = synthesize(sample, "open privacy settings", "Zira")
                privacy = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                                     ask=True, browser="chrome.exe" if app == "Chrome" else "msedge.exe")
                check(privacy.text == "Open privacy settings", "settings recognition")
            panel.voice_draft(draft)
            check(not panel.busy and not panel.auto_open.get() and panel.open_button.winfo_manager(), "dry run")
            panel.preview()
            check(not panel.busy and not panel.work.pid and panel.auto_toggle.winfo_manager(), "auto discovery during preview")
            check(window() == [(hwnd, pid)] and len(lab.windows(desk, pid)) == 1, "unexpected action")
            panel.auto_toggle.invoke()
            boundary = (100, hwnd)
            # The private desktop cannot be foreground. Simulate only this input clock.
            with patch("skyfall.interruption.input_reader", return_value=lambda: boundary):
                tasks = [(prompt, "tasks", "Task Manager"), (prompt, "tasks", "Task Manager"),
                         ("Open extensions", "extensions", "Extensions"),
                         ("Open browser settings", "settings", "Settings"),
                         (privacy.text, "privacy", "Settings")]
                if app == "Chrome":
                    tasks.extend((("Open downloads", "downloads", "Download history"),
                                  ("Where are my bookmarks?", "bookmarks", "Bookmarks"),
                                  ("Open bookmark manager", "bookmarks", "Bookmarks")))
                for task, action, title in tasks:
                    lab.isolated(desk, name)
                    before = len(run.events)
                    if not rows:
                        with foreground(desk, name, hwnd, root.winfo_id()), patch.object(subprocess, "Popen", ObservePointer):
                            panel.voice_draft(draft)
                            wait()
                            check(helper is not None, "helper missing")
                            check(len(positions) >= 3, "pointer positions " + str(len(positions)))
                            check(not lab.layers(desk, helper.pid), "pointer left behind")
                            helper = None
                            check("Verified open" in panel.detail.cget("text"), "named " + panel.detail.cget("text"))
                        check(not panel.work.pid and not panel.work.writable and not panel.target_image, "leaked target")
                    elif len(rows) == 1:
                        (manager,) = [h for h, caption in lab.windows(desk, pid) if "Task Manager" in caption]
                        with foreground(desk, name, manager, root.winfo_id()):
                            panel.voice_draft(draft)
                            wait()
                            check("Already open" in panel.detail.cget("text"), "repeat " + panel.detail.cget("text"))
                    elif len(rows) == 2:
                        with foreground(desk, name, hwnd, root.winfo_id()):
                            panel.text.set("Open extensions in " + app)
                            panel.enter(None)
                            wait()
                            statuses = [event["status"] for event in run.events[before:]
                                        if event["event"] == "browser_navigation"]
                            check("Verified open" in panel.detail.cget("text"),
                                  "extensions " + str(statuses) + " " + panel.detail.cget("text"))
                        check(not panel.work.pid and not panel.work.writable, "leaked target")
                        panel.attach(pid, hwnd)
                        wait()
                        check(not panel.auto_open.get() and panel.text.get() == "Open extensions in " + app, "draft or approval")
                        panel.auto_toggle.invoke()
                    elif task == privacy.text:
                        panel.voice_draft(privacy)
                    else:
                        panel.text.set(task)
                        panel.open_button.invoke()
                    wait()
                    titles = dict(lab.windows(desk, pid))
                    check("Unexpected action" not in str(titles) and not session.router and not panel.work.ticket, "unexpected action")
                    actions = [event for event in run.events[before:] if event["event"] == "browser_navigation"]
                    check(len(actions) == 1 and actions[0]["action"] == action, "unexpected dispatch")
                    state = actions[0]["status"]
                    repeat = bool(rows and rows[-1][0] == action)
                    check(state == ("present" if repeat else "opened"), action + " " + state)
                    if task == prompt:
                        check(window() == [(hwnd, pid)] and sum(title in t for t in titles.values()) == 1,
                              "unverified task window")
                    else:
                        check(titles[hwnd].startswith(title), "unverified page")
                    rows.append([action, state])
            panel.attach(None)
            wait()
            check(not panel.auto_open.get() and not panel.open_button.winfo_manager(), "stale grant")
        finally:
            panel.close()
    run.finish(False)
    return [app, rows, {"pointer_positions": len(positions)}]


if __name__ == "__main__":
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        from benchmarks.installed_menu_lab import install
        package = install(Path(tmp)/"private", "0.157.0") if "--installed" in sys.argv else None
        for app in ("Chrome", "Edge"):
            print(json.dumps(trial(app, package, paths=2)), flush=True)
