"""One live appearance question and a separately reviewed follow-up in a picked app."""

from dataclasses import dataclass
import os
from pathlib import Path
import re
from subprocess import TimeoutExpired
from time import monotonic

from . import chrome_status, launch, named_window
from .code_appearance import LAYOUT
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import compiled_helper, helper_process


CODE = "code.exe"
CHROME = "chrome.exe"
_CODE = {**LAYOUT, "minimap": "minimap", "mini map": "minimap", "breadcrumbs": "breadcrumbs",
         "sticky scroll": "sticky", "status bar": "statusbar"}
_CHROME = {"readhome": "home", "readgroups": "groups", "readrecent": "recent"}
_BAR = ("always visible", "shown on new tabs only", "hidden")
SPOKEN = {
    CODE: ("Is the minimap on", "Are breadcrumbs visible", "Is sticky scroll on",
           "Is my minimap enabled", "Is the minimap enabled", "Is my minimap on",
           "Are my breadcrumbs enabled", "Are breadcrumbs on", "Is sticky scroll enabled",
           "Is the side bar visible", "Is the panel visible", "Is the status bar visible"),
    CHROME: ("Check the bookmarks bar", "Is the Home button on", "Check recent tab switching",
             "Check tab groups in the bookmarks bar", "Show it on new tabs only",
             "Is my Home button enabled", "Is my Home button on", "Is the Home button visible",
             "Is my bookmarks bar visible", "Is the bookmarks bar hidden", "Is recent tab switching on"),
}
FOLLOW = ("Turn it on", "Turn it off", "Show it", "Hide it",
          "Switch it on", "Switch it off", "Enable it", "Disable it")


def _phrase(text, image):
    if (type(image) is str and image.lower() in SPOKEN and type(text) is str
            and len(text) <= 140 and text.isascii() and text.isprintable()):
        return " ".join(text.lower().split()).removeprefix("please ").removesuffix(".")
    return ""


def question(text, image):
    phrase = _phrase(text, image)
    if not phrase:
        return None
    phrase = re.sub(r"^(is|are|check) my ", r"\1 the ", phrase)
    if image.lower() == CHROME:
        checks = chrome_status.request(phrase)
        if len(checks) == 1:
            return _CHROME.get(checks[0])
        if re.fullmatch(r"is (?:the )?home button (?:visible|hidden)(?: in (?:google )?chrome)?\??", phrase):
            return "home"
        if re.fullmatch(r"(?:check (?:the )?bookmarks? bar|is (?:the )?bookmarks? bar (?:visible|on|hidden))"
                        r"(?: in (?:google )?chrome)?\??", phrase):
            return "bar"
        return None
    phrase = re.sub(r"(?: in (?:vs code|vscode|visual studio code))?\??$", "", phrase)
    match = re.fullmatch(r"(?:check (?:the )?(.+)|(?:is|are) (?:the )?(.+?) (?:on|off|visible|enabled|disabled|hidden))",
                         phrase)
    return _CODE.get(match[1] or match[2]) if match else None


def follow(text, image):
    phrase = _phrase(text, image).removeprefix("now ")
    if phrase in ("turn it on", "show it", "switch it on", "enable it"):
        return "show"
    if phrase in ("turn it off", "hide it", "switch it off", "disable it"):
        return "hide"
    if phrase == "show it on new tabs only" and image.lower() == CHROME:
        return "tabs"


def label(image, key):
    if image == CODE:
        from .code_appearance import OPTIONS
    else:
        from .chrome_appearance import OPTIONS
    return OPTIONS[key][0]


@dataclass(frozen=True, repr=False, eq=False)
class Reading:
    lease: object
    pid: int
    handle: int
    image: str
    key: str
    value: int
    identity: str
    created: float

    def current(self, work, image):
        return (type(image) is str and image in SPOKEN and self.image == image
                and self.lease is work.check and work.writable is True
                and self.pid == work.pid and self.handle == work.handle
                and 0 <= monotonic() - self.created < 120
                and self.key in (_CODE.values() if image == CODE else (*_CHROME.values(), "bar"))
                and type(self.value) is int and 0 <= self.value <= (2 if self.key == "bar" else 1)
                and type(self.identity) is str and re.fullmatch("[0-9a-f]{64}", self.identity) is not None)

    def target(self, direction):
        if self.key == "bar":
            return {"show": 0, "tabs": 1, "hide": 2}.get(direction)
        return {"show": 1, "hide": 0}.get(direction)

    def describe(self, value):
        state = _BAR[value] if self.key == "bar" else ("on" if value else "off")
        return f"{label(self.image, self.key)} is {state}"


def review(work, text, image):
    direction = follow(text, image)
    row = getattr(work, "display_reading", None)
    if direction and type(row) is Reading and row.current(work, image.lower()):
        value = row.target(direction)
        if value is not None:
            return row, value


def inspect(work, text, boundary, stop):
    """Send a read-only request. Accept one exact response and a clean helper exit."""
    work.display_reading = None
    work._verify(stop)
    lease, pid, handle = work.check, work.pid, work.handle
    image = (lease.image_name() or "").lower()
    key = question(text, image)
    if (os.name != "nt" or not key or work.writable is not True or not boundary or stop is None
            or type(pid) is not int or pid <= 0 or type(handle) is not int or handle <= 0):
        raise ProbeError("tabs_window")
    code = image == CODE
    budget = work.session.config["safety"]["max_batch"]
    if budget < (3 if code else 4):
        return "limit"
    run = work.session.run
    desktop = named_window.Desktop()
    app, helper = ("code", "EditorNav") if code else ("chrome", "BrowserNav")
    with (DispatchGuard(boundary, stop, target_focus=handle) as guard,
          launch.executable(app, desktop) as trusted, compiled_helper(run, helper) as program):
        def verify():
            guard.check()
            work._verify(stop)
            if (work.check is not lease or work.pid != pid or work.handle != handle or work.writable is not True
                    or (lease.image_name() or "").lower() != image
                    or budget > work.session.config["safety"]["max_batch"]):
                raise ProbeError("tabs_stale")
            if Path(lease.image_path() or "") != trusted:
                raise ProbeError("launch_untrusted")
            guard.check()

        verify()
        if code:
            named_window.focus_window(desktop, handle, stop, guard)
            verify()
            if guard.boundary[1] != handle:
                raise ProbeError("named_focus")
        args = (str(pid), str(handle), app, app + "option", guard.signal.key)
        if not code:
            args += (str(budget),)
        try:
            with helper_process(program, *args, run=run) as (child, receive):
                verify()
                child.stdin.write(f"read {key}\n".encode("ascii"))
                child.stdin.flush()
                result = re.fullmatch(rf"observed {key} ([012]) ([a-f0-9]{{64}})", receive(cancelled=stop))
                if not result:
                    return "unavailable"
                receive(cancelled=stop, eof=True)
        except (OSError, TimeoutExpired):
            return "unavailable"
        except ProbeError as error:
            if str(error) in ("native_failed", "native_incomplete"):
                return "unavailable"
            raise
        verify()
    reading = Reading(lease, pid, handle, image, key, int(result[1]), result[2], monotonic())
    if not reading.current(work, image):
        return "unavailable"
    work.display_reading = reading
    return "present"
