"""Plan a whole named Windows request before opening any application."""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path
import re

from . import chrome_status, editors, goal_views, launch, named_window, navigation, target
from . import explorer_goals
from .interruption import DispatchGuard
from .ollama import ProbeError


_METRIC_NAMES = {"cpu": "CPU", "memory": "memory", "both": "CPU and memory",
                 "topcpu": "CPU (top three)", "topmemory": "memory (top three)"}


# Routine-only IDs preserve the read intent without persisting a device
# state. Native navigation still receives the existing fixed page IDs.
DEVICE_CHECKS = {"check" + key.removesuffix("prefs"): name for key, name in navigation.DEFAULT_NAMES.items()}
_CONDITIONS = {"blocked": "block", "set to ask": "ask", "allowed": "allow", "on": "on", "off": "off"}


def _stored_keys(command, routes):
    if checks := chrome_status.report(command, routes):
        return checks
    if routes and navigation.device_report(command, routes):
        return tuple("check" + key.removesuffix("prefs") for _, key in routes)
    return tuple(key for _, key in routes)


@dataclass(frozen=True, repr=False)
class Step:
    app: str
    command: str = ""
    explicit: bool = False
    purposes: tuple = ()
    workspace: bool = False
    returning: bool = False
    file_goal: explorer_goals.Goal | None = None
    tab_metric: str = ""
    manager: tuple = ()  # one short-lived follow-up, never a saved route
    when: str = ""  # required Chrome permission default or switch state for the next step
    identity: tuple = ()  # discovered (pid, hwnd), valid for this request only

    def routes(self):
        if self.purposes and all(p.exact for p in self.purposes):
            return tuple((self.app, p.exact) for p in self.purposes)
        return navigation.plan(self.command, self.app + ".exe") if self.command else ()

    def describe(self, startup):
        if self.file_goal:
            goal = self.file_goal
            what = ("Open folder" if goal.order == "folder" else "Select named file" if goal.name else
                    f"Select {goal.order} {goal.kind}" + (" by filename" if goal.fragment else ""))
            if goal.day:
                what += f" modified {goal.day} (local time)"
            return f"File Explorer → {goal.location} → {what}"
        if self.manager:
            return ("Recheck " + launch.CATALOG[self.app].title + " in the same Task Manager"
                    + " - Compare visible tab " + _METRIC_NAMES[self.tab_metric])
        if self.returning:
            text = "Switch back to " + launch.CATALOG[self.app].title
            return text + (" → " + navigation.LABELS[self.routes()[0][1]] if self.command else "")
        text = ("Open " if startup or self.explicit else "Use running ") + launch.CATALOG[self.app].title
        if self.app == "chrome" and self.command and (checks := chrome_status.report(self.command, self.routes())):
            return text + " - " + chrome_status.preview(checks)
        if self.purposes and self.workspace:
            for item in self.purposes:
                allowed = " / ".join(navigation.LABELS[key] for key, _ in item.choices)
                text += " → " + (allowed if item.exact else "Local AI · " + allowed)
        elif self.purposes and self.purposes[0].permission_read:
            return text + " - " + navigation.device_preview(self.command, self.routes())
        elif self.purposes:
            text += " → " + goal_views.describe(self.purposes)
        elif self.command:
            routes = self.routes()
            if note := navigation.device_preview(self.command, routes):
                return text + " - " + note
            text += " → " + (" → ".join(navigation.LABELS[key] for _, key in routes) or "Local AI picks one view")
        if self.when:
            subject = "switch" if self.when in ("on", "off") else "Chrome default"
            text = f"Only if the {subject} is {self.when.title()} → " + text
        if self.tab_metric:
            text += " \u2192 Compare visible tab " + _METRIC_NAMES[self.tab_metric]
        return text


def _app_list(text):
    """A shared opening verb applies only to an exact list of catalog names."""
    match = re.fullmatch(r"(?:please )?(?:open|start|launch) (.+?)[.!]?", text)
    if match:
        names = re.split(r", (?:and )?| (?:and|then) ", match[1])
        if 2 <= len(names) <= 4 and all(name in launch.ALIASES for name in names):
            return [Step(launch.ALIASES[name], explicit=True) for name in names]


def _can_continue(app, routes):
    # Separate windows, modal dialogs and transient pickers end a request.
    return not routes or (app not in editors.DIALOG_APPS and not routes[-1][1].startswith("menu") and
                          routes[-1][1] not in ("tasks", "palette", "quick"))


def _return_view(app, key):
    # Only ordinary pages and panels. Exclude dialogs, popups and Task Manager.
    if app == "code":
        return key in editors.SIDEBAR or key in editors.PANELS
    if app in ("chrome", "msedge"):
        return (key in ("settings", "extensions") or key in navigation.SECTIONS
                or (app == "chrome" and key in ("downloads", "bookmarks", "history")))
    return False


def _group_step(group):
    command = ""
    if group[0].permission_read:
        names = " and ".join(navigation.DEFAULT_NAMES[p.exact].lower() for p in group)
        command = f"Check {names} permissions in Chrome"
    return Step(group[0].app, command, purposes=group)


def _switch_plan(condition, ai):
    """Bind the condition by name. An inferred destination cannot define or see the test."""
    from . import workspace_plan
    key, when, target = condition
    page, label, _ = chrome_status.CHECKS[key]
    command = f"check {label.lower()} in chrome"
    first = Step("chrome", command)
    if chrome_status.report(command, first.routes()) != (key,):
        return ()
    if target.startswith("open "):
        app = navigation.named_app(target, ai=False)
        if not app:
            return ()
        second = Step(app, target, when=when)
        if len(second.routes()) == 1:
            return first, second
        return ()
    # Accept only a standalone, explicitly scoped browser measurement.
    # No launch, file selection, plan repeat or extra steps can be inherited.
    metric = workspace_plan.parse(target)
    if len(metric) == 1 and metric[0].tab_metric in _METRIC_NAMES:
        step, = metric
        if (step.explicit or step.purposes or step.file_goal or step.manager or step.returning
                or step.app not in ("chrome", "msedge") or step.routes() != ((step.app, "tasks"),)):
            return ()
        return first, Step(step.app, "Open Browser Task Manager", when=when, tab_metric=step.tab_metric)
    if ai is True:
        groups = goal_views.groups(target)
        if len(groups) == 1 and len(groups[0]) == 1 and not groups[0][0].exact:
            purpose = goal_views.Purpose("chrome", "", ((page, navigation.LABELS[page]),), page)
            return (Step("chrome", command, purposes=(purpose,)),
                    Step(groups[0][0].app, target, purposes=groups[0], when=when))
    return ()


def parse(text, *, ai=False):
    """Each group names its app. Only a validated same-app route may omit a repeated name."""
    if type(text) is not str or not text.isprintable() or len(text) > 240:
        return ()
    if condition := chrome_status.condition(text):
        return _switch_plan(condition, ai)
    if (text.lower().strip().startswith(("if ", "please if ")) or
            not any(token in text.lower() for token in (" then ", " and ", ", "))):
        return ()
    if " then if " in text.lower():
        # This grammar is closed. Never pass the condition to an AI planner
        # or let an extra clause turn it into an unconditional sequence.
        match = re.fullmatch(
            r"check ([a-z]+|java script|pop[ -]ups?)(?: permissions)? in chrome,? "
            r"then if (blocked|set to ask|allowed) ([a-z0-9 ]+?)[?.!]?", text.lower(), re.ASCII)
        if not match or " then " in match[3]:
            return ()
        # Resolve one explicit topic before considering the second clause.
        # Ask is a device default, Allow is a content default.
        routes = navigation.single_device(f"check {match[1]} permissions in chrome")
        when = _CONDITIONS[match[2]]
        if not routes or not navigation.valid_default(routes[0][1], when):
            return ()
        topic = navigation.DEFAULT_NAMES[routes[0][1]].lower()
        first = Step("chrome", f"check {topic} permissions in chrome")
        if first.routes() != routes or not navigation.device_report(first.command, routes):
            return ()
        if not match[3].startswith("open "):
            if ai is not True:
                return ()
            plans = goal_views.groups(first.command + " then " + match[3])
            if (len(plans) != 2 or not plans[0][0].permission_read or len(plans[1]) != 1
                    or plans[1][0].exact):
                return ()
            return _group_step(plans[0]), Step(plans[1][0].app, match[3], purposes=plans[1], when=when)
        app = navigation.named_app(match[3], ai=False)
        if not app or app == "chrome":
            return ()
        second = Step(app, match[3], when=when)
        if len(second.routes()) != 1:
            return ()
        return first, second
    if tail := explorer_goals.sequence_file(text):
        prefix, goal = tail
        if not prefix or "switch back" in prefix.lower():
            return ()
        if explicit := launch.request(prefix):
            groups = (Step(*explicit, explicit=True),)
        elif app := navigation.named_app(prefix, ai=False):
            groups = (Step(app, prefix),)
        else:
            groups = parse(prefix, ai=False)
            if not groups:
                # Only the app clauses reach the workflow planner. Retain the exact
                # launch scope and reject inferred, modal or measurement plans.
                from . import workspace_plan
                plan = workspace_plan.parse(prefix)
                if not plan or any(not s.explicit or s.purposes or s.tab_metric or not s.routes()
                                   or not _can_continue(s.app, s.routes()) for s in plan):
                    return ()
                groups = tuple(Step(s.app, s.command, explicit=True) for s in plan)
        if (not 1 <= len(groups) <= 3 or any(s.app == "explorer" or s.purposes or s.file_goal for s in groups)
                or not _can_continue(groups[-1].app, groups[-1].routes())):
            return ()
        return (*groups, Step("explorer", explicit=True, file_goal=goal))
    text = " ".join(text.lower().replace("’", "'").split())
    if not text.isascii() or launch.request(text) or navigation.named_app(text, ai=ai):
        return ()
    if "switch back" in text:
        match = re.fullmatch(r"(.+?),? then switch back to ([a-z ]+?)(?: and open ([a-z ]+))?[.!]?", text)
        if not match or "switch back" in match[1]:
            return ()
        # A bare return grants focus only. Never infer a destination.
        steps = parse(match[1], ai=False)
        app = launch.ALIASES.get(match[2])
        if (not steps or app not in {s.app for s in steps[:-1]}
                or not _can_continue(steps[-1].app, steps[-1].routes())):
            return ()
        visit = Step(app, returning=True)
        if match[3]:
            keys = [key for key, label in navigation.LABELS.items()
                    if _return_view(app, key) and label.lower() == match[3]]
            if len(keys) != 1:
                return ()
            visit = Step(app, "Open " + navigation.LABELS[keys[0]], returning=True)
            if visit.routes() != ((app, keys[0]),):
                return ()
        return (*steps, visit)
    if ai is True and len(plans := goal_views.groups(text)) >= 2:
        return tuple(_group_step(group) for group in plans)
    steps = _app_list(text) or []
    if not steps:
        parts = re.split(r",? (?:and then |then |and (?=(?:open|start|launch|bring up) ))", text)
        if not 2 <= len(parts) <= 8:
            return ()
        initial = _app_list(parts[0])
        if initial:
            steps.extend(initial)
            parts = parts[1:]
        elif not launch.request(parts[0]) and not navigation.named_app(parts[0], ai=ai):
            # The user can name a single app at the end of a view sequence,
            # e.g. “Open Search then Problems in VS Code”.
            for size in range(2, min(len(parts), 5)):
                group = " then ".join(parts[:size])
                if app := navigation.named_app(group, ai=ai):
                    steps.append(Step(app, group))
                    parts = parts[size:]
                    break
        for part in parts:
            explicit = launch.request(part)
            if (explicit and steps and steps[-1].app == "code" and explicit[0] == "explorer"
                    and navigation.plan(part, "code.exe")):
                return ()  # File Explorer could mean the editor's own Explorer view.
            app = explicit[0] if explicit else navigation.named_app(part, ai=ai)
            if app and (not steps or steps[-1].app != app):
                steps.append(Step(app, explicit[1] if explicit else part, bool(explicit)))
                continue
            if not steps or explicit:
                return ()
            previous = steps[-1]
            if previous.app not in named_window.APPS:
                return ()
            # Reparse the entire group to preserve the destination order and
            # terminal-dialog rules of the single-application planner.
            command = previous.command + " then " + part if previous.command else part
            if not previous.command and not navigation.plan(command, previous.app + ".exe"):
                command = "open " + part
            if not navigation.plan(command, previous.app + ".exe"):
                return ()
            steps[-1] = Step(previous.app, command, previous.explicit)
    if not 2 <= len(steps) <= 4 or len({s.app for s in steps}) != len(steps):
        return ()
    # Reject a non-final dialog even before AI picks the page. A plain launch is fine.
    if any((s.app in editors.DIALOG_APPS and s.command) or not _can_continue(s.app, s.routes())
           for s in steps[:-1]):
        return ()
    return tuple(steps)


def fixed_steps(command):
    """Use the same whole-request grammar as named Ask, with no inference fallback."""
    if type(command) is not str or not 1 <= len(command) <= 240 or not command.isprintable():
        raise ValueError("Invalid routine request")
    if explorer_goals.sequence_file(command):
        raise ValueError("File requests cannot be saved in routines")
    if explicit := launch.request(command):
        steps = (Step(*explicit, explicit=True),)
    elif app := navigation.named_app(command, ai=False):
        steps = (Step(app, command),)
    else:
        steps = parse(command, ai=False)
    result = []
    for step in steps:
        routes = step.routes()
        if (step.when or step.file_goal or step.purposes or (step.command and not routes)
                or any(owner != step.app for owner, _ in routes)):
            raise ValueError("Unsupported routine step")
        result.append((step.app, step.explicit, _stored_keys(step.command, routes)))
    if not result:
        raise ValueError("Name a supported app and its views")
    return tuple(result)


def fixed_command(steps):
    """Only a lossless round trip can become a replay. In particular, preserve explicit launches."""
    if type(steps) is not tuple or not 1 <= len(steps) <= 5:
        raise ValueError("Invalid routine")
    # A final visit to a prior window never grants a second launch.
    last = steps[-1]
    if (len(steps) >= 3 and type(last) is tuple and len(last) == 3 and type(last[0]) is str
            and last[0] in launch.CATALOG and last[1] is False and type(last[2]) is tuple
            and any(type(s) is tuple and len(s) == 3 and s[0] == last[0] for s in steps[:-2])):
        command = fixed_command(steps[:-1]) + " then switch back to " + launch.CATALOG[last[0]].title
        if last[2]:
            if len(last[2]) != 1 or type(last[2][0]) is not str or not _return_view(last[0], last[2][0]):
                raise ValueError("Invalid return view")
            command += " and open " + navigation.LABELS[last[2][0]]
        if fixed_steps(command) != steps:
            raise ValueError("Invalid return destination")
        return command
    if len(steps) > 4:
        raise ValueError("Invalid routine")
    apps = set()
    clauses = []
    for step in steps:
        if type(step) is not tuple or len(step) != 3:
            raise ValueError("Invalid routine step")
        app, explicit, keys = step
        if (type(app) is not str or app not in launch.CATALOG or app in apps or type(explicit) is not bool
                or type(keys) is not tuple or len(keys) > 4 or not (explicit or keys)
                or any(type(key) is not str or (key not in navigation.LABELS and key not in DEVICE_CHECKS
                                                and key not in chrome_status.CHECKS) for key in keys)):
            raise ValueError("Invalid app or destination")
        apps.add(app)
        title = launch.CATALOG[app].title
        if explicit:
            clauses.append("Open " + title)
        if any(key in chrome_status.CHECKS for key in keys):
            if app != "chrome" or not chrome_status.routes(keys):
                raise ValueError("Invalid Chrome switch check")
            suffix = "" if explicit else " in Chrome"
            clauses.append("Check " + " and ".join(chrome_status.CHECKS[k][1] for k in keys) + suffix)
            continue
        if any(key in DEVICE_CHECKS for key in keys):
            if app != "chrome" or len(keys) > 2 or not all(key in DEVICE_CHECKS for key in keys):
                raise ValueError("Invalid Chrome device check")
            suffix = "" if explicit else " in Chrome"
            devices = " and ".join(DEVICE_CHECKS[key].lower() for key in keys)
            clauses.append("Check " + devices + " permissions" + suffix)
            continue
        for index, key in enumerate(keys):
            scope = index == (len(keys)-1 if len(steps) == 1 else 0)
            suffix = " in " + title if not explicit and scope else ""
            clauses.append("Open " + navigation.LABELS[key] + suffix)
    # Keep a pure app list distinct from a view (e.g. File Explorer after VS Code).
    if len(apps) > 1 and all(not keys for _, _, keys in steps):
        command = "Open " + " and ".join(launch.CATALOG[app].title for app, _, _ in steps)
    else:
        command = " then ".join(clauses)
    if fixed_steps(command) != steps:
        raise ValueError("Routine no longer matches its routes")
    return command


def _metric_question(step):
    app = launch.CATALOG[step.app].title
    if step.tab_metric in navigation.RANKED_METRICS:
        column = navigation.RANKED_METRICS[step.tab_metric]
        return f"Which three {app} tabs use the most {_METRIC_NAMES[column]}?"
    subject = "tabs use" if step.tab_metric == "both" else "tab uses"
    return f"Which {app} {subject} the most {_METRIC_NAMES[step.tab_metric]}?"


def _conditional_command(steps):
    if len(steps) != 2 or steps[1].when not in _CONDITIONS.values():
        return None
    condition = next(label for label, value in _CONDITIONS.items() if value == steps[1].when)
    second = steps[1]
    if second.tab_metric and (second.app not in ("chrome", "msedge") or second.tab_metric not in _METRIC_NAMES):
        return None
    target = _metric_question(second).lower() if second.tab_metric else second.command
    text = f"{steps[0].command} then if {condition} {target}"
    return text if parse(text, ai=bool(steps[1].purposes)) == tuple(steps) else None


def replay_command(steps, prepared):
    """Reduce verified actions to catalog IDs. Never save partial or cross-app routes."""
    if any(s.identity for s in steps):
        return None
    if any(s.when for s in steps):
        if not _conditional_command(steps) or len(prepared) != 2 or prepared[0] != (steps[0].routes(), False):
            return None
        second = steps[1]
        if not second.purposes:
            return _conditional_command(steps) if prepared[1] == (second.routes(), False) else None
        routes, inferred = prepared[1]
        if not inferred or not goal_views.valid_routes(second.purposes, routes):
            return None
        # Replay re-reads Chrome, never the model's input or a past answer.
        command = "open " + navigation.LABELS[routes[0][1]] + " in " + launch.CATALOG[second.app].title
        fixed = Step(second.app, command.lower(), when=second.when)
        if fixed.routes() != routes:
            return None
        return _conditional_command((Step("chrome", steps[0].command.lower()), fixed))
    if len(steps) == len(prepared) == 1 and steps[0].tab_metric:
        step = steps[0]
        if (step.app in ("chrome", "msedge") and step.tab_metric in _METRIC_NAMES
                and tuple(prepared[0][0]) == ((step.app, "tasks"),) and not step.file_goal):
            # Replay the question with fresh readings and no launch grant.
            return _metric_question(step)
    entries = []
    for step, (routes, _) in zip(steps, prepared, strict=True):
        if step.file_goal:
            return None
        if any(owner != step.app for owner, _ in routes):
            return None
        entries.append((step.app, step.explicit, _stored_keys(step.command, routes)))
    try:
        command = fixed_command(tuple(entries))
    except ValueError:
        return None
    if not any(s.tab_metric for s in steps):
        return command
    metric = steps[-1].tab_metric
    if (metric not in _METRIC_NAMES or any(s.tab_metric for s in steps[:-1])
            or steps[-1].app not in ("chrome", "msedge") or entries[-1][2][-1:] != ("tasks",)
            or any(not s.workspace or s.returning or s.explicit != steps[0].explicit for s in steps)):
        return None
    command += " then compare visible tab " + _METRIC_NAMES[metric]
    return command if len(command) <= 240 else None


class HandoffStopped(ProbeError):
    """The next destination failed its checks before any launch or focus."""
    remaining = ""


def remaining_command(steps, prepared, done):
    """Draft only independent, unstarted catalog actions. Never grant replay."""
    if (not 0 < done < len(steps) or len(prepared) != len(steps)
            or any(s.when or s.file_goal or s.returning or s.manager or s.tab_metric for s in steps)):
        return ""
    entries = []
    for step, (routes, inferred) in zip(steps[done:], prepared[done:], strict=True):
        if step.purposes:
            # An interrupted plan has no verified cache entry. Recheck the
            # original per-clause choices before displaying fixed menu names.
            if (inferred is not any(not item.exact for item in step.purposes)
                    or step.purposes[0].app != step.app
                    or not goal_views.valid_routes(step.purposes, routes)
                    or (step.command and step.routes() != routes)):
                return ""
            read = navigation.device_report(step.command, routes)
            if any(item.permission_read != bool(read) for item in step.purposes):
                return ""
        elif inferred or routes != step.routes() or (step.command and not routes):
            return ""
        entries.append((step.app, step.explicit, _stored_keys(step.command, routes)))
    try:
        return fixed_command(tuple(entries))
    except ValueError:
        return ""


@dataclass
class Destination:
    path: Path
    window: tuple | None


class Unavailable(ProbeError):
    """A required app was missing before any window was activated."""


@contextmanager
def destinations(steps, prepared, boundary, stop, *, startup, explicit, limit, article_app=None, run=None):
    """Pin every available process and every signed executable before the first effect."""
    with ExitStack() as leases:
        panel = leases.enter_context(target.caller(boundary[1]))
        desktop = named_window.Desktop()
        targets = {}
        budget = 0
        with DispatchGuard(boundary, stop) as guard:
            for step, (routes, _) in zip(steps, prepared, strict=True):
                guard.check()
                app = step.app
                if step.when and app == "chrome" and app in targets:
                    # A conditional follow-up on the original browser must
                    # use its pinned process, even if another profile appears.
                    if step.when not in ("on", "off") or step.explicit or step.manager:
                        raise ProbeError("named_changed")
                    budget += navigation.cost(routes)
                    if budget > limit:
                        raise ProbeError("sequence_limit")
                    continue
                if step.returning:
                    if (app not in targets or step.explicit or step.purposes or routes != step.routes()
                            or (routes and (len(routes) != 1 or not _return_view(app, routes[0][1])))):
                        raise ProbeError("named_changed")
                    budget += 1 + navigation.cost(routes)
                    if budget > limit:
                        raise ProbeError("sequence_limit")
                    continue
                try:
                    path = leases.enter_context(launch.executable(app, desktop))
                except ProbeError as error:
                    if str(error) == "launch_missing":
                        raise Unavailable(str(error)) from error
                    raise
                guard.check()
                try:
                    options = {"preferences": True} if navigation.preference_page(routes) else {}
                    window = leases.enter_context(named_window.select(app, stop, expected_path=path, **options))
                except ProbeError as error:
                    if (str(error) == "named_ambiguous" and run is not None and app in ("chrome", "msedge")
                            and step.tab_metric in _METRIC_NAMES and tuple(routes) == ((app, "tasks"),)):
                        # Reuse only a verified Task Manager for a read. Two browser
                        # windows or profiles never authorize choosing one by title.
                        window = leases.enter_context(named_window.select_browser_pair(
                            app, boundary, stop, run, routes, expected_path=path, manager=step.manager,
                            defer_read=len(steps) == 1 and not step.manager))
                    elif (str(error) == "named_missing" and not step.manager
                          and (startup is True or (explicit is True and step.explicit))):
                        if app == "explorer":
                            launch._shell_pid(desktop, path)
                        window = None
                    elif str(error) == "named_missing":
                        raise Unavailable(str(error)) from error
                    else:
                        raise
                if step.identity and (window is None or window[:2] != step.identity):
                    raise ProbeError("named_changed")
                if step.manager:
                    accepted = (named_window.TaskManagerWindow, named_window.PendingTabRead)
                    if len(steps) != 1 or not isinstance(window, accepted) or window[:2] != step.manager:
                        raise ProbeError("named_changed")
                budget += max(1, navigation.cost(routes) + int(window is None) + int(app == article_app))
                if budget > limit:
                    raise ProbeError("sequence_limit")
                targets[app] = Destination(path, window)
            panel()
            guard.check()

        def acquire(app, current, previous, *, returning=False):
            entry = targets[app]
            if returning and entry.window is None:
                raise ProbeError("named_changed")

            def verify_source():
                panel()
                if previous is None:
                    if current != boundary:
                        raise ProbeError("named_focus")
                else:
                    if current != (boundary[0], previous[1]):
                        raise ProbeError("named_focus")
                    previous[2](stop)

            try:
                with DispatchGuard(current, stop) as guard:
                    verify_source()
                    if entry.window:
                        entry.window[2](stop)
                    guard.check()
            except ProbeError as exc:
                if previous is not None and str(exc) in ("tabs_cancelled", "named_focus", "named_changed"):
                    raise HandoffStopped(str(exc)) from exc
                raise
            launched = entry.window is None
            if launched:
                try:
                    pid, handle, _ = launch._start_checked(app, desktop, entry.path, current, stop, verify_source)
                except launch.WindowAppeared as ready:
                    # Another app finished starting during earlier steps.
                    # Bind the observed window once, without a second launch
                    # or changing the original action budget.
                    with DispatchGuard(current, stop) as guard:
                        verify_source()
                        guard.check()
                        window = leases.enter_context(named_window.select(app, stop, expected_path=entry.path))
                        if (window[:2] != ready.identity[:2] or
                                named_window._single(desktop, app, {str(entry.path).lower()}, stop) != ready.identity):
                            raise ProbeError("named_changed")
                        window[2](stop)
                        verify_source()
                        guard.check()
                    entry.window = window
                    return window, False, entry.path
                entry.window = leases.enter_context(named_window.select(app, stop, expected_path=entry.path))
                if entry.window[:2] != (pid, handle):
                    raise ProbeError("named_changed")
            return entry.window, launched, entry.path

        yield acquire, limit - budget


def execute(work, steps, boundary, stop, *, ai, startup, explicit, progress, automatic=False,
            on_file_tools=None):
    from .annotations import TaskBadge
    badge = getattr(work.session, "task_badge", None)
    last = None
    readings = []

    def report(done, count, title):
        nonlocal last
        if progress:
            progress(done, count, title)
        if isinstance(badge, TaskBadge) and not stop.is_set():
            last = (boundary[0], done + 1, count, title)
            badge.post(*last, "running")

    state = "stopped"
    try:
        result = _execute(work, steps, boundary, stop, ai=ai, startup=startup, explicit=explicit,
                          progress=report, automatic=automatic, readings=readings, on_file_tools=on_file_tools)
        if result.outcome == "opened":
            state = "verified"
        elif result.outcome in ("accepted", "uncertain"):
            state = "check"
        return result
    finally:
        if last:
            if state == "verified" and readings and not stop.is_set():
                badge.post(*last, state, reading=readings[-1])
            else:
                badge.post(*last, "stopped" if stop.is_set() else state)


def _execute(work, steps, boundary, stop, *, ai, startup, explicit, progress, automatic, readings,
             on_file_tools):
    from .ask import Review

    limit = work.session.config["safety"]["max_batch"]
    prepared = []
    budget = 0
    batch = ()
    if not steps:
        raise ProbeError("named_changed")
    conditional = any(s.when for s in steps)
    if conditional:
        if not _conditional_command(steps):
            raise ProbeError("named_changed")
        if steps[1].purposes:
            if automatic is not False or ai is not True:
                return Review("navigation", "Review the condition", "Run this request manually with local AI.", "abstain")
        else:
            ai = False
    file_goal = steps[-1].file_goal
    tools = steps[:-1] if file_goal else steps
    if any(s.file_goal for s in steps):
        from .workspace_plan import file_plan
        inferred = file_plan(tools)
        if (not file_goal or len(steps) < 2 or explicit is not True or type(file_goal) is not explorer_goals.Goal
                or steps[-1] != Step("explorer", explicit=True, file_goal=file_goal)
                or (not inferred and any(s.app == "explorer" or s.file_goal or s.purposes or s.returning
                                         or s.workspace or (s.command and not s.routes()) for s in tools))):
            raise ProbeError("named_changed")
        if inferred and (automatic is not False or ai is not True):
            return Review("navigation", "Review the plan", "Enable local AI and run this plan manually.", "abstain")
        if automatic and startup is not True:
            return Review("navigation", "Review the sequence", "Allow startup or run the sequence manually.", "abstain")
    if any(step.purposes for step in tools):
        if ai is not True:
            raise ProbeError("named_changed")
        for step in tools:
            if not step.purposes or any(p.app != step.app for p in step.purposes):
                raise ProbeError("named_changed")
            if step.explicit and not (step.workspace and explicit is True):
                raise ProbeError("named_changed")
        if file_goal and sum(goal_views.minimum_cost(s.purposes) for s in tools) + 1 > limit:
            raise ProbeError("sequence_limit")
        batch = goal_views.resolve(work.session, tuple(s.purposes for s in tools), boundary, stop)
        if not batch:
            return Review("navigation", "No clear plan", "Try naming each view. No apps were opened.", "abstain")
        if file_goal:
            batch = (*batch, ((), False))
    for index, step in enumerate(steps):
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        option = batch[index] if batch else (work._plan_navigation(step.command, step.app+".exe", boundary, stop, ai)
                  if step.command else ((), False))
        if isinstance(option, Review):
            return option
        if conditional and step.when and step.purposes:
            if option[1] is not True or not goal_views.valid_routes(step.purposes, option[0]):
                raise ProbeError("named_changed")
        elif conditional and option != (step.routes(), False):
            raise ProbeError("named_changed")
        routes, _ = option
        if (step.command or step.purposes) and (not routes or any(app != step.app for app, _ in routes)):
            raise ProbeError("named_changed")
        if index < len(steps)-1 and not _can_continue(step.app, routes):
            return Review("navigation", "Put the dialog last", "A separate window must end the sequence.", "abstain")
        budget += 1 + navigation.cost(routes) if step.returning else max(1, navigation.cost(routes))
        if budget > limit:
            raise ProbeError("sequence_limit")
        prepared.append(option)

    current, previous = boundary, None
    complete = []
    app_count = len(steps) - int(file_goal is not None)
    from .annotations import pointer_batch
    with (ExitStack() as leases,
          destinations(steps[:app_count], prepared[:app_count], boundary, stop, startup=startup,
                       explicit=explicit, limit=limit - int(file_goal is not None),
                       run=work.session.run) as (acquire, spare),
          pointer_batch(work.session.run, stop, sum(len(option[0]) for option in prepared))):
        if file_goal:
            from . import explorer
            try:
                finish = leases.enter_context(explorer.reserve_last(file_goal, boundary, stop))
            except (OSError, ValueError, ProbeError) as exc:
                state = explorer.failure(exc, stop)
                work.session.run.emit(dict(event="explorer_navigation", status=state))
                title, detail = explorer.outcome(file_goal, state)
                return Review("navigation", title, detail + " No apps were opened.", state)
        for step, option in zip(steps[:app_count], prepared[:app_count], strict=True):
            title = launch.CATALOG[step.app].title
            if progress:
                progress(len(complete), len(steps), title)
            try:
                window, launched, _ = acquire(step.app, current, previous, returning=step.returning)
            except HandoffStopped as exc:
                exc.remaining = remaining_command(steps, prepared, len(complete))
                raise
            pid, handle, verify, focus = window
            pending = isinstance(window, named_window.PendingTabRead)
            activate = None if pending else partial(focus, previous=previous)
            existing = ((pending or isinstance(window, named_window.TaskManagerWindow))
                        and step.tab_metric in _METRIC_NAMES and step.app in ("chrome", "msedge")
                        and tuple(option[0]) == ((step.app, "tasks"),))
            if pending and (not existing or len(steps) != 1 or previous):
                raise ProbeError("named_changed")
            measuring = (step.tab_metric in _METRIC_NAMES and option[0]
                         and option[0][-1] == (step.app, "tasks"))
            if measuring:
                # The final helper both identifies Task Manager and samples it
                # after an independent read grant. Never retry a menu command.
                title += " → " + " → ".join(navigation.LABELS[key] for _, key in option[0])
            elif option[0]:
                # Spend spare View menu actions at most once, even if VS Code is revisited.
                reply = work._navigate(option, pid, handle, verify, current, stop, activate,
                                       spare=spare if step.app == "code" else 0, confirm=False, request=step.command)
                if step.app == "code":
                    spare = 0
                if reply.outcome not in ("opened", "present"):
                    return Review("navigation", f"Stopped at {title}", reply.detail, reply.outcome)
                title += " → " + " → ".join(navigation.LABELS[key] for _, key in option[0])
                if (tuple(option[0]) == (("audacity", "audtiming"),) or
                        chrome_status.report(step.command, option[0]) or
                        navigation.device_report(step.command, option[0])):
                    title += "\n" + reply.detail
                if conditional and not complete:
                    if stop.is_set():
                        raise ProbeError("tabs_cancelled")
                    expected = steps[1].when
                    if expected in ("on", "off"):
                        keys = chrome_status.report(step.command, option[0])
                        reading = reply.switch_reading
                        if (len(keys) != 1 or type(reading) is not tuple or len(reading) != 2
                                or type(reading[0]) is not str or reading[0] != keys[0]
                                or type(reading[1]) is not str or reading[1] not in ("on", "off")):
                            return Review("navigation", "Could not verify the Chrome switch",
                                          "Skipped the next step.", "uncertain")
                        observed = reading[1]
                    else:
                        observed = reply.permission_default
                        if not navigation.valid_default(option[0][0][1], observed):
                            return Review("navigation", "Could not verify Chrome default",
                                          "The second app was skipped.", "uncertain")
                    if observed != expected:
                        if not steps[1].purposes:
                            work.app_replay = replay_command(steps, prepared)
                        skipped = (navigation.LABELS[prepared[1][0][0][1]] if steps[1].app == step.app
                                   else launch.CATALOG[steps[1].app].title)
                        return Review("navigation", "Condition not met",
                                      title + "\nSkipped " + skipped + ".", "opened")
            else:
                with DispatchGuard(current, stop, target_focus=handle) as guard:
                    verify(stop)
                    activate(guard)
                    verify(stop)
                    guard.check()
                    if guard.boundary[1] != handle:
                        raise ProbeError("named_focus")
                work.session.run.emit(dict(event="application", status="opened" if launched else "present"))
            if measuring:
                from .annotations import TaskBadge
                badge = getattr(work.session, "task_badge", None)
                sampling = (partial(badge.sampling, boundary[0], len(steps), step.tab_metric)
                            if isinstance(badge, TaskBadge) and len(complete)+1 == len(steps) else None)
                answer = navigation.tab_usage(work.session.run, pid, handle, step.app, current, stop, verify,
                                              metric=step.tab_metric, focus=activate, on_read=sampling,
                                              open_routes=() if existing else option[0],
                                              **({"other": window.other, "discover": not step.manager} if pending else {}))
                if existing:
                    work.session.run.emit(dict(event="browser_navigation", browser=step.app, action="tasks",
                                               status="present" if answer else "verify"))
                if not answer:
                    metric = _METRIC_NAMES[step.tab_metric]
                    return Review("navigation", title, f"Could not verify visible tab {metric} in Task Manager.",
                                  "uncertain")
                title += "\n" + str(answer)
                if len(complete) + 1 == len(steps) and isinstance(answer, (navigation.TabReading, navigation.TabComparison)):
                    readings.append(answer)
            complete.append("Returned to " + title if step.returning else title)
            previous, current = window, (boundary[0], handle)
            if stop.is_set() and len(complete) != len(steps):
                return Review("navigation", f"Stopped after {len(complete)} of {len(steps)} " +
                              ("steps" if steps[-1].returning else "apps"),
                              "\n".join(complete), "interrupted",
                              remaining=remaining_command(steps, prepared, len(complete)))
        if file_goal:
            if progress:
                progress(len(complete), len(steps), "File Explorer")
            try:
                state = finish(work.session.run, current, previous)
            except (OSError, ValueError, ProbeError, explorer.TimeoutExpired) as exc:
                state = explorer.failure(exc, stop)
            work.session.run.emit(dict(event="explorer_navigation", status=state))
            title, detail = explorer.outcome(file_goal, state)
            if state != "verified":
                return Review("navigation", title, "\n".join([*complete, detail]), state)
            complete.append("File Explorer → " + detail)
    if file_goal and on_file_tools and not stop.is_set():
        # Only after verified shell handoff and lease cleanup. Never build a replay with the file.
        on_file_tools(replay_command(tools, prepared[:-1]))
    if not stop.is_set() and not file_goal:
        work.app_replay = replay_command(steps, prepared)
        if not step.tab_metric and step.app in navigation.APP_NAMES:
            # A return uses the same pinned window. Preserve only its verified views.
            views = tuple(route for visit, (routes, _) in zip(steps, prepared, strict=True)
                          if visit.app == step.app for route in routes)
            read = not option[1] and navigation.device_report(step.command, option[0])
            switches = not option[1] and bool(chrome_status.report(step.command, option[0]))
            work.tool_context = navigation.ToolContext(step.app, pid, handle).record_views(
                views, permission_read=read, switch_read=switches)
        # Readings are recorded only for the final step. Pin that manager,
        # never the preceding apps or their startup permissions, for follow-ups.
        if not conditional and readings and readings[-1].manager and work.app_replay:
            from .workspace_plan import TabContext
            work.tab_context = TabContext(step.app, step.tab_metric, pid, readings[-1].manager, work.app_replay)
    count = len({step.app for step in steps})
    title = "Verified 1 app" if count == 1 else f"Verified {count} apps"
    return Review("navigation", title, "\n".join(complete), "opened")
