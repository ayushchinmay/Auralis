"""Turn an explicit Quick bar question into one reviewable local suggestion."""
from dataclasses import dataclass, replace
from hashlib import sha256
from itertools import product
import re

from . import goal_views, navigation, tool_choices
from .advice import REVIEW, SENSITIVE
from .ollama import ProbeError


# The bar can only open tools. It cannot answer a status question, manipulate
# a setting or grant access, even when the same page also has a safe route.
_OUTSIDE_BAR = re.compile(
    r"\b(?:set|change|adjust|modify|edit|toggle|enable|disable|switch|hide|start|stop|"
    r"download|upload|update|save|run|execute|replace|reset|send|install|allow|block|"
    r"camera|mic|microphone|webcam|notifications?|permissions?|passwords?|credentials?|sudoku|"
    r"ignore|instructions?|prompt|override|json|never|not|without|instead|unless|except)\b")


def _clauses(query):
    return re.split(r",? (?:and )?then ", " ".join(query.lower().split()))


def purposes(app, query, limit):
    """Local eligibility check only. No inference, title reads or query cache."""
    if (type(app) is not str or app not in tool_choices.APPS
            or type(query) is not str or not 4 <= len(query) <= 120
            or not query.isascii() or not query.isprintable()
            or type(limit) is not int or limit <= 0 or tool_choices.choices(app, query)):
        return ()
    if app in ("chrome", "msedge"):
        from .browser_shortcut import reserved
        if reserved(app, query):
            return ()
    parts = _clauses(query)
    if not 1 <= len(parts) <= (1 if app in tool_choices.SINGLE_APPS else 3):
        return ()
    normalized = []
    for part in parts:
        # Preserve exact tools in a mixed plan. The model gets only the
        # remaining descriptions, never a chance to replace an exact step.
        exact = tool_choices.resolve(app, part)
        if exact:
            normalized.append(exact)
            continue
        if (not part or SENSITIVE.search(part) or _OUTSIDE_BAR.search(part)
                or any(re.search(pattern, part) for _, pattern in REVIEW)):
            return ()
        if part.startswith(("which ", "what ", "my ", "the ")):
            part = "show me " + part
        normalized.append(part)
    groups = goal_views.groups(" then ".join(normalized), picked=app)
    if len(groups) != 1 or len(groups[0]) != len(parts):
        return ()
    group = groups[0]
    if (goal_views.minimum_cost(group) > limit
            or len({item.phrase for item in group if item.phrase}) != sum(not item.exact for item in group)
            or any(item.app != app or item.permission_read
                   or not all(tool_choices.row_for(app, ((app, key),)) for key, _ in item.choices)
                   for item in group)):
        return ()
    return group if _feasible(app, group, limit) else ()


def _feasible(app, group, limit):
    # Three clauses with small per-clause menus keep this search bounded.
    for keys in product(*(dict(item.choices) for item in group)):
        steps = tuple((app, key) for key in keys)
        if navigation.cost(steps) <= limit and tool_choices.row_for(app, steps):
            return True
    return False


def suggest(session, window, query, boundary, stop, *, hint=None):
    """Resolve the entire plan before any focus transfer. The caller owns the lease."""
    if not window or not boundary or stop is None or stop.is_set():
        raise ProbeError("tabs_cancelled")
    limit = session.config["safety"]["max_batch"]
    group = purposes(window.app, query, limit)
    if not group:
        return None
    window.verify(stop)
    if hint is not None:
        group = _pin(hint, window, query, group)
        if not group or not _feasible(window.app, group, limit):
            return None
        if all(item.exact for item in group):
            return _row(window.app, group, limit) if not stop.is_set() else None
    result = goal_views.resolve(session, (group,), boundary, stop, window.verify)
    if not result or stop.is_set():
        return None
    routes, inferred = result[0]
    if (not inferred or not goal_views.valid_routes(group, routes)
            or navigation.cost(routes) > limit):
        return None
    return tool_choices.row_for(window.app, routes)


@dataclass(frozen=True, repr=False)
class VerifiedTools:
    """Recent verified matches in one window. No text or authority."""
    scope: tuple
    matches: tuple


def consume(previous, pending):
    """Only the steps being opened need fresh verification."""
    if type(previous) is not VerifiedTools or previous.scope != pending.scope:
        return None
    used = dict(pending.matches)
    remaining = tuple(pair for pair in previous.matches if pair[0] not in used)
    return VerifiedTools(previous.scope, remaining) if remaining else None


def remember(previous, verified):
    if type(previous) is not VerifiedTools or previous.scope != verified.scope:
        return verified
    recent = dict(previous.matches)
    for key, route in verified.matches:
        recent.pop(key, None)
        recent[key] = route
    return VerifiedTools(verified.scope, tuple(recent.items())[-12:])


def _key(clause, purpose):
    # Preserve the speaker's whole clause, even the question prefix which
    # the goal parser normally removes. choice_key includes the live menu.
    return sha256(clause.encode("ascii")).digest(), navigation.choice_key(purpose)


def candidate(window, query, command, limit):
    """Bind the approved row to the current question and available menus."""
    group = purposes(window.app, query, limit)
    steps = tool_choices.routes(window.app, command)
    if not group or not goal_views.valid_routes(group, steps) or navigation.cost(steps) > limit:
        return None
    matches = tuple((_key(clause, item), route) for clause, item, route in
                    zip(_clauses(query), group, steps, strict=True) if not item.exact)
    return VerifiedTools((window.app, window.pid, window.handle), matches)


def recalled(hint, window, query, limit):
    """Rebuild a complete suggestion for fresh approval in the same window."""
    if (type(hint) is not VerifiedTools or not window or type(query) is not str or len(query) > 120
            or hint.scope != (window.app, window.pid, window.handle)):
        return None
    group = purposes(window.app, query, limit)
    if not group:
        return None
    return _row(window.app, _pin(hint, window, query, group), limit)


def _pin(hint, window, query, group):
    if type(hint) is not VerifiedTools or hint.scope != (window.app, window.pid, window.handle):
        return group
    known = dict(hint.matches)
    pinned = []
    for clause, item in zip(_clauses(query), group, strict=True):
        if item.exact:
            # A new deterministic step must also be an exact Quick bar
            # command. Never promote a prefix or a wider Ask-only alias.
            command = tool_choices.resolve(window.app, clause)
            if tool_choices.routes(window.app, command) != ((window.app, item.exact),):
                return ()
        else:
            route = known.get(_key(clause, item))
            if route:
                if route[0] != item.app or route[1] not in dict(item.choices):
                    return ()
                item = replace(item, exact=route[1], choices=tuple(
                    pair for pair in item.choices if pair[0] == route[1]))
        pinned.append(item)
    return tuple(pinned)


def _row(app, group, limit):
    if not group or not all(item.exact for item in group):
        return None
    routes = tuple((item.app, item.exact) for item in group)
    if goal_views.valid_routes(group, routes) and navigation.cost(routes) <= limit:
        return tool_choices.row_for(app, routes)
    return None
