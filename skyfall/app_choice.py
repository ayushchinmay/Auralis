"""Resolve tools against running Windows apps before the first effect."""
from contextlib import ExitStack
from dataclasses import dataclass, replace
import re

from . import app_sequence, goal_views, launch, named_window, navigation
from .ollama import ProbeError


_names = "|".join(re.escape(name) for name, app in launch.ALIASES.items()
                  if app in navigation.APP_NAMES)
_pair = re.compile(rf"\bin ({_names}) or ({_names})(?=,? (?:and )?then |$)")
_scope = re.compile(r" in (?:(?:my|the|a) (browser|running app|office app))$")


@dataclass(frozen=True)
class Discovery:
    groups: tuple

    @property
    def inferred(self):
        return any(group[0].purposes for group in self.groups)


@dataclass(frozen=True, repr=False)
class Selection:
    request: Discovery
    windows: tuple  # (app, pid, hwnd) for a window, (app,) for a one-time start, None for inference

    @property
    def app(self):
        return self.windows[-1][0]

    @property
    def start(self):
        return len(self.windows[-1]) == 1


def _specific_tools(choices):
    """Remove weaker cross-app matches before window availability can bias a goal."""
    if len(choices) < 2:
        return choices
    evidence = {}
    for step in choices:
        purpose, = step.purposes
        terms = set(purpose.phrase.split()) - set("the for and with from where how can are you this that".split())
        for key, detail in purpose.choices:
            words = re.findall("[a-z]{3,}", (navigation.LABELS[key] + " " + detail).lower())
            evidence[step.app, key] = terms.intersection(words)
    kept = []
    for step in choices:
        purpose, = step.purposes
        candidates = tuple((key, detail) for key, detail in purpose.choices
                           if not any(other != step.app and len(words) >= 2
                                      and evidence[step.app, key] < words
                                      for (other, _), words in evidence.items()))
        if candidates:
            kept.append(replace(step, purposes=(replace(purpose, choices=candidates),)))
    return kept


def discover(text):
    """Prefer exact tools. Resolve descriptions only after checking running windows."""
    clauses = re.split(r",? (?:and )?then ", text)
    if len(clauses) > 4 or not any(_scope.search(c) for c in clauses):
        return ()
    groups = []
    for clause in clauses:
        scope = _scope.search(clause)
        command = clause[:scope.start()] if scope else clause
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
            for app in apps:
                purposes = goal_views.single(command, app + ".exe", picked=True)
                if purposes and len(purposes) == 1 and not purposes[0].exact:
                    choices.append(app_sequence.Step(app, command, purposes=purposes))
            choices = _specific_tools(choices)
        if not choices:
            return ()
        groups.append(tuple(choices))
    return Discovery(tuple(groups))


def plans(text):
    if not isinstance(text, str) or len(text) > 240 or not text.isprintable():
        return ()
    text = " ".join(text.lower().split()).rstrip(".?")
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
                  group[0].command for group in options.groups]
        if options.inferred:
            title = "Find tools with local AI" if panel.ai.get() else "Enable local AI to find tools"
            return panel.message(title, "\n".join(detail))
        return panel.message("Find one running app per tool", "\n".join(detail))
    choices = [" • ".join(step.describe(False) for step in steps)
               for steps in options]
    panel.message("Use running apps only", "\nIf unavailable, try ".join(choices))


def _interpret(session, live, guard):
    """One constrained answer per descriptive clause, using only live app IDs."""
    menus = []
    lines = ["Route the user to the view that lets them see or do what they describe. "
             "Do not answer the question. Select one view ID per step, independently. "
             "Choose abstain for a poor match or an ambiguous goal. Return only JSON."]
    for group in live:
        if not group[0].purposes:
            continue
        scope = " in " + navigation.APP_NAMES[group[0].app] if len(group) == 1 else ""
        lines.append(f"step{len(menus)+1}{scope}: show me {group[0].purposes[0].phrase}")
        menu = {}
        for step in group:
            for key, detail in step.purposes[0].choices:
                if key in menu:
                    return ()
                owner = "" if scope else navigation.APP_NAMES[step.app] + " "
                lines.append(f"{key} = {owner}{navigation.LABELS[key]} ({detail})")
                menu[key] = (step, key)
        menus.append(menu)
    if not menus:
        return tuple(group[0] for group in live)
    prompt = "\n".join(lines)
    if len(prompt.encode()) > 3200 or any(len(m) > 16 for m in menus):
        return ()
    guard.check()
    answers = session.model_call(lambda: session._infer(
        lambda router: router.choose_views(prompt, [tuple(m) for m in menus])), check=guard.check)
    guard.check()
    if type(answers) is not tuple or len(answers) != len(menus):
        return ()
    resolved = []
    pairs = iter(zip(menus, answers))
    for group in live:
        if not group[0].purposes:
            resolved.append(group[0])
            continue
        menu, answer = next(pairs)
        if type(answer) is not str or answer not in menu:
            return ()
        step, key = menu[answer]
        if not goal_views.valid_routes(step.purposes, ((step.app, key),)):
            return ()
        resolved.append(replace(step, command="open " + navigation.LABELS[key], purposes=()))
    return tuple(resolved)


def _start_options(options, resolved, group, guard):
    """Offer only installed, verified apps. Execution verifies each image again."""
    desktop = named_window.Desktop()
    choices = []
    for step in group:
        guard.check()
        if step.app not in launch.CATALOG:
            continue
        try:
            with launch.executable(step.app, desktop):
                choices.append(Selection(options, resolved + ((step.app,),)))
        except ProbeError as exc:
            if str(exc) not in ("launch_missing", "launch_untrusted", "launch_ambiguous"):
                raise
    guard.check()
    return tuple(choices)


def _resolve(work, options, boundary, stop, progress, selection):
    from .ask import Review
    if selection is not None and (
            not isinstance(selection, Selection) or selection.request != options
            or not 1 <= len(selection.windows) <= len(options.groups)):
        raise ProbeError("named_changed")
    bound = selection.windows if selection else ()
    resolved = ()
    steps = []
    live = []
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
                            if expected == (step.app,):
                                found.append(replace(step, explicit=True))
                            continue
                        raise
                    found.append(replace(step, identity=window[:2]))
                guard.check()
                if expected and (len(found) != 1 or found[0].identity != expected[1:]):
                    raise ProbeError("named_changed")
                if not found:
                    choices = _start_options(options, resolved, group, guard)
                    if choices:
                        return Review("navigation", "No matching window",
                                      f"Start an app for “{group[0].command}” and continue this request?",
                                      "abstain", app_options=choices)
                    names = " or ".join(navigation.APP_NAMES[s.app] for s in group)
                    return Review("navigation", "No matching window", "Open " + names + " and try again.", "abstain")
                keys = [key for s in found for key, _ in s.purposes[0].choices] if found[0].purposes else []
                if len(found) > 1 and (not keys or len(keys) != len(set(keys))):
                    choices = tuple(Selection(options, resolved + ((s.app, *s.identity),)) for s in found)
                    return Review("navigation", "Which app?",
                                  f"Choose an app for “{group[0].command}” to continue.",
                                  "abstain", app_options=choices)
                live.append(found)
                resolved += ((found[0].app, *found[0].identity) if len(found) == 1 else None,)
            if options.inferred and progress:
                progress(0, None, "Finding tools with local AI")
            selected = _interpret(work.session, live, guard)
            if not selected:
                return Review("navigation", "No clear match", "Name the app or tool. No windows changed.", "abstain")
            for step in selected:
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
        start = any(step.explicit for step in steps)
        try:
            return app_sequence.execute(work, tuple(steps), boundary, stop, ai=False, startup=False,
                                        explicit=start, progress=progress)
        finally:
            # A choice applies only to this request, even if every app was closed.
            if start:
                work.app_replay = None


def run(work, options, boundary, stop, progress, selection=None, *, ai=False):
    from .ask import Review
    work.discard()
    work.last_menu = work.tool_context = work.tab_context = work.app_replay = None
    if isinstance(options, Discovery):
        if options.inferred and ai is not True:
            return Review("navigation", "Local AI is off", "Enable local AI or name the tools.", "abstain")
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
