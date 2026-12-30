"""Explicit voice directions for a separately verified foreground window."""

from . import navigation


# These are whole requests, not fragments to combine with arbitrary dictation.
# Pin each destination as well as its wording so parser changes fail closed.
_BROWSER = (
    ("Task Manager", ("tasks",)),
    ("Downloads", ("downloads",)),
    ("Extensions", ("extensions",)),
    ("Find on page", ("findpage",)),
    ("Settings", ("settings",)),
    ("History", ("history",)),
    ("Downloads then open Extensions", ("downloads", "extensions")),
    ("Extensions then open Task Manager", ("extensions", "tasks")),
)
_REQUESTS = {
    "chrome": _BROWSER + (("Bookmarks", ("bookmarks",)),),
    "msedge": _BROWSER + (("Favorites", ("favorites",)),),
    "code": (
        ("Source Control", ("scm",)),
        ("Extensions", ("addons",)),
        ("Problems", ("problems",)),
        ("Output", ("output",)),
        ("Keyboard Shortcuts", ("bindings",)),
        ("Settings", ("codeprefs",)),
        ("Search", ("find",)),
        ("Source Control then open Problems", ("scm", "problems")),
        ("Problems then open Output", ("problems", "output")),
    ),
}
# Keep Windows speech and Vosk on the same explicit whole-utterance vocabulary.
_MEASURE = {
    "which tab is using the most memory": "memory",
    "which tab is taking all the memory": "memory",
    "which tab uses the most memory": "memory",
    "which tab is using the most cpu": "cpu",
    "which tab uses the most cpu": "cpu",
    "which three tabs use the most memory": "topmemory",
    "which three tabs use the most cpu": "topcpu",
    "compare tab cpu and memory": "both",
}
MEASURE_LABELS = {"memory": "Highest tab memory", "cpu": "Highest tab CPU",
                  "topmemory": "Top three tabs by memory", "topcpu": "Top three tabs by CPU",
                  "both": "Highest tab CPU and memory"}


def measurement(app, text, *, typed=False):
    """Retain the question through approval. Opening Task Manager alone never requests a sample."""
    if (app not in ("chrome", "msedge") or type(text) is not str or not text.isascii()
            or not text.isprintable() or len(text) > 80):
        return ""
    phrase = text.strip().lower().removesuffix("?")
    for suffix in (" here", " in this browser"):
        if phrase.endswith(suffix):
            return _MEASURE.get(phrase.removesuffix(suffix), "")
    return _MEASURE.get(phrase, "") if typed else ""


_BROWSER_GOALS = {
    "show me where my downloads go": ("downloadprefs",),
    "show me where to make the text bigger": ("appearance",),
    "show me where to restore my previous tabs": ("startup",),
    "show me live captions": ("accessibility",),
}
_GOALS = {
    "chrome": {**_BROWSER_GOALS, "show me where to save battery": ("performance",)},
    "msedge": {**_BROWSER_GOALS, "show me where to save battery": ("system",)},
    "code": {
        "show me my uncommitted changes": ("scm",),
        "show me compiler warnings": ("problems",),
        "show me my uncommitted changes then show me compiler warnings": ("scm", "problems"),
        "show me my project files": ("explorer",),
        "show me my installed extensions": ("addons",),
        "show me the list of available commands": ("palette",),
        "show me where to search across files": ("find",),
    },
}


def _goal_forms(app, spoken):
    from . import tool_choices

    scope = " in this window" if app == "code" else " in this browser"
    for question, keys in _GOALS[app].items():
        expected = tuple((app, key) for key in keys)
        row = tool_choices.row_for(app, expected)
        if not row:
            continue
        command = row[1]
        aliases = (question + " here", question + scope, command.lower() + " here")
        if spoken is not None and spoken not in aliases:
            continue
        if (tool_choices.resolve(app, question) == command
                and navigation.plan(command, app + ".exe") == expected):
            yield aliases, command + " here", expected


_QUESTIONS = {
    "tasks": "where is the task manager",
    "downloads": "where are my downloads",
    "extensions": "where are the extensions",
    "findpage": "where is find on page",
    "settings": "where are the settings",
    "history": "where is my history",
    "bookmarks": "where are my bookmarks",
    "favorites": "where are my favorites",
    "scm": "where is source control",
    "addons": "where are the extensions",
    "problems": "where is the problems panel",
    "output": "where is the output panel",
    "bindings": "where are the keyboard shortcuts",
    "codeprefs": "where are the settings",
    "find": "where is search",
}

# Allow only single navigation steps. Even if a future Quick bar entry can
# change a setting, it cannot become a voice command just by being added.
_EDITOR = {
    "winword": {
        "menumargins": "where are the margins",
        "menupagenumber": "where is page number",
        "menutableofcontents": "where is the table of contents",
        "tabinsert": "where is the insert tab",
        "tabreview": "where is the review tab",
    },
    "excel": {
        "menufreezepanes": "where are freeze panes",
        "menuconditionalformatting": "where is conditional formatting",
        "tabdata": "where is the data tab",
        "tabformulas": "where is the formulas tab",
        "tabinsert": "where is the insert tab",
    },
    "powerpnt": {
        "tabanimations": "where are the animations",
        "tabtransitions": "where are the transitions",
        "menuslidesize": "where is slide size",
        "menulayout": "where is layout",
        "menuarrange": "where is arrange",
    },
    "pcbnew": {
        "board": "where is board setup",
        "stats": "where are the board statistics",
        "drc": "where is the design rules checker",
        "footbrowser": "where is the footprint library browser",
        "hotkeys": "where is the hotkey list",
    },
    "eeschema": {
        "schematicsetup": "where is schematic setup",
        "erc": "where is the electrical rules checker",
        "symbolbrowser": "where is the symbol library browser",
        "simulator": "where is the simulator",
        "hotkeys": "where is the hotkey list",
    },
}


def _editor_forms(app, spoken):
    from .tool_choices import row_for

    for key, question in _EDITOR[app].items():
        expected = ((app, key),)
        row = row_for(app, expected)
        if not row:
            continue
        command = row[1]
        short = command.lower().removesuffix(" menu").removesuffix(" tab")
        draft = command + " here"
        aliases = (short + " here", short + " in this window", question + " here",
                   question + " in this window", draft.lower())
        if spoken is None or spoken in aliases:
            yield aliases, draft, expected


def missing_scope(app, phrases):
    """Keep an unscoped version of each shortcut as a non-command for Windows speech."""
    if type(app) is str and app in _GOALS:
        for phrase, draft in phrases.items():
            if (phrase.endswith(" here") and draft and draft.endswith(" here")
                    and (phrase.startswith("open ") or phrase.removesuffix(" here") in _GOALS[app]
                         or measurement(app, phrase))):
                yield phrase.removesuffix(" here")
    if type(app) is str and app in _EDITOR:
        for phrase, draft in phrases.items():
            if (phrase.endswith(" here") and draft.startswith("Open ") and draft.endswith(" here")
                    and phrase.startswith(("open ", "where is ", "where are "))):
                yield phrase.removesuffix(" here")


def _forms(app, spoken=None):
    if type(app) is not str:
        return
    if app in _EDITOR:
        yield from _editor_forms(app, spoken)
        return
    if app in ("chrome", "msedge"):
        for question in _MEASURE:
            aliases = (question + " here", question + " in this browser")
            if spoken is None or spoken in aliases:
                yield aliases, question.capitalize().replace("cpu", "CPU") + " here", ((app, "tasks"),)
    for title, keys in _REQUESTS.get(app, ()):
        request = "Open " + title
        aliases = (request.lower() + " here", request.lower() + " in this window")
        if len(keys) == 1:
            question = _QUESTIONS[keys[0]]
            scope = " in this window" if app == "code" else " in this browser"
            aliases += (question + " here", question + scope)
        if spoken is not None and spoken not in aliases:
            continue
        expected = tuple((app, key) for key in keys)
        if navigation.plan(request, app + ".exe") == expected:
            yield aliases, request + " here", expected
    if app in _GOALS:
        yield from _goal_forms(app, spoken)


def commands(app):
    """Return spoken forms and canonical drafts for one supported app key."""
    return {alias: draft for aliases, draft, _ in _forms(app) for alias in aliases}


def routes(app, text):
    """Match a complete scoped request. The caller owns consent and HWND checks."""
    if type(text) is not str or len(text) > 80 or not text.isascii() or not text.isprintable():
        return ()
    return next((steps for _, _, steps in _forms(app, text.lower())), ())


def for_window(app, text):
    """Also bind direct tool requests naming the app that was already in front."""
    if (type(app) is not str or (app not in _REQUESTS and app not in _EDITOR)
            or type(text) is not str):
        return ()
    explicit = routes(app, text)
    if explicit:
        return explicit
    # Only a complete, explicitly named navigation request can share this
    # handoff. Never convert a status read, launch, edit or a named plan.
    if (not text.lower().startswith(("open ", "where is ", "where are "))
            or navigation.named_app(text) != app):
        return ()
    plan = navigation.plan(text, app + ".exe")
    if app in _EDITOR:
        if len(plan or ()) == 1 and plan[0][0] == app and plan[0][1] in _EDITOR[app]:
            from .tool_choices import row_for
            return plan if row_for(app, plan) else ()
        return ()
    if plan and len(plan) == 1 and (plan[0][1],) in (keys for _, keys in _REQUESTS[app]):
        return plan if plan[0][0] == app else ()
    return ()
