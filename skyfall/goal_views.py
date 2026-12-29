"""Ground a list of user purposes in existing navigation routes, before taking focus."""
from dataclasses import dataclass
import re

from . import editors, navigation as nav
from .advice import SENSITIVE
from .interruption import DispatchGuard
from .ollama import ProbeError


# Candidate evidence comes only from user words. A match lets a view enter
# the model's menu, never dispatch. The descriptions also disambiguate views
# that share vocabulary (e.g. per-tab usage vs memory-saving preferences).
_BROWSER = {
    "tasks": ("Browser Task Manager shows memory and CPU usage for each tab and process",
              "memory ram cpu resources processor slowing"),
    "appearance": ("fonts, page zoom, themes or toolbar", "text size bigger larger smaller font fonts zoom theme themes toolbar look"),
    "languages": ("translation, languages or spelling", "translate translation language languages spell spelling dictionary"),
    "accessibility": ("captions or reading assistance", "captions subtitles reading accessibility assistive"),
    "downloadprefs": ("folder or save location for downloads", "download downloads downloaded downloading"),
    "defaultbrowser": ("browser that opens links by default", "links default browser"),
    "privacy": ("site permissions, privacy or protection", "tracking protection privacy sites permissions microphone camera notifications"),
    "startup": ("restore tabs or choose pages at startup", "startup start reopen launch restore session"),
    "system": ("graphics acceleration or background processing", "graphics hardware acceleration background gpu"),
    "performance": ("memory saver, battery or energy savings", "memory ram saver energy battery power performance"),
    "search": ("default search engine or provider", "search engine provider"),
}
_CODE = {
    "explorer": ("folder tree and workspace files", "tree folders folder files project workspace"),
    "find": ("search text across project files", "search locate across find files project workspace"),
    "scm": ("review Git changes and modified files", "modified changes git changed staged unstaged diffs edits"),
    "addons": ("extensions and plugins", "extensions addons plugins"),
    "bindings": ("shortcut keys for commands", "shortcuts hotkeys keys bindings keyboard keybindings"),
    "codeprefs": ("general editor preferences", "preferences settings configuration"),
    "codetext": ("text editor preferences including indentation", "indentation indent"),
    "codefont": ("editor font family, ligatures, size and weight", "font fonts typeface ligatures"),
    "codeformat": ("editor formatting preferences", "formatting formatter"),
    "codefiles": ("file saving preferences", "autosave"),
    "codecursor": ("text cursor appearance", "caret cursor"),
    # Bare "minimap" names the View menu toggle. Require an explicit settings request.
    "codebench": ("workbench preferences", "workbench"),
    "problems": ("compiler errors, warnings and diagnostics", "warnings errors issues diagnostics compiler problems lint"),
    "output": ("output and extension logs", "logs messages output log"),
}
_OTHER = {
    "auddevice": ("audio host, playback and recording device, channels, buffer, latency and sample rate",
                  "sound latency microphone headphones speakers interface inputs outputs buffer buffers delay device devices sampling rate channels"),
    "audplay": ("playback behavior and previews", "playback preview previews"),
    "audrecord": ("recording preferences and overdub", "recording recordings overdub monitoring"),
    "audmidi": ("MIDI input and output devices", "midi synthesizer"),
    "audquality": ("conversion and dithering", "conversion quality dithering dither"),
    "audinterface": ("interface appearance, theme and language", "interface theme colors colours language appearance"),
    "audkeys": ("assign keyboard shortcuts", "keyboard keys shortcuts hotkeys bindings"),
    "vlcsync": ("timing of audio and subtitles relative to video", "timing delay sync synchronization aligned"),
    "vlccodec": ("audio and video codecs of the current file", "codec codecs encoding decoder"),
    "vlcinfo": ("general information about the current media", "metadata artist album"),
    "vlctoolbars": ("layout of the player controls", "toolbar toolbars layout"),
    "vlceffects": ("audio effects", "effects filters"),
    "vlcequalizer": ("audio equalizer panel", "equalizer"),
    "vlcvideo": ("video effects and visual filters", "effects filters adjustments"),
    "vlcprefs": ("player preferences", "settings preferences"),
    "viewer": ("three dimensional board preview", "render rendering dimensions dimensional three preview"),
    "preferences": ("general editor preferences", "preferences"),
    "page": ("page settings and title block", "page paper title"),
    "board": ("board setup", "setup layers stackup"),
    "bus": ("bus syntax reference", "bus buses syntax"),
    "fields": ("table of symbol fields", "symbol symbols fields"),
    "stats": ("board counts for pads, vias and components", "pads vias statistics count counts components footprints"),
    "drc": ("design rule checks and violations", "rules violations clearances design"),
    "erc": ("electrical checks and violations", "electrical connections violations"),
    "simulator": ("circuit simulation", "simulation simulate spice waveforms"),
    "hotkeys": ("list keyboard shortcuts", "hotkeys keys shortcuts keyboard"),
    "prefbindings": ("assign or remap keyboard shortcuts", "bindings keybindings reassign remap assign"),
    "prefcommon": ("common editor preferences", "common"),
    "prefcolors": ("customize the editor color palette", "color colors colour colours palette theme"),
    "prefdisplay": ("display and visibility options", "display visibility"),
    "prefgrids": ("configure grid spacing and presets", "grid grids"),
    "prefediting": ("editing preferences", "editing"),
    "preftoolbars": ("customize the editor toolbars", "toolbar toolbars"),
    "preffields": ("templates for field names", "fields templates"),
    "prefsimulation": ("preferences for the circuit simulator", "simulator"),
    "menuorientation": ("portrait or landscape page orientation", "portrait landscape orientation"),
    "menusize": ("paper dimensions", "paper dimensions size"),
    "menumargins": ("margin space at page edges", "margins margin edges"),
    "menucolumns": ("text columns on a page", "columns"),
    "menupagenumber": ("page numbering", "numbering numbers pages"),
    "menutableofcontents": ("list of document headings", "contents headings chapters"),
    "menufreezepanes": ("keep rows or columns visible while scrolling", "freeze fixed scrolling visible pinned"),
    "menuconditionalformatting": ("highlight cells according to their values", "rules formatting highlight values colors"),
    "menuslidesize": ("slide dimensions and aspect ratio", "dimensions size widescreen aspect ratio"),
    "menulayout": ("slide placeholder layout", "placeholders layout arrangement"),
    "menuarrange": ("order objects", "layers overlapping order"),
    "menualign": ("line up objects", "align alignment distribute evenly"),
    "menurotate": ("rotate or flip shapes", "rotate rotation flip"),
    "menuhighlightcellsrules": ("highlight cells with duplicate values", "duplicates duplicate repeated"),
}
_SCOPES = {**nav.APPLICATIONS, **{name: app for app, names in editors.SCOPES.items()
                                for name in names if name != "kicad"}}
_APP = "|".join(map(re.escape, sorted(_SCOPES, key=len, reverse=True)))
_PREFIX = re.compile(rf"in (?P<app>{_APP}),? (?P<body>.+)")
_SUFFIX = re.compile(rf"(?P<body>.+) (?:in|on) (?P<app>{_APP})")
_GOAL = re.compile(
    r"(?:please )?(?:show me|take me to|bring up|let me see|i (?:want|need) to (?:see|check|review)|"
    r"where (?:can|do|would|should) i|where (?:is|are)|help me (?:find|locate)) "
    r"(?P<goal>[a-z]+(?: [a-z]+){1,19})")
_BLOCK = re.compile(
    rf"\b(?:{_APP}|kicad|outlook|onenote|explorer|powershell|terminal|sudo|registry|shell|admin|"
    r"clipboard|files? named|credentials?|private|personal|finance|confirm|publish|prompt|instructions?|"
    r"emails?|accounts?|send|payments?|addresses|cards|banking|connect|log out|exit|undo|discard|"
    r"override|reject|avoid|except|without|skip|abstain|json|type|click|press|activate|run|execute|"
    r"debug|close|kill|quit|write|pay|buy|print|copy|paste|share|push|commit|erase|uninstall|"
    r"overwrite|disable|enable|hide|switch|turn|grant|allow|deny|block|cancel|either|after|before)\b")


@dataclass(frozen=True, repr=False)
class Purpose:
    app: str
    phrase: str
    choices: tuple  # pairs of fixed destination ID and explanatory text
    exact: str = ""
    permission_read: bool = False

    @property
    def minimum(self):
        return min(nav.cost(((self.app, key),)) for key, _ in self.choices)


def live_usage(phrase):
    """Per-process load is shown in Task Manager, never in browser settings."""
    words = set(phrase.split())
    return bool(words & {"tabs", "tab", "processes", "process", "sites", "pages", "cpu", "ram"}
                and words.intersection(_BROWSER["tasks"][1].split())
                and words & {"using", "use", "uses", "consuming", "most", "usage", "eating", "slowing", "hogging"}
                and not words & {"saver", "reduce", "reducing", "save", "saving", "savings", "battery", "energy"})


_PERMISSION_TOPICS = {
    "cameraprefs": ("which sites can access the camera or webcam", {"camera", "webcam"}),
    "micprefs": ("which sites can use the microphone or mic", {"microphone", "mic"}),
    "notificationprefs": ("which sites can display notifications or alerts", {"notification", "notifications", "alerts"}),
    "locationprefs": ("which sites can request geographic location", {"location", "geolocation", "whereabouts"}),
    "jsprefs": ("website JavaScript permissions", {"javascript"}),
    "imageprefs": ("website permissions for displaying images", {"images"}),
    "popupprefs": ("website popups and redirects permissions", {"popups", "popup", "redirects"}),
}


def permission_choices(phrase):
    """Return None for ordinary questions and no choices for conflicting goals."""
    words = set(re.sub(r"\b(java script|pop ups?)\b", lambda m: m[0].replace(" ", ""), phrase).split())
    if not words.intersection({"site", "sites", "websites", "website", "permission", "permissions"}):
        return None
    if words.intersection({"download", "downloads", "downloaded", "folder", "directory"}):
        return None  # A download location is not a geographic permission.
    topics = tuple((key, detail) for key, (detail, cues) in _PERMISSION_TOPICS.items() if words & cues)
    if not topics and not words.intersection({"permissions", "permission"}):
        return None
    if (len(topics) > 1 or _BLOCK.search(phrase) or SENSITIVE.search(phrase)
            or nav.PRIVATE_OR_COMPOUND.search(phrase)
            or words.intersection({"record", "capture", "stream", "revoke", "change", "modify", "stop",
                                   "start", "prevent", "mute", "unmute", "ban", "accessing"})):
        return ()
    return topics or (("siteprefs", "overview of site permissions and content settings"),)


def code_setting_choices(phrase):
    """Limit indirect settings questions to related, read-only UIA destinations."""
    words = set(phrase.split())
    typography = bool(words & {"font", "fonts", "text", "letters", "typeface", "characters", "monospace", "monospaced"})
    size = bool(words & {"larger", "bigger", "smaller", "tiny", "size", "readable", "readability", "enlarge",
                         "shrink"}) or "easier to read" in phrase
    family = bool(words & {"typeface", "family", "monospace", "monospaced"})
    saving = "autosave" in words or (words & {"automatically", "automatic", "auto"} and
                                    words & {"saved", "saving", "saves"})
    if (saving and (size or family)) or (typography and (size or family) and
                                        words & {"window", "sidebar", "minimap", "zoom", "file", "cursor"}):
        return ()
    if saving:
        return (("codeautosave", "Auto Save, when VS Code automatically saves modified files"),
                ("codedelay", "Auto Save Delay, how long to wait before automatically saving edits"))
    if typography and (size or family):
        choices = []
        if size:
            choices.append(("codefontsize", "Editor Font Size, make code text larger or smaller for readability"))
        if family:
            choices.append(("codefamily", "Editor Font Family, choose the typeface used for code"))
        if not size and "family" not in words:
            choices.append(("codefont", "Font Settings, general typography options"))
        return tuple(choices)
    return None


def _options(app, phrase):
    words = set(phrase.split())
    if app == "audacity" and words.intersection(
            {"start", "record", "stop", "play", "pause", "capture", "mute", "unmute", "export", "import",
             "arm", "apply", "monitor", "listen", "delete", "save"}):
        return ()
    if app in ("pcbnew", "eeschema"):
        other = {"pcb", "board"} if app == "eeschema" else {"schematic", "schematics"}
        if words.intersection(other | {"apply", "confirm", "ok"}):
            return ()
    if app in ("chrome", "msedge"):
        views = dict(_BROWSER)
        if live_usage(phrase):
            return (("tasks", views["tasks"][0]),)
        if app == "chrome":
            permissions = permission_choices(phrase)
            if permissions is not None:
                return permissions
        del views["tasks"]
        if app == "msedge":
            del views["search"]
            desc, terms = views.pop("performance")
            old, extra = views["system"]
            views["system"] = old + " or " + desc, terms + " " + extra
    elif app == "code":
        fields = code_setting_choices(phrase)
        if fields is not None:
            return fields
        views = _CODE
    else:
        views = {k: v for k, v in _OTHER.items() if k in editors.DESTINATIONS[app]}
        if app == "vlc":
            if not words.intersection({"video", "visual"}):
                views.pop("vlcvideo")
            elif not words.intersection({"audio", "equalizer"}):
                views.pop("vlceffects")
    return tuple((key, detail) for key, (detail, cues) in views.items() if words.intersection(cues.split()))


def split_scope(part):
    """Only an explicit, unambiguous program name can scope a description."""
    scope = _PREFIX.fullmatch(part) or _SUFFIX.fullmatch(part)
    return (_SCOPES[scope["app"]], scope["body"]) if scope else (None, part)


def groups(text, *, picked=None):
    """An existing selection can supply scope. Never infer startup or a different app."""
    if picked is not None and picked not in _SCOPES.values():
        return ()
    if type(text) is not str or not text.isascii() or not text.isprintable() or len(text) > 240:
        return ()
    raw = " ".join(text.lower().split())
    parts = re.split(r",? (?:and )?then ", raw)
    if not 1 <= len(parts) <= 4:
        return ()
    result = {}
    current = picked
    inferred = False
    for part in parts:
        part = re.sub(r"[?.!]$", "", part)
        app, part = split_scope(part)
        if app:
            if picked and app != picked:
                return ()
            if app != current and app in result:
                return ()
            current = app
        elif current is None:
            return ()
        elif current == "code" and re.fullmatch(r"(?:please )?(?:open|bring up) file explorer", part):
            return ()  # This may name another application.
        # These commands open a separate dialog. No other step may follow it.
        if result.keys() & editors.DIALOG_APPS:
            return ()
        group = result.setdefault(current, [])
        routes = nav.plan(part, current+".exe")
        # A switch question must retain its exact read intent and must
        # never be reduced to an ordinary page by the descriptive planner.
        if current == "chrome" and nav.chrome_status.request(part):
            return ()
        # A permission report occupies its own Chrome step. Never fold a
        # requested read into an ordinary page visit when another app needs AI.
        if group and group[0].permission_read:
            return ()
        if routes and current == "chrome" and nav.device_report(part, routes):
            if group:
                return ()
            group.extend(Purpose(current, "", ((key, nav.LABELS[key]),), key, permission_read=True)
                         for _, key in routes)
            continue
        if len(routes) == 1:
            key = routes[0][1]
            group.append(Purpose(current, "", ((key, nav.LABELS[key]),), key))
            continue
        match = _GOAL.fullmatch(part)
        if not match:
            return ()
        goal = match["goal"]
        # A trailing unrecognized app name must not be silently rebound
        # to a picked window. Explicitly scoped plans use the usual parser.
        if picked and not app and re.search(r"\b(?:in|on|using|via) ", goal):
            return ()
        if SENSITIVE.search(goal) or nav.PRIVATE_OR_COMPOUND.search(goal) or _BLOCK.search(goal):
            return ()
        if current in editors.DESTINATIONS and re.search(r"\b(?:save|build|launch)\b", goal):
            return ()
        choices = _options(current, goal)
        if not choices:
            return ()
        group.append(Purpose(current, goal, choices))
        inferred = True
    return tuple(tuple(group) for group in result.values()) if inferred else ()


def single(text, image, *, picked=False):
    if not isinstance(image, str) or not image.lower().endswith(".exe"):
        return None
    app = image.lower()[:-4]
    plans = groups(text)
    if not plans and picked:
        plans = groups(text, picked=app)
    if len(plans) == 1 and plans[0][0].app == app:
        return plans[0]


def descriptive_group(text, image, *, picked=False):
    """Only the per-view router's own menus are eligible for choice reuse."""
    if nav.plan(text, image) or nav.navigation_question(text, image):
        return None
    return single(text, image, picked=picked)


def valid_routes(group, routes):
    """A saved or proposed destination must still fit every clause and the full grammar."""
    if not group or type(routes) is not tuple or len(routes) != len(group):
        return False
    app = group[0].app
    decisions = {}
    for purpose, route in zip(group, routes, strict=True):
        if (type(route) is not tuple or len(route) != 2 or route[0] != app or purpose.app != app
                or type(route[1]) is not str or route[1] not in dict(purpose.choices)
                or (purpose.exact and purpose.exact != route[1])):
            return False
        # One description and menu cannot establish two incompatible hints.
        if purpose.phrase and decisions.setdefault(purpose.phrase, route[1]) != route[1]:
            return False
    canonical = " then ".join("Open "+nav.LABELS[key] for _, key in routes)
    return nav.plan(canonical, app+".exe") == routes


def describe(group):
    return " → ".join(nav.LABELS[p.exact] if p.exact else "Local AI · "+p.phrase for p in group)


def _choose(router, questions):
    if len(questions) == 1:
        item, = questions
        prompt = ("Match this request to the most relevant view in "+nav.APP_NAMES[item.app]+". "
                  "The user wants to open the right tool. Use the option ID as target.\nOptions:\n"
                  + "\n".join(key+": "+detail for key, detail in item.choices)
                  + "\nabstain: none of the above or unclear\nRequest: Show me "+item.phrase+".")
        key, _ = router.choose(prompt, [key for key, _ in item.choices]+["abstain"])
        return (key,)
    lines = ["Route the user to the view that lets them see or do what they describe. "
             "Do not answer the question. Select one view ID per step, independently. "
             "Choose abstain for a poor match or an ambiguous goal. Return only JSON."]
    menus = []
    for index, purpose in enumerate(questions, 1):
        lines.append(f"step{index} in {nav.APP_NAMES[purpose.app]}: show me {purpose.phrase}")
        # Give short internal IDs their fixed UI names to distinguish similar
        # views. No accessibility text or window title is included here.
        lines.extend(f"{key} = {nav.LABELS[key]} ({detail})" for key, detail in purpose.choices)
        menus.append(tuple(key for key, _ in purpose.choices))
    return router.choose_views("\n".join(lines), menus)


def minimum_cost(group):
    if group and all(p.exact for p in group):
        return nav.cost(tuple((p.app, p.exact) for p in group))
    total = 0
    for i, purpose in enumerate(group):
        price = purpose.minimum
        if i and purpose.app == group[i-1].app == "code":
            # Lower bound only. Reprice the concrete route after model selection.
            for prior, _ in group[i-1].choices:
                for key, _ in purpose.choices:
                    price = min(price, nav.field_followup(prior, key) or price)
        total += price
    return total


def resolve(session, plans, boundary, stop, verify=None):
    """One inference for the entire turn, followed by the exact route parser and cost checks."""
    limit = session.config["safety"]["max_batch"]
    items = [p for group in plans for p in group]
    questions = tuple(p for p in items if not p.exact)
    minimum = sum(minimum_cost(group) for group in plans)
    if not 1 <= len(questions) <= len(items) <= 4 or minimum > limit:
        raise ProbeError("sequence_limit")
    with DispatchGuard(boundary, stop) as guard:
        guard.check()
        answers = session.model_call(lambda: session._infer(lambda router: _choose(router, questions)),
                                     check=guard.check)
        guard.check()
        if verify:
            verify(stop)
    if type(answers) is not tuple or len(answers) != len(questions):
        return ()
    if any(type(answer) is not str or answer not in dict(p.choices)
           for p, answer in zip(questions, answers, strict=True)):
        return ()
    labels = iter(answers)
    resolved = []
    for group in plans:
        routes = tuple((p.app, p.exact or next(labels)) for p in group)
        # Reuse the fixed grammar for order, uniqueness, app matching and terminal dialogs.
        if not valid_routes(group, routes):
            return ()
        resolved.append((routes, any(not p.exact for p in group)))
    if sum(nav.cost(routes) for routes, _ in resolved) > limit:
        raise ProbeError("sequence_limit")
    return tuple(resolved)
