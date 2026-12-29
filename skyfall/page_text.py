"""One scoped, local search through static browser text. No query in argv or audit."""
from base64 import b64encode
from contextlib import ExitStack
import os
from pathlib import Path
from time import monotonic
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
_HEADING = re.compile(
    r'(?:please )?(?:go to|jump to|take me to|find|locate) (?:the )?'
    r'(?:(?:"([^"]{3,64})"|([a-z][a-z -]{1,62}[a-z])) (?:section|heading)|(?:section|heading) "([^"]{3,64})") '
    r'on (?:this|the) page(?: in (google chrome|chrome|microsoft edge|edge))?[.!?]?', re.I | re.ASCII)
_IN_TAB = re.compile(
    r'(.+(?:"| heading| section)) in (?:the )?([^"]{2,90}) tab'
    r'( in (?:google chrome|chrome|microsoft edge|edge))?[.!?]?', re.I | re.ASCII)
_UNSAFE_HEADING = re.compile(
    r"\b(?:then|also|instead|except|not|never|before|after|tab|tabs|open|switch|click|submit|"
    r"delete|remove|close|send|pay|chrome|edge|or)\b|\bon (?:this|the) page\b", re.I | re.ASCII)


class PageSearch(NamedTuple):
    app: str
    phrase: str
    ordinal: int | str
    after: str | None

    def __repr__(self):
        return f"PageSearch(app={self.app!r}, ordinal={self.ordinal}, contextual={self.after is not None})"


class Passage(NamedTuple):
    task: PageSearch
    pid: int
    handle: int
    stamp: str
    expires: float

    def __repr__(self):
        return f"Passage({self.task!r})"


def direction(text):
    if type(text) is not str or len(text) > 48 or not text.isprintable():
        return 0
    match = re.fullmatch(r"(?:please )?find (?:the )?(next|previous) (?:one|match)[.!?]?", text.strip(), re.I | re.ASCII)
    return (1 if match[1].lower() == "next" else -1) if match else 0


def request(text, image=None):
    if type(text) is not str or len(text) > 210 or not text.isprintable():
        return None
    text = text.strip().replace(chr(8220), '"').replace(chr(8221), '"')
    heading = _HEADING.fullmatch(text)
    match = heading or _COMMAND.fullmatch(text)
    if not match:
        return None
    app = BROWSERS.get((match[4] or "").lower())
    if image is not None:
        picked = {"chrome.exe": "chrome", "msedge.exe": "msedge"}.get(str(image).lower())
        if not picked or (app and app != picked):
            return None
        app = picked
    if heading:
        phrase = match[1] or match[2] or match[3]
        if (not app or not re.fullmatch(r"[a-z][a-z -]{1,62}[a-z]", phrase, re.I | re.ASCII)
                or _PRIVATE.search(phrase) or _UNSAFE_HEADING.search(phrase)):
            return None
        return PageSearch(app, phrase, "heading", None)
    if _PRIVATE.search(match[2]) or _PRIVATE.search(match[3] or ""):
        return None
    position = (match[1] or "first").lower()
    ordinal = "last" if position == "last" else _ORDINALS.index(position) + 1
    return PageSearch(app, match[2], ordinal, match[3]) if app else None


def tab_request(text, image=None):
    """Parse both clauses before allowing either action."""
    if type(text) is not str or len(text) > 290 or not text.isprintable():
        return None
    text = text.strip().replace(chr(8220), '"').replace(chr(8221), '"')
    match = _IN_TAB.fullmatch(text)
    if not match or _PRIVATE.search(match[2]):
        return None
    suffix = match[3] or ""
    search = request(match[1] + " on this page" + suffix, image)
    switch = tab_titles.request("Switch to the " + match[2] + " tab" + suffix, image)
    if search and switch and switch[0] == search.app and switch[1]:
        return search, switch[1]


def is_heading(text):
    """Use only to label a parsed browser search, never to authorize one."""
    text = text.strip().replace(chr(8220), '"').replace(chr(8221), '"')
    tab = _IN_TAB.fullmatch(text)
    return bool(_HEADING.fullmatch(tab[1] + " on this page" if tab else text))


def spoken_request(text, image=None):
    """Quote a lowercase ASR transcript for review. Never infer a live target."""
    # Vosk can hear the final "in Chrome" as "and Chrome". Only this
    # review-only path may repair it, after a complete page or tab scope.
    text = re.sub(r"\b(page|tab) and (chrome|edge)$", r"\1 in \2", text)
    if re.search(r"\b(?:heading|section) (?:on|in) ", text):
        return text.capitalize() if request(text, image) or tab_request(text, image) else None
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
    step = direction(text)
    previous = getattr(work, "passage", None) if step else None
    work.passage = None
    if step:
        if type(previous) is not Passage or monotonic() >= previous.expires:
            return "stale"
        number = previous.task.ordinal + step
        if not 1 <= number <= 64:
            work.passage = previous
            return "first" if number == 0 else "limit"
    picked = work.pid is not None
    if picked:
        work._verify(stop)
        if not work.handle or not work.writable:
            raise ProbeError("tabs_window")
    image = (work.check.image_name() or "") if picked else None
    combined = tab_request(text, image)
    if step:
        task = previous.task._replace(ordinal=number)
    else:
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
        if step and (pid, handle) != (previous.pid, previous.handle):
            return "stale"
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
            position = {"last": b"L", "heading": b"H"}.get(task.ordinal, str(task.ordinal).encode("ascii"))
            fields = [position, b64encode(task.phrase.encode("ascii"))]
            if step:
                if monotonic() >= previous.expires:
                    return "stale"
                fields[:1] = [b"N" if step > 0 else b"P", str(previous.task.ordinal).encode("ascii"),
                              previous.stamp.encode("ascii")]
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
        receipt = re.fullmatch(r"(opened|present) ([1-9]|[1-5][0-9]|6[0-4]) ([a-f0-9]{64})", state)
        if receipt:
            state, actual, stamp = receipt.groups()
            if task.ordinal != "last" and int(actual) != task.ordinal:
                raise ProbeError("native_incomplete")
        if state == "cancelled":
            raise ProbeError("tabs_cancelled")
        allowed = ("opened", "changed", "unavailable") if scrolling else ("missing", "present", "changed", "unavailable")
        if not scrolling and task.ordinal in ("last", "heading") and state == "limit":
            allowed += ("limit",)
        if not scrolling and task.ordinal == "heading":
            allowed += ("ambiguous",)
        if not scrolling and step:
            allowed += ("stale",)
        if state not in allowed:
            raise ProbeError("native_incomplete")
        if receipt:
            work.passage = Passage(task._replace(ordinal=int(actual)), pid, handle, stamp, monotonic() + 120)
        elif step and state == "missing":
            work.passage = previous
        run.emit(dict(event="browser_navigation", action="pagetext", status=state))
        return state
