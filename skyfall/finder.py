"""Read-only per-window lookup. Separate preview and approval gate optional visual hints."""

from base64 import b64encode
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
import re
import time

from .annotations import GUIDES
from .ollama import ProbeError
from .vision import Crop, Grid
from .windows import compiled_helper, helper_process


KINDS = ("button", "checkbox", "radio", "link", "menu", "tab")
OPERATIONS = (
    "save", "open", "print", "copy", "paste", "cut", "undo", "redo", "search",
    "refresh", "zoom in", "zoom out", "settings", "help", "previous", "next",
    "bold", "italic", "underline", "cancel", "abstain",
)
HOTKEY = re.compile(r"(?:(?:Ctrl|Shift|Alt)\+){1,3}(?:[A-Z0-9]|F(?:[1-9]|1[0-2]))")


@dataclass(frozen=True)
class Match:
    state: str
    kind: str = ""
    shortcut: str = ""


@dataclass(frozen=True)
class Hint:
    request: str
    operation: str
    kind: str


def parse_target(text):
    if not isinstance(text, str) or not text.isprintable() or not 1 <= len(text) <= 240:
        raise ProbeError("control_query")
    name = " ".join(text.split())
    name = re.sub(r"^(?:(?:please|could you|can you) )*(?:where is |locate |find |show )?(?:the )?",
                  "", name, flags=re.I).rstrip("?.! ")
    kind = "any"
    suffix = re.search(r" (radio button|check box|checkbox|button|link|menu item|menu|tab)$", name, flags=re.I)
    if suffix:
        title = suffix[1].lower()
        kind = {"radio button": "radio", "check box": "checkbox", "menu item": "menu"}.get(title, title)
        name = name[:suffix.start()].strip()
    if len(name) >= 2 and name[0] == name[-1] == '"':
        name = name[1:-1].strip()
    if not name or len(name) > 120:
        raise ProbeError("control_query")
    return kind, name


def infer_operation(router, request):
    """Classify user words only. The model cannot discover labels in the selected app."""
    label, _ = router.choose(
        "You are locating a single toolbar control. Classify the desired function, including indirect "
        "questions and synonyms. Use this command dictionary: save = persist changes to disk, "
        "open = load a document, print = paper output, copy = duplicate to clipboard, "
        "paste = insert from clipboard, cut = remove to clipboard, undo = reverse the last action, "
        "redo = reapply an undone action, search = look up content, refresh = reload, "
        "zoom in = enlarge, zoom out = reduce, settings = change preferences, help = support or documentation, "
        "previous = move back, next = move forward, bold = heavier text, italic = slanted text, "
        "underline = line below text, cancel = dismiss. "
        "Use abstain when unrelated, ambiguous or unsupported. Output only JSON with one target. "
        "Request: " + json.dumps(request),
        list(OPERATIONS))
    return label


def shortcut(text):
    parts = [part.strip() for part in text.split("+")]
    value = "+".join([part.title() for part in parts[:-1]] + [parts[-1].upper()])
    if len(set(value.split("+"))) == len(parts) and HOTKEY.fullmatch(value):
        return value
    return None


def fallback_allowed(name):
    return not shortcut(name) and not re.search(
        r"[;\x26|]|\b(?:and|or|then|password|passcode|pin|secret|token|credential|otp)\b", name, re.I)


class WindowsFinder:
    def __init__(self, process, receive):
        self.process, self.receive = process, receive
        self.closed = False

    def _ask(self, request):
        if self.closed:
            raise ProbeError("control_provider")
        try:
            self.process.stdin.write((request + "\n").encode("ascii"))
            self.process.stdin.flush()
            reply = self.receive()
        except ProbeError:
            # Never accept a delayed image as a reply to the next command.
            self.closed = True
            if self.process.poll() is None:
                self.process.kill()
            raise
        except (ValueError, OSError):
            self.closed = True
            raise ProbeError("control_provider") from None
        if reply in ("provider", "budget"):
            raise ProbeError("control_" + reply)
        return reply

    def find(self, kind, name, *, by_key=False):
        if (kind not in ("any", *KINDS) or not isinstance(name, str) or not name.isprintable()
                or not 1 <= len(name) <= 120):
            raise ProbeError("control_query")
        if by_key and not HOTKEY.fullmatch(name):
            raise ProbeError("control_query")
        payload = b64encode(name.encode("utf-8")).decode("ascii")
        reply = self._ask(f"{'key' if by_key else 'find'} {kind} {payload}")
        if reply in ("missing", "ambiguous", "stale"):
            return Match(reply)
        parts = reply.split(" ")
        if (len(parts) != 3 or parts[0] != "found" or parts[1] not in KINDS
                or kind not in ("any", parts[1])
                or parts[2] != "-" and not HOTKEY.fullmatch(parts[2])
                or by_key and parts[2] != name):
            raise ProbeError("control_provider")
        return Match("found", parts[1], "" if parts[2] == "-" else parts[2])

    def show(self, tool):
        if tool not in GUIDES:
            raise ProbeError("control_query")
        reply = self._ask(f"show {tool}")
        if reply not in ("stale", "hidden", "scheduled"):
            raise ProbeError("control_provider")
        return reply

    def clear(self):
        if self._ask("clear") != "cleared":
            raise ProbeError("control_provider")

    def capture(self):
        return Crop.from_bridge(self._ask("crop"))

    def ocr(self, review):
        payload = b64encode(review.request.name.encode("utf-8")).decode("ascii")
        result = self._ask("ocr " + payload)
        if result == "stale":
            raise ProbeError("crop_stale")
        if result in ("ambiguous", "missing", "unavailable"):
            return result, None, None
        if result.startswith(("missing ", "unavailable ")):
            state, fields = result.split(" ", 1)
            return state, None, Grid.parse(fields, review.crop)
        match = re.fullmatch(r"point (\d{1,3}) (\d{1,3})", result)
        if match:
            x, y = map(int, match.groups())
            if x < review.crop.width and y < review.crop.height:
                return "found", (x, y), None
        raise ProbeError("control_provider")

    def mark(self, tool, point):
        if (tool not in GUIDES or len(point) != 2
                or not all(type(i) is int and 0 <= i < 512 for i in point)):
            raise ProbeError("control_query")
        reply = self._ask(f"mark {tool} {point[0]} {point[1]}")
        if reply not in ("stale", "hidden", "scheduled"):
            raise ProbeError("control_provider")
        return reply


@contextmanager
def open_finder(run, pid, handle=0):
    if type(pid) is not int or not 0 < pid < 2**31 or type(handle) is not int or not 0 <= handle < 2**63:
        raise ProbeError("tabs_window")
    if os.name == "nt":
        with (compiled_helper(run, "ControlBridge") as program,
              helper_process(program, str(pid), str(handle)) as (child, receive)):
            if receive() != "ready":
                raise ProbeError("tabs_window")
            yield WindowsFinder(child, receive)
    else:
        from .atspi import LinuxFinder
        yield LinuxFinder(pid)


def locate(backend, request, tool, *, suggest=None, cancelled=None, remembered=None):
    if tool not in GUIDES:
        raise ProbeError("control_query")
    kind, name = parse_target(request)

    def check():
        if cancelled is not None and cancelled.is_set():
            raise ProbeError("control_cancelled")

    check()
    hit = backend.find(kind, name)
    check()
    key = shortcut(name)
    if hit.state == "missing" and key and isinstance(backend, WindowsFinder):
        hit = backend.find(kind, key, by_key=True)
        check()
    inferred = False
    replayed = False
    # Never turn an unsupported sequence or protected-field request into a single model suggestion.
    if hit.state == "missing" and remembered is not None:
        # Replay the confirmed meaning only. Resolve the label from scratch, including duplicates.
        if remembered.request != request or remembered.operation not in OPERATIONS[:-1]:
            raise ProbeError("control_query")
        command = remembered.operation
        hit = backend.find(kind, command)
        check()
        if hit.state == "found" and hit.kind != remembered.kind:
            return {"result": "stale"}
        replayed = True
    elif hit.state == "missing" and suggest is not None and fallback_allowed(name):
        command = suggest(name)
        check()
        if command in OPERATIONS and command != "abstain" and command != name.casefold():
            hit = backend.find(kind, command)
            inferred = True
            check()
    if hit.state != "found":
        return {"result": hit.state}
    outcome = backend.show(tool)
    if cancelled is not None and cancelled.is_set():
        backend.clear()
        check()
    if outcome == "stale":
        return {"result": outcome}
    return dict(result=outcome, kind=hit.kind, shortcut=hit.shortcut,
                inferred=inferred, replayed=replayed,
                **({"suggestion": command} if inferred or replayed else {}))


def command(args, config, run):
    from .session import Session
    session = Session(config, run)
    try:
        session.attach(args.pid, find=True)
        result = session.preview(args.task, args.ai)
        print(json.dumps(result))
        if result["result"] == "scheduled":
            # The process owns the temporary layer. Ctrl+C or exit releases it.
            time.sleep(3.7)
        return result["result"] in ("scheduled", "preview", "hidden")
    finally:
        session.close()
