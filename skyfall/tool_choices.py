"""Keyboard-only suggestions for a verified window. Never execute query text."""
from functools import cache
import re
from typing import NamedTuple

from . import editors, navigation


# Keep destinations explicit. Adding a voice phrase, model route, permission
# page or editable field elsewhere must not grant it to the keyboard popup.
# The first five destinations in each app are the empty-query shortcuts.
_KICAD_SHARED = (
    "preferences", "page", "hotkeys", "kicadpaths", "blocklibs", "prefbindings", "prefcommon",
    "prefdisplay", "prefcolors", "prefgrids", "prefediting", "preftoolbars",
)
_SINGLE = {
    "winword": (
        "tabinsert", "menumargins", "menupagenumber", "menutableofcontents", "tabreview",
        "tabhome", "tabdraw", "tabdesign", "tablayout", "tabreferences", "tabmailings", "tabview",
        "menuorientation", "menusize", "menucolumns", "menushapes", "menubullets", "menunumbering",
        "menutopofpage", "menubottomofpage", "menupagemargins", "menucurrentposition",
    ),
    "excel": (
        "tabdata", "tabformulas", "menuconditionalformatting", "menufreezepanes", "tabinsert",
        "tabhome", "tabdraw", "tabpagelayout", "tabreview", "tabview", "menuformatastable",
        "menucellstyles", "menushapes", "menuhighlightcellsrules", "menudatabars", "menucolorscales",
        "menuiconsets",
    ),
    "powerpnt": (
        "menulayout", "menuarrange", "tabanimations", "tabtransitions", "menuslidesize",
        "tabhome", "tabinsert", "tabdraw", "tabdesign", "tabslideshow", "tabreview", "tabview",
        "menushapes", "menualign", "menurotate",
    ),
    "pcbnew": (
        "board", "drc", "stats", "viewer", "footbrowser", "footprints", "routersettings", "zones",
        "ruleeditor", *_KICAD_SHARED,
    ),
    "eeschema": (
        "schematicsetup", "erc", "symbolbrowser", "symbollibs", "simulator", "bus", "fields",
        "preffields", "prefsimulation", *_KICAD_SHARED,
    ),
}


def _editor_tools(app, keys):
    # Reuse the same labels as the native route manifest. A ribbon gallery
    # such as Freeze Panes can only be expanded, never applied to the sheet.
    tools = {}
    for key in keys:
        item = editors.DESTINATIONS[app].get(key)
        if item is None:
            continue
        label = item.title + " menu" if key.startswith("menu") else item.title
        aliases = (name for name in item.aliases if name != "bulk edit symbol fields")
        tools[key] = (label, item.title, *aliases)
    return tools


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
    **{app: _editor_tools(app, keys) for app, keys in _SINGLE.items()},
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
SINGLE_APPS = frozenset(_SINGLE)
APPS = frozenset(_TOOLS)
_NAMES = {
    "chrome": ("google chrome", "chrome"),
    "msedge": ("microsoft edge", "edge"),
    "code": ("visual studio code", "vs code", "vscode"),
    "winword": ("microsoft word", "word"),
    "excel": ("microsoft excel", "excel"),
    "powerpnt": ("microsoft powerpoint", "microsoft power point", "powerpoint", "power point"),
    "pcbnew": ("kicad pcb editor", "pcb editor", "pcbnew", "kicad"),
    "eeschema": ("kicad schematic editor", "schematic editor", "eeschema", "kicad"),
}
_LEAD = re.compile(
    r"^(?:please )?(?:(?:open|show(?: me)?|go to|bring up|take me to|navigate to|"
    r"where(?: is| are|'s)|where (?:can|do) i (?:find|see)|how (?:can|do) i (?:open|find|get to)|"
    r"can you (?:open|show me)) )?(?:(?:the|my) )?"
)
_THEN = re.compile(r",? (?:and )?then (?:open )?(?:the )?")


class _Tool(NamedTuple):
    row: tuple[str, str]
    terms: tuple[str, ...]


@cache
def _catalog(app):
    # Cache only fixed catalogs, never user input or permutations.
    catalog = {}
    for key, names in _TOOLS[app].items():
        command = "Open " + names[0]
        if navigation.plan(command, app + ".exe") == ((app, key),):
            catalog[key] = _Tool((names[0], command), tuple(dict.fromkeys(name.lower() for name in names)))
    return catalog


def row_for(app, steps):
    """Render only a complete, independently verified plan for one window."""
    if type(app) is not str or app not in _TOOLS or type(steps) is not tuple or not 1 <= len(steps) <= 3:
        return None
    if app in SINGLE_APPS and len(steps) != 1:
        return None
    catalog = _catalog(app)
    keys = []
    for step in steps:
        if (type(step) is not tuple or len(step) != 2 or type(step[0]) is not str or step[0] != app
                or type(step[1]) is not str or step[1] not in catalog or step[1] in keys):
            return None
        keys.append(step[1])
    # A browser find bar needs its own turn. Task Manager takes focus.
    # In VS Code only sidebar and panel views allow a verified next step.
    if (len(keys) > 1 and "findpage" in keys or "tasks" in keys[:-1]
            or app == "code" and any(k not in editors.SIDEBAR and k not in editors.PANELS for k in keys[:-1])):
        return None
    labels = [catalog[key].row[0] for key in keys]
    command = "Open " + " then open ".join(labels)
    # The parser can collapse redundant settings steps. Never silently
    # substitute that shorter route or a different target for the request.
    if len(command) <= 120 and navigation.plan(command, app + ".exe") == steps:
        return " → ".join(labels), command
    return None


def _steps(app, parts):
    if not 1 <= len(parts) <= 3:
        return ()
    steps = []
    for part in parts:
        keys = [key for key, tool in _catalog(app).items() if part in tool.terms]
        if len(keys) != 1:
            return ()
        steps.append((app, keys[0]))
    return tuple(steps)


def _parts(app, text):
    text = _LEAD.sub("", text[:-1] if text.endswith(("?", ".", "!")) else text, count=1)
    if not text:
        return ()
    # One matching scope at most. Unrecognized qualifiers remain part of
    # the phrase and prevent a match, including a different app's name.
    names = _NAMES[app]
    scopes = (" here", " in this window")
    if app in ("chrome", "msedge"):
        scopes += (" in this browser",)
    elif app in ("pcbnew", "eeschema", "code"):
        scopes += (" in this editor",)
    for suffix in (*scopes, *(" in " + name for name in names)):
        if text.endswith(suffix):
            return tuple(_THEN.split(text[:-len(suffix)]))
    for name in names:
        for prefix in (name + " ", name + "'s "):
            if text.startswith(prefix):
                return tuple(_THEN.split(text[len(prefix):]))
    return tuple(_THEN.split(text))


def _described(app, text):
    """Reuse Ask's whole-phrase rules without broadening the bar's tool list."""
    if " " not in text:
        return None
    from .view_phrases import destination

    clauses = re.split(r",? (?:and )?then ", text)
    if len(clauses) > 3:
        return None
    steps = []
    translated = False
    for clause in clauses:
        # The bar deliberately excludes permission pages, including Edge's
        # broader Privacy route for site permissions.
        if re.search(r"\b(?:permissions?|camera|microphone|mic|webcam|notifications?)\b", clause):
            return None
        plain = clause[:-1] if clause.endswith(("?", ".", "!")) else clause
        if plain.startswith(("which ", "what ")):
            plain = "show me " + plain
        key = destination(app, plain)
        if key:
            steps.append((app, key))
            translated = True
        else:
            steps.extend(_steps(app, _parts(app, clause)))
    if translated and len(steps) == len(clauses):
        return row_for(app, tuple(steps))
    return None


def _matches(app, query, *, exact):
    if (type(app) is not str or app not in _TOOLS or type(query) is not str
            or len(query) > 120 or not query.isascii() or not query.isprintable()):
        return ()
    text = " ".join(query.lower().split())
    tools = _catalog(app).values()
    if not text:
        return () if exact else tuple(tool.row for tool in tools)[:5]
    parts = _parts(app, text)
    if not parts or not all(parts):
        return ()
    if exact or len(parts) != 1:
        row = row_for(app, _steps(app, parts)) or _described(app, text)
        return (row,) if row else ()
    # Only a prefix of a whole known phrase can produce a suggestion.
    # Never recover a single step from an unfinished or invalid batch.
    matches = tuple(tool.row for tool in tools if parts[0] in tool.terms)
    if matches:
        return matches
    if row := _described(app, text):
        return (row,)
    return tuple(tool.row for tool in tools if any(term.startswith(parts[0]) for term in tool.terms))


def choices(app, query):
    """Return up to five (display label, canonical command) suggestions."""
    return _matches(app, query, exact=False)[:5]


def resolve(app, query):
    """Unselected Enter requires one complete match, even when only one row is visible."""
    rows = _matches(app, query, exact=True)
    return rows[0][1] if len(rows) == 1 else None


def named_tool(clause):
    """Resolve one explicitly named app and tool, independent of the foreground."""
    from .goal_views import split_scope

    app, body = split_scope(clause)
    # A bare catalog alias such as "kicad" may refer to two editors.
    # Keep both candidates until the complete tool name is checked.
    if app:
        owners = (app,) if app in APPS else ()
    else:
        body = _LEAD.sub("", body, count=1)
        owners = tuple(owner for owner, names in _NAMES.items()
                       if any(body.startswith((name + " ", name + "'s ")) for name in names))
    matches = []
    for owner in owners:
        steps = routes(owner, resolve(owner, body))
        if len(steps) == 1:
            matches.append(steps[0])
    return matches[0] if len(matches) == 1 else None


def routes(app, command):
    """Recheck the exact selected command against the current navigation parser."""
    if (type(app) is not str or app not in _TOOLS or type(command) is not str
            or len(command) > 120 or not command.startswith("Open ")):
        return ()
    steps = _steps(app, command[5:].lower().split(" then open "))
    row = row_for(app, steps)
    return steps if row and row[1] == command else ()
