"""Bring a running desktop app forward. No launch, control or title access."""
import ntpath
import os
import re

from . import app_guide, named_window, target
from .interruption import DispatchGuard
from .ollama import ProbeError


APPS = {p.title: p.binaries for p in app_guide.PROFILES if p.binaries}
APPS["Chromium"] = ("chromium.exe",)
ALIASES = {title.lower(): title for title in APPS}
ALIASES.update({k: v for k, v in app_guide.ALIASES.items() if v in APPS})
ALIASES.update({"f l studio": "FL Studio", "l t spice": "LTspice", "calculator": "Windows Calculator",
                "fusion three sixty": "Autodesk Fusion", "firefox": "Mozilla Firefox",
                "notepad plus plus": "Notepad++", "seven zip": "7-Zip", "v s code": "Visual Studio Code",
                "discord": "Discord", "obs": "OBS Studio", "slack": "Slack Desktop"})


def request(text):
    if type(text) is not str or len(text) > 100 or not text.isascii() or not text.isprintable():
        return None
    match = re.fullmatch(r"(?:please )?(?:switch to (.+?)|bring (.+?) to the front)[.!]?",
                         " ".join(text.lower().split()))
    if match:
        return ALIASES.get(match[1] or match[2])


def voice_commands():
    # One spoken form per program leaves room for user-defined routines.
    spoken = {title: title.lower() for title in APPS}
    for alias, title in ALIASES.items():
        if re.fullmatch("[a-z ]+", alias) and len(alias) < len(spoken[title]):
            spoken[title] = alias
    spoken.update({"FL Studio": "f l studio", "LTspice": "l t spice", "7-Zip": "seven zip",
                   "Notepad++": "notepad plus plus", "Autodesk Fusion": "fusion three sixty",
                   "Visual Studio Code": "visual studio code", "KiCad PCB Editor": "kicad pcb editor"})
    return {"switch to " + alias: "Switch to " + title for title, alias in spoken.items()}


def preview(panel):
    name = request(panel.text.get())
    if name:
        panel.message("Switch to " + name + "?", "Bring one visible window forward. No startup or keystrokes.")


def _folders(desktop, title):
    for key in (named_window.PROGRAMS, named_window.X86, named_window.WINDOWS, named_window.LOCAL):
        base = desktop.folder(key)
        if not base or not ntpath.isabs(base):
            continue
        if key == named_window.LOCAL:
            for part in ("Programs", r"Autodesk\webdeploy\production", "Discord", "GitHubDesktop"):
                yield ntpath.normcase(ntpath.join(base, part)) + "\\"
        elif key == named_window.WINDOWS:
            yield ntpath.normcase(ntpath.join(base, "System32")) + "\\"
            if title == "File Explorer":
                yield ntpath.normcase(base).rstrip("\\") + "\\"
        else:
            yield ntpath.normcase(base).rstrip("\\") + "\\"


def _single(desktop, binaries, folders, stop):
    found = None
    category = "CabinetWClass" if binaries == ("explorer.exe",) else None
    for pid, hwnd, thread in desktop.roots(category):
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        if pid == os.getpid():
            continue
        try:
            with target.bind(pid, hwnd) as check:
                path = ntpath.normcase(check.image_path() or "")
        except ProbeError as error:
            if str(error) != "tabs_window":
                raise
            continue  # Other users, system windows and elevated processes.
        if ntpath.basename(path) not in binaries:
            continue
        if not path.startswith(folders) or ntpath.normpath(path) != path:
            raise ProbeError("named_unavailable")
        if found:
            raise ProbeError("named_ambiguous")
        found = (pid, hwnd, thread, path)
    if not found:
        raise ProbeError("switch_missing")
    if not desktop.ready(found[1]):
        raise ProbeError("named_hidden")
    return found


def run(work, text, boundary, stop):
    title = request(text)
    if (os.name != "nt" or not title or work.pid is not None or work.check is not None
            or not boundary or stop is None):
        raise ProbeError("tabs_window")
    desktop = named_window.Desktop()
    with target.caller(boundary[1]) as caller:
        folders = tuple(_folders(desktop, title))
        def current():
            return _single(desktop, APPS[title], folders, stop)
        identity = current()
        pid, hwnd, _, path = identity
        with target.bind(pid, hwnd) as check, DispatchGuard(boundary, stop, target_focus=hwnd) as guard:
            def verify():
                guard.check()
                caller()
                if (work.pid is not None or work.check is not None or
                        ntpath.normcase(check.image_path() or "") != path or current() != identity):
                    raise ProbeError("named_changed")
                guard.check()
            verify()
            named_window.focus_window(desktop, hwnd, stop, guard)
            verify()
            if guard.boundary[1] != hwnd:
                raise ProbeError("named_focus")
    return title
