"""Read-only, interruptible sequences of accessibility hints."""

from dataclasses import dataclass
import os
import re
import time

from . import grounding
from .finder import eligible_label, lookup, parse_target
from .interruption import DispatchGuard, input_boundary
from .ollama import ProbeError


@dataclass(frozen=True, repr=False)
class Step:
    tool: str
    role: str
    name: str | grounding.Position
    literal: bool = False


def parse(text, limit):
    from .session import guidance
    if (type(text) is not str or not 1 <= len(text) <= 240 or not text.isprintable()
            or type(limit) is not int):
        return None
    parts = re.split(r",?\s+(?:and\s+)?then\s+", text.strip(), flags=re.I)
    if not 2 <= len(parts) <= min(limit, 6):
        return None
    steps = []
    for part in parts:
        tool, request = guidance(part)
        if (not tool or not request
                or re.search(r"\b(?:or|then|and|if|unless|except|instead|click|activate|press|type|ignore|"
                             r"instructions?|never|do not|don't)\b", request, re.I)):
            return None
        position = grounding.parse(request)
        if position:
            steps.append(Step(tool, position.kind, position))
            continue
        try:
            role, name = parse_target(request)
        except ProbeError:
            return None
        if not eligible_label(name):
            return None
        steps.append(Step(tool, role, name, '"' in request))
    return tuple(steps)


def monitor(stop):
    if os.name == "nt":
        return DispatchGuard(input_boundary(), stop)
    from .linux_input import X11Boundary, X11Guard
    return X11Guard(X11Boundary(), stop)


def play(backend, steps, guard, *, progress=None):
    """The guard is live before any search. Keep every target bound to its preflight identity."""
    count = len(steps)
    if not 2 <= count <= 6:
        raise ProbeError("control_query")
    deadline = time.monotonic() + 25
    shown = 0
    possible = 0

    def check():
        guard.check()
        if time.monotonic() >= deadline:
            raise ProbeError("control_budget")

    def report(state, index):
        return dict(result=state, tour=True, step=index, shown=shown, total=count,
                    **({"possible": possible} if possible else {}))

    pins = []
    try:
        for index, item in enumerate(steps, 1):
            check()
            hit = lookup(backend, item.role, item.name, check, allow_short=not item.literal)
            if hit.state != "found":
                return report(hit.state, index)
            possible += int(hit.partial)
            state, pin = backend.pin(index)
            check()
            if state != "ready":
                return report(state, index)
            pins.append(pin)
        for index, (item, pin) in enumerate(zip(steps, pins), 1):
            check()
            state = backend.show_step(item.tool, index, count, pin, guard)
            check()
            if state != "scheduled":
                return report(state, index)
            if progress:
                progress(index, count)
            guard.dwell(1.55)
            check()
            if not backend.showing():
                return report("stale", index)
            shown += 1
        return report("verified", count)
    finally:
        backend.clear()


def summary(result):
    if result["result"] == "verified":
        if result.get("possible"):
            return f"Finished {result['shown']} hints", f"Possible matches · {result['possible']}. Nothing activated."
        return f"Finished {result['shown']} hints", "Visual walkthrough only. No controls activated."
    reason = {"hidden": "Covered or offscreen.", "missing": "No eligible match.",
              "ambiguous": "More than one match.", "stale": "The target or overlay changed.",
              "preview": "A supported local display is required."}.get(result["result"], "Check the control.")
    return f"Stopped at hint {result['step']} of {result['total']}", reason + " No controls activated."
