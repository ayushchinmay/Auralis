"""Turn an explicit Quick bar question into one reviewable local suggestion."""
from dataclasses import dataclass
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
    r"camera|mic|microphone|webcam|notifications?|permissions?|passwords?|credentials?|"
    r"ignore|instructions?|prompt|override|json|never|not|without|instead|unless|except)\b")


def purposes(app, query, limit):
    """Local eligibility check only. No inference, title reads or query cache."""
    if (type(app) is not str or app not in ("chrome", "msedge", "code")
            or type(query) is not str or not 4 <= len(query) <= 120
            or not query.isascii() or not query.isprintable()
            or type(limit) is not int or limit <= 0 or tool_choices.choices(app, query)):
        return ()
    raw = " ".join(query.lower().split())
    parts = re.split(r",? (?:and )?then ", raw)
    if not 1 <= len(parts) <= 3:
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
    # Only offer inference if there is at least one possible complete plan.
    # Three clauses with small per-clause menus keep this search bounded.
    for keys in product(*(dict(item.choices) for item in group)):
        steps = tuple((app, key) for key in keys)
        if navigation.cost(steps) <= limit and tool_choices.row_for(app, steps):
            return group
    return ()


def suggest(session, window, query, boundary, stop):
    """Resolve the entire plan before any focus transfer. The caller owns the lease."""
    if not window or not boundary or stop is None or stop.is_set():
        raise ProbeError("tabs_cancelled")
    limit = session.config["safety"]["max_batch"]
    group = purposes(window.app, query, limit)
    if not group:
        return None
    window.verify(stop)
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
    """One session hint. It carries neither the words nor an action grant."""
    scope: tuple
    question: bytes
    menus: tuple
    steps: tuple


def _question(query):
    return sha256(" ".join(query.lower().split()).encode()).digest()


def candidate(window, query, command, limit):
    """Bind the approved row to the current question and available menus."""
    group = purposes(window.app, query, limit)
    steps = tool_choices.routes(window.app, command)
    if not group or not goal_views.valid_routes(group, steps) or navigation.cost(steps) > limit:
        return None
    return VerifiedTools((window.app, window.pid, window.handle), _question(query),
                         tuple(navigation.choice_key(item) for item in group), steps)


def recalled(hint, window, query, limit):
    """Offer a previously verified row for fresh approval in the same app window."""
    if (type(hint) is not VerifiedTools or not window or type(query) is not str or len(query) > 120
            or hint.scope != (window.app, window.pid, window.handle) or hint.question != _question(query)):
        return None
    row = tool_choices.row_for(window.app, hint.steps)
    if row and candidate(window, query, row[1], limit) == hint:
        return row
    return None
