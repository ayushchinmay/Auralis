"""One scoped, local search through static browser text. No query in argv or audit."""
from base64 import b64encode
from contextlib import ExitStack
import os
from pathlib import Path
from typing import NamedTuple
import re

from . import launch, named_window, tab_titles
from .interruption import DispatchGuard
from .ollama import ProbeError
from .tab_titles import BROWSERS
from .windows import compiled_helper, helper_process


_ORDINALS = ("first", "second", "third", "fourth", "fifth")
_COMMAND = re.compile(
    r'(?:please )?(?:find|locate|highlight) (?:(?:the )?(first|second|third|fourth|fifth|last) (?:occurrence of )?|the phrase )?'
    r'"([a-z][a-z -]{1,62}[a-z])"(?: after "([a-z][a-z -]{1,62}[a-z])")? '
    r'on (?:this|the) page(?: in (google chrome|chrome|microsoft edge|edge))?[.!?]?', re.I | re.ASCII)
_PRIVATE = re.compile(r"\b(?:passwords?|passcodes?|credentials?|secrets?|tokens?|pin|login|api key|private key)\b", re.I)


class PageSearch(NamedTuple):
    app: str
    phrase: str
    ordinal: int | str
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
    position = (match[1] or "first").lower()
    ordinal = "last" if position == "last" else _ORDINALS.index(position) + 1
    return PageSearch(app, match[2], ordinal, match[3]) if app else None


def tab_request(text, image=None):
    """Parse both clauses before allowing either action."""
    if type(text) is not str or len(text) > 290 or not text.isprintable():
        return None
    text = text.strip().replace(chr(8220), '"').replace(chr(8221), '"')
    match = re.fullmatch(r'(.+") in (?:the )?([^"]{2,90}) tab( in (?:google chrome|chrome|microsoft edge|edge))?[.!?]?',
                         text, re.I | re.ASCII)
    if not match or _PRIVATE.search(match[2]):
        return None
    suffix = match[3] or ""
    search = request(match[1] + " on this page" + suffix, image)
    switch = tab_titles.request("Switch to the " + match[2] + " tab" + suffix, image)
    if search and switch and switch[0] == search.app and switch[1]:
        return search, switch[1]


def spoken_request(text, image=None):
    """Quote a lowercase ASR transcript for review. Never infer a live target."""
    # Vosk can hear the final "in Chrome" as "and Chrome". Only this
    # review-only path may repair it, after a complete page or tab scope.
    text = re.sub(r"\b(page|tab) and (chrome|edge)$", r"\1 in \2", text)
    match = re.fullmatch(
        r'find (?:the (first|second|third|fourth|fifth|last) occurrence of )?'
        r'([a-z ]+?) (on this page|in the [a-z ]+? tab)( in (?:google chrome|chrome|microsoft edge|edge))?',
        text)
    if not match:
        return None
    ordinal, words, scope, suffix = match.groups()
    if (words.count(" after ") > 1 or re.search(
            r"\b(?:then|also|instead|except|not|never|tab|tabs|occurrence|before|open|close|switch|click|"
            r"chrome|edge|and|or)\b|\bon this page\b", words)):
        return None
    phrase, _, anchor = words.partition(" after ")
    if any("after" in part.split() for part in (phrase, anchor)):
        return None
    prefix = f"the {ordinal} occurrence of " if ordinal else ""
    context = f' after "{anchor}"' if anchor else ""
    command = f'Find {prefix}"{phrase}"{context} {scope}{suffix or ""}'
    parse = request if scope == "on this page" else tab_request
    return command if parse(command, image) else None


def locate(work, text, boundary, stop):
    if os.name != "nt" or stop is None or not boundary or stop.is_set():
        raise ProbeError("tabs_cancelled")
    picked = work.pid is not None
    if picked:
        work._verify(stop)
        if not work.handle or not work.writable:
            raise ProbeError("tabs_window")
    image = (work.check.image_name() or "") if picked else None
    combined = tab_request(text, image)
    task = combined[0] if combined else request(text, image)
    if not task or work.session.config["safety"]["max_batch"] < (2 if combined else 1):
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
        mode = "tabtext" if combined else "pagetext"
        with helper_process(program, str(pid), str(handle), app, mode, guard.signal.key, run=run) as channel:
            child, receive = channel
            if combined:
                def authorize():
                    verify(stop)
                    guard.check()
                    if stop.is_set():
                        raise ProbeError("tabs_cancelled")
                    work.title_receipt = None

                state, receipt = tab_titles.exchange(channel, tab_titles.match_command(combined[1]),
                                                     authorize, stop, (app, pid, handle), work.title_receipt, False)
                run.emit(dict(event="browser_navigation", action="tabtitle", status=state))
                if state not in ("opened", "present"):
                    receive(cancelled=stop, eof=True)
                    verify(None)
                    guard.check()
                    return "tab_" + state
                work.title_receipt = receipt
                verify(stop)
                guard.check()
                if stop.is_set():
                    raise ProbeError("tabs_cancelled")
            position = b"L" if task.ordinal == "last" else str(task.ordinal).encode("ascii")
            fields = [position, b64encode(task.phrase.encode("ascii"))]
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
        if not scrolling and task.ordinal == "last" and state == "limit":
            allowed += ("limit",)
        if state not in allowed:
            raise ProbeError("native_incomplete")
        run.emit(dict(event="browser_navigation", action="pagetext", status=state))
        return state
