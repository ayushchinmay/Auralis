"""Open one PowerToys module in a running, unelevated Windows session.

Runner names come from microsoft/PowerToys src/runner/settings_window.cpp.
Headings are the English ModuleTitle strings, not the command-line tokens.
"""
from contextlib import ExitStack, contextmanager
import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
import time
from types import MappingProxyType

from . import launch, named_window, target, win_trust
from .interruption import DispatchGuard, input_boundary
from .ollama import ProbeError
from .windows import compiled_helper, helper_process


@dataclass(frozen=True, slots=True)
class Module:
    heading: str
    spoken: str
    topics: tuple = ()

    @property
    def command(self):
        return f"Open {self.heading} settings in PowerToys"


MODULES = MappingProxyType({
    "FancyZones": Module("FancyZones", "fancy zones", ("window layouts", "snapping layouts", "zones")),
    "KBM": Module("Keyboard Manager", "keyboard manager", ("key remapping", "remap keys", "remap shortcuts")),
    "ColorPicker": Module("Color Picker", "color picker", ("colour picker", "eyedropper")),
    "AlwaysOnTop": Module("Always On Top", "always on top", ("window pinning",)),
    "Awake": Module("Awake", "awake", ("keep awake",)),
    "MouseUtils": Module("Mouse utilities", "mouse utilities", ("find my mouse", "mouse highlighter")),
    "PowerRename": Module("PowerRename", "power rename", ("bulk rename",)),
    "ImageResizer": Module("Image Resizer", "image resizer", ("image resizing",)),
    "PowerLauncher": Module("PowerToys Run", "power toys run", ("launcher",)),
    "MeasureTool": Module("Screen Ruler", "screen ruler", ("pixel ruler",)),
    "PowerOcr": Module("Text Extractor", "text extractor", ("screen ocr",)),
    "ShortcutGuide": Module("Shortcut Guide", "shortcut guide"),
    "AdvancedPaste": Module("Advanced Paste", "advanced paste"),
    "PowerPreview": Module("File Explorer Add-ons", "file explorer add ons", ("preview handlers",)),
    "FileLocksmith": Module("File Locksmith", "file locksmith"),
    "MouseWithoutBorders": Module("Mouse Without Borders", "mouse without borders"),
    "PowerAccent": Module("Quick Accent", "quick accent"),
    "Workspaces": Module("Workspaces", "workspaces"),
    "Peek": Module("Peek", "peek"),
    "ZoomIt": Module("ZoomIt", "zoom it"),
    "CmdPal": Module("Command Palette", "command palette"),
})
_TOPICS = {word: key for key, module in MODULES.items()
           for word in (module.heading.lower(), module.spoken, *module.topics)}
_QUESTIONS = {
    "where can i remap a key": "KBM", "where can i remap keys": "KBM",
    "where can i remap shortcuts": "KBM", "where can i change window layouts": "FancyZones",
    "where can i customize window layouts": "FancyZones", "where can i pick a color": "ColorPicker",
    "where can i find my mouse": "MouseUtils", "where can i resize images": "ImageResizer",
}


def request(text):
    """Require explicit PowerToys scope. A request to run a utility is not a settings request."""
    if type(text) is not str or len(text) > 160 or not text.isascii() or not text.isprintable():
        return None
    words = " ".join(text.lower().split()).removeprefix("please ")
    words = re.sub(r"\bpower toys\b", "powertoys", words)
    match = re.fullmatch(r"(.+?) in (?:microsoft )?powertoys(?: settings)?[.?!]?", words)
    if match and match[1] in _QUESTIONS:
        return _QUESTIONS[match[1]]
    match = re.fullmatch(r"(?:open|show(?: me)?|go to|where is|where are) (?:the )?"
                         r"(?:(.+?) in (?:microsoft )?powertoys(?: settings)?|(?:microsoft )?powertoys (.+?))[.?!]?", words)
    if match:
        topic = (match[1] or match[2]).removeprefix("the ").removesuffix(" page").removesuffix(" settings")
        if match[2] == "run settings":
            return "PowerLauncher"
        return _TOPICS.get(topic)
    return None


def vocabulary():
    phrases = {f"open {m.spoken} settings in power toys": m.command for m in MODULES.values()}
    phrases.update({f"{q} in power toys": f"{q} in PowerToys" for q in _QUESTIONS})
    return phrases


def _tray(desktop):
    # The runner sends its request to the first hidden tray window of this
    # class. Reject duplicates, including visible lookalikes, before dispatch.
    rows = desktop.roots("PToyTrayIconWindow", include_hidden=True)
    if not rows:
        return None
    if len(rows) != 1:
        raise ProbeError("launch_ambiguous")
    return rows[0]


@contextmanager
def _images(desktop):
    base = desktop.folder(named_window.PROGRAMS)
    if not base:
        raise ProbeError("launch_missing")
    directory = Path(base) / "PowerToys"
    runner = directory / "PowerToys.exe"
    settings = directory / "WinUI3Apps/PowerToys.Settings.exe"
    with ExitStack() as locks:
        for path, original in ((runner, "powertoys.exe"), (settings, "powertoys.settings.dll")):
            handle = locks.enter_context(win_trust.locked_image(path))
            if (win_trust.publisher(path, handle) != launch.MS or
                    win_trust.version_identity(path) != (original, "powertoys")):
                raise ProbeError("launch_untrusted")
        yield runner, settings


def _send(runner, key):
    if key not in MODULES:
        raise ProbeError("launch_untrusted")
    return subprocess.Popen([str(runner), "--open-settings=" + key], executable=str(runner),
                            cwd=str(runner.parent), env=launch.application_environment(),
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            close_fds=True, shell=False)


def _observe(program, run, settings, module, desktop, origin, tray, stop):
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        tick, window = input_boundary()
        if stop.is_set() or tick != origin[0]:
            return "cancelled"
        if window and window not in (origin[1], tray):
            pid = w.DWORD()
            if not desktop.identity(window, c.byref(pid)) or not desktop.ready(window):
                return "uncertain"
            with target.bind(pid.value, window) as check:
                if Path(check.image_path() or "") != settings:
                    return "uncertain"
                with DispatchGuard((tick, window), stop) as guard:
                    with helper_process(program, "powertoys", str(pid.value), str(window), str(tick),
                                        module.heading, run=run) as (_, receive):
                        state = receive(cancelled=stop)
                        receive(cancelled=stop, eof=True)
                    check()
                    guard.check()
                    return "verified" if state == "verified" and desktop.ready(window) else "uncertain"
        if stop.wait(.035):
            return "cancelled"
    return "uncertain"


def navigate(run, key, stop, boundary):
    if (os.name != "nt" or type(key) is not str or key not in MODULES or stop is None
            or type(boundary) is not tuple or len(boundary) != 2
            or type(boundary[0]) is not int or not 0 <= boundary[0] < 2**32
            or type(boundary[1]) is not int or not 0 < boundary[1] < 2**63):
        raise ProbeError("tabs_window")
    if stop.is_set():
        return "cancelled"
    sent = False
    try:
        desktop = named_window.Desktop()
        with ExitStack() as stack:
            with DispatchGuard(boundary, stop) as guard:
                caller = stack.enter_context(target.caller(boundary[1]))
                tray = _tray(desktop)
                if not tray:
                    return "inactive"
                runner, settings = stack.enter_context(_images(desktop))
                pid, hwnd, _ = tray
                check = stack.enter_context(target.bind(pid, hwnd))
                if Path(check.image_path() or "") != runner:
                    return "unavailable"
                program = stack.enter_context(compiled_helper(run, "SettingsPage"))
                guard.check()
            # The runner can transfer focus immediately. Do not let a watcher
            # on the old foreground window cancel a legitimate handoff.
            caller()
            check()
            if _tray(desktop) != tray or input_boundary() != boundary or stop.is_set():
                return "cancelled"
            child = _send(runner, key)
            sent = True
            try:
                return _observe(program, run, settings, MODULES[key], desktop, boundary, hwnd, stop)
            finally:
                # Only release the process handle. The app may now own user work.
                child.poll()
    except (ProbeError, OSError, subprocess.TimeoutExpired, ValueError):
        if stop.is_set():
            return "cancelled"
        return "uncertain" if sent else "unavailable"


def outcome(key, status):
    heading = MODULES[key].heading
    if status == "verified":
        return "Page confirmed", f"PowerToys → {heading}\nNo settings changed."
    if status == "inactive":
        return "Start PowerToys", "Open PowerToys normally, then repeat the request. It can stay in the tray."
    if status == "unavailable":
        return "PowerToys unavailable", "I couldn’t verify one non-administrator PowerToys installation."
    if status == "cancelled":
        return "Stopped", "I stopped checking PowerToys. A page may already be open."
    return "Check PowerToys", f"I couldn’t confirm {heading}. I won’t repeat the request."
