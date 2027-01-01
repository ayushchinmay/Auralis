"""Bind user-supplied actions to a fresh, verified foreground window.

A declined match may go to planning. Once input is sent, failure is terminal.
"""
from dataclasses import dataclass
import re
from time import monotonic

from . import operations
from .agent import Step, named
from .runner import launch_clauses, launch_name, matching_app


@dataclass(frozen=True)
class Task:
    app: str | None
    operation: Step
    hwnd: int | None = None
    destination: str | None = None


@dataclass(frozen=True)
class Followup:
    request: str
    hwnd: int


def direct_operation(text):
    """Parse only complete, literal operands. Other language stays with the planner."""
    words = text.strip().rstrip(".!").split()
    if len(words) < 3:
        return None
    verb, arg = words[0].casefold(), words[1].casefold()
    if (verb, arg) == ("search", "for"):
        return Step("search", " ".join(words[2:]))
    # Binary arithmetic grammar. Operand order is determined by the operator.
    operators = {("add", "to"): "+", ("subtract", "from"): "-",
                 ("multiply", "by"): "*", ("divide", "by"): "/"}
    if len(words) == 4:
        op = operators.get((verb, words[2].casefold()))
        if op:
            a, b = words[1], words[3]
            if op == "-":
                a, b = b, a
            if all(n.isascii() and n.replace(".", "", 1).isdigit() for n in (a, b)):
                return Step("sequence", a + op + b)
    return None


def bind(host, request, subject):
    clauses = re.split(r"\s+(?:and\s+)?then\s+", request.strip().rstrip(".!"), maxsplit=1, flags=re.I)
    if len(clauses) == 2:
        head = clauses[0].rstrip(",.;")
        source = _single(host, head, launch_name(head))
        if source and source.operation.kind == "sequence":
            target = re.fullmatch(r"(?:write|type|put) (?:the )?(?:result|answer) (?:in|into) (.+)",
                                  clauses[1], flags=re.I)
            if target:
                return Task(source.app, source.operation, destination=target[1])
    return _single(host, request, subject)


def _single(host, request, subject):
    if not subject:
        action = direct_operation(request)
        return Task(None, action) if action else None
    for prefix, tail in launch_clauses(subject):
        action = direct_operation(tail)
        if prefix and action:
            choice = host.request("resolve", value=prefix)
            if matching_app(choice, prefix):
                return Task(choice["app"], action)
    return None


def execute(agent, task, request, job, progress):
    host = agent.desktop
    app, operation = task.app, task.operation
    job.check()
    if task.destination is not None:
        from . import transfer
        destination = transfer.prepare(host, task.destination)
        if destination is None:
            return False, "Bring one blank, untitled Notepad document to the front first."
        job.check()
    if app:
        progress(f"Opening {app}…")
        opened = host.request("open", value=app)
        if opened.get("status") != "ok":
            return False, opened.get("reason", "Unable to open the requested app.")
    target = opened["hwnd"] if app else task.hwnd
    deadline = monotonic() + (4 if target else 0)
    while True:
        job.check()
        screen = host.snapshot()
        if target is not None and screen.get("hwnd") != target:
            return False, "The active window changed before the next step."
        if screen.get("status") != "ok" or screen.get("protectedContent"):
            return False, "I couldn’t verify the active window."
        ready = (screen.get("browser") if operation.kind == "search"
                 else operations.standard_keys(screen, operation.text))
        if ready or monotonic() >= deadline:
            break
        job.cancelled.wait(.15)
    if ready:
        result = operations.perform(agent, operation, request, screen, job, progress, None, named)
        if result[0] and task.destination is not None:
            return transfer.finish(agent, screen, operation.text, destination, job, progress)
        return result
    if app:
        return False, f"Opened {app}, but could not verify the required controls."
    if task.hwnd is not None or task.destination is not None:
        return False, "I couldn't verify the controls for the follow-up."
    return None
