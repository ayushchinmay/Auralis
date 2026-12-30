"""Guard the handoff from a picked app's menu to its settings dialog."""

import ctypes as c
from dataclasses import dataclass
from ctypes import wintypes as w
import re
import secrets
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


def audio_dialog(desktop, editor, pid, popup):
    from .editors import AUDACITY_CAPTIONS
    from .preference_window import _class
    if (not _owned(desktop, editor, pid, popup) or _class(desktop, editor) != "wxWindowNR"
            or _class(desktop, popup) != "#32770"):
        return False
    return _caption(popup) in AUDACITY_CAPTIONS


def _owned(d, editor, pid, popup):
    if (not popup or popup == editor or d.owner(popup, 4) != editor or d.owner(editor, 6) != popup
            or d.owner(editor, 4) or not d.shown(editor) or not d.shown(popup) or not d.enabled(popup)):
        return False
    owner, current = w.DWORD(), w.DWORD()
    thread = d.identity(editor, c.byref(owner))
    return bool(thread and d.identity(popup, c.byref(current)) == thread and owner.value == pid and current.value == pid)


@dataclass(frozen=True, repr=False)
class DialogRef:
    lease: object
    pid: int
    editor: int
    popup: int
    thread: int
    caption: str

    @classmethod
    def capture(cls, guard, lease):
        guard.check_dialog()
        hwnd = guard.destination
        pid = w.DWORD()
        thread = guard.desktop.identity(hwnd, c.byref(pid))
        caption = _caption(hwnd)
        if not thread or pid.value != guard.pid or caption not in _CAPTIONS.get(guard.command, ()):
            raise ProbeError("tabs_stale")
        return cls(lease, guard.pid, guard.editor, hwnd, thread, caption)

    def matches(self, guard, lease):
        return (self.lease is lease and self.editor == guard.editor and self.pid == guard.pid
                and self.popup == guard.destination and self == self.capture(guard, lease))


@dataclass(frozen=True, repr=False)
class MenuTrail:
    """Volatile search order for a single verified connection. Never a grant."""
    lease: object
    pid: int
    editor: int
    created: float
    scope: str
    tags: tuple


class MenuGuard(DispatchGuard):
    def __init__(self, boundary, stop, desktop, pid, editor, *, audacity=False):
        self.audacity = audacity
        picked = editor
        if audacity and desktop.owner(picked, 4):
            editor = desktop.owner(picked, 4)
            if not audio_dialog(desktop, editor, pid, picked) or desktop.enabled(editor):
                raise ProbeError("tabs_window")
        self.desktop, self.pid, self.editor = desktop, pid, editor
        self.command = None
        self.preferred = self.heading = None
        self.scope = None
        self.prior = self.trail = ()
        self.destination = editor
        if desktop.owner(editor, 4) or not desktop.shown(editor):
            raise ProbeError("tabs_window")
        if not desktop.enabled(editor):
            popup = desktop.owner(editor, 6)
            self.command = self.dialog_command(popup)
            if not self.command:
                raise ProbeError("tabs_window")
            self.destination = popup
        if picked != editor and picked != self.destination:
            raise ProbeError("tabs_stale")
        super().__init__(boundary, stop, target_focus=self.destination)

    def order_menus(self, lease, hint):
        if self.audacity:
            return
        if (type(hint) is MenuTrail and hint.lease is lease and hint.pid == self.pid
                and hint.editor == self.editor and type(hint.created) is float
                and 0 <= time.monotonic() - hint.created <= 120
                and type(hint.scope) is str and re.fullmatch("[a-f0-9]{32}", hint.scope)
                and type(hint.tags) is tuple and 1 <= len(hint.tags) <= 4
                and all(type(tag) is str and re.fullmatch("~[a-f0-9]{32}", tag) for tag in hint.tags)
                and len(set(hint.tags)) == len(hint.tags)):
            self.scope, self.prior = hint.scope, hint.tags
        else:
            self.scope, self.prior = secrets.token_hex(16), ()

    def verified_trail(self, lease):
        if self.scope and self.trail and self.command:
            self.check_dialog()
            return MenuTrail(lease, self.pid, self.editor, time.monotonic(), self.scope, self.trail)

    def dialog_command(self, popup):
        if self.audacity:
            return "preferences" if audio_dialog(self.desktop, self.editor, self.pid, popup) else None
        if not _owned(self.desktop, self.editor, self.pid, popup):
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

    def enter(self, program, run, limit, verify, progress, *, locate=False, channel=None):
        if channel is None:
            with helper_process(program, str(self.pid), str(self.editor), self.signal.key, run=run) as (child, receive):
                status, left = self.exchange(child, receive, limit, verify, progress, locate=locate)
                receive(cancelled=self.stop, eof=True)
        else:
            status, left = self.exchange(*channel, limit, verify, progress, locate=locate)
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

    def exchange(self, child, receive, limit, verify, progress, *, locate=False):
        """Authorize one checked command. Exploring empty headings spends the same move budget."""
        minimum = 1 if locate else 2 if self.audacity else 3
        if (type(limit) is not int or not minimum <= limit <= 8 or self.command or self.destination != self.editor
                or type(locate) is not bool or (locate and self.audacity)):
            raise ProbeError("tabs_invalid_request")
        if self.preferred is not None and (self.audacity or type(self.preferred) is not str
                                           or self.preferred not in ("tools", "edit", "settings", "file")):
            raise ProbeError("tabs_invalid_request")
        verify()
        mode = "locate" if locate else "menu"
        hint = " " + self.preferred if self.preferred else ""
        if self.scope:
            hint += " @" + " ".join((self.scope, *self.prior))
        child.stdin.write(f"{mode} {limit}{hint}\n".encode("ascii"))
        child.stdin.flush()
        checked, expanded, nested, seen = False, None, [], set()
        exploring = 0
        explored = returning = False
        expected_command = None
        reserve = 0 if self.audacity else 1
        for moves in range(limit + 1):
            line = receive(cancelled=self.stop)
            verify()
            if line == "dispatched" and self.command:
                return None, limit - moves
            if line in ("changed", "unavailable", "ambiguous", "interrupted", "uncertain"):
                return line, 0
            if line == "missing" and not moves:
                return "menu_missing", 0
            if line == "exhausted" and (seen or explored) and not (expanded or exploring or self.command):
                return "menu_exhausted", 0
            if line == "budget" and not (self.command or expanded or exploring) and limit-moves < 3:
                return "menu_limit" if moves else "budget", 0
            depth = int(bool(expanded)) + len(nested) + exploring
            closing = (exploring and line == f"return {depth}"
                       or explored and expanded and line == "collapse " + expanded)
            if self.command or moves >= limit or (moves >= limit-reserve and not closing):
                raise ProbeError("tabs_unverified")
            if self.audacity and (moves > 1 or line != ("inspect edit", "invoke preferences")[moves]):
                raise ProbeError("tabs_unverified")
            scan = re.fullmatch(r"scan ([1-4]) (~[a-f0-9]{32})" if self.scope else r"scan ([1-4])", line)
            if not checked and scan and int(scan[1]) == depth + 1:
                # Reserve enough for either an invocation plus a page move
                # or a complete return from all newly opened menus on a miss.
                returns = exploring + int(bool(expanded)) + 1
                if depth >= 4 or limit-moves < 1 + max(2, returns):
                    raise ProbeError("tabs_unverified")
                exploring += 1
                if self.scope:
                    if scan[2] in self.trail:
                        raise ProbeError("tabs_unverified")
                    self.trail += (scan[2],)
                explored = True
                caption = "Checking app menu" if not depth else "Checking submenu"
            elif exploring:
                if line == f"return {depth}":
                    exploring -= 1
                    returning = bool(expanded)
                    self.trail = self.trail[:-1]
                    caption = "Closing submenu" if depth > 1 else "Closing app menu"
                elif (step := re.fullmatch(r"invoke application (settings|preferences|options)", line)):
                    caption = "Opening " + step[1].title()
                else:
                    raise ProbeError("tabs_unverified")
            elif returning and line != "collapse " + expanded:
                # Back at a standard heading after exploration. Only another
                # scan or closing that heading is valid, never a generic action.
                raise ProbeError("tabs_unverified")
            elif moves == 0 and (step := re.fullmatch(r"inspect application (settings|preferences|options)", line)):
                if limit < 2 + reserve:
                    raise ProbeError("tabs_unverified")
                checked = True
                expected_command = step[1]
                caption = "Checking app " + expected_command
            elif moves == 0 and (step := re.fullmatch(
                    r"inspect (tools|edit|settings|toolbar|(?:tools|edit|settings|file)(?: (?:preferences|settings|options)){1,2})",
                    line)):
                categories = step[1].split()[1:]
                if len(set(categories)) != len(categories) or limit < 2+reserve:
                    raise ProbeError("tabs_unverified")
                checked = True
                caption = "Checking " + step[1].title().replace(" ", " → ")
            elif not checked and not expanded and (step := re.fullmatch(r"expand (tools|edit|settings|file)", line)):
                if step[1] in seen or limit-moves < 3:
                    raise ProbeError("tabs_unverified")
                expanded = step[1]
                seen.add(expanded)
                caption = "Opening " + expanded.title()
            elif expanded and (step := re.fullmatch(r"submenu (settings|preferences|options)", line)):
                if limit-moves < 3 or len(nested) >= 2 or step[1] in nested:
                    raise ProbeError("tabs_unverified")
                nested.append(step[1])
                caption = "Opening " + " → ".join(part.title() for part in (expanded, *nested))
            elif expanded and line == "collapse " + expanded:
                returning = False
                nested.clear()
                caption = "Closing " + expanded.title()
                expanded = None
            elif (expanded or checked) and (step := re.fullmatch(r"invoke (settings|preferences|options)", line)):
                if expected_command and expected_command != step[1]:
                    raise ProbeError("tabs_unverified")
                caption = "Opening " + step[1].title()
            else:
                raise ProbeError("tabs_unverified")
            if progress:
                progress(moves + 1, None, caption)
            verify()
            if line.startswith("invoke "):
                self.command = step[1]
                self.heading = expanded
            child.stdin.write(b"go\n")
            child.stdin.flush()
        raise ProbeError("tabs_unverified")
