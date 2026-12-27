"""A local, one-shot title match in one authorized Chromium tab strip."""
from base64 import b64encode
from contextlib import ExitStack
from dataclasses import dataclass
import os
from pathlib import Path
import re

from . import launch, named_window
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import bundled_helpers, compiled_helper, helper_process


BROWSERS = {"chrome": "chrome", "google chrome": "chrome", "edge": "msedge", "microsoft edge": "msedge"}
SCOPE = re.compile(r" in (google chrome|chrome|microsoft edge|edge)$")
COMMAND = re.compile(
    r"(?:please )?(?:switch to|go to|find|show|bring up|open) (?:(?:my|the) )?"
    r"(?:tab (?:called|named|titled|containing|with) (.+)|(.+) tab)")
BLOCKED = re.compile(
    r"\b(?:then|and|or|also|except|ignore|instead|not|never|delete|remove|close|pay|send|submit|install|"
    r"passwords?|password manager|passcodes?|tokens?|login|credentials?|secret|banking|chrome|edge|"
    r"firefox|safari|tab|tabs)\b")
POSITION = re.compile(r"\b(?:first|last|next|prev|previous|prior|new|active|current|another|other|second|third|"
                      r"fourth|fifth|sixth|seventh|eighth|ninth|tenth|leftmost|rightmost|preceding|following|"
                      r"[0-9]+(?:st|nd|rd|th))\b")


def request(text, image=None):
    """Without a picked window a browser suffix is mandatory. Never infer one."""
    if type(text) is not str or not text.isprintable() or len(text) > 140:
        return None
    text = " ".join(text.lower().split()).removesuffix(".")
    scope = SCOPE.search(text)
    app = BROWSERS[scope[1]] if scope else None
    if image is not None:
        picked = {"chrome.exe": "chrome", "msedge.exe": "msedge"}.get(image.lower()) if isinstance(image, str) else None
        if not picked or (app and app != picked):
            return None
        app = picked
    if not app:
        return None
    words = text[:scope.start()] if scope else text
    if words == "undo tab switch":
        return app, None
    match = COMMAND.fullmatch(words)
    if not match:
        return None
    query = match[1] or match[2]
    if (not re.fullmatch(r"[^\W_]+(?:[ -][^\W_]+){0,9}", query) or not 2 <= len(query) <= 72
            or not any(c.isalpha() for c in query) or BLOCKED.search(query) or (match[2] and POSITION.search(query))
            or re.search(r"\d{6}", query)):
        return None
    return app, query


@dataclass(frozen=True, repr=False)
class Receipt:
    app: str
    pid: int
    handle: int
    before: int
    after: int
    stamp: str


def exchange(channel, command, authorize, stop, window, previous, undo):
    child, receive = channel
    child.stdin.write(command + b"\n")
    child.stdin.flush()
    state = receive(cancelled=stop)
    if state != "ready":
        if state in ("missing", "ambiguous", "stale", "unavailable"):
            return state, None if undo and state == "stale" else previous
        raise ProbeError("native_incomplete")
    authorize()
    child.stdin.write(b"select\n")
    child.stdin.flush()
    state = receive(cancelled=stop)
    if state == "present" and not undo:
        return "present", previous
    if state == "undone" and undo:
        return "undone", None
    if state == "stale":
        return "stale", None
    match = re.fullmatch(r"opened ([0-9]{1,2}) ([0-9]{1,2}) ([0-9a-f]{64})", state)
    if match and not undo and int(match[1]) != int(match[2]):
        return "opened", Receipt(*window, int(match[1]), int(match[2]), match[3])
    return "uncertain", None


def switch(work, text, boundary, stop):
    if os.name != "nt" or stop is None or not boundary or stop.is_set():
        raise ProbeError("tabs_cancelled")
    picked = work.pid is not None
    if picked:
        work._verify(stop)
        if not work.handle or not work.writable:
            raise ProbeError("tabs_window")
        task = request(text, work.check.image_name() or "")
    else:
        task = request(text)
    if not task or work.session.config["safety"]["max_batch"] < 1:
        raise ProbeError("tabs_window")
    app, query = task
    previous = work.title_receipt
    undo = query is None
    if undo and (not previous or previous.app != app):
        return "stale"
    run = work.session.run
    with ExitStack() as stack:
        path = stack.enter_context(launch.executable(app, named_window.Desktop()))
        if picked:
            if Path(work.check.image_path() or "") != path:
                raise ProbeError("launch_untrusted")
            pid, handle, verify, focus = work.pid, work.handle, work._verify, None
        else:
            try:
                pid, handle, verify, focus = stack.enter_context(named_window.select(app, stop, expected_path=path))
            except ProbeError as error:
                if str(error) == "named_missing":
                    return "closed"
                raise
        if undo:
            if (pid, handle) != (previous.pid, previous.handle):
                return "stale"
            command = f"undo {previous.before} {previous.after} {previous.stamp}".encode("ascii")
        else:
            command = b"match " + b64encode(query.encode("utf8"))
        guard = stack.enter_context(DispatchGuard(boundary, stop, target_focus=handle))

        def authorize():
            verify(stop)
            guard.check()
            if focus:
                focus(guard)
                verify(stop)
            guard.check()
            # A stop after the selection was sent must not leave a stale undo.
            work.title_receipt = None

        verify(stop)
        program = stack.enter_context(compiled_helper(run, "BrowserNav"))
        guard.check()
        with helper_process(program, str(pid), str(handle), app, "tabtitle", guard.signal.key, run=run) as channel:
            state, receipt = exchange(channel, command, authorize, stop, (app, pid, handle), previous, undo)
        verify(None)
        guard.check()
        work.title_receipt = receipt
        run.emit(dict(event="browser_navigation", action="tabtitle", status="opened" if state == "undone" else state))
        if state in ("opened", "present", "undone") and bundled_helpers() and not stop.is_set():
            try:
                work.session.ink.confirm(pid, handle, boundary[0], "tabtitle", "present" if state == "present" else "opened")
            except (OSError, ProbeError):
                pass  # A failed caption never triggers a second selection.
        return state
