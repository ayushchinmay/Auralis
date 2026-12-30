"""Bring a running app forward and optionally open tools in that exact window."""
from contextlib import ExitStack
from functools import cache
import ntpath
import os
import re
import time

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


def _parse(text):
    if type(text) is not str or len(text) > 100 or not text.isascii() or not text.isprintable():
        return None, None
    match = re.fullmatch(r"(?:please )?(?:switch to (.+?)|bring (.+?) to the front)[.!]?",
                         " ".join(text.lower().split()))
    if match:
        app, sep, phrase = (match[1] or match[2]).partition(" window titled ")
        if not sep:
            return ALIASES.get(app), None
        if (app in ALIASES and 2 <= len(phrase) <= 64 and re.fullmatch(r"[a-z0-9]+(?:[ -][a-z0-9]+){0,8}", phrase)
                and re.search("[a-z]", phrase) and not re.search(r"\d{6}|\b(?:and|then|or|except|not|never|"
                    r"close|send|delete|run|open|type|press|passwords?|tokens?|secrets?|login|banking)\b", phrase)):
            return ALIASES[app], phrase
    return None, None


def request(text):
    return _parse(text)[0]


def tool_request(text):
    """Resolve the complete suffix before reading any window or changing focus."""
    if type(text) is not str or len(text) > 224 or not text.isascii() or not text.isprintable():
        return None
    lead, sep, tools = " ".join(text.lower().split()).partition(" then open ")
    if not sep or not tools:
        return None
    title, phrase = _parse(lead)
    if not title:
        return None
    from . import tool_choices
    app = APPS[title][0].removesuffix(".exe")
    if app not in tool_choices.APPS:
        return None
    command = tool_choices.resolve(app, "open " + tools)
    routes = tool_choices.routes(app, command)
    if routes and all(owner == app for owner, _ in routes):
        return title, phrase, routes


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


@cache
def spoken_tools():
    """Use the five primary destinations for each supported running app."""
    from . import tool_choices
    pairs = []
    for spoken, command in voice_commands().items():
        title = command.removeprefix("Switch to ")
        app = APPS[title][0].removesuffix(".exe")
        if app not in tool_choices.APPS:
            continue
        for label, _ in tool_choices.choices(app, ""):
            text = command + " then open " + label
            lead = {"pcbnew": "switch to key cad", "eeschema": "switch to key cad schematic"}.get(app, spoken)
            tool = label.lower().replace("3d", "three d").removesuffix(" menu").removesuffix(" tab")
            phrase = lead + " then open " + tool
            if re.fullmatch("[a-z ]{2,80}", phrase) and tool_request(text):
                pairs.append((phrase, text))
    return tuple(pairs)


def preview(panel):
    if task := tool_request(panel.text.get()):
        from .navigation import LABELS
        title, phrase, routes = task
        scope = "Match one title locally." if phrase else "Find one running window."
        labels = " → ".join(LABELS[key] for _, key in routes)
        return panel.message("Switch to " + title + " and open tools?",
                             f"{scope} Restore if minimized, then open {labels} in that window.")
    name, phrase = _parse(panel.text.get())
    if name:
        scope = "Match one window title locally." if phrase else "Find one window."
        panel.message("Switch to " + name + "?", scope + " Restore if minimized. No startup or keystrokes.")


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


def _single(desktop, binaries, folders, stop, pattern=None):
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
                if ntpath.basename(path) not in binaries:
                    continue
                if not path.startswith(folders) or ntpath.normpath(path) != path:
                    raise ProbeError("named_unavailable")
                caption = None
                if pattern is not None:
                    caption = desktop.window_title(hwnd)
                    check()
                    if not pattern.search(" ".join(caption.lower().split())):
                        continue
        except ProbeError as error:
            if str(error) != "tabs_window":
                raise
            continue  # Other users, system windows and elevated processes.
        if found:
            raise ProbeError("switch_ambiguous")
        found = (pid, hwnd, thread, path, caption)
    if not found:
        raise ProbeError("switch_title_missing" if pattern is not None else "switch_missing")
    return found


def run(work, text, boundary, stop, *, tools=False):
    routes = ()
    if tools:
        from . import launch, navigation, voice_target
        task = tool_request(text)
        if not task:
            raise ProbeError("tabs_invalid_request")
        title, phrase, routes = task
        app = routes[0][0]
        spare = work.session.config["safety"]["max_batch"] - 1 - navigation.cost(routes)
        if spare < 0:
            raise ProbeError("sequence_limit")
    else:
        title, phrase = _parse(text)
    if (os.name != "nt" or not title or work.pid is not None or work.check is not None
            or not boundary or stop is None):
        raise ProbeError("tabs_window")
    desktop = named_window.Desktop()
    pattern = re.compile(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)") if phrase else None
    with target.caller(boundary[1]) as caller, ExitStack() as leases:
        folders = tuple(_folders(desktop, title))
        def current():
            return _single(desktop, APPS[title], folders, stop, pattern)
        identity = current()
        pid, hwnd, _, path, _ = identity
        check = leases.enter_context(target.bind(pid, hwnd))

        def verify(guard):
            guard.check()
            caller()
            if (work.pid is not None or work.check is not None or
                    ntpath.normcase(check.image_path() or "") != path or current() != identity):
                raise ProbeError("named_changed")
            guard.check()

        with DispatchGuard(boundary, stop, target_focus=hwnd) as guard:
            if routes:
                installed = leases.enter_context(launch.executable(app, desktop))
                if ntpath.normcase(installed) != path:
                    raise ProbeError("named_changed")
            verify(guard)
            if not desktop.ready(hwnd):
                if desktop.restorable(hwnd) is not True:
                    raise ProbeError("named_hidden")
                if routes:
                    if not spare:
                        raise ProbeError("sequence_limit")
                    spare -= 1
                guard.check()
                if not desktop.show_async(hwnd, 9):  # SW_RESTORE, once only
                    raise ProbeError("named_hidden")
                deadline = time.monotonic() + 2
                while not desktop.ready(hwnd):
                    guard.check()
                    check()
                    if time.monotonic() >= deadline:
                        raise ProbeError("named_hidden")
                    stop.wait(.025)
                verify(guard)
            if not desktop.ready(hwnd):
                raise ProbeError("named_hidden")
            named_window.focus_window(desktop, hwnd, stop, guard)
            verify(guard)
            if guard.boundary[1] != hwnd or not desktop.ready(hwnd):
                raise ProbeError("named_focus")
            if not routes:
                return title
            window = voice_target.capture(hwnd, tools=True)
            if not window:
                raise ProbeError("named_changed")
            leases.callback(window.close)
            if window.app != app or window.pid != pid or window.handle != hwnd:
                raise ProbeError("named_changed")
            verify(guard)
            active = guard.boundary

        # Keep the same input tick and process lease across both guards.
        # The caption can legitimately change once the first tool opens.
        def focused(nav_guard):
            verify(nav_guard)
            if nav_guard.boundary != active:
                raise ProbeError("named_focus")
            window.focus(nav_guard)

        work.discard()
        work.last_menu = work.tool_context = work.tab_context = work.app_replay = None
        return work._navigate((routes, False), pid, hwnd, window.verify, active, stop, focused, spare=spare)
