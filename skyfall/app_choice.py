"""Resolve tools against running Windows apps before the first effect."""
from contextlib import ExitStack
from dataclasses import dataclass, replace
import re

from . import app_sequence, launch, named_window, navigation
from .ollama import ProbeError


_names = "|".join(re.escape(name) for name, app in launch.ALIASES.items()
                  if app in navigation.APP_NAMES)
_pair = re.compile(rf"\bin ({_names}) or ({_names})(?=,? (?:and )?then |$)")
_scope = re.compile(r" in (?:(?:my|the|a) (browser|running app|office app))$")


@dataclass(frozen=True)
class Discovery:
    groups: tuple


@dataclass(frozen=True, repr=False)
class Selection:
    request: Discovery
    windows: tuple  # (app, pid, hwnd) for each clause through the chosen tool

    @property
    def app(self):
        return self.windows[-1][0]


def discover(text):
    """Match each exact tool independently. Window lookup belongs on the worker."""
    clauses = re.split(r",? (?:and )?then ", text)
    if len(clauses) > 4 or not any(_scope.search(c) for c in clauses):
        return ()
    groups = []
    for clause in clauses:
        scope = _scope.search(clause)
        command = clause[:scope.start()] if scope else clause
        if not command.startswith(("open ", "show ", "find ")):
            return ()
        apps = navigation.APP_NAMES
        if scope and scope[1] == "browser":
            apps = ("chrome", "msedge")
        elif scope and scope[1] == "office app":
            apps = ("winword", "excel", "powerpnt")
        choices = []
        for app in apps:
            step = app_sequence.Step(app, command)
            routes = step.routes()
            if len(routes) == 1 and routes[0][0] == app:
                choices.append(step)
        if not choices:
            return ()
        groups.append(tuple(choices))
    return Discovery(tuple(groups))


def plans(text):
    if not isinstance(text, str) or len(text) > 240 or not text.isprintable():
        return ()
    text = " ".join(text.lower().split()).removesuffix(".")
    if " or " not in text:
        return discover(text) if " in " in text else ()
    if text.count(" or ") != 1 or not (match := _pair.search(text)):
        return ()
    options = []
    for name in match.groups():
        command = text[:match.start(1)] + name + text[match.end():]
        steps = app_sequence.parse(command)
        if not steps and (app := navigation.named_app(command)):
            steps = (app_sequence.Step(app, command),)
        if not steps or any(not s.command or s != app_sequence.Step(s.app, s.command)
                            or not s.routes() for s in steps):
            return ()
        options.append(steps)
    first, second = options
    if len(first) != len(second):
        return ()
    changed = [(a.app, b.app) for a, b in zip(first, second) if a.app != b.app]
    if changed != [tuple(launch.ALIASES[name] for name in match.groups())]:
        return ()

    def keys(steps):
        return tuple(tuple(key for _, key in step.routes()) for step in steps)
    return tuple(options) if keys(first) == keys(second) else ()


def preview(panel):
    options = plans(panel.text.get())
    if isinstance(options, Discovery):
        detail = [" / ".join(navigation.APP_NAMES[s.app] for s in group) + " → " +
                  group[0].command.split(" ", 1)[1] for group in options.groups]
        return panel.message("Find one running app per tool", "\n".join(detail))
    choices = [" • ".join(step.describe(False) for step in steps)
               for steps in options]
    panel.message("Use running apps only", "\nIf unavailable, try ".join(choices))


def _resolve(work, options, boundary, stop, progress, selection):
    from .ask import Review
    if selection is not None and (
            not isinstance(selection, Selection) or selection.request != options
            or not 1 <= len(selection.windows) <= len(options.groups)):
        raise ProbeError("named_changed")
    bound = selection.windows if selection else ()
    resolved = ()
    steps = []
    with ExitStack() as leases:
        with app_sequence.DispatchGuard(boundary, stop) as guard:
            for index, group in enumerate(options.groups):
                expected = bound[index] if index < len(bound) else None
                found = []
                for step in group:
                    if expected and step.app != expected[0]:
                        continue
                    guard.check()
                    try:
                        window = leases.enter_context(named_window.select(
                            step.app, stop, preferences=bool(navigation.preference_page(step.routes()))))
                    except ProbeError as exc:
                        if str(exc) == "named_missing":
                            continue
                        raise
                    found.append(replace(step, identity=window[:2]))
                guard.check()
                if expected and (len(found) != 1 or found[0].identity != expected[1:]):
                    raise ProbeError("named_changed")
                if not found:
                    names = " or ".join(navigation.APP_NAMES[s.app] for s in group)
                    return Review("navigation", "No matching window", "Open " + names + " and try again.", "abstain")
                if len(found) > 1:
                    choices = tuple(Selection(options, resolved + ((s.app, *s.identity),)) for s in found)
                    return Review("navigation", "Which app?",
                                  f"Choose where to {group[0].command} and continue. Nothing has opened yet.",
                                  "abstain", app_options=choices)
                step = found[0]
                resolved += ((step.app, *step.identity),)
                if steps and steps[-1].app == step.app:
                    previous = steps.pop()
                    if previous.identity != step.identity:
                        raise ProbeError("named_changed")
                    combined = replace(step, command=previous.command + " then " + step.command)
                    if combined.routes() != previous.routes() + step.routes():
                        return Review("navigation", "Separate these tools",
                                      "Open the tools in separate requests.", "abstain")
                    step = combined
                steps.append(step)
        if len({s.app for s in steps}) != len(steps):
            return Review("navigation", "Same app twice", "Group tools for the same app together.", "abstain")
        # Keep process handles live through signed executable and window checks.
        return app_sequence.execute(work, tuple(steps), boundary, stop, ai=False, startup=False,
                                    explicit=False, progress=progress)


def run(work, options, boundary, stop, progress, selection=None):
    from .ask import Review
    work.discard()
    work.last_menu = work.tool_context = work.tab_context = work.app_replay = None
    if isinstance(options, Discovery):
        return _resolve(work, options, boundary, stop, progress, selection)
    if selection is not None:
        raise ProbeError("named_changed")
    for steps in options:
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        try:
            return app_sequence.execute(work, steps, boundary, stop, ai=False, startup=False,
                                        explicit=False, progress=progress)
        except app_sequence.Unavailable:
            continue
        finally:
            # A fixed replay would silently discard the original preference.
            work.app_replay = None
    return Review("navigation", "Required windows missing",
                  "Open the apps for either option and try again.", "abstain")
