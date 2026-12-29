"""Keyboard-only suggestions for a verified window. Never execute query text."""
from functools import cache
import re
from typing import NamedTuple

from . import navigation


# Keep destinations explicit. Adding a voice phrase, model route, permission
# page or editable field elsewhere must not grant it to the keyboard popup.
# The first five destinations in each app are the empty-query shortcuts.
_BROWSER = {
    "tasks": ("Task Manager", "task", "tasks", "browser task manager"),
    "downloads": ("Downloads", "download history", "download list"),
    "extensions": ("Extensions", "extension manager", "extensions page", "add ons"),
    "history": ("History", "browsing history", "browser history"),
    "settings": ("Settings", "browser settings", "preferences"),
    "findpage": ("Find on page", "find", "find bar", "find in page", "find on this page"),
    "appearance": ("Appearance", "appearance settings", "theme", "themes", "page zoom"),
    "languages": ("Languages", "language", "language settings", "spell check", "translation settings"),
    "accessibility": ("Accessibility", "accessibility settings", "live captions"),
    "downloadprefs": ("Download settings", "downloads settings", "download location settings"),
    "defaultbrowser": ("Default browser", "default browser settings"),
    "privacy": ("Privacy", "privacy settings"),
    "startup": ("Startup", "startup settings", "on startup", "startup pages"),
}
_TOOLS = {
    "chrome": {
        **_BROWSER,
        "bookmarks": ("Bookmark Manager", "bookmarks", "bookmarks manager"),
        "privacy": ("Privacy and security", "privacy", "privacy settings"),
        "system": ("System", "system settings", "hardware acceleration settings"),
        "performance": ("Performance", "performance settings", "memory saver", "energy saver"),
        "search": ("Search engine", "default search engine", "search engine settings"),
        "engines": ("Search engines", "site search", "manage search engines and site search"),
        "fonts": ("Fonts", "font settings", "browser fonts"),
    },
    "msedge": {
        **_BROWSER,
        "favorites": ("Favorites", "favourites", "favorites manager"),
        "system": ("System and performance", "system", "performance", "performance settings", "system settings"),
    },
    "code": {
        "scm": ("Source Control", "git", "git panel", "scm", "source control panel",
                "version control", "git changes", "uncommitted changes", "changed files"),
        "problems": ("Problems", "problems panel", "errors", "error list", "warnings", "diagnostics",
                     "compiler errors", "build errors", "errors and warnings"),
        "output": ("Output", "output panel", "output logs", "extension logs"),
        "find": ("Search", "search panel", "search view", "find in files", "workspace search"),
        "palette": ("Command Palette", "palette", "commands"),
        "explorer": ("Explorer", "explorer view", "project files", "files sidebar", "workspace tree"),
        "addons": ("Extensions", "extensions panel", "extensions view", "plugins"),
        "debug": ("Debug view", "debug sidebar", "run and debug view"),
        "bindings": ("Keyboard Shortcuts", "shortcuts", "keybindings", "key bindings", "hotkeys"),
        "quick": ("Quick Open", "find file", "file picker", "find file by name"),
        "codeprefs": ("Settings", "user settings", "preferences"),
        "codetext": ("Text Editor Settings", "editor settings", "indentation settings"),
        "codefont": ("Font Settings", "editor font settings"),
        "codeformat": ("Formatting Settings", "formatting preferences"),
        "codeminimap": ("Minimap Settings", "minimap preferences"),
        "codecursor": ("Cursor Settings", "editor cursor settings"),
        "codefiles": ("Files Settings", "file settings"),
        "codebench": ("Workbench Settings", "workbench preferences"),
        "codewindow": ("Window Settings", "window preferences"),
    },
}
_BROWSER_PAIRS = (("downloads", "extensions"), ("extensions", "tasks"))
_PAIRS = {
    "chrome": _BROWSER_PAIRS,
    "msedge": _BROWSER_PAIRS,
    "code": (("scm", "problems"), ("problems", "output"), ("find", "problems"), ("scm", "output")),
}
_NAMES = {
    "chrome": ("google chrome", "chrome"),
    "msedge": ("microsoft edge", "edge"),
    "code": ("visual studio code", "vs code", "vscode"),
}
_LEAD = re.compile(
    r"^(?:please )?(?:(?:open|show(?: me)?|go to|bring up|take me to|navigate to|"
    r"where(?: is| are|'s)|where (?:can|do) i (?:find|see)|how (?:can|do) i (?:open|find|get to)|"
    r"can you (?:open|show me)) )?(?:(?:the|my) )?"
)
_THEN = re.compile(r",? (?:and )?then (?:open )?(?:the )?")


class _Tool(NamedTuple):
    label: str
    command: str
    steps: tuple
    terms: tuple


@cache
def _catalog(app):
    # Cache only the three fixed catalogs. Typed queries are never retained.
    tools = _TOOLS[app]
    rows = []
    for keys in (*((key,) for key in tools), *_PAIRS[app]):
        labels = [tools[key][0] for key in keys]
        command = "Open " + " then open ".join(labels)
        steps = tuple((app, key) for key in keys)
        if navigation.plan(command, app + ".exe") == steps:
            terms = tuple(tuple(term.lower() for term in tools[key]) for key in keys)
            rows.append(_Tool(" → ".join(labels), command, steps, terms))
    return tuple(rows)


def _parts(app, text):
    text = _LEAD.sub("", text[:-1] if text.endswith(("?", ".", "!")) else text, count=1)
    if not text:
        return ()
    # One matching scope at most. Unrecognized qualifiers remain part of
    # the phrase and prevent a match, including a different app's name.
    names = _NAMES[app]
    scopes = (" here", " in this window") + (() if app == "code" else (" in this browser",))
    for suffix in (*scopes, *(" in " + name for name in names)):
        if text.endswith(suffix):
            return tuple(_THEN.split(text[:-len(suffix)]))
    for name in names:
        for prefix in (name + " ", name + "'s "):
            if text.startswith(prefix):
                return tuple(_THEN.split(text[len(prefix):]))
    return tuple(_THEN.split(text))


def _matches(app, query, *, exact):
    if (type(app) is not str or app not in _TOOLS or type(query) is not str
            or len(query) > 120 or not query.isascii() or not query.isprintable()):
        return ()
    text = " ".join(query.lower().split())
    rows = _catalog(app)
    if not text:
        return () if exact else rows[:5]
    parts = _parts(app, text)
    if not parts or len(parts) > 2 or not all(parts):
        return ()
    matches = tuple(row for row in rows if len(parts) == len(row.terms)
                    and all(part in terms for part, terms in zip(parts, row.terms)))
    if matches or exact or len(parts) != 1:
        return matches
    # Only a prefix of a whole known phrase can produce a suggestion.
    # Never recover a single step from an unfinished or invalid batch.
    return tuple(row for row in rows if len(row.terms) == 1
                 and any(term.startswith(parts[0]) for term in row.terms[0]))


def choices(app, query):
    """Return up to five (display label, canonical command) suggestions."""
    return tuple((row.label, row.command) for row in _matches(app, query, exact=False)[:5])


def resolve(app, query):
    """Unselected Enter requires one complete match, even when only one row is visible."""
    rows = _matches(app, query, exact=True)
    if len(rows) == 1 and routes(app, rows[0].command):
        return rows[0].command
    return None


def routes(app, command):
    """Recheck the exact selected command against the current navigation parser."""
    if type(app) is not str or app not in _TOOLS or type(command) is not str or len(command) > 80:
        return ()
    for row in _catalog(app):
        if row.command == command and navigation.plan(command, app + ".exe") == row.steps:
            return row.steps
    return ()
