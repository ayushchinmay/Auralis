"""Exercise a spoken 'here' on one of two windows in one disposable browser profile."""
from contextlib import ExitStack, closing, contextmanager, nullcontext
import os
from pathlib import Path
from threading import Event
from time import monotonic, sleep
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.browser_guide_lab import APPS
from benchmarks.edge_page_lab import owned
from benchmarks.launch_lab import profile_flags
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from benchmarks.voice_shortcut_lab import Shortcut
from skyfall import here_commands, interruption, launch, named_window, quick_voice, voice, voice_popup
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.windows import compiled_helper

CASES = {"chrome": ("Chrome", "downloads", "Download history"),
         "msedge": ("Edge", "extensions", "Extensions")}


def private_run(name, home, task):
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(task in CASES and branch().startswith("lab/") and home.name == name and home.resolve() == home
          and home.parent.parent == Path("artifacts/runs").resolve() and not any(home.iterdir()), "blank lab required")
    return desk, Run(home)


@contextmanager
def browser_pair(desk, name, home, job, task, *, boards=None, extra_tabs=()):
    """Two marked windows sharing one offline disposable profile and PID."""
    lab.isolated(desk, name)
    exe = APPS[CASES[task][0]]
    check(all(file.resolve() == file and file.parent == home and file.suffix == ".html" and file.is_file()
              for file in extra_tabs), "expected local lab tabs")
    pages = [file.as_uri() for file in extra_tabs]
    flags = profile_flags(task, home, name)[:-1] + ["--disable-backgrounding-occluded-windows"]
    env = {k: v for k, v in os.environ.items() if k.upper() in (
        "SYSTEMROOT", "WINDIR", "COMSPEC", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS")}
    env.update(PATH=str(Path(env["SYSTEMROOT"])/"System32"), TEMP=str(home/"tmp"), TMP=str(home/"tmp"),
               HOME=str(home), USERPROFILE=str(home), APPDATA=str(home/"roaming"), LOCALAPPDATA=str(home/"local"),
               HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1")

    def windows():
        lab.isolated(desk, name)
        return {hwnd: (pid, title) for hwnd, pid, title in owned(desk, job, exe)}

    def close(hwnd):
        check(hwnd in windows() and lab.user.PostMessageW(hwnd, 0x10, 0, 0), "private browser close failed")

    with ExitStack() as processes:
        try:
            handles = []
            for index, caption in enumerate(("Origin", "Sibling")):
                title_prefix = "OCU " + caption
                if boards is None:
                    page = "data:text/html,<title>" + title_prefix + "</title>"
                else:
                    from skyfall.sudoku import sheet
                    title_prefix = "Sudoku | Open Computer Use"
                    page = sheet(boards[index])
                with patch.dict(os.environ, env, clear=True):
                    processes.enter_context(lab.launch(desk, name, [exe, *flags, page, *pages], home))
                deadline = monotonic() + 15
                while True:
                    matches = [h for h, (_, title) in windows().items()
                               if h not in handles and title.startswith(title_prefix)]
                    if len(matches) == 1:
                        handles.append(matches[0])
                        break
                    check(monotonic() < deadline, "missing private " + caption)
                    sleep(.05)
            original = windows()
            first, sibling = handles
            check(first != sibling and set(original) == set(handles) and original[first][0] == original[sibling][0],
                  "two windows of one browser process required")
            yield first, sibling, original, windows, close
        finally:
            for hwnd in windows():
                if hwnd in windows():
                    close(hwnd)
            deadline = monotonic() + 5
            while windows() and monotonic() < deadline:
                sleep(.05)


@contextmanager
def stale_menu(desk, name, run, scenario):
    """Give the lab helper an obsolete route while retaining real Chrome UIA and verification."""
    from tempfile import TemporaryDirectory
    from benchmarks.rule_build import BROWSER_SOURCES
    from skyfall import navigation, windows

    @contextmanager
    def compile_stale(owner, helper):
        lab.isolated(desk, name)
        check(owner is run and helper == "BrowserNav" and not windows.bundled_helpers(), "source lab only")
        with TemporaryDirectory(dir=run.directory) as temp:
            folder = Path(temp).resolve()
            for stem in BROWSER_SOURCES:
                source = Path(windows.__file__).with_name(stem + ".cs")
                data = source.read_bytes()
                if stem == "BrowserNav":
                    if scenario == "chrome-stale":
                        original = b'RunMenu(null, action == "downloads"'
                        replacement = b'RunMenu("More tools", action == "downloads"'
                    else:
                        # Change only the observed name. Keep the actual shortcut,
                        # UIA element, invocation and destination verification.
                        original = b'string key = ChromeShortcut(label);'
                        replacement = (b'command = command.Replace("Downloads", "Transferred files");\n'
                                       + original)
                        if scenario == "chrome-duplicate":
                            replacement = (b'if (command.StartsWith("Print")) command = "Other files Ctrl+J";\n'
                                           + replacement)
                    check(data.count(original) == 1, "missing browser menu fixture hook")
                    data = data.replace(original, replacement)
                (folder / source.name).write_bytes(data)
            with patch.object(windows, "__file__", str(folder / "windows.py")), compiled_helper(
                    owner, helper, fresh=True) as program:
                yield program

    with patch.object(navigation, "compiled_helper", compile_stale):
        yield


def exercise_switch(name, home, job, task):
    """Real minimize/restore on a private desktop, simulated foreground transfer."""
    stale = task if task in ("chrome-stale", "chrome-renamed", "chrome-duplicate") else None
    if stale:
        task = "chrome"
    desk, run = private_run(name, home, task)
    config = load_config(Path("config.yaml"))
    config["ollama"].update(auto_pull=False, panel_inventory=False, prepare_on_enable=False)
    desktop = named_window.Desktop()
    transfers = []

    def activate(hwnd):
        nonlocal foreground
        lab.isolated(desk, name)
        check(hwnd == sibling and desktop.ready(hwnd) and windows() == original, "wrong transfer")
        transfers.append(hwnd)
        foreground = hwnd
        return True

    def wait(until):
        deadline = monotonic() + 12
        while not until():
            lab.isolated(desk, name)
            check(monotonic() < deadline, "window transition timeout")
            root.update()
            sleep(.015)

    desktop.activate = activate
    with (browser_pair(desk, name, home, job, task) as pair,
          stale_menu(desk, name, run, stale) if stale else nullcontext(),
          closing(Session(config, run)) as session,
          patch.object(named_window, "Desktop", return_value=desktop),
          patch.object(interruption, "input_reader", return_value=lambda: (70, foreground))):
        first, sibling, original, windows, _ = pair
        root = tk.Tk()
        foreground = root.winfo_id()
        panel = Panel(root, session, start_in_ask=True)
        try:
            root.update()
            wait(lambda: not panel.busy)
            check(sibling in windows() and desktop.show_async(sibling, 6), "minimize")
            wait(lambda: desktop.iconic(sibling))
            for suffix in ("", " window titled OCU", " window titled Sibling"):
                panel.text.set("Switch to " + CASES[task][0] + suffix)
                panel.preview()
                check(not transfers and desktop.iconic(sibling) and panel.navigation_action() == "Switch app",
                      "preview side effect")
                panel.open_button.invoke()
                wait(lambda: not panel.busy)
                if not suffix.endswith("Sibling"):
                    check(not transfers and desktop.iconic(sibling) and "Several windows" in panel.detail.cget("text"),
                          "ambiguous switch " + panel.detail.cget("text"))
            check(transfers == [sibling] and desktop.ready(first) and desktop.ready(sibling)
                  and panel.summary.cget("text").startswith("Switched to "), "restore " + panel.detail.cget("text"))
            foreground = root.winfo_id()
            app, action, expected = CASES[task]
            check(windows() == original and desktop.show_async(sibling, 6), "minimize for tools")
            wait(lambda: desktop.iconic(sibling))
            for title in ("OCU", "Sibling"):
                panel.text.set(f"Switch to {app} window titled {title} then open {action}")
                panel.preview()
                check(panel.navigation_action() == "Switch and open" and desktop.iconic(sibling)
                      and transfers == [sibling] and not panel.busy, "tool preview")
                panel.open_button.invoke()
                wait(lambda: not panel.busy)
                if title == "OCU":
                    check(windows() == original and desktop.iconic(sibling) and transfers == [sibling],
                          "ambiguous tool target")
            current = windows()
            if stale == "chrome-duplicate":
                from benchmarks.browser_paths_lab import inspect
                popup, = set(current) - set(original)
                check(transfers == [sibling, sibling] and all(current.get(h) == original[h] for h in original) and
                      "Downloads" in inspect(desk, name, original[sibling][0], popup) and
                      any(e["event"] == "browser_navigation" and e["status"] == "menu" for e in run.events),
                      "ambiguous shortcut " + panel.detail.cget("text"))
                return dict(duplicate_stopped=True, pages_unchanged=True, menu_open=True)
            check(transfers == [sibling, sibling] and set(current) == set(original)
                  and current[first] == original[first] and current[sibling][1].startswith(expected)
                  and not panel.work.app_replay and not panel.work.tool_context,
                  "tool handoff " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
            check("sibling" not in str(run.events).lower() and not session.router, "title or model")
            return dict(windows=2, ambiguous_stopped=True, restored=True, focus_requests=len(transfers),
                        tool=action, sibling_unchanged=True, scenario=stale or "normal")
        finally:
            panel.close()


def exercise(name, home, job, task):
    desk, run = private_run(name, home, task)
    app, action, _ = CASES[task]
    question = "where are my downloads in this browser" if task == "chrome" else "where are the extensions in this browser"
    with compiled_helper(run, "SpeechSample") as sample:
        audio = [synthesize(sample, words, "Zira") for words in
                 (question, f"open {action} here", f"open {action} in {app.lower()}")]
    with browser_pair(desk, name, home, job, task) as pair:
        return _turns(desk, name, task, run, audio, *pair)


def _turns(desk, name, task, run, audio, first, sibling, original, windows, close):
    _, action, expected = CASES[task]
    config = load_config(Path("config.yaml"))
    config["ollama"].update(auto_pull=False, panel_inventory=False, prepare_on_enable=False, prepare_after_idle=False)
    config["overlay"]["task_badge"] = False
    desktop = named_window.Desktop()
    key = Shortcut()
    foreground = first
    ready, release = Event(), Event()
    activations, errors, heard = [], [], []
    transcribe = voice.transcribe

    def recognize(*args, **kwargs):
        draft = transcribe(*args, **kwargs)
        expected_text = f"open {action} here" if turn < 3 else f"open {action} in {CASES[task][0].lower()}"
        heard.append(draft.text and draft.text.lower() == expected_text and not draft.review_only
                     and here_commands.for_window(task, draft.text) == ((task, action),))
        return draft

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

    def synthetic(device, hwnd, stop, update, badge=None):
        check(hwnd == foreground and hwnd in dict(lab.windows(desk, os.getpid())) and not stop.is_set(),
              "invalid microphone grant")
        update("listening")
        ready.set()
        check(release.wait(7), "synthetic speech stalled")
        return nullcontext(chunks(audio[turn-1], False))

    def wait(until):
        deadline = monotonic() + 25
        while True:
            lab.isolated(desk, name)
            root.update()
            check(not errors, "Tk callback " + str(errors))
            if until():
                return
            check(monotonic() < deadline, "timeout: " + panel.summary.cget("text"))
            sleep(.01)

    def actions():
        return [(e.get("action"), e["status"]) for e in run.events
                if e["event"] in ("application", "browser_navigation", "editor_navigation")]

    desktop.activate = activate
    with (closing(Session(config, run)) as session,
          patch.object(named_window, "Desktop", return_value=desktop),
          patch.object(interruption, "input_reader", return_value=lambda: (70, foreground)),
          patch.object(quick_voice, "VoiceShortcut", return_value=key),
          patch.object(quick_voice, "bring_forward", side_effect=prompt_focus),
          patch.object(quick_voice, "ready_for_voice", return_value=True),
          patch.object(launch, "start", side_effect=AssertionError("unexpected launch")) as start,
          patch.object(launch, "_spawn", side_effect=AssertionError("unexpected spawn")) as spawn,
          patch.object(voice_popup, "_work_area", return_value=(0, 0, 1920, 1040)),
          patch.object(voice, "transcribe", side_effect=recognize),
          patch.object(voice, "microphone", side_effect=synthetic) as device):
        root = tk.Tk()
        root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)
        panel = Panel(root, session, start_in_ask=True)
        try:
            root.update()
            panel.auto_toggle.invoke()
            panel.offer_voice()
            panel.shortcut_toggle.invoke()
            check(key.active and panel.auto_open.get() and not panel.allow_start.get(), "shortcut permission")
            # Close only the originating window during turn two. Close the
            # last window during turn three with startup permission granted.
            for turn, source in enumerate((first, first, sibling), 1):
                ready.clear()
                release.clear()
                device.reset_mock()
                panel.text.set("")
                if turn == 3:
                    panel.launch_toggle.invoke()
                    check(panel.allow_start.get(), "missing startup permission")
                root.iconify()
                root.update()
                foreground = source
                check(source in windows() and not panel.work.pid, "wrong originating window")
                key.posted = source
                wait(lambda: ready.is_set() or (key.posted is None and not panel.busy))
                check(ready.is_set() and foreground == panel.shortcut_popup.hwnd() and root.state() == "iconic",
                      "prompt not focused")
                target = panel.shortcut_target
                check(target is not None and target.app == task and target.handle == source
                      and target.pid == original[source][0], "origin not bound to expected window")
                if turn > 1:
                    close(source)
                    wait(lambda: source not in windows())
                    check(foreground == panel.shortcut_popup.hwnd(), "lost prompt before recognition")
                release.set()
                wait(lambda: not panel.busy)
                device.assert_called_once()
                start.assert_not_called()
                spawn.assert_not_called()
                check(not panel.shortcut_popup and not panel.shortcut_target and not panel.work.pid
                      and not session.router, "stale session")
                now = windows()
                if turn != 3:
                    check(now.get(sibling) == original[sibling], "other window changed")
                check(activations == [first] and actions() == [(action, "opened")],
                      str(actions()) + " " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
                if turn == 3:
                    check(not now, "unexpected launch")
                elif turn == 2:
                    check(set(now) == {sibling}, "unexpected replacement window")
                else:
                    check(set(now) == set(original) and now[first][0] == original[first][0]
                          and now[first][1].startswith(expected) and root.state() == "iconic",
                          "wrong destination window")
                check(heard == [True] * turn, "wrong local transcript")
        finally:
            release.set()
            panel.close()
    run.finish(False)
    return dict(verified=[action], same_process=True, sibling_unchanged=True,
                stale_rejected=True, no_relaunch=True, speech=True, microphone=False)
