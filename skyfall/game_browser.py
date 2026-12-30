"""One signed, fresh Windows game browser. No existing profile or network automation endpoint."""
from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
from threading import Thread
from types import SimpleNamespace
from uuid import uuid4

from . import interruption, launch, named_window, puzzle_window, rule_play, target
from .ollama import ProbeError
from .photo_store import Folder
from .windows import compiled_helper, helper_process


GAME = "https://neal.fun/password-game/"


def _profile_parent():
    base = named_window.Desktop().folder(named_window.LOCAL)
    if not base:
        raise ProbeError("launch_untrusted")
    return Path(base) / "Temp"


def _spawn(exe, args):
    return subprocess.Popen([str(exe), *args], executable=str(exe), shell=False, cwd=str(exe.parent),
                            env=launch.application_environment(), close_fds=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run(work, app, boundary, stop, progress=None):
    if (os.name != "nt" or app not in ("chrome", "msedge") or stop is None or type(boundary) is not tuple
            or len(boundary) != 2 or type(boundary[0]) is not int or not 0 <= boundary[0] < 2**32
            or type(boundary[1]) is not int or not 0 < boundary[1] < 2**63
            or work.pid is not None or work.check is not None):
        raise ProbeError("tabs_window")
    if stop.is_set():
        return "interrupted"
    desktop = named_window.Desktop()
    result = None
    try:
        with ExitStack() as stack:
            caller = stack.enter_context(target.caller(boundary[1]))
            with interruption.DispatchGuard(boundary, stop) as guard:
                image = stack.enter_context(launch.executable(app, desktop))
                program = stack.enter_context(compiled_helper(work.session.run, "BrowserNav"))
                parent = stack.enter_context(Folder(_profile_parent()))
                folder = parent.path / ("OCU-Game-" + uuid4().hex)
                folder.mkdir(mode=0o700)
                profile = stack.enter_context(Folder(folder))
                args = ["--user-data-dir=" + str(folder), "--no-first-run", "--no-default-browser-check",
                        "--disable-extensions", "--disable-sync", "--disable-background-mode",
                        "--disable-background-networking", "--incognito" if app == "chrome" else "--inprivate",
                        "--new-window", GAME]
                old = {h for _, h, _ in desktop.roots(named_window.CHROMIUM)}
                profile.verify()
                if any(folder.iterdir()):
                    return "changed"
                caller()
                guard.check()
            if stop.is_set() or interruption.input_boundary() != boundary:
                return "interrupted"
            process = _spawn(image, args)
            Thread(target=process.wait, name="game-window-exit", daemon=True).start()
            pid, hwnd = puzzle_window._new_window(desktop, old, boundary, stop)
            if process.pid != pid or process.poll() is not None:
                return "changed"
            _, _, verify, focus = stack.enter_context(puzzle_window._specific(desktop, image, pid, hwnd, stop))
            guard = stack.enter_context(interruption.DispatchGuard(boundary, stop, target_focus=hwnd))
            focus(guard)
            from .maintenance import safe
            profile.verify()
            safe(folder / "Default", True)

            def check():
                guard.check()
                verify(stop)
                if guard.boundary[1] != hwnd or process.poll() is not None:
                    raise ProbeError("named_changed")
                guard.check()

            check()
            args = (str(pid), str(hwnd), app, "newgame", guard.signal.key, str(boundary[0]))
            # No ongoing permission to edit the launched window after handoff.
            scoped = SimpleNamespace(pid=pid, handle=hwnd, session=work.session, rule_receipt=None)
            with helper_process(program, *args, run=work.session.run) as (child, receive):
                result = rule_play.exchange(scoped, child, receive, "solve", check, stop, progress, launched=True)
                if result in ("uncertain", "interrupted", "changed"):
                    return result
                receive(cancelled=stop, eof=True)
                check()
            return result
    except (OSError, ValueError, ProbeError, subprocess.TimeoutExpired):
        if result in ("handoff", "paused", "uncertain"):
            return "uncertain"
        return "interrupted" if stop.is_set() else "changed"
