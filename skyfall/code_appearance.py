"""One reversible change in a picked VS Code View → Appearance menu."""

from dataclasses import dataclass
import os
from pathlib import Path
import re
from subprocess import TimeoutExpired

from . import launch, named_window
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import compiled_helper, helper_process


OPTIONS = {
    "minimap": ("Minimap", ("Hide minimap", "Show minimap")),
    "breadcrumbs": ("Breadcrumbs", ("Hide breadcrumbs", "Show breadcrumbs")),
    "sticky": ("Sticky Scroll", ("Hide sticky scroll", "Show sticky scroll")),
    "sidebar": ("Primary Side Bar", ("Hide primary side bar", "Show primary side bar")),
    "panel": ("Panel", ("Hide panel", "Show panel")),
    "statusbar": ("Status Bar", ("Hide status bar", "Show status bar")),
}
LAYOUT = {"side bar": "sidebar", "sidebar": "sidebar", "primary side bar": "sidebar",
          "primary sidebar": "sidebar", "panel": "panel", "bottom panel": "panel"}
COMMANDS = {choice.lower(): (key, i) for key, (_, pair) in OPTIONS.items() for i, choice in enumerate(pair)}
COMMANDS["undo vs code change"] = ("undo", None)
_APP = r"(?:vs code|vscode|visual studio code)"
_CHANGE = re.compile(
    rf"(?:please )?(show|hide|enable|disable|turn on|turn off|open|close) (?:the )?"
    rf"(?:({_APP}) )?(minimap|mini map|breadcrumbs|sticky scroll|status bar|(?:primary )?side ?bar|(?:bottom )?panel)(?: in ({_APP}))?[.!]?"
)
_READY = re.compile(r"ready ([a-f0-9]{64}) ([01])")
_VERIFIED = re.compile(r"verified ([a-f0-9]{64})")


def request(text, image):
    if (type(text) is not str or not text.isascii() or not text.isprintable() or len(text) > 120
            or type(image) is not str or image.casefold() != "code.exe"):
        return None
    text = " ".join(text.lower().split())
    if re.fullmatch(rf"(?:please )?undo {_APP} change[.!]?", text):
        return "undo", None
    match = _CHANGE.fullmatch(text)
    if match and not (match[2] and match[4]):
        if match[3] in LAYOUT:
            return LAYOUT[match[3]], int(match[1] in ("open", "show", "enable", "turn on"))
        if match[1] in ("open", "close"):
            return None
        action = "show " if match[1] in ("show", "enable", "turn on") else "hide "
        return COMMANDS.get(action + match[3].replace("mini map", "minimap"))


@dataclass(frozen=True, repr=False)
class Receipt:
    key: str
    before: int
    after: int
    identity: str

    def valid(self):
        return (self.key in OPTIONS and type(self.before) is int and type(self.after) is int
                and self.before in (0, 1) and self.after == 1 - self.before
                and type(self.identity) is str and bool(re.fullmatch("[a-f0-9]{64}", self.identity)))


def ready(work, key, before, identity, stop):
    """Revalidate the grant while the native process waits at its single mutation boundary."""
    work._verify(stop)
    if (not work.writable or not work.handle or (work.check.image_name() or "").casefold() != "code.exe"
            or key not in OPTIONS or before not in (0, 1) or not re.fullmatch("[a-f0-9]{64}", identity)):
        raise ProbeError("tabs_window")


def _send(child, line):
    child.stdin.write((line + "\n").encode("ascii"))
    child.stdin.flush()


class _Refused(Exception):
    """Leave the helper context without interpreting any late reply as a success."""


def run_option(work, task, boundary, stop, *, reference=None):
    work._verify(stop)
    if (os.name != "nt" or work.writable is not True or type(work.handle) is not int or work.handle <= 0
            or not boundary or stop is None or type(work.pid) is not int or work.pid <= 0
            or task not in COMMANDS.values() or (task[0] != "undo" and type(task[1]) is not int)):
        raise ProbeError("tabs_window")
    lease, pid, handle = work.check, work.pid, work.handle

    def verify():
        work._verify(stop)
        if work.check is not lease or work.pid != pid or work.handle != handle or work.writable is not True:
            raise ProbeError("tabs_window")

    key, desired = task
    old = work.code_receipt
    undo = key == "undo"
    if reference is not None:
        if reference.key != key or not reference.current(work, "code.exe"):
            return "stale"
        command = f"follow {key} {desired} {reference.value} {reference.identity}"
    elif undo:
        if not isinstance(old, Receipt) or not old.valid():
            work.code_receipt = None
            return "stale"
        key, desired = old.key, old.before
        command = f"undo {key} {desired} {old.after} {old.identity}"
    else:
        command = f"set {key} {desired}"
    # Two expansions, one toggle, two expansions to verify and up to two closes.
    if work.session.config["safety"]["max_batch"] < 7:
        return "limit"
    run = work.session.run
    dispatched = False
    new = None
    with DispatchGuard(boundary, stop, target_focus=work.handle) as guard:
        desktop = named_window.Desktop()
        with launch.executable("code", desktop) as image, compiled_helper(run, "EditorNav") as program:
            verify()
            if Path(work.check.image_path() or "") != image:
                raise ProbeError("launch_untrusted")
            if guard.signal is None or not re.fullmatch("[a-f0-9]{32}", guard.signal.key):
                raise ProbeError("tabs_input_unavailable")
            guard.check()
            named_window.focus_window(desktop, work.handle, stop, guard)
            if guard.boundary[1] != work.handle:
                raise ProbeError("named_focus")
            args = (str(work.pid), str(work.handle), "code", "codeoption", guard.signal.key)
            try:
                with helper_process(program, *args, run=run) as (child, receive):
                    verify()
                    guard.check()
                    _send(child, command)
                    reply = receive(cancelled=stop)
                    guard.check()
                    if snapshot := _READY.fullmatch(reply):
                        identity, before = snapshot[1], int(snapshot[2])
                        if before == desired or (undo and (old.identity != identity or old.after != before)):
                            raise _Refused()
                        if reference is not None and (reference.identity != identity or reference.value != before):
                            raise _Refused()
                        ready(work, key, before, identity, stop)
                        verify()
                        if work.code_receipt is not old:
                            raise _Refused()
                        if reference is not None and not reference.current(work, "code.exe"):
                            raise _Refused()
                        guard.check()
                        # Once transmission begins, only a clean verified exit can create an undo.
                        work.code_receipt = None
                        dispatched = True
                        _send(child, "continue")
                        verified = _VERIFIED.fullmatch(receive(cancelled=stop))
                        if not verified:
                            raise _Refused()
                        # VS Code can rebuild its menu bar on a setting change.
                        # Bind undo to the independently observed post-change bar.
                        new = Receipt(key, before, desired, verified[1])
                    elif reply != "present" or undo or (reference is not None and reference.value != desired):
                        raise _Refused()
                    receive(cancelled=stop, eof=True)
                verify()
                guard.check()
            except (_Refused, ProbeError, OSError, TimeoutExpired):
                if dispatched:
                    return "uncertain"
                if stop.is_set():
                    return "interrupted"
                if undo:
                    work.code_receipt = None
                    return "stale"
                if reference is not None:
                    return "stale"
                return "unavailable"
    if new is None:
        return "present"
    if undo:
        return "undone"
    work.code_receipt = new
    return "changed"
