"""Resolve common Windows navigation goals locally. Unknown phrases never authorize a partial route."""
import re

from . import goal_views, navigation
from .advice import SENSITIVE


# These descriptions name the view that exposes the requested information.
# Full matches prevent negations, instructions or a second goal from being
# silently dropped. A request to *change* a preference is not a navigation goal.
_USAGE = r"(?:memory|ram|cpu|processor time|resources)"
_TABS = r"(?:tabs?|process(?:es)?|pages?)"
_SETTING = r"(?:(?:where|how) to (?:adjust|customize|change|set|check|manage|find|see) )?(?:(?:my|the) )?"
_SITE_QUESTION = re.compile(
    r"(?:please )?(?:show me |where (?:can|do) i (?:see|check|review) )?which (?:websites|sites) can "
    r"(?:(?:use|access) (?:my |the )?(?P<device>camera|webcam|microphone|mic)|"
    r"(?:request|access|use|see) (?:my )?(?P<location>location)|"
    r"(?P<notify>send (?:me )?|display |show )(?:notifications|alerts)|"
    r"(?P<javascript>run|use) java ?script|(?P<images>show|display|load) images|"
    r"(?P<popups>show|display|open) pop[ -]?ups(?: and (?:use )?redirects)?)"
)
_BROWSER = {
    "tasks": (
        rf"(?:which|what) {_TABS} (?:(?:is|are) (?:using|consuming|hogging|taking up)|uses?|consumes?) (?:the )?most {_USAGE}",
        rf"(?:which|what) {_TABS} (?:is|are) (?:using|consuming|hogging|eating|taking)(?: up)? all (?:the |my )?{_USAGE}",
        rf"(?:how much {_USAGE} (?:each|every|my) {_TABS} (?:uses?|(?:is|are) using)|(?:per tab|tab|process) {_USAGE} usage)",
        rf"{_USAGE} usage (?:by|for each|per) (?:tab|process)",
    ),
    "downloadprefs": (
        r"where (?:(?:my|the) )?(?:downloads|downloaded files) (?:go|are (?:saved|stored))",
        _SETTING + r"(?:default )?download(?:s)? (?:destination|location|directory|folder)",
        r"(?:where|how) to (?:choose|change|set) where (?:my )?(?:downloads|downloaded files) (?:go|are saved)",
    ),
    "appearance": (
        _SETTING + r"(?:default )?(?:font size|text size|page zoom|browser theme|toolbar appearance)",
        r"(?:where|how) to make (?:the )?(?:text|fonts?) (?:larger|bigger|smaller)",
    ),
    "performance": (
        r"(?:where|how) to (?:save (?:memory|ram|battery|energy)|reduce (?:memory|ram|energy) usage)",
        _SETTING + r"(?:memory|energy|battery) saver(?: settings)?",
    ),
    "languages": (_SETTING + r"(?:translation|spelling|spell check|preferred languages)(?: settings)?",),
    "accessibility": (_SETTING + r"(?:live captions|caption settings|accessibility settings)",),
    "privacy": (_SETTING + r"tracking protection",),
    **{key: (_SETTING + label.lower().removesuffix(" settings") + r" (?:permissions|settings)",)
       for key, (label, *_) in navigation.PERMISSIONS.items()},
    "startup": (r"(?:where|how) to (?:restore|reopen) (?:(?:my|the) )?(?:previous |last )?tabs(?: (?:on|at) startup)?",
                _SETTING + r"(?:pages to open (?:at|on) startup|startup pages)"),
    "defaultbrowser": (_SETTING + r"(?:default browser|which browser opens links)",),
    "system": (_SETTING + r"(?:hardware|graphics) acceleration(?: settings)?",),
    "engines": (r"(?:(?:where|how) to manage )?(?:search engines(?: and site search)?|site search(?: shortcuts)?)",),
    "fonts": (r"(?:where|how) to (?:customi[sz]e|change) (?:my |the )?(?:browser )?fonts",),
    "search": (_SETTING + r"(?:default )?search (?:engine|provider)",),
}
_CODE = {
    "explorer": (r"(?:(?:the|my) )?(?:workspace|project|folder) (?:tree|files|folders|structure)",),
    "find": (r"(?:where|how) to (?:search|find text) (?:in|across) (?:all |my |the )?(?:project |workspace )?files",
             r"(?:project|workspace) search"),
    "scm": (r"(?:(?:my|the) )?(?:(?:local|git|unstaged|staged|uncommitted|pending) (?:git )?changes"
            r"|(?:changed|modified|staged|unstaged) files|files with (?:unstaged|staged|local|uncommitted) changes)",),
    "problems": (r"(?:the |my )?(?:(?:compiler|compilation|syntax|build|lint|project|code) (?:errors|warnings|diagnostics)"
                 r"|(?:errors|warnings) (?:in my code|from the compiler)|diagnostic messages)",),
    "output": (r"(?:the )?(?:extension logs|output logs|output messages|output panel)",),
    "bindings": (_SETTING + r"(?:keyboard shortcuts|shortcut keys|key bindings|keybindings|hotkeys)",),
    "addons": (r"(?:(?:my|the) )?(?:installed extensions|installed plugins|extensions list)",),
    "codeprefs": (_SETTING + r"editor preferences",),
    "codetext": (_SETTING + r"(?:(?:text )?editor|indentation) settings",),
    "codefont": (_SETTING + r"(?:editor )?font (?:settings|ligatures|weight)",),
    "codefiles": (_SETTING + r"files? settings",),
    "codeformat": (_SETTING + r"formatting settings",),
    "codefontsize": (_SETTING + r"(?:editor )?font size",),
    "codefamily": (_SETTING + r"(?:editor )?font family",),
    "codefmtsave": (_SETTING + r"format on save",),
    "codefmtpaste": (_SETTING + r"format on paste",),
    "codefmttype": (_SETTING + r"format on type",),
    "codefmtmode": (_SETTING + r"format on save mode",),
    "codeautosave": (_SETTING + r"auto ?save(?: settings)?",),
    "codedelay": (_SETTING + r"auto ?save delay",),
    "codeminimap": (_SETTING + r"minimap settings",),
    "codecursor": (_SETTING + r"(?:editor )?cursor settings",),
    "codebench": (_SETTING + r"workbench settings",),
    "codewindow": (_SETTING + r"window settings",),
    "debug": (r"(?:the )?(?:debugging tools|debug sidebar|debugger view|run and debug view)",),
    "palette": (r"(?:the )?(?:list of available commands|command palette)",),
    "quick": (r"(?:where|how) to (?:locate|find|open) (?:a )?file by name",),
}
_VLC = {
    "vlcequalizer": (_SETTING + r"(?:(?:audio|graphic) )?equalizer",),
    "vlccompressor": (_SETTING + r"(?:audio )?compressor",),
    "vlcgeometry": (_SETTING + r"video rotation",),
    "vlcvideo": (_SETTING + r"video (?:effects|filters|adjustments)",),
    "vlcsync": (r"(?:(?:where|how) to (?:adjust|fix|correct|change|set) )?(?:the )?"
                r"(?:audio|sound|subtitle) (?:delay|sync|timing|synchronization)",
                r"(?:where|how) to (?:sync|synchronize) (?:the )?(?:audio|subtitles)(?: with (?:the )?video)?"),
    "vlccodec": (r"(?:what|which) (?:video |audio )?codecs? (?:my|this|the) (?:video|file|movie) uses",
                 r"(?:the )?(?:audio|video) codec(?: information)?"),
    "vlcinfo": (r"(?:the )?(?:media|video|file) (?:information|metadata|details)",),
    "vlctoolbars": (_SETTING + r"(?:player |main )?toolbar(?: layout| buttons)?",),
}
_RULES = {app: tuple((key, re.compile("|".join(patterns))) for key, patterns in entries.items())
          for app, entries in (("chrome", _BROWSER), ("code", _CODE), ("vlc", _VLC))}
_RULES["msedge"] = _RULES["chrome"]


def destination(app, clause):
    """No model, UI strings or live application data enter the matcher."""
    if app in ("winword", "excel", "powerpnt", "pcbnew", "eeschema"):
        # The Quick bar can supply a whole question including its app name.
        # Preserve Ask's explicit scope and keep this grammar local to these editors.
        scope, body = goal_views.split_scope(clause)
        if scope and scope != app:
            return None
        clause = re.sub(r"^(?:please )?how (?:do|can) i ", "show me how to ", body)
    # Keep this exact, local-only wording separate from the broad sensitive
    # word filter for "code". Never pass it through to a model.
    if app == "code" and re.fullmatch(
            r"(?:please )?where (?:can|do) i make (?:the |my )?code easier to read", clause):
        return "codefontsize"
    if app == "pcbnew":
        clause = re.sub(r"\b3d\b", "three d", clause.replace("three-dimensional", "three dimensional"))
    if app == "audacity":
        # Preserve the picked-window settings grammar using a known page.
        from .tree_goals import _MENU
        if request := _MENU.fullmatch(clause):
            clause = "where can i " + request[2] if request[2] else "show me the " + request[1]
    if app == "chrome" and (site := _SITE_QUESTION.fullmatch(clause)):
        if site["location"]:
            return "locationprefs"
        if site["notify"]:
            return "notificationprefs"
        if site["device"]:
            return "cameraprefs" if site["device"] in ("camera", "webcam") else "micprefs"
        if site["javascript"]:
            return "jsprefs"
        if site["images"]:
            return "imageprefs"
        if site["popups"]:
            return "popupprefs"
        return None
    if app in ("chrome", "msedge"):
        clause = re.sub(r"^(?:please )?where do ((?:(?:my|the) )?(?:downloaded files|downloads)) go$",
                        r"show me where \1 go", clause)
    match = goal_views._GOAL.fullmatch(clause)
    if not match or SENSITIVE.search(clause):
        return None
    phrase = match["goal"]
    question = clause[:match.start("goal")].removeprefix("please ")
    if question in ("where can i ", "where do i ", "where would i ", "where should i "):
        phrase = "where to " + phrase
    if app not in _RULES:
        from .office_phrases import match as office_match
        return office_match(app, phrase)
    # Normalize a navigation verb only at the start of the complete goal.
    phrase = re.sub(r"^(?:where to )?(?:see|view|check|review|find|locate) ", "", phrase, count=1)
    matches = [key for key, pattern in _RULES[app] if pattern.fullmatch(phrase)]
    if len(matches) != 1:
        return None
    key, = matches
    if app == "msedge":
        if key in ("jsprefs", "imageprefs", "popupprefs"):
            return None
        if key in navigation.PERMISSIONS:
            return "privacy" if key != "locationprefs" and phrase.endswith(" permissions") else None
        if key in ("search", "engines", "fonts"):
            return None
        if key == "performance":
            return "system"
    return key


def route(text, image):
    """Translate clauses one by one, then validate their order through the original action grammar."""
    if not text.isascii() or not text.isprintable() or not 1 <= len(text) <= 240:
        return ()
    app = image.lower().removesuffix(".exe")
    if app not in navigation.APP_NAMES or image.lower() != app+".exe":
        return ()
    parts = re.split(r",? (?:and )?then ", " ".join(text.lower().split()))
    if len(parts) > 4:
        return ()
    translated = False
    commands = []
    for part in parts:
        scope, body = goal_views.split_scope(re.sub(r"[?.!]$", "", part))
        if scope and scope != app:
            return ()
        key = destination(app, body)
        if key:
            translated = True
            commands.append("open " + navigation.LABELS[key])
        else:
            commands.append(part)
    if not translated:
        return ()
    return navigation.fixed_plan(" then ".join(commands), image)
