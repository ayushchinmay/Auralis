"""Compose navigation plans. Only an explicit launch clause can name an app to start."""
from dataclasses import dataclass, field, replace
from time import monotonic
from hashlib import sha256
import json
import re

from . import app_sequence, explorer_goals, goal_views, launch, navigation, view_phrases
from .advice import SENSITIVE

# Never guess a browser or a profile. An unscoped description must uniquely
# identify a supported tool from the editor and Office catalog.
_APPS = ("code", "winword", "excel", "powerpnt", "pcbnew", "eeschema")
_START = re.compile(r"(?:please )?(?:help me|set me up to) (.+)")
_LAUNCH = re.compile(r"(?:open|start|launch) ([a-z0-9 ]+?) to (.+)")
_VERB = re.compile(r"(?:review|inspect|check(?: for)?|look at|see|view|find|locate|show me|investigate) (.+)")
_SEPARATOR = re.compile(r",? (?:and then|then|and) |, ")
_SAVES = re.compile(r"where ((?:google )?chrome|(?:microsoft )?edge) (?:saves|stores) (?:(?:the|my) )?downloads")
# These conjunctions describe one view. Keep the entire expression intact
# when separating it from requests for other views.
_DIAGNOSTICS = re.compile(r"\b(compiler|build|lint|syntax|compilation) (?:errors and warnings|warnings and errors)\b")
_CHANGES = re.compile(r"\b(?:staged and unstaged|unstaged and staged) (?:git )?changes\b")
# Local AI is only needed for unfamiliar wording. Bound that wording to
# inspection vocabulary, including the verbs, before offering any choices.
_TERMS = frozenset("""
a an the in of for with from by my our this these which what where how much are is
each all most recently currently current pending local project workspace files file
modified changed edits uncommitted unstaged staged git changes diffs differences
outstanding unresolved reported compiler compilation errors warnings diagnostics
issues problems lint syntax build output messages logs log extension folder folders
tree structure saved downloaded downloading downloads download items land end up
stored go default location directory destination tabs tab browser processes process
pages using use uses eating taking consuming slowing hogging cpu memory ram resources
usage excessive lots battery energy saver saving power performance
""".split())
_CODE_CUES = frozenset("git unstaged staged uncommitted project compiler compilation syntax lint workspace".split())
_BROWSER_CUES = frozenset("tabs tab browser processes process pages downloaded downloading downloads download".split())
_SAFE_VIEWS = {
    "code": {"scm", "find", "explorer", "problems", "output"},
    "chrome": {"tasks", "performance", "downloadprefs"},
    "msedge": {"tasks", "system", "downloadprefs"},
}


# Only an explicitly scoped app may use these terms. Keep the wording
# independent of the desktop and let each app's existing tool catalog
# provide the only candidate IDs. No verbs for changes or playback.
_INSPECTION = frozenset("""a an the my our this these of for from to by with on in at per is are
what which where how much many currently current default settings options preferences
information details list about available used using while""".split())
_BOARD = "board pcb pads vias footprints components counts count layers stackup design rules violations clearances"
_SCHEMATIC = "schematic symbols fields electrical connections violations circuit simulation simulator spice waveforms"
_KICAD = "editor grid grids spacing colors colours palette display visibility toolbars keyboard shortcuts hotkeys"
_INSPECTION_TOPICS = {
    "audacity": """audio input output sound latency delay microphone headphones speakers interface
                   playback recording monitoring buffer buffers channels sampling sample rate device devices
                   previews midi synthesizer quality conversion dithering keyboard shortcuts overdub""",
    "vlc": """audio video subtitle subtitles sound timing delay sync synchronization aligned
              codec codecs encoding decoder metadata artist album media controls toolbar layout
              equalizer effects filters movie file""",
    "winword": """document paper portrait landscape orientation dimensions size page pages margins margin
                  space edges columns numbering numbers contents headings chapters""",
    "excel": """sheet worksheet freeze fixed scrolling visible pinned rows columns headers top first
                cells rules formatting highlight values colors duplicates duplicate repeated""",
    "powerpnt": """slide slides dimensions size widescreen aspect ratio placeholders layout arrangement
                   layers overlapping order objects shapes alignment rotation""",
    "pcbnew": _BOARD + " " + _KICAD,
    "eeschema": _SCHEMATIC + " " + _KICAD,
}
_INSPECTION_TERMS = {app: _INSPECTION.union(topics.split()) for app, topics in _INSPECTION_TOPICS.items()}


# Inspection only. The order keeps complementary panels visible where possible
# and visits a modal last. No app name, argument or action is taken from a match.
_WORKFLOWS = (
    (r"(?:prepare|get ready) for (?:a |my |the )?code review", {"code": ("scm", "problems")}),
    (r"(?:troubleshoot|investigate) (?:a |my |the )?(?:failed build|build failure|build errors)",
     {"code": ("output", "problems")}),
    (r"(?:troubleshoot|investigate) (?:my |the )?(?:extensions|extension errors|extension issues)",
     {"code": ("addons", "output")}),
    (r"(?:troubleshoot|investigate) (?:my |the )?(?:missing downloads|download issues|download problems)",
     {"chrome": ("downloads", "downloadprefs"), "msedge": ("downloads", "downloadprefs")}),
    (r"(?:troubleshoot|investigate) (?:high (?:memory|ram) usage|slow browsing)",
     {"chrome": ("performance", "tasks"), "msedge": ("system", "tasks")}),
    (r"(?:find|check for|identify) (?:the )?(?:memory hungry|cpu heavy|resource hungry) tabs",
     {"chrome": ("tasks",), "msedge": ("tasks",)}),
)


def _expand(part, owner):
    scope, body = goal_views.split_scope(part)
    if owner and scope:
        return ()
    app = owner or scope
    for pattern, choices in _WORKFLOWS:
        if re.fullmatch(pattern, body):
            # Only the unqualified code review goal has an unambiguous editor.
            if not app and body.endswith("code review"):
                app = "code"
            return tuple(goal_views.Purpose(app, "", ((key, navigation.LABELS[key]),), key)
                         for key in choices.get(app, ()))
    item = _clause(body, app)
    return (item,) if item else ()


def _clause(body, scope):
    match = _VERB.fullmatch(body)
    if not match:
        return None
    goal = match[1]
    if SENSITIVE.search(goal):
        return None
    if saved := _SAVES.fullmatch(goal):
        if scope:
            return None
        scope, goal = navigation.APPLICATIONS[saved[1]], "where downloads go"
    direct = [(app, key) for app in ((scope,) if scope else _APPS)
              if (key := view_phrases.destination(app, "show me "+goal))]
    if len(direct) == 1:
        app, key = direct[0]
        return goal_views.Purpose(app, "", ((key, navigation.LABELS[key]),), key)
    words = set(goal.split())
    if (direct or not 2 <= len(goal.split()) <= 18 or not words <= _INSPECTION_TERMS.get(scope, _TERMS)
            or navigation.PRIVATE_OR_COMPOUND.search(goal) or goal_views._BLOCK.search(goal)):
        return None
    if scope in _INSPECTION_TERMS:
        options = goal_views._options(scope, goal)
        return goal_views.Purpose(scope, goal, options) if options else None
    app = scope or "code"
    if app not in _SAFE_VIEWS:
        return None
    if app == "code":
        if words & _BROWSER_CUES or not words & _CODE_CUES:
            return None
    elif words & _CODE_CUES or not words & _BROWSER_CUES:
        return None
    options = tuple((key, detail) for key, detail in goal_views._options(app, goal)
                    if key in _SAFE_VIEWS[app])
    if options:
        return goal_views.Purpose(app, goal, options)


def _terminal(item):
    return any(not app_sequence._can_continue(item.app, ((item.app, key),)) for key, _ in item.choices)


def _inspection(part, *, continuation):
    """A shared verb can introduce another view, never a new launch."""
    from .tool_choices import named_tool

    if group := _expand(part, None):
        return group
    if launch.request(part):
        return ()
    if named := named_tool(part):
        app, key = named
        return (goal_views.Purpose(app, "", ((key, navigation.LABELS[key]),), key),)
    if continuation:
        scope, body = goal_views.split_scope(part)
        # An omitted verb is only recoverable for a known destination.
        # Do not send fragments or dropped qualifiers to the model.
        implied = _clause("show me " + body, scope)
        if implied and implied.exact:
            return (implied,)
    return ()


def parse(text):
    """Compute a preview without inference, desktop access or file I/O."""
    if type(text) is not str or not text.isascii() or not text.isprintable() or len(text) > 240:
        return ()
    if tail := explorer_goals.sequence_file(text):
        # Split literal file input before normalizing the app clauses. The
        # Explorer step has no purposes and never enters a model prompt.
        prefix, goal = tail
        if not prefix or "switch back" in prefix.lower():
            return ()
        tools = _tools(prefix)
        if not file_plan(tools):
            return ()
        return (*tools, app_sequence.Step("explorer", explicit=True, file_goal=goal))
    if " then compare visible tab " in text.lower():
        return _measurement_replay(text)
    return _tools(text)


def _measurement_replay(text):
    """Accept only a catalog round trip ending in a browser Task Manager."""
    prefix, _, label = text.lower().rpartition(" then compare visible tab ")
    metric = next((key for key, name in app_sequence._METRIC_NAMES.items() if name.lower() == label), "")
    if not metric:
        return ()
    try:
        entries = app_sequence.fixed_steps(prefix)
    except ValueError:
        return ()
    steps = []
    for app, explicit, keys in entries:
        if not keys or any(key not in navigation.LABELS for key in keys):
            return ()
        command = " then ".join("Open " + navigation.LABELS[key] for key in keys)
        step = app_sequence.Step(app, command, explicit=explicit, workspace=True)
        if step.routes() != tuple((app, key) for key in keys):
            return ()
        steps.append(step)
    steps[-1] = replace(steps[-1], tab_metric=metric)
    canonical = app_sequence.replay_command(steps, [(s.routes(), False) for s in steps])
    return tuple(steps) if canonical and canonical.lower() == text.lower() else ()


def file_plan(tools):
    """Exact commands use app_sequence. Inference needs explicit, nonmodal app groups."""
    return (1 <= len(tools) <= 3 and
            all(s.workspace and s.explicit and s.purposes and not s.file_goal and not s.returning
                and not s.tab_metric and s.app != "explorer" and not any(map(_terminal, s.purposes))
                for s in tools) and
            any(not p.exact for s in tools for p in s.purposes))


def _tab_comparison(item):
    """The user supplies the measurement. Inference may only select the view."""
    if (item.app not in ("chrome", "msedge") or item.exact
            or tuple(key for key, _ in item.choices) != ("tasks",)):
        return ""
    words = set(item.phrase.split())
    if (not words.intersection({"tab", "tabs"}) or words.intersection({"process", "processes", "pages"})
            or "which" not in words or not words.intersection({"most", "hogging"})):
        return ""
    cpu, memory = "cpu" in words, bool(words.intersection({"memory", "ram"}))
    if cpu == memory:
        return ""
    return "cpu" if cpu else "memory"


def _ranking(text, owner=None):
    """One explicit browser source, either the launch clause or the ranking itself."""
    ranked = re.fullmatch(
        r"(?:please )?(?:which|what|show me the|find the) (?:top )?(?:3|three) "
        r"(?:(chrome|edge) tabs|tabs) (?:use|are using|using|consume|are consuming|consuming) "
        r"the most (cpu|memory|ram)(?: in (chrome|edge))?", text)
    if not ranked:
        ranked = re.fullmatch(
            r"(?:please )?(?:show(?: me)?|list|find|rank) (?:the )?top (?:3|three) "
            r"(?:(chrome|edge) tabs|tabs) by (cpu|memory|ram)(?: usage)?(?: in (chrome|edge))?", text)
    if not ranked or sum(bool(x) for x in (owner, ranked[1], ranked[3])) != 1:
        return None
    app = owner or navigation.APPLICATIONS[ranked[1] or ranked[3]]
    if app not in ("chrome", "msedge"):
        return None
    return app, "topcpu" if ranked[2] == "cpu" else "topmemory"


def _tools(text):
    raw = re.sub(r"[.?!]$", "", " ".join(text.lower().split()))
    if ranked := _ranking(raw):
        app, metric = ranked
        return (app_sequence.Step(app, "Open Browser Task Manager", workspace=True, tab_metric=metric),)
    # Keep a paired measurement together before splitting app clauses.
    pair = r"(?:cpu and (?:memory|ram)|(?:memory|ram) and cpu)"
    paired = re.fullmatch(
        r"(?:please )?which (?:(chrome|edge) tabs?|tabs?) (?:use|uses|is using|are using) the most "
        + pair + r"(?: in (chrome|edge))?", raw)
    if paired and bool(paired[1]) != bool(paired[2]):
        raw = "help me find resource hungry tabs in " + (paired[1] or paired[2])
    raw = re.sub(r"\bcheck tab " + pair + r" usage\b", "find resource hungry tabs", raw)
    question = re.fullmatch(
        r"(?:please )?which (?:(chrome|edge) tabs?|tabs?) "
        r"(?:(?:uses?|is using|are using|is eating|are eating) the most |(?:is|are) hogging (?:the most )?)"
        r"(memory|ram|cpu)(?: in (chrome|edge))?", raw)
    if question and bool(question[1]) != bool(question[3]):
        kind = "cpu heavy" if question[2] == "cpu" else "memory hungry"
        raw = f"help me find {kind} tabs in " + (question[1] or question[3])
    match = _START.fullmatch(raw)
    body = match[1] if match else raw.removeprefix("please ")
    body = _CHANGES.sub("git changes", _DIAGNOSTICS.sub(r"\1 diagnostics", body))
    parts = _SEPARATOR.split(body)
    explicit = match is None and bool(_LAUNCH.fullmatch(parts[0]) or launch.request(parts[0]))
    if not explicit and not match:
        # Only compose complete multi-view requests. Leave individual
        # questions and commands to their existing single-app handlers.
        if len(parts) < 2 or not (_VERB.fullmatch(parts[0]) or parts[0].startswith("open ")):
            return ()
    if explicit:
        # Bind a standalone launch only to its immediate inspection clause.
        # A second launch, missing purpose or unknown app invalidates the plan.
        clauses = iter(parts)
        parts = []
        for part in clauses:
            if not _LAUNCH.fullmatch(part) and (bare := re.fullmatch(r"(?:open|start|launch) ([a-z0-9 ]+)", part)):
                purpose = next(clauses, "")
                app = launch.ALIASES.get(bare[1])
                if not app or launch.request(text) or not (_VERB.fullmatch(purpose) or _ranking(purpose, app)):
                    return ()
                part += " to " + purpose
            parts.append(part)
    if not 1 <= len(parts) <= 4:
        return ()
    items = []
    compare = {}
    owner = None
    for part in parts:
        if explicit:
            if named := _LAUNCH.fullmatch(part):
                owner = launch.ALIASES.get(named[1])
                if not owner or any(item.app == owner for item in items):
                    return ()
                part = named[2]
            if not owner:
                return ()
        if ranked := _ranking(part, owner):
            app, metric = ranked
            if len(items) >= 4:
                return ()
            items.append(goal_views.Purpose(app, "", (("tasks", navigation.LABELS["tasks"]),), "tasks"))
            compare[app] = metric
            continue
        group = (_expand(part, owner) if explicit or len(parts) == 1
                 else _inspection(part, continuation=bool(items)))
        if not group or len(items) + len(group) > 4:
            return ()
        if "resource hungry tabs" in part:
            compare.update((item.app, "both") for item in group if item.exact == "tasks")
        elif metric := re.search(r"\b(memory|ram|cpu|processor time)\b", part):
            unit = "cpu" if metric[1] in ("cpu", "processor time") else "memory"
            compare.update((item.app, unit) for item in group if item.exact == "tasks")
        for item in group:
            if metric := _tab_comparison(item):
                compare[item.app] = metric
        items.extend(group)
    if len(set(items)) != len(items):
        return ()
    ordered = explicit or " then " in body
    groups = {}
    for item in items:
        groups.setdefault(item.app, []).append(item)
    if not ordered:
        # Keep related views together and leave popups visible at the end.
        for group in groups.values():
            group.sort(key=_terminal)
        batches = sorted(groups.values(), key=lambda group: _terminal(group[-1]))
    else:
        batches = list(groups.values())
        if [item for group in batches for item in group] != items:
            return ()
    sequence = [item for group in batches for item in group]
    if any(_terminal(item) for item in sequence[:-1]):
        return ()
    needs_ai = any(not item.exact for item in items)
    steps = []
    for group in batches:
        app = group[0].app
        command = ""
        if all(item.exact for item in group):
            command = " then ".join("Open "+navigation.LABELS[item.exact] for item in group)
            if navigation.plan(command, app+".exe") != tuple((app, item.exact) for item in group):
                return ()
        step = app_sequence.Step(app, command=command, explicit=explicit,
                                 purposes=tuple(group) if needs_ai else (), workspace=True, tab_metric=compare.get(app, ""))
        steps.append(step)
    return tuple(steps)


def hands_free(steps, startup):
    """Automatic startup requires a named launch for every group and an exact route."""
    if steps and len(steps) == 1 and steps[0].manager:
        return (type(startup) is bool and steps[0].workspace and not steps[0].explicit
                and not steps[0].purposes and steps[0].app in ("chrome", "msedge")
                and steps[0].routes() == ((steps[0].app, "tasks"),))
    return bool(steps) and type(startup) is bool and all(
        step.workspace and not step.purposes and step.explicit is startup for step in steps)


FOLLOW_UPS = {"What about memory": "memory", "What about RAM": "memory",
              "What about CPU": "cpu", "Check both again": "both", "Check again": "repeat",
              "Show the top three": "rank", "Show the top three by CPU": "topcpu",
              "Show the top three by memory": "topmemory"}


@dataclass(frozen=True, repr=False)
class TabContext:
    app: str
    metric: str
    pid: int
    handle: int
    replay: str
    created: float = field(default_factory=monotonic)


def follow_metric(text):
    if type(text) is str and text.isascii() and text.isprintable():
        words = re.sub(r"[?.]$", "", text.strip().lower())
        return next((v for k, v in FOLLOW_UPS.items() if k.lower() == words), None)


def follow_steps(work, text):
    metric = follow_metric(text)
    context = getattr(work, "tab_context", None)
    if (not metric or type(context) is not TabContext or context.replay != work.app_replay
            or not 0 <= monotonic() - context.created < 120):
        return ()
    if metric == "repeat":
        metric = context.metric
    elif metric == "rank":
        column = navigation.RANKED_METRICS.get(context.metric, context.metric)
        if column not in ("cpu", "memory"):
            return ()
        metric = "top" + column
    return (app_sequence.Step(context.app, "Open Browser Task Manager", workspace=True,
                              tab_metric=metric, manager=(context.pid, context.handle)),)


REPEAT = "Run my plan"


def repeat_request(text):
    return type(text) is str and text.strip().lower() == REPEAT.lower()


class PlanMemory:
    """Keep only route IDs and an optional session shortcut. No window or prompt survives."""
    def __init__(self):
        self._routes = {}
        self.last = ()
        self.enabled = ()

    def disable(self, *_):
        self.enabled = ()

    def candidate(self, steps):
        if not self.last or not steps:
            return ()
        resolved = self.lookup(steps) if any(s.purposes for s in steps) else steps
        return self.last if resolved == self.last else ()

    def enable(self, reviewed, startup):
        if not self.last or reviewed != self.last or not hands_free(self.last, startup):
            raise ValueError("Review the completed plan and startup permission")
        self.enabled = self.last

    def repeat(self, startup):
        if self.enabled == self.last and hands_free(self.enabled, startup):
            return self.enabled
        return ()

    @staticmethod
    def _key(step, purpose):
        # Never transfer a choice between apps, launch scopes or different menus.
        data = (step.app, step.explicit, purpose.phrase, purpose.choices)
        return sha256(json.dumps(data, separators=(",", ":")).encode()).digest()

    def clear(self):
        self._routes.clear()
        self.last = ()
        self.disable()

    def forget(self, steps):
        self.disable()
        self.last = ()
        for step in steps:
            for purpose in step.purposes:
                if step.workspace and not purpose.exact:
                    self._routes.pop(self._key(step, purpose), None)

    def prefill(self, steps):
        """Resolve known parts without making an inferred plan eligible for automatic execution."""
        if steps and steps[-1].file_goal:
            tools = self.prefill(steps[:-1]) if file_plan(steps[:-1]) else ()
            return (*tools, steps[-1]) if tools else ()
        if not self._routes or not steps or not all(s.workspace and s.purposes for s in steps):
            return ()
        result = []
        reused = False
        for step in steps:
            purposes = []
            for purpose in step.purposes:
                if purpose.app != step.app:
                    return ()
                key = self._routes.get(self._key(step, purpose)) if not purpose.exact else None
                if key in navigation.LABELS and key in dict(purpose.choices):
                    purpose = replace(purpose, exact=key, choices=((key, navigation.LABELS[key]),))
                    reused = True
                purposes.append(purpose)
            result.append(replace(step, purposes=tuple(purposes)))
        return tuple(result) if reused else ()

    def lookup(self, steps):
        if steps and steps[-1].file_goal:
            # The caller still checks manual approval on the original request.
            # Only exact catalog commands may enter the fixed Explorer path.
            tools = self.lookup(steps[:-1]) if file_plan(steps[:-1]) else ()
            return (*[replace(s, workspace=False) for s in tools], steps[-1]) if tools else ()
        result = []
        for step in self.prefill(steps):
            group = tuple(p.exact for p in step.purposes)
            if not all(group):
                return ()
            command = " then ".join("Open " + navigation.LABELS[key] for key in group)
            fixed = replace(step, command=command, purposes=())
            if fixed.routes() != tuple((step.app, key) for key in group):
                return ()
            result.append(fixed)
        if result and not app_sequence.replay_command(result, [(s.routes(), False) for s in result]):
            return ()
        return tuple(result)

    def remember_tools(self, tools, command):
        """Cache verified view choices without arming a repeatable plan."""
        if file_plan(tools):
            self.remember(tools, command, repeatable=False)

    def remember(self, steps, replay, *, repeatable=True):
        self.disable()
        self.last = ()
        if not steps or not replay or not all(s.workspace and not s.manager for s in steps):
            return
        if not any(s.purposes for s in steps):
            routes = [(s.routes(), False) for s in steps]
            if all(group for group, _ in routes) and app_sequence.replay_command(steps, routes) == replay:
                self.last = tuple(steps)
            return
        if not all(s.purposes for s in steps):
            return
        # A single comparison replays as a question without launch permission.
        # Validate the exact metric and browser before remembering the route.
        if len(steps) == 1 and steps[0].tab_metric and len(steps[0].purposes) == 1:
            step, = steps
            route = ((step.app, "tasks"),)
            if (step.tab_metric != _tab_comparison(step.purposes[0]) or
                    replay != app_sequence.replay_command(steps, [(route, True)])):
                return
            entries = ((step.app, step.explicit, ("tasks",)),)
        elif any(s.tab_metric for s in steps):
            fixed = parse(replay)
            if tuple(s.tab_metric for s in fixed) != tuple(s.tab_metric for s in steps):
                return
            entries = tuple((s.app, s.explicit, tuple(key for _, key in s.routes())) for s in fixed)
        else:
            try:
                entries = app_sequence.fixed_steps(replay)
            except ValueError:
                return
        if tuple((app, start) for app, start, _ in entries) != tuple((s.app, s.explicit) for s in steps):
            return
        additions = {}
        for step, (_, _, group) in zip(steps, entries, strict=True):
            if len(group) != len(step.purposes):
                return
            for purpose, key in zip(step.purposes, group, strict=True):
                if (purpose.app != step.app or key not in dict(purpose.choices)
                        or key not in navigation.LABELS or purpose.exact and key != purpose.exact):
                    return
                if not purpose.exact:
                    additions[self._key(step, purpose)] = key
        for digest, key in additions.items():
            self._routes.pop(digest, None)
            self._routes[digest] = key
        while len(self._routes) > 16:
            self._routes.pop(next(iter(self._routes)))
        if repeatable:
            self.last = self.lookup(steps)


LAUNCH_SPOKEN = (
    "Open VS Code to review my Git changes then open Chrome to check tab memory usage",
    "Open Chrome to see where downloads go then open VS Code to review Git changes",
    "Open VS Code to review Git changes and check for compiler warnings",
    "Open VS Code to prepare for a code review",
    "Open VS Code to investigate a failed build",
    "Open VS Code to troubleshoot extensions",
    "Open Chrome to troubleshoot missing downloads",
    "Open Chrome to investigate high memory usage",
    "Open Edge to investigate high memory usage",
    "Open VS Code to prepare for code review then open Chrome to check tab RAM usage",
    "Open Chrome to check tab CPU usage",
    "Open Edge to check tab CPU usage",
    "Open Chrome and show the top three tabs by memory",
    "Open Chrome and show the top three tabs by CPU",
    "Open Edge and show the top three tabs by memory",
    "Open Edge and show the top three tabs by CPU",
    "Open VS Code and review Git changes then open Chrome and check tab CPU usage",
    "Open Chrome to show the top three tabs by memory",
    "Open Chrome to show the top three tabs by CPU",
    "Open Edge to show the top three tabs by memory",
    "Open Edge to show the top three tabs by CPU",
    "Open VS Code to check Git changes then open Chrome to rank top three tabs by RAM",
)


SPOKEN = (
    "Which Chrome tab uses the most memory",
    "Which Edge tab uses the most memory",
    "Which Chrome tab uses the most CPU",
    "Which Edge tab uses the most CPU",
    "Which Chrome tabs use the most CPU and memory",
    "Which Edge tabs use the most CPU and memory",
    "Help me review Git changes and check the number of pads",
    "Help me review my local changes and check for compiler warnings",
    "Help me review my Git changes and see which tabs use the most memory in Chrome",
    "Help me review my Git changes and see which tabs use the most memory in Edge",
    "Help me find my project files and check for build errors",
    "Help me prepare for a code review",
    "Help me troubleshoot missing downloads in Chrome",
    "Help me investigate high memory usage in Chrome",
    "Help me prepare for a code review and find memory hungry tabs in Chrome",
    "Which three Chrome tabs use the most memory",
    "Which three Chrome tabs use the most CPU",
    "Which three Edge tabs use the most memory",
    "Which three Edge tabs use the most CPU",
)
