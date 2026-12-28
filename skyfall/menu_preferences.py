"""Guard the handoff from a picked app's menu to its settings dialog."""

import ctypes as c
from ctypes import wintypes as w
import re
import time

from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import helper_process


def _caption(hwnd):
    text = c.create_unicode_buffer(64)
    read = c.WinDLL("user32").GetWindowTextW
    read.argtypes = [w.HWND, w.LPWSTR, c.c_int]
    n = read(hwnd, text, len(text))
    return text.value if 0 < n < len(text)-1 else ""


_CAPTIONS = {name: (name.title(), "Application " + name.title(), "Program " + name.title())
             for name in ("settings", "preferences", "options")}


class MenuGuard(DispatchGuard):
    def __init__(self, boundary, stop, desktop, pid, editor):
        self.desktop, self.pid, self.editor = desktop, pid, editor
        self.command = None
        self.destination = editor
        if desktop.owner(editor, 4) or not desktop.shown(editor):
            raise ProbeError("tabs_window")
        if not desktop.enabled(editor):
            popup = desktop.owner(editor, 6)
            self.command = self.dialog_command(popup)
            if not self.command:
                raise ProbeError("tabs_window")
            self.destination = popup
        super().__init__(boundary, stop, target_focus=self.destination)

    def dialog_command(self, popup):
        d = self.desktop
        if (not popup or popup == self.editor or d.owner(popup, 4) != self.editor
                or d.owner(self.editor, 6) != popup or d.owner(self.editor, 4)
                or not d.shown(self.editor) or not d.shown(popup) or not d.enabled(popup)):
            return None
        owner, current = w.DWORD(), w.DWORD()
        thread = d.identity(self.editor, c.byref(owner))
        if (not thread or d.identity(popup, c.byref(current)) != thread
                or owner.value != self.pid or current.value != self.pid):
            return None
        caption = _caption(popup)
        return next((key for key, names in _CAPTIONS.items() if caption in names), None)

    def _allows_focus(self, hwnd):
        if (self.command and self.destination == self.editor and self.boundary[1] == self.editor
                and hwnd != self.editor and self.dialog_command(hwnd) == self.command):
            self.destination = hwnd
            return True
        return super()._allows_focus(hwnd)

    def check_dialog(self):
        if (self.destination == self.editor or not self.command or self.desktop.enabled(self.editor)
                or self.dialog_command(self.destination) != self.command):
            raise ProbeError("tabs_stale")

    def enter(self, program, run, limit, verify, progress):
        with helper_process(program, str(self.pid), str(self.editor), self.signal.key, run=run) as (child, receive):
            status, left = self.exchange(child, receive, limit, verify, progress)
            receive(cancelled=self.stop, eof=True)
        if status:
            return status, left
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            verify()
            if (self.destination != self.editor and not self.desktop.enabled(self.editor)
                    and self.boundary[1] == self.destination):
                self.check_dialog()
                self.dwell(.06)
                self.check_dialog()
                return None, left
            self.stop.wait(.015)
        return "uncertain", 0

    def exchange(self, child, receive, limit, verify, progress):
        """Charge for the checked route and invocation. Keep one move for the page."""
        if type(limit) is not int or not 3 <= limit <= 8 or self.command or self.destination != self.editor:
            raise ProbeError("tabs_invalid_request")
        verify()
        child.stdin.write(f"menu {limit}\n".encode("ascii"))
        child.stdin.flush()
        for moves in range(3):
            line = receive(cancelled=self.stop)
            verify()
            if line == "dispatched" and moves == 2 and self.command:
                return None, limit - moves
            if line in ("changed", "unavailable", "ambiguous", "interrupted", "uncertain"):
                return line, 0
            if line == "missing" and not moves:
                return "menu_missing", 0
            if moves == 0 and (step := re.fullmatch(r"inspect (tools|edit|settings|toolbar)", line)):
                caption = "Checking " + step[1].title()
            elif moves == 1 and (step := re.fullmatch(r"invoke (settings|preferences|options)", line)):
                caption = "Opening " + step[1].title()
            else:
                raise ProbeError("tabs_unverified")
            if progress:
                progress(moves + 1, None, caption)
            verify()
            if moves == 1:
                self.command = step[1]
            child.stdin.write(b"go\n")
            child.stdin.flush()
        raise ProbeError("tabs_unverified")
