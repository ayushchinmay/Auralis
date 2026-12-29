"""One shortcut turn's original window, independent of later popup focus."""

from contextlib import ExitStack, contextmanager
import ctypes as c
from ctypes import wintypes as w
import ntpath
import os
from pathlib import Path
from threading import RLock

from . import named_window, target
from .ollama import ProbeError


_VOICE_IMAGES = {app + ".exe": app for app in ("chrome", "msedge", "code")}
_KICAD = ("pcbnew", "eeschema")
_TOOL_IMAGES = _VOICE_IMAGES | {app + ".exe": app for app in ("winword", "excel", "powerpnt", *_KICAD)}
_CLASSES = frozenset(named_window.APPS[app][0] for app in _TOOL_IMAGES.values())
_NATIVE_ERRORS = (OSError, ValueError, c.ArgumentError)
_HWND_LIMIT = min(2**63, 1 << (8 * c.sizeof(w.HWND)))


def _modal(desktop, hwnd, pid, thread):
    """A disabled KiCad editor must still own its enabled dialog on the same thread."""
    if desktop.enabled(hwnd) or desktop.owner(hwnd, 4) or not desktop.shown(hwnd):
        return False
    dialog = desktop.owner(hwnd, 6)  # GW_ENABLEDPOPUP
    child, name = w.DWORD(), c.create_unicode_buffer(128)
    return (dialog and dialog != hwnd and desktop.owner(dialog, 4) == hwnd
            and desktop.identity(dialog, c.byref(child)) == thread and child.value == pid
            and desktop.window_class(dialog, name, len(name)) and name.value == "#32770"
            and desktop.enabled(dialog) and desktop.shown(dialog))


def _identity(desktop, hwnd, *, allow_modal=False):
    pid = w.DWORD()
    thread = desktop.identity(hwnd, c.byref(pid))
    name = c.create_unicode_buffer(128)
    if (not thread or not pid.value or not desktop.window_class(hwnd, name, len(name))
            or name.value not in _CLASSES):
        raise ProbeError("named_changed")
    if not desktop.ready(hwnd) and not (allow_modal and name.value == named_window.WX
                                        and _modal(desktop, hwnd, pid.value, thread)):
        raise ProbeError("named_changed")
    return pid.value, thread, name.value


class Target:
    """Retain the process handle until the popup or its worker ends this turn."""

    def __init__(self, desktop, app, hwnd, identity, path, check, lease):
        self._desktop, self._app, self._hwnd = desktop, app, hwnd
        self._identity, self._path = identity, path
        self._check, self._lease = check, lease
        self._focused = False
        self._lock = RLock()

    @property
    def app(self):
        return self._app

    @property
    def pid(self):
        return self._identity[0]

    @property
    def handle(self):
        return self._hwnd

    def verify(self, stop):
        with self._lock:
            if self._check is None:
                raise ProbeError("named_changed")
            try:
                if stop is not None and stop.is_set():
                    raise ProbeError("tabs_cancelled")
                self._check()
                # Native KiCad guards pass None after opening a dialog and
                # validate that destination separately. Never focus a modal
                # or allow it to substitute for a ready editor before input.
                modal = stop is None and self._focused and self.app in _KICAD
                if (ntpath.normcase(self._check.image_path() or "") != self._path
                        or _identity(self._desktop, self.handle, allow_modal=modal) != self._identity):
                    raise ProbeError("named_changed")
            except ProbeError:
                self.close()
                raise
            except _NATIVE_ERRORS:
                self.close()
                raise ProbeError("named_changed") from None

    def focus(self, guard):
        with self._lock:
            self._focused = False
            self.verify(guard.stop)
            try:
                named_window.focus_window(self._desktop, self.handle, guard.stop, guard)
            except (ProbeError, *_NATIVE_ERRORS):
                self.close()
                raise
            self.verify(guard.stop)
            self._focused = True

    @contextmanager
    def trusted_image(self, stop):
        """Check the exact file off the Tk thread before handing over focus."""
        from . import launch, win_trust

        self.verify(stop)
        with ExitStack() as stack:
            try:
                path = Path(self._path)
                handle = stack.enter_context(win_trust.locked_image(path))
                if not launch.verified(self.app, path, handle):
                    raise ProbeError("launch_untrusted")
            except _NATIVE_ERRORS:
                raise ProbeError("launch_untrusted") from None
            self.verify(stop)
            yield

    def close(self):
        with self._lock:
            self._path = self._check = None
            self._lease.close()


def capture(hwnd: int, *, tools=False) -> Target | None:
    """Only the typed bar can opt into Office and KiCad editor classes.

    Caller checks the foreground HWND on both sides of this operation.
    Never discover a replacement by app name. A second window in the very
    same process is allowed and is never inspected.
    """
    if os.name != "nt" or type(tools) is not bool or type(hwnd) is not int or not 0 < hwnd < _HWND_LIMIT:
        return None
    try:
        desktop = named_window.Desktop()
        identity = _identity(desktop, hwnd)
        if not tools and identity[2] != named_window.CHROMIUM:
            return None
        with ExitStack() as stack:
            check = stack.enter_context(target.bind(identity[0], hwnd))
            path = ntpath.normcase(check.image_path() or "")
            app = (_TOOL_IMAGES if tools else _VOICE_IMAGES).get(ntpath.basename(path))
            if (not app or identity[2] != named_window.APPS[app][0]
                    or path not in named_window._paths(app, desktop.folder)):
                return None
            if _identity(desktop, hwnd) != identity:
                return None
            return Target(desktop, app, hwnd, identity, path, check, stack.pop_all())
    except (ProbeError, *_NATIVE_ERRORS):
        return None
