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


@dataclass(frozen=True)
class Receipt:
    hwnd: int
    pid: int
    number: str
    expires: float


def contextual(request):
    text = request.strip().rstrip(".!?")
    ref = r"(?:that|it|(?:this|the|that) (?:result|answer|number))"
    copy = re.fullmatch(r"(?:copy|put|write|type) " + ref +
                        r"(?: and paste (?:it|that))? (?:in|into|to) (?:a )?new notepad(?: document)?", text, re.I)
    if copy:
        return Step("transfer")
    match = re.fullmatch(r"(multiply|divide|add|subtract) " + ref + r" (by|to|from) ([0-9]+(?:\.[0-9]+)?)", text, re.I)
    if match:
        op = direct_operation(f"{match[1]} 0 {match[2]} {match[3]}")
        if op and op.text.startswith(("0*", "0/", "0+")):
            return Step("continue", op.text[1:])


def remember(agent, source, expression):
    from .transfer import read_number
    fresh = agent.desktop.snapshot()
    value = read_number(fresh, expression)
    if value is None or any(fresh[k] != source[k] for k in ("hwnd", "pid")):
        return False, "Calculator result unconfirmed."
    agent.receipt = Receipt(fresh["hwnd"], fresh["pid"], value, monotonic()+90)
    return True, f"{expression} = {value} · Display verified"


def direct_operation(text):
    """Parse only complete, literal operands. Other language stays with the planner."""
    words = text.strip().rstrip(".!").split()
    if len(words) < 3:
        return None
    verb, arg = words[0].casefold(), words[1].casefold()
    if len(words) > 4 and " ".join(words[:4]).casefold() == "search the web for":
        return Step("web", " ".join(words[4:]))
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
    from .page_context import link_request
    if link_request(request):
        return Task(None, Step("link", request))
    if not subject:
        text = re.sub(r"^(?:(?:good|ok(?:ay)?),?\s+)?(?:now\s+)?(?:please\s+|(?:can|could) you\s+)?",
                      "", request.strip().rstrip(".!?"), flags=re.I)
        history = re.fullmatch(r"go (back|forward)(?: one page)?", text, re.I)
        if history:
            return Task(None, Step("history", history[1].lower()))
        search = re.fullmatch(r"search (?:the web )?for (.+)", text, re.I)
        if search and search[1].strip():
            if re.search(r"\b(?:and|then)\b.*\bsearch (?:the web )?for\b", search[1], re.I):
                return Task(None, Step("compound_search"))
            return Task(None, direct_operation(text))
        action = contextual(request) or direct_operation(request)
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
    if operation.kind == "compound_search":
        return False, "Please give one search at a time. Nothing submitted."
    if operation.kind in ("continue", "transfer"):
        from . import transfer
        prior = getattr(agent, "receipt", None)
        screen = host.snapshot()
        if (not prior or monotonic() > prior.expires or screen.get("hwnd") != prior.hwnd
                or screen.get("pid") != prior.pid or transfer.read_number(screen, prior.number) != prior.number):
            return False, "No matching recent Calculator result. Nothing sent."
        agent.receipt = None
        if operation.kind == "transfer":
            return transfer.new_document(agent, prior.number, job)
        expr = prior.number + operation.text
        if not operations.standard_keys(screen, expr):
            return False, "Calculator controls unavailable."
        result = operations.sequence(agent, screen, expr, job, progress, None, displayed=prior.number)
        return remember(agent, screen, expr) if result[0] else result
    agent.receipt = None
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
    deadline = monotonic() + (10 if target else 0)
    while True:
        job.check()
        screen = host.snapshot()
        if target is not None and screen.get("hwnd") != target:
            return False, "The active window changed before the next step."
        if screen.get("status") != "ok" or screen.get("protectedContent"):
            return False, "I couldn’t verify the active window."
        ready = (screen.get("browser") if operation.kind in ("search", "web", "link", "history")
                 else operations.standard_keys(screen, operation.text))
        if ready or monotonic() >= deadline:
            break
        job.cancelled.wait(.15)
    if ready:
        if operation.kind == "history":
            from . import page_context
            return page_context.history(host, screen, operation.text, job)
        if operation.kind == "link":
            from . import page_context
            return page_context.follow(agent, screen, request, job, progress)
        if operation.kind == "search" and not app and not task.hwnd:
            from . import page_context
            return page_context.search(agent, screen, operation.text, job, progress)
        if operation.kind == "web":
            operation = Step("search", operation.text)
        result = operations.perform(agent, operation, request, screen, job, progress, None, named)
        if result[0] and task.destination is not None:
            return transfer.finish(agent, screen, operation.text, destination, job, progress)
        if result[0] and operation.kind == "sequence":
            return remember(agent, screen, operation.text)
        return result
    if app:
        return False, f"Opened {app}, but could not verify the required controls."
    if task.hwnd is not None or task.destination is not None:
        return False, "I couldn't verify the controls for the follow-up."
    return False, "Requested controls unavailable. No action sent."
