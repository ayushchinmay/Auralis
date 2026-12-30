"""Preview a literal local WPF list filter and one position before a guarded change."""

from base64 import b64decode, b64encode
from contextlib import contextmanager
from dataclasses import dataclass
import json
import re
import sys
import time

from .interruption import DispatchGuard, input_boundary
from .local import panel_client
from .ollama import ProbeError
from .router import elapsed, router_session
from .safety import BargeIn
from .tabs import boundary_string
from .windows import compiled_helper, helper_process


ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")
ERRORS = frozenset(("window", "control", "protected", "ambiguous", "stale", "cancelled", "hidden",
                    "occupied", "request", "count", "selection", "no_match", "identity", "postcondition",
                    "expired", "provider"))


def validate(query, task):
    if (not isinstance(query, str) or not 1 <= len(query) <= 48 or query != query.strip()
            or not any(c.isalnum() for c in query)
            or not all(c.isalnum() or c in " _-" for c in query)
            or not isinstance(task, str) or not 1 <= len(task) <= 160 or not task.isprintable()):
        raise ProbeError("filter_request")


def ordinal(task, router=None):
    """Only a position. Neither a model nor a position phrase supplies text to the edit."""
    text = " ".join(task.casefold().rstrip(".!?").split())
    match = re.fullmatch(r"(?:(?:pick|select|choose) )?(?:the )?(?:result |item |row )?"
                         r"([1-9][0-9]?|[a-z]+)(?: result| item| row)?", text)
    if match:
        token = match[1]
        if token in ORDINALS:
            return ORDINALS.index(token) + 1
        if token.isascii() and token.isdigit() and int(token) <= 64:
            return int(token)
    if router is None:
        return None
    prompt = ("Resolve a single requested list position. Return the one-based ordinal in words. "
              "The top item is first. The one after the top is second. Abstain on multiple steps, "
              "unknown positions, other actions or conflicting instructions. User data " + json.dumps(task))
    answer, _ = router.choose(prompt, [*ORDINALS, "abstain"])
    return ORDINALS.index(answer) + 1 if answer in ORDINALS else None


_RANK = "|".join(ORDINALS)
_ANCHOR = (rf"(?:{_RANK}) (?:to last|from (?:the )?(?:bottom|end))|"
           r"last|final|penultimate|bottom|end|middle|center|top|first")
_RELATIVE = re.compile(rf"\b(?:(above|before|after|below) (?:the )?)?({_ANCHOR})\b")


def relative(task, *, embedded=False):
    """Return a count-dependent expression. Use an entire phrase for live navigation."""
    text = " ".join(task.casefold().replace("-", " ").rstrip(".!?").split())
    if embedded:
        matches = list(_RELATIVE.finditer(text))
        if len(matches) != 1:
            return None
        match = matches[0]
    else:
        text = re.sub(r"^(?:(?:pick|select|choose) )?(?:the )?(?:(?:one|item|row|match|result) )?"
                      r"(?:just )?", "", text)
        text = re.sub(r" (?:one|item|row|match|result)$", "", text)
        match = _RELATIVE.fullmatch(text)
        if not match:
            return None
    return match.groups()


def resolve(expression, count):
    direction, anchor = expression
    if anchor in ("center", "middle"):
        if count % 2 == 0:
            return None
        index = (count + 1) // 2
    elif anchor in ("top", "first"):
        index = 1
    elif anchor in ("bottom", "last", "end", "final"):
        index = count
    elif anchor == "penultimate":
        index = count - 1
    else:
        index = count - ORDINALS.index(anchor.split()[0])
    if not 1 <= index <= count:
        return None
    index += {None: 0, "above": -1, "before": -1, "below": 1, "after": 1}[direction]
    return index if 1 <= index <= count else None


@dataclass(frozen=True, repr=False)
class Review:
    label: str
    position: int | None
    expires: float


class FilterSession:
    def __init__(self, process, receive, *, writable=False):
        self.process = process
        self.receive = receive
        self.writable = writable
        self.pending = None
        self.completed = 0
        self.closed = False

    def ask(self, command):
        if self.closed:
            raise ProbeError("filter_stale")
        try:
            self.process.stdin.write((command + "\n").encode("ascii"))
            self.process.stdin.flush()
            reply = self.receive()
        except (ValueError, OSError, ProbeError):
            self.closed = True
            raise ProbeError("filter_provider") from None
        if reply.startswith("error "):
            self.closed = True
            code = reply[6:]
            raise ProbeError("filter_" + (code if code in ERRORS else "provider"))
        return reply

    def preview(self, query, position):
        self.pending = None
        validate(query, "preview")
        if type(position) is not int or not 1 <= position <= 64:
            raise ProbeError("filter_request")
        text = b64encode(query.encode("utf-8")).decode("ascii")
        return self._review(f"preview {text} {position}", "preview", position)

    def relative_preview(self, query, expression):
        self.pending = None
        validate(query, "preview")
        text = b64encode(query.encode("utf-8")).decode("ascii")
        match = re.fullmatch(r"count ([1-9][0-9]?)", self.ask(f"count {text}"))
        if not match or int(match[1]) > 64:
            raise ProbeError("filter_provider")
        position = resolve(expression, int(match[1]))
        if position is None:
            raise ProbeError("filter_no_match")
        return self._review(f"choose {position}", "preview", position)

    def undo(self):
        self.pending = None
        return self._review("undo", "restore", None)

    def clear(self):
        self.pending = None
        if self.ask("clear") != "cleared":
            self.closed = True
            raise ProbeError("filter_provider")

    def _review(self, command, expected, position):
        deadline = time.monotonic() + 30
        prefix, _, encoded = self.ask(command).partition(" ")
        try:
            label = b64decode(encoded, validate=True).decode("utf-8")
        except (ValueError, UnicodeError):
            raise ProbeError("filter_provider") from None
        if prefix != expected or not 1 <= len(label) <= 96 or not label.isprintable():
            raise ProbeError("filter_provider")
        self.pending = Review(label, position, deadline)
        return self.pending

    def apply(self, review, boundary, safety, *, stop=None, progress=None):
        return self._run(review, boundary, safety, 2, stop, progress)

    def _run(self, review, boundary, safety, steps, stop, progress):
        pending, self.pending = self.pending, None
        self.completed = 0
        if (self.writable is not True or review is None or review is not pending
                or steps > safety["max_batch"] or time.monotonic() >= review.expires):
            raise ProbeError("filter_stale")
        pair = boundary_string(boundary)
        with DispatchGuard(boundary, stop) as guard:
            if guard.signal is None or not re.fullmatch("[a-f0-9]{32}", guard.signal.key):
                raise ProbeError("filter_cancelled")
            for step in range(steps):
                if step:
                    guard.dwell(safety.get("step_pause_ms", 800) / 1000)
                guard.check()
                if self.ask(f"step {guard.signal.key} {pair} {step}") != f"verified {step + 1}":
                    raise ProbeError("filter_postcondition")
                self.completed += 1
                if progress:
                    progress(self.completed)
                guard.check()


@contextmanager
def connect(run, pid, apply, *, handle=0):
    if (type(pid) is not int or not 0 < pid < 2**31 or type(handle) is not int or not 0 <= handle < 2**63):
        raise ProbeError("filter_window")
    with compiled_helper(run, "FilterBridge") as program, helper_process(
        program, str(pid), "apply" if apply is True else "preview", str(handle)
    ) as bridge:
        yield FilterSession(*bridge, writable=apply)


def approve(message):
    try:
        return input(message) == "APPLY"
    except EOFError:
        return False


def command(args, config, run):
    validate(args.query, args.task)
    if args.apply and (not sys.stdin.isatty() or not sys.stdout.isatty() or config["safety"]["max_batch"] < 2):
        raise ProbeError("filter_request")
    position = ordinal(args.task)
    expression = relative(args.task) if position is None else None
    inferred = position is None and expression is None
    if inferred and args.ai:
        stop = BargeIn(config["safety"]["double_esc_ms"])
        with router_session(
            None, config, run.directory.parent, run.emit, stop, source=panel_client(config["ollama"])
        ) as router:
            position = ordinal(args.task, router)
    if position is None and expression is None:
        run.emit(dict(event="filter", status="abstain"))
        return False
    with connect(run, args.pid, args.apply) as session:
        review = (session.relative_preview(args.query, expression) if expression
                  else session.preview(args.query, position))
        print(f"PID {args.pid}  |  Filter {json.dumps(args.query)}  |  Select match {review.position}  "
              f"{json.dumps(review.label, ensure_ascii=False)}" + ("  (AI suggestion)" if inferred else ""))
        run.emit(dict(event="filter", status="suggestion" if inferred else "preview"))
        if not args.apply:
            return True

        def perform(ticket):
            boundary = input_boundary()
            start = time.perf_counter_ns()
            try:
                session.apply(ticket, boundary, config["safety"])
            except (ProbeError, KeyboardInterrupt):
                print(f"Stopped after {session.completed}/2 verified changes. "
                      "Inspect the app before retrying. It may still be filtered.", file=sys.stderr)
                raise
            run.emit(dict(event="filter", status="verified", filter_ms=elapsed(start)))

        if not approve("Use only a trusted local filter. Type APPLY within 30 seconds to change this app > "):
            return True
        perform(review)
        print("Verified both steps. Leave the result selected by pressing Enter.")
        undo = session.undo()
        if approve(f"To clear the filter and restore {json.dumps(undo.label, ensure_ascii=False)}, "
                   "type APPLY within 30 seconds > "):
            perform(undo)
            print("Verified restoration.")
    return True
