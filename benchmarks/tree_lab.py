"""Verify desktop settings navigation against independent WPF events on a disposable desktop."""

from contextlib import closing, contextmanager
import ctypes
import os
from pathlib import Path
import re
import subprocess
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.edge_page_lab import owned
from benchmarks.linux_lab import check
from skyfall import named_window
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.interruption import ApprovalStop
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import Draft


COLORS = "Open the Colors page under Display"
UNITS = "Open settings tree Preferences > Display > Units"
CHANNELS = "Open settings tree Audio > Channels"
QUALITY = "Open settings tree Advanced > Quality"
MISSING = "Open settings tree Advanced > Missing"
FONTS = "Open settings tree Tools > Fonts"
TITLE = re.compile(r"OCU tree ((?:[0-9]+ ){6}[0-9]+)")


@contextmanager
def fixture(desk, name, home, job):
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank lab folder required")
    framework = Path(os.environ["SystemRoot"])/"Microsoft.NET/Framework64/v4.0.30319"
    libraries = ("WindowsBase", "PresentationCore", "PresentationFramework", "UIAutomationClient", "UIAutomationTypes")
    program = home/"TreeFixture.exe"
    source = Path(__file__).resolve().with_name("TreeFixture.cs")
    args = [framework/"csc.exe", "/nologo", "/target:winexe", "/out:"+str(program), "/r:System.Xaml.dll",
            *("/r:"+str(framework/"WPF"/(ref+".dll")) for ref in libraries), source]
    build = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
                           cwd=home, creationflags=subprocess.CREATE_NO_WINDOW)
    check(not build.returncode, "fixture compiler "+build.stdout.decode("ascii", "replace")[-116:])
    with lab.launch(desk, name, [program, name], home) as child:
        def windows():
            lab.isolated(desk, name)
            return [(h, t) for h, p, t in owned(desk, job, program) if p == child.pid]

        try:
            deadline = time.monotonic() + 15
            while True:
                ready = [h for h, t in windows() if TITLE.fullmatch(t)]
                if ready:
                    break
                check(lab.kernel.WaitForSingleObject(child.process, 0) == 258, "tree fixture exited")
                check(time.monotonic() < deadline, "tree fixture not ready")
                time.sleep(.04)
            check(len(ready) == 1, "ambiguous tree window")
            hwnd, = ready

            def state():
                title = dict(windows()).get(hwnd, "")
                match = TITLE.fullmatch(title)
                check(match, "fixture window changed")
                return tuple(map(int, match[1].split()))

            yield child.pid, hwnd, state
        finally:
            for handle, _ in windows():
                lab.user.PostMessageW(handle, 0x10, 0, 0)
            check(lab.kernel.WaitForSingleObject(child.process, 5000) == 0, "tree fixture still running")
            code = lab.w.DWORD()
            check(lab.kernel.GetExitCodeProcess(child.process, ctypes.byref(code)) and code.value == 0,
                  f"fixture exit {code.value}")


def exercise_tree(name, home, job, task):
    check(os.name == "nt" and branch().startswith("lab/") and task == "navigation", "Windows tree lab only")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    run, config = Run(), load_config(Path("config.yaml"))
    config["ollama"]["auto_pull"] = False
    focus, results = [], []
    desktop = named_window.Desktop()
    with (fixture(desk, name, home, job) as (pid, hwnd, state),
          closing(Session(config, run)) as session, closing(Panel(tk.Tk(), session, start_in_ask=True)) as panel):
        root = panel.root
        root.update()
        origin = root.winfo_id()

        def activate(target):
            check(target == hwnd and not focus and state(), "unexpected foreground transfer")
            focus.append(target)
            return True

        def wait():
            deadline = time.monotonic() + 25
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "panel timeout")
                root.update()
                time.sleep(.015)
            root.update()

        def verify(page, selections, mask):
            # A bit per expanded branch. No collapse, repeat expansion or decoy action is allowed.
            expected = (page, selections, mask, mask.bit_count(), 0, int(bool(mask & 4)), 0)
            got = state()
            check(got == expected, f"settings state {got}, expected {expected}")

        def enter():
            with patch.object(root, "focus_get", return_value=panel.entry):
                panel.enter(None)

        def navigate(text, status, *, mode="click"):
            focus.clear()
            panel.text.set(text)
            check(panel.navigation_action() == "Open page" and panel.open_button.winfo_manager()
                  and panel.open_button.cget("text") == "Open page", "missing tree action")
            start = len(run.events)
            if mode == "voice":
                panel.voice_draft(Draft(text, "draft", 800, 20, True))
            elif mode == "enter":
                enter()
            else:
                panel.open_button.invoke()
            wait()
            rows = [e["status"] for e in run.events[start:] if e["event"] == "tree_navigation"]
            check(rows == [status], f"expected {status}, received {rows}, state {state()}")
            results.append(status)

        desktop.activate = activate
        with (patch.object(named_window, "Desktop", return_value=desktop),
              patch("skyfall.interruption.input_reader", return_value=lambda: (70, focus[-1] if focus else origin)),
              patch.object(session, "model_call", side_effect=AssertionError("unexpected model")) as calls):
            verify(1, 0, 0)
            panel.attach(pid, hwnd)
            wait()
            check(panel.target_image == "treefixture.exe" and not panel.auto_open.get(), "unexpected pick")
            panel.text.set(COLORS)
            panel.preview()
            enter()
            panel.voice_draft(Draft(COLORS, "draft", 800, 20, True))
            check(not panel.busy and not panel.automatic_action() and not focus, "implicit navigation")
            verify(1, 0, 0)
            navigate(COLORS, "opened")
            verify(3, 2, 1)
            panel.auto_toggle.invoke()
            check(panel.auto_open.get() and panel.automatic_action(), "automatic navigation unavailable")
            navigate(COLORS, "present", mode="voice")
            verify(3, 2, 1)
            navigate(UNITS, "opened", mode="enter")
            verify(6, 5, 7)
            navigate(CHANNELS, "ambiguous")
            verify(7, 6, 15)
            with patch.dict(config["safety"], max_batch=1):
                navigate(QUALITY, "limit")
            verify(10, 7, 31)
            navigate(MISSING, "missing")
            verify(10, 7, 31)

            focus.clear()
            stop, progress = ApprovalStop(), []

            def interrupt(index, total, label):
                progress.append((index, total))
                if index == 2:
                    stop.set()

            result = panel.work.navigate_tree(FONTS, boundary=(70, origin), stop=stop, progress=interrupt)
            check(result.outcome == "interrupted" and progress == [(1, 2), (2, 2)], "late cancellation")
            results.append(result.outcome)
            verify(12, 8, 63)
            check(not calls.called and session.router is None and not panel.work.ticket, "unexpected authority")
            check(not any(s in str(run.events).lower() for s in (
                "colors", "preferences", "channels", "advanced", "fonts", "fixture text")), "fixture data in audit")
            panel.attach(None)
            wait()
            check(not panel.auto_open.get(), "navigation permission survived detach")
    run.finish(False)
    return dict(statuses=results, selections=8, expansions=6, lazy_loads=1, decoy_actions=0, model_calls=0)
