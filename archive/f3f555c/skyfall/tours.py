"""Read-only, interruptible sequences of accessibility hints."""

from dataclasses import dataclass
import os
import re
import time

from . import grounding, meaning
from .finder import (can_interpret, eligible_label, lookup, parse_target,
                     scoped_target, supports_scope, within_request)
from .interruption import DispatchGuard, input_boundary
from .ollama import ProbeError


@dataclass(frozen=True, repr=False)
class Step:
    tool: str
    role: str
    name: str | grounding.Position
    literal: bool = False
    within: tuple[str, str] | tuple[str, str, str] | None = None
    browser: str | None = None


def browser_steps(destinations, limit):
    """Only complete, read-only routes on one verified browser are eligible."""
    if not 2 <= len(destinations) <= min(limit, 6):
        return ()
    names = {"Google Chrome": "chrome", "Microsoft Edge": "msedge", "Chromium": "chromium"}
    steps = []
    for destination in destinations:
        if not destination or not destination.tool or not destination.default:
            return ()
        profile, command, _ = destination.default
        browser = names.get(profile.title)
        if not browser or (steps and steps[0].browser != browser):
            return ()
        steps.append(Step(destination.tool, "browser", command, literal=True, browser=browser))
    return tuple(steps)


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
        if match := within_request(request):
            try:
                binding = scoped_target(match)
            except ProbeError:
                return None
            if not binding:
                return None
            role, name, within = binding
            steps.append(Step(tool, role, name, literal=True, within=within))
            continue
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
        steps.append(Step(tool, role, name, role == "searchbox" or '"' in request))
    return tuple(steps)


def monitor(stop):
    if os.name == "nt":
        return DispatchGuard(input_boundary(), stop)
    from .linux_input import X11Boundary, X11Guard
    return X11Guard(X11Boundary(), stop)


def play(backend, steps, guard, *, progress=None, suggest=None, wait=None):
    """The guard is live before any search. Keep every target bound to its preflight identity."""
    count = len(steps)
    if not 2 <= count <= 6:
        raise ProbeError("control_query")
    deadline = time.monotonic() + 25
    shown = 0
    possible = 0
    inferred = {}

    def check():
        guard.check()
        if time.monotonic() >= deadline:
            raise ProbeError("control_budget")

    def report(state, index):
        return dict(result=state, tour=True, step=index, shown=shown, total=count,
                    **({"inferred": len(inferred)} if inferred else {}),
                    **({"possible": possible} if possible else {}))

    def search(item):
        if item.within is None:
            return lookup(backend, item.role, item.name, check, allow_short=not item.literal)
        hit = backend.find(item.role, item.name, within=item.within)
        check()
        return hit

    pins = []
    try:
        browser = steps[0].browser
        if any(item.browser != browser for item in steps):
            raise ProbeError("control_query")
        for index, item in enumerate(steps, 1):
            if item.within is not None and not supports_scope(backend):
                return report("missing", index)
        missing = {}
        if browser:
            check()
            state, index, pins = backend.browser_route(browser, [item.name for item in steps], guard, check)
            check()
            if state != "ready":
                return report(state, index)
            if len(pins) != count:
                raise ProbeError("control_provider")
        for index, item in enumerate(() if browser else steps, 1):
            check()
            hit = search(item)
            if (hit.state == "missing" and suggest is not None and not item.literal and item.within is None
                    and can_interpret(item.name, item.role)):
                missing[index] = item.name
                continue
            if hit.state != "found":
                return report(hit.state, index)
            if missing:
                continue  # The bridge needs consecutive pins. Repeat this search after interpretation.
            possible += int(hit.partial)
            state, pin = backend.pin(index)
            check()
            if state != "ready":
                return report(state, index)
            pins.append(pin)
        if missing:
            check()
            phrases = tuple(missing.values())
            guesses = wait(lambda: suggest(phrases), check=check) if wait else suggest(phrases)
            check()
            if type(guesses) is not tuple or len(guesses) != len(missing):
                raise ProbeError("invalid_decision")
            for (index, phrase), guess in zip(missing.items(), guesses, strict=True):
                if not meaning.accepted(phrase, guess):
                    return report("missing", index)
                inferred[index] = guess
            for index in range(len(pins)+1, count+1):
                item = steps[index-1]
                check()
                hit = search(item)
                if index in inferred:
                    if hit.state != "missing":
                        return report("stale", index)
                    hit = backend.find(item.role, inferred[index])
                    check()
                    if hit.partial:
                        return report("stale", index)
                if hit.state != "found":
                    return report(hit.state, index)
                possible += int(hit.partial)
                state, pin = backend.pin(index, inferred=True) if index in inferred else backend.pin(index)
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
            visible = backend.showing()
            check()
            if not visible:
                return report("stale", index)
            shown += 1
        return report("verified", count)
    finally:
        backend.clear()


def summary(result):
    if result["result"] == "verified":
        if result.get("inferred"):
            return f"Finished {result['shown']} hints", f"AI suggestions · {result['inferred']}. Nothing activated."
        if result.get("possible"):
            return f"Finished {result['shown']} hints", f"Possible matches · {result['possible']}. Nothing activated."
        return f"Finished {result['shown']} hints", "Visual walkthrough only. No controls activated."
    reason = {"hidden": "Covered or offscreen.", "missing": "No eligible match.",
              "ambiguous": "More than one match.", "stale": "The target or overlay changed.",
              "preview": "A supported local display is required."}.get(result["result"], "Check the control.")
    return f"Stopped at hint {result['step']} of {result['total']}", reason + " No controls activated."
