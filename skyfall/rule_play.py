"""Bounded opening moves in a single authorized game editor."""
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import re
from subprocess import TimeoutExpired
from types import SimpleNamespace

from . import launch, named_window
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import compiled_helper, helper_process


COMMANDS = {
    "play the password game": "start",
    "solve the password game": "solve",
    "play password game": "start",
    "solve password game": "solve",
    "finish puzzle opening": "finish",
    "continue puzzle opening": "continue",
    "undo puzzle opening": "undo",
}
LABELS = {"start": "Play opening", "solve": "Solve opening", "continue": "Continue opening",
          "finish": "Finish opening", "undo": "Undo opening"}
NEW_GAME = "Open & solve"
READY = re.compile(r"ready ([0-9a-f]{64}) ([0-9]|10)( symbols)?( extend)?( stream)?")


def request(text):
    if type(text) is str and len(text) <= 80 and text.isascii() and text.isprintable():
        return COMMANDS.get(" ".join(text.lower().split()).removeprefix("please ").removesuffix("."))


def new_game(text):
    """Only an explicit new window request can visit an external site."""
    if type(text) is str and len(text) <= 90 and text.isascii() and text.isprintable():
        match = re.fullmatch(r"(?:please )?open and (?:play|solve) (?:the )?password game in (chrome|edge)[.]?",
                             " ".join(text.lower().split()))
        if match:
            return "chrome" if match[1] == "chrome" else "msedge"


@dataclass(frozen=True, repr=False)
class Receipt:
    pid: int
    handle: int
    identity: str
    answer: str
    rule: int

    def valid(self, work):
        from .rule_solver import candidate, complete
        return (self.pid == work.pid and self.handle == work.handle and type(self.rule) is int
                and 0 <= self.rule <= 10 and type(self.identity) is str
                and re.fullmatch("[0-9a-f]{64}", self.identity) and type(self.answer) is str
                and (complete(self.answer) or
                     any(candidate(i) == self.answer for i in range(min(10, self.rule + 1)))))


def can_finish(work):
    from .rule_solver import complete
    prior = work.rule_receipt
    return (type(prior) is Receipt and prior.valid(work) and prior.rule < 10
            and not complete(prior.answer))


def _send(child, line):
    child.stdin.write((line + "\n").encode("ascii"))
    child.stdin.flush()


class Refused(Exception):
    pass


def exchange(work, child, receive, task, check, stop, progress, *, launched=False):
    """A reply certifies the previous edit and supplies the next visible rule.
    Only fixed, program-generated game pieces can travel toward the browser.
    """
    from .rule_solver import candidate, complete, extended, planned
    fresh = task in ("start", "solve")
    prior = work.rule_receipt if not fresh else None
    if task not in LABELS or (not fresh and (type(prior) is not Receipt or not prior.valid(work))):
        work.rule_receipt = None
        return "stale"
    finishing = task == "finish"
    if finishing and (launched or not can_finish(work)):
        return "stale"
    identity = prior.identity if prior else None
    last = prior.rule if prior else 0
    answer = prior.answer if prior else ""
    limit = min(8, work.session.config["safety"]["max_batch"])
    count = 0
    part = 0
    stream = False
    pending = False
    try:
        check()
        if finishing:
            _send(child, f"finish {identity} {answer} {last}")
        else:
            _send(child, "start" if not prior else f"resume {identity} {answer}")
        while True:
            line = receive(cancelled=stop)
            if line.startswith("part "):
                if (not (launched or stream) or task != "solve" or not pending or line != f"part {part+1}"
                        or part+1 >= len(answer)):
                    raise Refused()
                part += 1
                check()
                _send(child, "next")
                continue
            if line in ("page", "editor", "stale", "changed"):
                if pending:
                    return "uncertain"
                if not fresh and line == "stale":
                    work.rule_receipt = None
                return line
            match = READY.fullmatch(line)
            if not match or (identity and identity != match[1]):
                raise Refused()
            if match[5]:
                if identity or launched or task != "solve" or not match[3] or match[4]:
                    raise Refused()
                stream = True
            if identity and bool(match[3]) != (finishing and not pending):
                raise Refused()
            identity, rule = match[1], int(match[2])
            if match[4] and (launched or finishing or match[3] or rule != 9 or answer != candidate(8)):
                raise Refused()
            if pending:
                if rule < last or ((part or stream) and part != len(answer)-1):
                    raise Refused()
                if not stream:
                    work.rule_receipt = Receipt(work.pid, work.handle, identity, answer, rule)
                pending = False
                count += 1
                if progress:
                    progress(rule)
            check()
            if not count and ((not prior and rule > 3) or (prior and rule < last) or (finishing and rule != last)):
                if prior:
                    work.rule_receipt = None
                _send(child, "stop")
                return "stale"
            if task == "undo":
                check()
                pending = True
                work.rule_receipt = None
                _send(child, "clear")
                if receive(cancelled=stop) != "cleared":
                    raise Refused()
                return "undone"
            if rule == 10:
                _send(child, "stop")
                return "handoff"
            if complete(answer) or (count and rule == last):
                _send(child, "stop")
                return "paused"
            if count >= limit:
                _send(child, "stop")
                return "limit"
            if task in ("solve", "finish"):
                proposal = planned(datetime.now(timezone.utc)) if match[3] else candidate(9)
            elif match[4]:
                proposal = extended(datetime.now(timezone.utc))
            else:
                proposal = candidate(rule)
            if proposal == answer or not (complete(proposal) or
                                          any(proposal == candidate(i) for i in range(9))):
                _send(child, "stop")
                return "paused"
            check()
            last, answer = rule, proposal
            work.rule_receipt = None
            pending = True
            _send(child, "set " + answer)
    except (OSError, ProbeError, TimeoutExpired, Refused):
        if pending:
            return "uncertain"
        return "interrupted" if stop.is_set() else "changed"


def run(work, task, boundary, stop, *, progress=None):
    if (os.name != "nt" or task not in LABELS or stop is None or not boundary or work.check is None
            or work.writable is not True or type(work.pid) is not int or work.pid <= 0
            or type(work.handle) is not int or work.handle <= 0):
        raise ProbeError("tabs_window")
    work._verify(stop)
    pid, handle, lease = work.pid, work.handle, work.check
    app = {"chrome.exe": "chrome", "msedge.exe": "msedge"}.get((lease.image_name() or "").lower())
    if not app:
        raise ProbeError("tabs_window")
    if task not in ("start", "solve") and (type(work.rule_receipt) is not Receipt or not work.rule_receipt.valid(work)):
        work.rule_receipt = None
        return "stale"
    if task == "finish" and not can_finish(work):
        return "stale"
    with DispatchGuard(boundary, stop, target_focus=handle) as guard:
        desktop = named_window.Desktop()
        with launch.executable(app, desktop) as image, compiled_helper(work.session.run, "BrowserNav") as program:
            def check():
                guard.check()
                work._verify(stop)
                if (work.check is not lease or work.pid != pid or work.handle != handle
                        or work.writable is not True or Path(lease.image_path() or "") != image):
                    raise ProbeError("named_changed")
                guard.check()

            check()
            named_window.focus_window(desktop, handle, stop, guard)
            check()
            if guard.boundary[1] != handle:
                raise ProbeError("named_focus")
            return _drive(work, app, task, program, guard, check, stop, progress)


def solve_here(work, window, boundary, stop):
    """One Quick bar opening. The shortcut cannot grant a later edit."""
    if (os.name != "nt" or not window or window.app not in ("chrome", "msedge")
            or work.pid is not None or work.check is not None or not boundary or not stop or stop.is_set()):
        raise ProbeError("tabs_window")
    scoped = SimpleNamespace(session=work.session, pid=window.pid, handle=window.handle, rule_receipt=None)
    with (DispatchGuard(boundary, stop, target_focus=window.handle) as guard,
          window.trusted_image(stop), compiled_helper(work.session.run, "BrowserNav") as program):
        def check():
            guard.check()
            window.verify(stop)
            if guard.boundary[1] != window.handle:
                raise ProbeError("named_focus")
            guard.check()

        guard.check()
        window.focus(guard)
        check()
        return _drive(scoped, window.app, "solve", program, guard, check, stop, None)


def _drive(work, app, task, program, guard, check, stop, progress):
    status = None
    mode = ("solvepicked", guard.signal.key, str(guard.boundary[0])) if task == "solve" else (
        "playrules", guard.signal.key)
    try:
        with helper_process(program, str(work.pid), str(work.handle), app, *mode,
                            run=work.session.run) as (child, receive):
            status = exchange(work, child, receive, task, check, stop, progress)
            if status in ("changed", "uncertain", "interrupted"):
                raise Refused()
            receive(cancelled=stop, eof=True)
        check()
    except (OSError, ProbeError, TimeoutExpired, Refused):
        if status == "uncertain":
            return status
        if stop.is_set():
            return "interrupted"
        return "uncertain" if status in ("undone", "handoff", "limit", "paused") else "changed"
    return status
