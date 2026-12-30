"""A local, one-shot title match in one authorized Chromium tab strip."""
from base64 import b64encode
from contextlib import ExitStack
from dataclasses import dataclass, replace
import os
from pathlib import Path
import re

from . import launch, named_window
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import bundled_helpers, compiled_helper, helper_process


BROWSERS = {"chrome": "chrome", "google chrome": "chrome", "edge": "msedge", "microsoft edge": "msedge"}
SCOPE = re.compile(r" in (google chrome|chrome|microsoft edge|edge)$")
ACROSS = re.compile(r" across (google chrome|chrome|microsoft edge|edge) windows$")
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
ORDER = re.compile(r"(?:please )?(?:switch to|go to|find|show|bring up|open) the "
                   r"(first|second|third|fourth|fifth|last|next|previous) (.+) tab")


@dataclass(frozen=True, repr=False)
class OrderedTitle:
    position: str
    words: str


def across(text):
    return type(text) is str and bool(ACROSS.search(" ".join(text.lower().split()).removesuffix(".")))


def request(text, image=None):
    """Without a picked window a browser suffix is mandatory. Never infer one."""
    if type(text) is not str or not text.isprintable() or len(text) > 140:
        return None
    text = " ".join(text.lower().split()).removesuffix(".")
    # A malformed two-part section request must never select a tab by
    # treating the heading and the tab title as one long title.
    if re.search(r"\b(?:(?:heading|section) in (?:the )?.+ tab|section about)\b", text):
        return None
    group = ACROSS.search(text)
    if group and image is not None:
        return None
    scope = group or SCOPE.search(text)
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
        return None if group else (app, None)
    ordered = ORDER.fullmatch(words)
    if ordered and group:
        return None
    match = ordered or COMMAND.fullmatch(words)
    if not match:
        return None
    query = ordered[2] if ordered else match[1] or match[2]
    if (not re.fullmatch(r"[^\W_]+(?:[ -][^\W_]+){0,9}", query) or not 2 <= len(query) <= 72
            or not any(c.isalpha() for c in query) or BLOCKED.search(query) or (match[2] and POSITION.search(query))
            or re.search(r"\d{6}", query)):
        return None
    return app, OrderedTitle(ordered[1], query) if ordered else query


@dataclass(frozen=True, repr=False)
class Receipt:
    app: str
    pid: int
    handle: int
    before: int
    after: int
    stamp: str
    grouped: bool = False


def probe(program, window, query, guard, stop, run):
    """A probe has no selection phase and never returns a title or URL."""
    app, pid, handle = window
    guard.check()
    with helper_process(program, str(pid), str(handle), app, "tabtitle", guard.signal.key, run=run) as (child, receive):
        child.stdin.write(b"probe " + b64encode(query.encode("utf8")) + b"\n")
        child.stdin.flush()
        status = receive(cancelled=stop)
        receive(cancelled=stop, eof=True)
    guard.check()
    return status if status in ("found", "missing", "ambiguous") else "unavailable"


def unique_window(group, inspect):
    match = None
    for pid, hwnd, _ in group:
        status = inspect(pid, hwnd)
        if status == "missing":
            continue
        if status == "ambiguous" or (status == "found" and match):
            return "ambiguous", None
        if status != "found":
            return "unavailable", None
        match = pid, hwnd
    return ("found", match) if match else ("missing", None)


def match_command(query):
    if isinstance(query, OrderedTitle):
        return b"ordered " + query.position.encode("ascii") + b" " + b64encode(query.words.encode("utf8"))
    return b"match " + b64encode(query.encode("utf8"))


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
    return selection_result(state, window, previous, undo)


def selection_result(state, window, previous, undo):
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


def captured_image(work, window):
    """A one-turn shortcut must never borrow a picked or rediscovered window."""
    if (work.pid is not None or work.check is not None or not window or window.app not in ("chrome", "msedge")
            or not window.pid or not window.handle):
        raise ProbeError("tabs_window")
    return window.app + ".exe"


def switch(work, text, boundary, stop, *, window=None):
    if os.name != "nt" or stop is None or not boundary or stop.is_set():
        raise ProbeError("tabs_cancelled")
    picked = work.pid is not None
    if window is not None:
        task = request(text, captured_image(work, window))
    elif picked:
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
    if undo and (type(previous) is not Receipt or previous.app != app):
        return "stale"
    if window is not None and undo and (previous.grouped
            or (previous.pid, previous.handle) != (window.pid, window.handle)):
        return "stale"
    grouped = window is None and not picked and (previous.grouped if undo else across(text))
    run = work.session.run
    with ExitStack() as stack:
        if window is None:
            path = stack.enter_context(launch.executable(app, named_window.Desktop()))
        if window is not None:
            stack.enter_context(window.trusted_image(stop))
            pid, handle, verify, focus = window.pid, window.handle, window.verify, window.focus
        elif grouped:
            desktop = named_window.Desktop()
            guard = stack.enter_context(DispatchGuard(boundary, stop))
            group = named_window.browser_group(desktop, app, path, stop)
            if not group:
                return "closed"
            leases = [stack.enter_context(named_window.bind(p, h)) for p, h, _ in group]
            program = stack.enter_context(compiled_helper(run, "BrowserNav"))

            def verify(signal):
                guard.check()
                for lease in leases:
                    lease()
                    if Path(lease.image_path() or "") != path:
                        raise ProbeError("named_changed")
                if named_window.browser_group(desktop, app, path, stop) != group:
                    raise ProbeError("named_changed")

            def inspect(p, h):
                return probe(program, (app, p, h), query, guard, stop, run)

            verify(stop)
            if undo:
                pid, handle = previous.pid, previous.handle
                if not any((pid, handle) == pair[:2] for pair in group):
                    return "stale"
            else:
                status, target = unique_window(group, inspect)
                if not target:
                    return status
                pid, handle = target

            def focus(current):
                if not undo:
                    for p, h, _ in group:
                        if h != handle and inspect(p, h) != "missing":
                            raise ProbeError("named_changed")
                verify(stop)
                with current.lock:
                    current.target_focus = handle
                named_window.focus_window(desktop, handle, stop, current)
        elif picked:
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
            command = match_command(query)
        if not grouped:
            guard = stack.enter_context(DispatchGuard(boundary, stop, target_focus=handle))
            program = stack.enter_context(compiled_helper(run, "BrowserNav"))

        expected = previous

        def authorize():
            nonlocal expected
            verify(stop)
            guard.check()
            if window is not None and work.title_receipt is not previous:
                raise ProbeError("tabs_cancelled")
            if focus:
                focus(guard)
                verify(stop)
            guard.check()
            if stop.is_set() or (window is not None and work.title_receipt is not previous):
                raise ProbeError("tabs_cancelled")
            # A stop after the selection was sent must not leave a stale undo.
            work.title_receipt = expected = None

        verify(stop)
        guard.check()
        with helper_process(program, str(pid), str(handle), app, "tabtitle", guard.signal.key, run=run) as channel:
            state, receipt = exchange(channel, command, authorize, stop, (app, pid, handle), previous, undo)
        verify(None)
        guard.check()
        if window is not None and work.title_receipt is not expected:
            raise ProbeError("tabs_cancelled")
        work.title_receipt = replace(receipt, grouped=True) if grouped and state == "opened" else receipt
        run.emit(dict(event="browser_navigation", action="tabtitle", status="opened" if state == "undone" else state))
        if state in ("opened", "present", "undone") and bundled_helpers() and not stop.is_set():
            try:
                work.session.ink.confirm(pid, handle, boundary[0], "tabtitle", "present" if state == "present" else "opened")
            except (OSError, ProbeError):
                pass  # A failed caption never triggers a second selection.
        return state
