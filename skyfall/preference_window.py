"""Cross the modal boundary only for KiCad's own verified Preferences window."""
import ctypes as c
from ctypes import wintypes as w
import subprocess
import time

from .editors import DESTINATIONS
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import compiled_helper


def _class(desktop, hwnd):
    name = c.create_unicode_buffer(64)
    if hwnd and desktop.window_class(hwnd, name, len(name)):
        return name.value


def dialog(desktop, editor, pid, handle):
    """A candidate must be the editor's enabled modal, in the original thread and process."""
    if not handle or handle == editor or desktop.owner(handle, 4) != editor:
        return False
    owner, current = w.DWORD(), w.DWORD()
    thread = desktop.identity(editor, c.byref(owner))
    if (not thread or desktop.identity(handle, c.byref(current)) != thread or owner.value != pid
            or current.value != pid or not desktop.visible(handle) or not desktop.enabled(handle)
            or desktop.iconic(handle) or _class(desktop, handle) != "#32770"
            or _class(desktop, editor) != "wxWindowNR"):
        return False
    text = c.create_unicode_buffer(64)
    get_title = c.WinDLL("user32").GetWindowTextW
    get_title.argtypes = [w.HWND, w.LPWSTR, c.c_int]
    return get_title(handle, text, len(text)) == len("Preferences") and text.value == "Preferences"


class PreferencesGuard(DispatchGuard):
    def __init__(self, boundary, stop, desktop, pid, handle):
        self.desktop, self.pid, self.editor = desktop, pid, handle
        self.opening = False
        self.destination = handle
        self.needs_menu = False
        if _class(desktop, handle) == "#32770":
            self.editor = desktop.owner(handle, 4)
        elif _class(desktop, handle) == "wxWindowNR" and not desktop.owner(handle, 4):
            if desktop.enabled(handle):
                self.needs_menu = True
            else:
                self.destination = desktop.owner(handle, 6)  # GW_ENABLEDPOPUP
        else:
            raise ProbeError("tabs_window")
        if not self.needs_menu and not self.valid(self.destination):
            raise ProbeError("tabs_window")
        super().__init__(boundary, stop, target_focus=self.destination)

    def valid(self, hwnd):
        return dialog(self.desktop, self.editor, self.pid, hwnd)

    @staticmethod
    def menu_cost(app):
        return DESTINATIONS[app]["preferences"].cost

    def _allows_focus(self, hwnd):
        if self.opening and self.boundary[1] == self.editor and hwnd != self.editor:
            if self.valid(hwnd):
                self.destination = hwnd
                self.opening = False
                return True
            return False
        return super()._allows_focus(hwnd)

    def enter_preferences(self, run, app, limit, verify):
        cost = self.menu_cost(app)
        if limit <= cost:
            return "limit", 0
        with compiled_helper(run, "EditorNav") as helper:
            verify()
            self.opening = True
            try:
                result = subprocess.run([helper, str(self.pid), str(self.editor), app, "preferences", self.signal.key],
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
            except subprocess.TimeoutExpired:
                return "uncertain", 0
            verify()
            if result.returncode or result.stdout.strip() != b"opened":
                return "uncertain", 0
        deadline = time.monotonic() + .8
        while self.opening and time.monotonic() < deadline:
            self.stop.wait(.015)
            verify()
        if self.opening or not self.valid(self.destination):
            return "unavailable", 0
        return None, limit - cost
