"""One scoped, local search through static browser text. No query in argv or audit."""
from base64 import b64encode
from contextlib import ExitStack
import os
from pathlib import Path
from typing import NamedTuple
import re

from . import launch, named_window
from .interruption import DispatchGuard
from .ollama import ProbeError
from .tab_titles import BROWSERS
from .windows import compiled_helper, helper_process


_ORDINALS = ("first", "second", "third", "fourth", "fifth")
_COMMAND = re.compile(
    r'(?:please )?(?:find|locate|highlight) (?:(?:the )?(first|second|third|fourth|fifth) (?:occurrence of )?|the phrase )?'
    r'"([a-z][a-z -]{1,62}[a-z])"(?: after "([a-z][a-z -]{1,62}[a-z])")? '
    r'on (?:this|the) page(?: in (google chrome|chrome|microsoft edge|edge))?[.!?]?', re.I | re.ASCII)
_PRIVATE = re.compile(r"\b(?:passwords?|passcodes?|credentials?|secrets?|tokens?|pin|login|api key|private key)\b", re.I)


class PageSearch(NamedTuple):
    app: str
    phrase: str
    ordinal: int
    after: str | None

    def __repr__(self):
        return f"PageSearch(app={self.app!r}, ordinal={self.ordinal}, contextual={self.after is not None})"


def request(text, image=None):
    if type(text) is not str or len(text) > 210 or not text.isprintable():
        return None
    match = _COMMAND.fullmatch(text.strip().replace(chr(8220), '"').replace(chr(8221), '"'))
    if not match or _PRIVATE.search(match[2]) or _PRIVATE.search(match[3] or ""):
        return None
    app = BROWSERS.get((match[4] or "").lower())
    if image is not None:
        picked = {"chrome.exe": "chrome", "msedge.exe": "msedge"}.get(str(image).lower())
        if not picked or (app and app != picked):
            return None
        app = picked
    ordinal = _ORDINALS.index((match[1] or "first").lower()) + 1
    return PageSearch(app, match[2], ordinal, match[3]) if app else None


def locate(work, text, boundary, stop):
    if os.name != "nt" or stop is None or not boundary or stop.is_set():
        raise ProbeError("tabs_cancelled")
    picked = work.pid is not None
    if picked:
        work._verify(stop)
        if not work.handle or not work.writable:
            raise ProbeError("tabs_window")
    task = request(text, (work.check.image_name() or "") if picked else None)
    if not task or work.session.config["safety"]["max_batch"] < 1:
        raise ProbeError("tabs_window")
    app = task.app
    run = work.session.run
    with ExitStack() as stack:
        path = stack.enter_context(launch.executable(app, named_window.Desktop()))
        if picked:
            if Path(work.check.image_path() or "") != path:
                raise ProbeError("launch_untrusted")
            pid, handle, verify, focus = work.pid, work.handle, work._verify, None
        else:
            pid, handle, verify, focus = stack.enter_context(named_window.select(app, stop, expected_path=path))
        guard = stack.enter_context(DispatchGuard(boundary, stop, target_focus=handle))
        program = stack.enter_context(compiled_helper(run, "BrowserNav"))
        verify(stop)
        guard.check()
        if focus:
            focus(guard)
        verify(stop)
        guard.check()
        with helper_process(program, str(pid), str(handle), app, "pagetext", guard.signal.key, run=run) as channel:
            child, receive = channel
            fields = [str(task.ordinal).encode("ascii"), b64encode(task.phrase.encode("ascii"))]
            if task.after:
                fields.append(b64encode(task.after.encode("ascii")))
            child.stdin.write(b" ".join(fields) + b"\n")
            child.stdin.flush()
            state = receive(cancelled=stop)
            scrolling = state == "ready"
            if scrolling:
                verify(stop)
                guard.check()
                if stop.is_set():
                    raise ProbeError("tabs_cancelled")
                child.stdin.write(b"scroll\n")
                child.stdin.flush()
                state = receive(cancelled=stop)
            receive(cancelled=stop, eof=True)
        verify(None)
        guard.check()
        if state == "cancelled":
            raise ProbeError("tabs_cancelled")
        allowed = ("opened", "changed", "unavailable") if scrolling else ("missing", "present", "changed", "unavailable")
        if state not in allowed:
            raise ProbeError("native_incomplete")
        run.emit(dict(event="browser_navigation", action="pagetext", status=state))
        return state
