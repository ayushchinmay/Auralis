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


def _forms(app, spoken=None):
    if type(app) is not str:
        return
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
    if type(app) is not str or app not in _REQUESTS or type(text) is not str:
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
    if plan and len(plan) == 1 and (plan[0][1],) in (keys for _, keys in _REQUESTS[app]):
        return plan if plan[0][0] == app else ()
    return ()
