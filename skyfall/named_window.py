"""Short-lived identity for one explicitly named, already running Windows app.

Discovery uses window class, ownership and executable identity. Reusing
Preferences also checks the owned dialog caption. The optional browser
pair check classifies the native Task Manager before any focus transfer.
A pinned follow-up defers that check to the measurement helper.
"""
from contextlib import contextmanager
from functools import partial
from typing import Callable, NamedTuple
import ctypes as c
from ctypes import wintypes as w
import ntpath
import os
import time

from . import store_apps
from .ollama import ProbeError
from .target import bind


# Same standard locations as the native navigation helpers. Resolve the
# known folders through Windows, not PATH, an app alias or a user command.
PROGRAMS, X86, LOCAL, WINDOWS = 0x26, 0x2a, 0x1c, 0x24
CHROMIUM = "Chrome_WidgetWin_1"
WX = "wxWindowNR"
APPS = {
    "chrome": (CHROMIUM, r"Google\Chrome\Application\chrome.exe"),
    "msedge": (CHROMIUM, r"Microsoft\Edge\Application\msedge.exe"),
    "code": (CHROMIUM, r"Microsoft VS Code\Code.exe"),
    "pcbnew": (WX, r"KiCad\10.0\bin\pcbnew.exe"),
    "eeschema": (WX, r"KiCad\10.0\bin\eeschema.exe"),
    "winword": ("OpusApp", r"Microsoft Office\root\Office16\WINWORD.EXE"),
    "excel": ("XLMAIN", r"Microsoft Office\root\Office16\EXCEL.EXE"),
    "powerpnt": ("PPTFrameClass", r"Microsoft Office\root\Office16\POWERPNT.EXE"),
    "vlc": ("Qt5QWindowIcon", r"VideoLAN\VLC\vlc.exe"),
    "audacity": (WX, r"Audacity\Audacity.exe"),
}
# A match here authorizes window selection only. The menu helpers have
# separate, smaller sets of applications and actions.
WINDOWS_APPS = {
    **APPS,
    **{app: (category, relative) for app, (_, category, relative) in store_apps.APPS.items()},
    "onenote": ("Framework::CFrame", r"Microsoft Office\root\Office16\ONENOTE.EXE"),
    "explorer": ("CabinetWClass", "explorer.exe"),
}


def _paths(app, folder):
    if app in store_apps.APPS:
        yield store_apps.path(app, folder(PROGRAMS))
        return
    relative = WINDOWS_APPS[app][1]
    for source in ((WINDOWS,) if app == "explorer" else (PROGRAMS, X86, LOCAL)):
        if source == LOCAL and app not in ("chrome", "msedge", "code"):
            continue
        base = folder(source)
        if base and ntpath.isabs(base):
            if source == LOCAL and app == "code":
                base = ntpath.join(base, "Programs")
            yield ntpath.normcase(ntpath.join(base, relative))


class Desktop:
    def __init__(self):
        def api(fn, result, *args):
            fn.restype, fn.argtypes = result, args
            return fn

        user, shell, kernel, dwm = (c.WinDLL(name, use_last_error=True) for name in
                                     ("user32", "shell32", "kernel32", "dwmapi"))
        self.visit = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        tid = api(kernel.GetCurrentThreadId, w.DWORD)()
        self.desktop = api(user.GetThreadDesktop, w.HANDLE, w.DWORD)(tid)
        if not self.desktop:
            raise ProbeError("named_unavailable")
        self.enum = api(user.EnumDesktopWindows, w.BOOL, w.HANDLE, self.visit, w.LPARAM)
        self.visible = api(user.IsWindowVisible, w.BOOL, w.HWND)
        self.enabled = api(user.IsWindowEnabled, w.BOOL, w.HWND)
        self.iconic = api(user.IsIconic, w.BOOL, w.HWND)
        self.show_async = api(user.ShowWindowAsync, w.BOOL, w.HWND, c.c_int)
        self.caption = api(user.GetWindowTextW, c.c_int, w.HWND, w.LPWSTR, c.c_int)
        self.owner = api(user.GetWindow, w.HWND, w.HWND, w.UINT)
        self.window_class = api(user.GetClassNameW, c.c_int, w.HWND, w.LPWSTR, c.c_int)
        self.identity = api(user.GetWindowThreadProcessId, w.DWORD, w.HWND, c.POINTER(w.DWORD))
        self.attribute = api(dwm.DwmGetWindowAttribute, c.c_long, w.HWND, w.DWORD, c.c_void_p, w.DWORD)
        self.known_folder = api(shell.SHGetFolderPathW, c.c_long, w.HWND, c.c_int, w.HANDLE, w.DWORD, w.LPWSTR)
        self.activate = api(user.SetForegroundWindow, w.BOOL, w.HWND)
        self.shell = api(user.GetShellWindow, w.HWND)

    def folder(self, source):
        path = c.create_unicode_buffer(260)
        if self.known_folder(None, source, None, 0, path) == 0:
            return path.value

    def roots(self, category, *, include_hidden=False):
        candidates = []
        failures = []
        count = 0

        @self.visit
        def collect(hwnd, _):
            nonlocal count
            try:
                count += 1
                if count > 4096:
                    return False
                if include_hidden or (self.visible(hwnd) and not self.owner(hwnd, 4)):  # GW_OWNER
                    name = c.create_unicode_buffer(128)
                    # FindWindow treats class names case-insensitively. Count
                    # all candidates when checking a hidden singleton.
                    if (category is None and not include_hidden) or self.window_class(hwnd, name, len(name)) and (
                            name.value == category or include_hidden and name.value.casefold() == category.casefold()):
                        pid = w.DWORD()
                        thread = self.identity(hwnd, c.byref(pid))
                        if not thread or not pid.value or len(candidates) >= 128:
                            return False
                        candidates.append((pid.value, hwnd, thread))
                return True
            except Exception:
                failures.append(True)
                return False

        if not self.enum(self.desktop, collect, 0) or failures:
            raise ProbeError("named_unavailable")
        return candidates

    def uncloaked(self, hwnd):
        cloaked = w.DWORD()
        return (self.visible(hwnd) and
                self.attribute(hwnd, 14, c.byref(cloaked), c.sizeof(cloaked)) == 0
                and not cloaked.value)

    def shown(self, hwnd):
        return not self.iconic(hwnd) and self.uncloaked(hwnd)

    def restorable(self, hwnd):
        return bool(self.iconic(hwnd) and self.enabled(hwnd) and not self.owner(hwnd, 4)
                    and self.uncloaked(hwnd))

    def window_title(self, hwnd):
        buf = c.create_unicode_buffer(1025)
        length = self.caption(hwnd, buf, len(buf))
        if length >= len(buf)-1:
            raise ProbeError("named_unavailable")
        return buf.value

    def ready(self, hwnd):
        return self.enabled(hwnd) and not self.owner(hwnd, 4) and self.shown(hwnd)


def _matching(desktop, app, paths, stop):
    for candidate in desktop.roots(WINDOWS_APPS[app][0]):
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        pid, hwnd, _ = candidate
        with bind(pid, hwnd) as check:
            path = check.image_path()
            if not path:
                raise ProbeError("named_unavailable")
            if ntpath.basename(path).lower() != app + ".exe":
                continue
            if ntpath.normcase(path) not in paths:
                raise ProbeError("named_unavailable")
            if app in store_apps.APPS and not store_apps.matches(app, path, check.package_identity()):
                raise ProbeError("launch_untrusted")
            yield candidate


def _single(desktop, app, paths, stop, *, preferences=False):
    found = None
    for candidate in _matching(desktop, app, paths, stop):
        if found is not None:
            raise ProbeError("named_ambiguous")
        found = candidate
    if not found:
        raise ProbeError("named_missing")
    if not desktop.ready(found[1]):
        # Only a request for a specific preference may reuse the
        # disabled editor's existing modal. Keep every other command blocked.
        if preferences is True and app in ("pcbnew", "eeschema", "audacity"):
            from .preference_window import dialog
            if app == "audacity":
                from .menu_preferences import audio_dialog as dialog
            pid, editor, thread = found
            modal = desktop.owner(editor, 6)  # GW_ENABLEDPOPUP
            if (not desktop.enabled(editor) and not desktop.owner(editor, 4) and desktop.shown(editor)
                    and dialog(desktop, editor, pid, modal) and desktop.shown(modal)):
                return pid, modal, thread
        raise ProbeError("named_hidden")
    return found


def browser_group(desktop, app, path, stop):
    """Explicit title search only. Keep a stable order even after focus changes."""
    if app not in ("chrome", "msedge") or stop.is_set():
        raise ProbeError("tabs_cancelled")
    group = []
    for candidate in _matching(desktop, app, {ntpath.normcase(path)}, stop):
        if len(group) >= 4 or not desktop.ready(candidate[1]):
            raise ProbeError("named_ambiguous")
        group.append(candidate)
    return tuple(sorted(group))


@contextmanager
def select(app, stop, *, expected_path=None, preferences=False):
    """Hold the process through interpretation, focus transfer and verification."""
    if os.name != "nt" or app not in WINDOWS_APPS or stop is None or stop.is_set():
        raise ProbeError("tabs_cancelled")
    desktop = Desktop()
    paths = set(_paths(app, desktop.folder))
    identity = _single(desktop, app, paths, stop, preferences=preferences)
    pid, hwnd, _ = identity
    with bind(pid, hwnd) as check:
        if expected_path is not None:
            paths = {ntpath.normcase(expected_path)}
            if ntpath.normcase(check.image_path() or "") not in paths:
                raise ProbeError("named_changed")

        def verify(signal):
            check()
            # A successful dispatch may disable the editor or open a second
            # top-level window. Require uniqueness only BEFORE acting.
            if signal is not None:
                if signal.is_set():
                    raise ProbeError("tabs_cancelled")
                if (_single(desktop, app, paths, signal, preferences=preferences) != identity or
                        ntpath.normcase(check.image_path() or "") not in paths):
                    raise ProbeError("named_changed")

        yield pid, hwnd, verify, partial(focus_window, desktop, hwnd, stop)


class TaskManagerWindow(NamedTuple):
    """Only issued for the native Task Manager in a verified two-window lease."""
    pid: int
    handle: int
    verify: Callable
    focus: Callable


class PendingTabRead(NamedTuple):
    """Pinned handles only. No focus capability before native classification."""
    pid: int
    handle: int
    verify: Callable
    other: int


@contextmanager
def select_browser_pair(app, boundary, stop, run, routes, *, expected_path=None, manager=(), defer_read=False):
    """An existing native Task Manager can look like a second browser root."""
    import subprocess
    from . import nav_process
    from .interruption import DispatchGuard
    from .windows import compiled_helper
    if (app not in ("chrome", "msedge") or boundary is None or not routes
            or any(owner != app for owner, _ in routes)):
        raise ProbeError("named_ambiguous")
    desktop = Desktop()
    paths = set(_paths(app, desktop.folder))
    if expected_path is not None:
        path = ntpath.normcase(expected_path)
        if path not in paths:
            raise ProbeError("named_changed")
        paths = {path}

    def snapshot(signal):
        pair = tuple(sorted(_matching(desktop, app, paths, signal)))
        if (len(pair) != 2 or pair[0][0] != pair[1][0] or pair[0][2] != pair[1][2]
                or pair[0][1] == pair[1][1] or not all(desktop.ready(item[1]) for item in pair)):
            raise ProbeError("named_ambiguous")
        return pair

    pair = snapshot(stop)
    (pid, first, _), (_, second, _) = pair
    with bind(pid, first) as left, bind(pid, second) as right:
        def verify(signal):
            left()
            right()
            if signal is not None and snapshot(signal) != pair:
                raise ProbeError("named_changed")

        if manager or defer_read:
            if tuple(routes) != ((app, "tasks"),) or (manager and manager not in ((pid, first), (pid, second))):
                raise ProbeError("named_changed")
            # For a new question neither handle is trusted as the manager yet.
            candidate = manager[1] if manager else first
            yield PendingTabRead(pid, candidate, verify, second if first == candidate else first)
            return

        with DispatchGuard(boundary, stop) as guard, compiled_helper(run, "BrowserNav") as program:
            verify(stop)
            guard.check()
            try:
                result = nav_process.run([program, str(pid), str(first), app, "taskpair", guard.signal.key, str(second)],
                                         stop=stop, timeout=4)
            except subprocess.TimeoutExpired:
                raise ProbeError("named_ambiguous") from None
            guard.check()
            reply = result.stdout.strip()
            if result.returncode != 0 or reply not in (b"first", b"second"):
                raise ProbeError("named_ambiguous")
            verify(stop)
        tasks = len(routes) == 1 and routes[0][1] == "tasks"
        hwnd = first if (reply == b"first") == tasks else second
        window = pid, hwnd, verify, partial(focus_window, desktop, hwnd, stop)
        yield TaskManagerWindow(*window) if tasks else window


def focus_window(desktop, hwnd, stop, guard, *, previous=None):
    """Hand off focus to the checked window, preserving the physical input clock."""
    guard.check()
    if guard.boundary[1] == hwnd:
        return
    if previous is None:
        caller = w.DWORD()
        if (not desktop.identity(guard.boundary[1], c.byref(caller)) or caller.value != os.getpid()):
            raise ProbeError("named_focus")
    else:
        # A sequence retains the preceding window lease. Never adopt
        # an unrelated foreground window as the source of the handoff.
        _, source, verify_previous, _ = previous
        if guard.boundary[1] != source:
            raise ProbeError("named_focus")
        verify_previous(stop)
    guard.check()
    if not desktop.activate(hwnd):
        raise ProbeError("named_focus")
    until = time.monotonic() + .45
    while time.monotonic() < until:
        guard.check()
        if guard.boundary[1] == hwnd:
            return
        stop.wait(.01)
    raise ProbeError("named_focus")
