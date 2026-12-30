"""User-authorized Windows startup. No search path, shell, files or model-generated arguments."""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
import time

from . import named_window, store_apps, target, win_trust
from .interruption import DispatchGuard, input_boundary
from .ollama import ProbeError


@dataclass(frozen=True)
class Application:
    title: str
    publisher: str
    product: str
    spoken: str
    aliases: tuple = ()


MS = "Microsoft Corporation"
KICAD = "KICAD SERVICES CORPORATION"
CATALOG = {
    "mspaint": Application("Paint", MS, "paint", "paint", ("ms paint", "microsoft paint")),
    "notepad": Application("Notepad", MS, "notepad", "notepad", ("windows notepad",)),
    "chrome": Application("Chrome", "Google LLC", "google chrome", "chrome", ("google chrome",)),
    "msedge": Application("Edge", MS, "microsoft edge", "edge", ("microsoft edge",)),
    "code": Application("VS Code", MS, "visual studio code", "vs code", ("visual studio code", "vscode")),
    "pcbnew": Application("KiCad PCB Editor", KICAD, "kicad eda", "key cad p c b editor"),
    "eeschema": Application("KiCad Schematic Editor", KICAD, "kicad eda", "key cad schematic editor"),
    "winword": Application("Word", MS, "microsoft office", "word", ("microsoft word",)),
    "excel": Application("Excel", MS, "microsoft office", "excel", ("microsoft excel",)),
    "powerpnt": Application("PowerPoint", MS, "microsoft office", "power point", ("microsoft powerpoint",)),
    "onenote": Application("OneNote", MS, "microsoft onenote", "one note", ("microsoft onenote",)),
    "vlc": Application("VLC", "VideoLAN", "vlc media player", "v l c", ("vlc media player",)),
    "audacity": Application("Audacity", "MuseCY SM Ltd", "audacity", "audacity"),
    "explorer": Application("File Explorer", "Microsoft Windows", "microsoft® windows® operating system",
                            "file explorer", ("windows explorer",)),
}
ALIASES = {name: app for app, entry in CATALOG.items()
           for name in (entry.title.lower(), entry.spoken, *entry.aliases)}


def request(text):
    """An explicit app verb may include a supported, same-app menu sequence."""
    if type(text) is not str or not text.isascii() or not text.isprintable() or len(text) > 240:
        return None
    from .explorer_goals import sequence_file
    if sequence_file(text):
        return None
    text = " ".join(text.lower().split())
    command, *tail = re.split(r",? (?:and then|then|and) ", text, maxsplit=1)
    match = re.fullmatch(r"(?:please )?(?:start|launch|open|bring up) ([a-z ]+?)[.!]?", command)
    if not match or not (app := ALIASES.get(match[1])):
        return None
    if not tail:
        return app, ""
    from .editors import ambiguous_explorer
    if app == "code" and ambiguous_explorer(text):
        return None
    from .navigation import plan
    if app in named_window.APPS and plan(tail[0], app+".exe"):
        return app, tail[0]
    return None


def verified(app, path, handle):
    """Require both the trusted publisher and the expected product in that signed image."""
    expected = CATALOG[app]
    original = "electron.exe" if app == "code" else app + ".exe"
    return (win_trust.publisher(path, handle) == expected.publisher and
            win_trust.version_identity(path) == (original, expected.product))


@contextmanager
def executable(app, desktop):
    if app in store_apps.APPS:
        # Windows owns the package files. Pin the resolved version and
        # check it again immediately before activation and on window bind.
        yield Path(store_apps.path(app, desktop.folder(named_window.PROGRAMS)))
        return
    try:
        paths = [Path(p) for p in dict.fromkeys(named_window._paths(app, desktop.folder)) if Path(p).is_file()]
        if not paths:
            raise ProbeError("launch_missing")
        if len(paths) != 1:
            raise ProbeError("launch_ambiguous")
        path, = paths
        with win_trust.locked_image(path) as handle:
            if not verified(app, path, handle):
                raise ProbeError("launch_untrusted")
            yield path
    except (AttributeError, ValueError, OSError) as error:
        raise ProbeError("launch_untrusted") from error


def application_environment():
    return {key: value for key, value in os.environ.items()
            if not key.upper().startswith(("ELECTRON_", "VSCODE_", "NODE_", "COR_", "CORECLR_", "DOTNET_"))}


def _spawn(path):
    # Start in the installed directory. No shell verbs, URLs, documents,
    # macros, supplied options or inherited Electron development hooks.
    env = application_environment()
    try:
        return subprocess.Popen([str(path)], executable=str(path), cwd=str(path.parent), env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                close_fds=True, shell=False)
    except OSError as error:
        raise ProbeError("launch_failed") from error


class WindowAppeared(ProbeError):
    """A single ready window appeared before any startup was dispatched."""

    def __init__(self, identity):
        super().__init__("named_changed")
        self.identity = identity


def _absent(desktop, app, paths, stop):
    try:
        identity = named_window._single(desktop, app, paths, stop)
    except ProbeError as error:
        if str(error) == "named_missing":
            return
        raise
    raise WindowAppeared(identity)


def _shell_pid(desktop, path):
    """Never start a replacement Windows shell. Explorer usually delegates to the running shell."""
    import ctypes as c
    from ctypes import wintypes as w
    shell = desktop.shell()
    pid = w.DWORD()
    if not shell or not desktop.identity(shell, c.byref(pid)):
        raise ProbeError("launch_untrusted")
    with target.bind(pid.value, shell) as check:
        if Path(check.image_path() or "") != path:
            raise ProbeError("launch_untrusted")
    return pid.value


def _wait(desktop, app, path, allowed, boundary, stop):
    """Wait only for the original verified process, with the same physical input clock."""
    import ctypes as c
    from ctypes import wintypes as w
    started = time.monotonic()
    deadline = started + 15
    last, since = None, None
    while time.monotonic() < deadline:
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        tick, focus = input_boundary()
        if tick != boundary[0]:
            raise ProbeError("tabs_cancelled")
        if focus != boundary[1]:
            pid = w.DWORD()
            if not desktop.identity(focus, c.byref(pid)) or pid.value not in allowed:
                raise ProbeError("tabs_cancelled")
        try:
            identity = named_window._single(desktop, app, {str(path).lower()}, stop)
        except ProbeError as error:
            if str(error) not in ("named_missing", "named_hidden"):
                raise
            identity = None
        if identity and identity[0] not in allowed:
            raise ProbeError("launch_handoff")
        now = time.monotonic()
        # Give a slow first window time to settle. Extend only with live
        # evidence from the authorized PID, never just because time elapsed.
        # A splash may own focus while the main editor is still hidden.
        if now >= started + 14 and (identity or focus != boundary[1]):
            deadline = started + 30
        if now >= deadline:
            break
        if identity != last:
            last, since = identity, now
        if identity and focus in (boundary[1], identity[1]) and now-since >= .25:
            if stop.is_set() or input_boundary() != (tick, focus):
                raise ProbeError("tabs_cancelled")
            return identity
        stop.wait(.04)
    raise ProbeError("launch_timeout")


def open_only(app, origin, stop, *, foreground=None, activate=None):
    """One named launch or switch. No typing, clicks, or queued follow-up actions."""
    desktop = named_window.Desktop()
    def current():
        if stop.is_set() or input_boundary()[1] != (origin if foreground is None else foreground):
            raise ProbeError("tabs_cancelled")

    current()
    with target.caller(origin) as caller, executable(app, desktop) as path:
        paths = {str(path).lower()}
        def ready():
            caller()
            current()
        try:
            existing = named_window._single(desktop, app, paths, stop)
        except ProbeError as error:
            if app == "mspaint" and str(error) in ("named_ambiguous", "named_hidden"):
                # Generated drawings each have a window. For an open-only request,
                # bring the frontmost available Paint forward without editing it.
                for _, hwnd, _ in named_window._matching(desktop, app, paths, stop):
                    if not desktop.ready(hwnd) and not desktop.restorable(hwnd):
                        continue
                    ready()
                    if desktop.restorable(hwnd):
                        desktop.show_async(hwnd, 9)
                    desktop.activate(hwnd)
                    for _ in range(20):
                        if stop.wait(.05):
                            raise ProbeError("tabs_cancelled")
                        if desktop.ready(hwnd) and input_boundary()[1] == hwnd:
                            return CATALOG[app].title
                    raise ProbeError("named_focus")
            if str(error) != "named_missing":
                raise
            existing = None
        if existing:
            with named_window.select(app, stop, expected_path=path) as window:
                if window[:2] != existing[:2]:
                    raise ProbeError("named_changed")
                window[2](stop)
                ready()
                if not desktop.activate(existing[1]):
                    raise ProbeError("named_focus")
                pid = existing[0]
        elif app in store_apps.APPS:
            with store_apps.manager() as start_store:
                if Path(store_apps.path(app, desktop.folder(named_window.PROGRAMS))) != path:
                    raise ProbeError("named_changed")
                ready()
                pid = start_store(app)
        else:
            shell = _shell_pid(desktop, path) if app == "explorer" else None
            ready()
            pid = _spawn(path).pid
            if shell:
                pid = shell
        # Observe only after dispatch. Windows can briefly focus a splash or
        # shell broker. A pointer move cannot undo an already dispatched launch.
        deadline = time.monotonic() + 12
        while not stop.is_set() and time.monotonic() < deadline:
            try:
                found = named_window._single(desktop, app, paths, stop)
                if (activate and existing is None and found[0] == pid
                        and input_boundary()[1] == foreground and found[1] != foreground):
                    activate(desktop, found[1], stop)
                if (found[0] == pid and input_boundary()[1] == found[1]
                        and (existing is None or existing == found)):
                    return CATALOG[app].title
            except ProbeError as error:
                if str(error) not in ("named_missing", "named_hidden", "tabs_input_unavailable"):
                    raise
            stop.wait(.06)
    raise ProbeError("tabs_cancelled" if stop.is_set() else "launch_timeout")


def start(app, boundary, stop):
    """One launch at most. A stop never kills an app that may now contain user work."""
    if os.name != "nt" or app not in CATALOG or not boundary or stop.is_set():
        raise ProbeError("tabs_cancelled")
    desktop = named_window.Desktop()
    with target.caller(boundary[1]) as panel, executable(app, desktop) as path:
        return _start_checked(app, desktop, path, boundary, stop, panel)


def _start_checked(app, desktop, path, boundary, stop, verify_source):
    """Caller holds the image lock or Store path, and the original panel lease."""
    with DispatchGuard(boundary, stop) as guard:
        allowed = {_shell_pid(desktop, path)} if app == "explorer" else set()
        _absent(desktop, app, set(named_window._paths(app, desktop.folder)), stop)
        verify_source()
        guard.check()
    # After CreateProcess, foreground transitions are legal only for this
    # new PID (or the verified Explorer shell). Do not use the generic
    # foreground watcher while the new app creates its splash window.
    if stop.is_set() or input_boundary() != boundary:
        raise ProbeError("tabs_cancelled")
    if app in store_apps.APPS:
        with store_apps.manager() as activate:
            if Path(store_apps.path(app, desktop.folder(named_window.PROGRAMS))) != path:
                raise ProbeError("named_changed")
            _absent(desktop, app, {str(path).lower()}, stop)
            verify_source()
            if stop.is_set() or input_boundary() != boundary:
                raise ProbeError("tabs_cancelled")
            allowed.add(activate(app))
    else:
        child = _spawn(path)
        allowed.add(child.pid)
    return _wait(desktop, app, path, allowed, boundary, stop)


@contextmanager
def acquire(app, boundary, stop, *, allow_start, preferences=False, browser_route=None):
    """Only an absent window can lead to startup. Never replay a failed action."""
    launched = False
    with ExitStack() as stack:
        try:
            window = stack.enter_context(named_window.select(app, stop, preferences=preferences))
        except ProbeError as error:
            if str(error) == "named_ambiguous" and browser_route and app in ("chrome", "msedge"):
                window = stack.enter_context(named_window.select_browser_pair(app, boundary, stop, *browser_route))
            elif str(error) == "named_missing" and allow_start is True:
                pid, handle, _ = start(app, boundary, stop)
                launched = True
                window = stack.enter_context(named_window.select(app, stop))
                if window[:2] != (pid, handle):
                    raise ProbeError("named_changed")
            else:
                raise
        yield window, launched
