"""Fixed Windows editor destinations. A guide entry alone never confers authority."""
from dataclasses import dataclass
import re

from .app_guide import CODE_MENUS, PCB_MENUS, SCHEMATIC_MENUS, VLC_EFFECT_PAGES, VLC_TOOLS


@dataclass(frozen=True)
class Destination:
    title: str
    path: str
    aliases: tuple[str, ...]
    preference_path: tuple[str, ...] = ()
    field_category: str = ""

    @property
    def cost(self):
        return self.path.count(" → ") + 1


def menu(entries, title, *aliases):
    route, = [path for label, path, *_ in entries if label == title]
    return Destination(title, route, aliases)


SHARED = {
    "preferences": Destination("Preferences", "Preferences → Preferences", ("settings",)),
    "page": Destination("Page Settings", "File → Page Settings", ("page setup",)),
    "hotkeys": menu(PCB_MENUS, "Hotkey list", "keyboard shortcuts", "hotkeys", "list hotkeys"),
    "kicadpaths": Destination("Library Paths", "Preferences → Configure Paths", ("paths", "configure paths", "path settings")),
    "blocklibs": Destination("Design Block Libraries", "Preferences → Manage Design Block Libraries",
                             ("manage design block libraries", "design block library manager", "manage my design block libraries")),
}


def kicad_pages(parent):
    """Keep repeated leaf names anchored to the requested editor."""
    def page(title, *aliases, common=False, leaf=None):
        branch = (leaf or title,) if common else (parent, leaf or title)
        path = " → ".join((SHARED["preferences"].path, *branch))
        return Destination(title, path, aliases, tuple(label.lower() for label in branch))

    pages = {
        "prefbindings": page("Hotkey settings", "shortcut settings", "keyboard shortcut settings",
                             "hotkey preferences", "key bindings", common=True, leaf="Hotkeys"),
        "prefcommon": page("Common preferences", "common settings", common=True, leaf="Common"),
        "prefdisplay": page("Display options", "display settings", "display preferences"),
        "prefcolors": page("Color settings", "colors", "color preferences", "colour settings", "colours",
                           "color scheme", "color theme", "colour scheme", "colour theme", leaf="Colors"),
        "prefgrids": page("Grid settings", "grid spacing", "grids", "grid preferences", leaf="Grids"),
        "prefediting": page("Editing options", "editing settings", "editing preferences"),
        "preftoolbars": page("Toolbar settings", "toolbar layout", "toolbars", leaf="Toolbars"),
    }
    if parent == "Schematic Editor":
        pages.update({
            "preffields": page("Field name templates", "field templates"),
            "prefsimulation": page("Simulator settings", "simulation settings", "simulator preferences",
                                   leaf="Simulator"),
        })
    return pages


SIDEBAR = {
    "explorer": Destination("Explorer", "Explorer", ("file explorer", "files sidebar", "explorer view")),
    "find": Destination("Search", "Search", ("search panel", "search view", "find in files")),
    "scm": Destination("Source Control", "Source Control", ("git", "git panel", "source control panel")),
    "debug": Destination("Run and Debug", "Run and Debug", ("debug sidebar", "debug view")),
    "addons": Destination("Extensions", "Extensions", ("extensions view", "extensions panel")),
}
PANELS = {"problems", "output"}
OFFICE = {"winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint"}
RIBBON_TABS = {
    "winword": ("Home", "Insert", "Draw", "Design", "Layout", "References", "Mailings", "Review", "View"),
    "excel": ("Home", "Insert", "Draw", "Page Layout", "Formulas", "Data", "Review", "View"),
    "powerpnt": ("Home", "Insert", "Draw", "Design", "Transitions", "Animations", "Slide Show", "Review", "View"),
}
# Only expansion is allowed on a menu. Its default button action may edit
# the document and must never be used as a substitute.
RIBBON_MENUS = {
    "winword": (
        ("Layout", "Page Setup", "Margins", "page margins"),
        ("Layout", "Page Setup", "Orientation", "page orientation"),
        ("Layout", "Page Setup", "Size", "paper size", "page size"),
        ("Layout", "Page Setup", "Columns"),
        ("Insert", "Illustrations", "Shapes"),
        ("Insert", "Header & Footer", "Page Number", "page numbers"),
        ("References", "Table of Contents", "Table of Contents"),
        ("Home", "Paragraph", "Bullets"),
        ("Home", "Paragraph", "Numbering"),
    ),
    "excel": (
        ("Home", "Styles", "Conditional Formatting"),
        ("Home", "Styles", "Format as Table"),
        ("Home", "Styles", "Cell Styles"),
        ("View", "Window", "Freeze Panes", "freeze panes options"),
        ("Insert", "Illustrations", "Shapes"),
    ),
    "powerpnt": (
        ("Home", "Slides", "Layout", "slide layout", "slide layouts"),
        ("Home", "Drawing", "Arrange"),
        ("Design", "Customize", "Slide Size"),
        ("Insert", "Illustrations", "Shapes"),
    ),
}


RIBBON_SUBMENUS = {
    "winword": ("menupagenumber", ("Top of Page", "Bottom of Page", "Page Margins", "Current Position")),
    "excel": ("menuconditionalformatting", ("Highlight Cells Rules", "Data Bars", "Color Scales", "Icon Sets")),
    "powerpnt": ("menuarrange", ("Align", "Rotate")),
}


def ribbon_destinations(app):
    items = {}
    for tab in RIBBON_TABS[app]:
        name = tab.lower()
        items["tab"+name.replace(" ", "")] = Destination(tab+" tab", tab, (name, name+" ribbon"))
    for tab, group, menu_label, *aliases in RIBBON_MENUS[app]:
        name = menu_label.lower()
        items["menu"+name.replace(" ", "")] = Destination(
            menu_label, " → ".join((tab, group, menu_label)), (name+" menu", *aliases))
    parent, labels = RIBBON_SUBMENUS[app]
    for label in labels:
        # Disambiguate Word's Page Margins gallery from Layout → Margins.
        title = "Page Number " + label if app == "winword" else label
        items["menu"+label.lower().replace(" ", "")] = Destination(
            title, items[parent].path+" → "+label, (title.lower()+" menu",))
    return items


def player_tool(title):
    _, path, aliases = next(item for item in VLC_TOOLS if item[0] == title)
    return Destination(title, path, tuple(aliases.split("|")))


def audio_page(title, page, *aliases):
    # Public command names never become command-line arguments or raw UI selectors.
    return Destination(title, "Edit → Preferences → " + page, aliases, (page.lower().replace(" / ", " "),))


AUDACITY = {
    "audprefs": Destination("Preferences", "Edit → Preferences", ("settings", "preferences dialog")),
    "auddevice": audio_page("Audio settings", "Audio Settings", "audio preferences", "audio devices",
                            "audio device settings", "buffer size", "sample rate", "audio latency"),
    "audtiming": audio_page("Audio timing", "Audio Settings", "buffer length", "audio buffer length",
                            "sample rate and buffer length"),
    "audplay": audio_page("Playback settings", "Playback", "playback preferences"),
    "audrecord": audio_page("Recording settings", "Recording", "recording preferences"),
    "audmidi": audio_page("MIDI devices", "MIDI Devices", "midi settings", "midi preferences"),
    "audquality": audio_page("Quality settings", "Quality", "quality preferences"),
    "audinterface": audio_page("Interface settings", "Interface", "interface preferences", "theme settings"),
    "audtracks": audio_page("Track settings", "Tracks", "tracks preferences"),
    "audfiles": audio_page("Import export settings", "Import / Export", "export settings", "import settings"),
    "audfolders": audio_page("Directory settings", "Directories", "directories preferences"),
    "audeffects": audio_page("Effect settings", "Effects", "effects preferences", "effects settings"),
    "audkeys": audio_page("Keyboard shortcuts", "Shortcuts", "shortcut settings", "shortcuts", "hotkeys"),
    "audmodules": audio_page("Module settings", "Modules", "modules preferences"),
    "audapp": audio_page("Application settings", "Application", "application preferences"),
}
AUDACITY_CAPTIONS = frozenset("Preferences: " + page.path.rsplit(" → ", 1)[1]
                              for page in AUDACITY.values() if page.preference_path)


def code_field(category, title, *aliases):
    # Reserve one move to reveal a partially clipped field.
    path = code_category(("Text Editor", category)).path
    return Destination(title, path + " → " + title, aliases, field_category=category)


def code_category(path, *aliases):
    root = menu(CODE_MENUS, "Settings").path
    return Destination(path[-1] + " Settings", " → ".join((root, *path)), aliases)


CODE_FIELDS = {
    "codefontsize": code_field("Font", "Editor Font Size", "font size"),
    "codefamily": code_field("Font", "Editor Font Family", "font family"),
    "codefmtsave": code_field("Formatting", "Format On Save"),
    "codefmtpaste": code_field("Formatting", "Format On Paste"),
    "codefmttype": code_field("Formatting", "Format On Type"),
    "codefmtmode": code_field("Formatting", "Format On Save Mode"),
    "codeautosave": code_field("Files", "Auto Save", "auto save settings"),
    "codedelay": code_field("Files", "Auto Save Delay"),
}


DESTINATIONS = {
    **{app: ribbon_destinations(app) for app in OFFICE},
    "audacity": AUDACITY,
    "vlc": {
        **{key: player_tool(item[0]) for key, item in VLC_EFFECT_PAGES.items()},
        "vlcprefs": player_tool("Preferences"),
        "vlceffects": player_tool("Effects and Filters"),
        "vlcvideo": player_tool("Video Effects"),
        "vlcsync": player_tool("Track Synchronization"),
        "vlcinfo": player_tool("Media Information"),
        "vlccodec": player_tool("Codec Information"),
        "vlctoolbars": player_tool("Customize Interface"),
    },
    "code": {
        **SIDEBAR,
        "palette": menu(CODE_MENUS, "Command palette", "commands"),
        "quick": menu(CODE_MENUS, "Quick open", "go to file", "find file", "file picker"),
        "codetext": code_category(("Text Editor",), "editor settings", "indentation settings"),
        **CODE_FIELDS,
        "codefont": code_category(("Text Editor", "Font"), "editor font settings"),
        "codeformat": code_category(("Text Editor", "Formatting"), "formatting preferences"),
        "codeminimap": code_category(("Text Editor", "Minimap"), "minimap preferences"),
        "codecursor": code_category(("Text Editor", "Cursor"), "editor cursor settings"),
        "codefiles": code_category(("Text Editor", "Files"), "file settings"),
        "codebench": code_category(("Workbench",), "workbench preferences"),
        "codewindow": code_category(("Window",), "window preferences"),
        "codeprefs": menu(CODE_MENUS, "Settings", "user settings", "preferences"),
        "bindings": menu(CODE_MENUS, "Keyboard Shortcuts", "keybindings", "key bindings", "hotkeys"),
        "problems": Destination("Problems", "View → Problems", ("problems panel", "error list")),
        "output": Destination("Output", "View → Output", ("output panel",)),
    },
    "pcbnew": {
        **SHARED,
        **kicad_pages("PCB Editor"),
        "board": Destination("Board Setup", "File → Board Setup", ("board settings",)),
        "stats": menu(PCB_MENUS, "Board statistics", "board stats", "show board statistics"),
        "footprints": Destination("Footprint Libraries", "Preferences → Manage Footprint Libraries",
                                  ("manage footprint libraries", "footprint library manager", "manage my footprint libraries")),
        "footbrowser": menu(PCB_MENUS, "Footprint Library Browser", "footprint browser"),
        "routersettings": menu(PCB_MENUS, "Interactive Router Settings", "router settings", "routing settings"),
        "zones": menu(PCB_MENUS, "Zone Manager", "zones"),
        "ruleeditor": Destination("Design Rule Editor", "Tools → DRC Rule Editor", ("drc rule editor", "rule editor")),
        "drc": menu(PCB_MENUS, "Design Rules Checker", "drc", "design rule checker"),
        "viewer": menu(PCB_MENUS, "3D Viewer", "three d viewer", "3d view", "board viewer"),
    },
    "eeschema": {
        **SHARED,
        **kicad_pages("Schematic Editor"),
        "schematicsetup": Destination("Schematic Setup", "File → Schematic Setup", ("schematic settings",)),
        "symbollibs": menu(SCHEMATIC_MENUS, "Symbol libraries", "manage symbol libraries", "symbol library manager"),
        "symbolbrowser": menu(SCHEMATIC_MENUS, "Symbol Library Browser", "symbol browser"),
        "erc": menu(SCHEMATIC_MENUS, "Electrical Rules Checker", "erc", "electrical rule checker"),
        "bus": menu(SCHEMATIC_MENUS, "Bus syntax help", "bus syntax", "show bus syntax help"),
        "fields": menu(SCHEMATIC_MENUS, "Symbol fields", "symbol fields table", "bulk edit symbol fields"),
        "simulator": menu(SCHEMATIC_MENUS, "Simulator", "spice simulator"),
    },
}
IMAGES = {app + ".exe": app for app in DESTINATIONS}
DIALOG_APPS = frozenset(("vlc", "audacity", "pcbnew", "eeschema"))
NAMES = {"code": "VS Code", "pcbnew": "KiCad PCB Editor", "eeschema": "KiCad Schematic Editor",
         "vlc": "VLC", "audacity": "Audacity", **OFFICE}
APP = (r"(?:visual studio code|vs code|vscode|audacity|vlc(?: media player)?|(?:kicad )?(?:schematic|pcb) editor|"
       r"kicad|(?:microsoft )?(?:word|excel|power ?point))")
COMMAND = re.compile(
    rf"(?:please )?(?:open|show|go to|take me to|bring up|where(?: is| are|'s)|where can i find) "
    rf"(?:(?:the|my) )?(?:(?P<prefix>{APP})(?:'s)? )?(?P<topic>[a-z3 ]+?)"
    rf"(?: (?:in|on|for) (?P<suffix>{APP}))?[?.!]?"
)
SCOPES = {"code": {"vs code", "visual studio code", "vscode"},
          "audacity": {"audacity"},
          "vlc": {"vlc", "vlc media player"},
          "pcbnew": {"kicad", "kicad pcb editor", "pcb editor"},
          "eeschema": {"kicad", "kicad schematic editor", "schematic editor"},
          **{app: {name.lower(), "microsoft "+name.lower()} for app, name in OFFICE.items()}}
SCOPES["powerpnt"].update(("power point", "microsoft power point"))


def office_resource():
    """Embed only known routes into the native helper. No run-time paths or labels as arguments."""
    lines = []
    for app in OFFICE:
        for key, item in DESTINATIONS[app].items():
            fields = [app, key, *item.path.split(" → ")]
            if len(fields) not in (3, 5, 6) or any(not re.fullmatch("[A-Za-z &]+", f) for f in fields):
                raise ValueError("Invalid ribbon route")
            lines.append("|".join(fields))
    return "\n".join(lines).encode("ascii")


def ambiguous_explorer(text):
    """In VS Code an unqualified File Explorer step can name two different apps."""
    if type(text) is not str or not text.isprintable() or len(text) > 240:
        return False
    return bool(re.search(r"\b(?:then|and) (?:please )?(?:open|bring up) (?:the )?file explorer"
                          r"(?:[.?!]?$|,? (?:then|and) )", " ".join(text.lower().split())))


def plan(text, app):
    if type(text) is not str or not text.isprintable() or len(text) > 240 or app not in DESTINATIONS:
        return ()
    if app == "audacity" and re.fullmatch(
            r"(?:what is|read|check) (?:my |the )?(?:audio timing|(?:audio )?buffer length|"
            r"sample rate and buffer length)(?: in audacity)?[?.!]?", " ".join(text.lower().split())):
        return ((app, "audtiming"),)
    parts = re.split(r",? (?:and )?then ", " ".join(text.lower().replace("’", "'").split()))
    if len(parts) > 4 or (app == "code" and ambiguous_explorer(text)):
        return ()
    routes = []
    for part in parts:
        match = COMMAND.fullmatch(part)
        if not match and routes:
            match = COMMAND.fullmatch("open " + part)
        if not match or match["prefix"] and match["suffix"]:
            return ()
        scope = match["prefix"] or match["suffix"]
        if scope and scope not in SCOPES[app]:
            return ()
        keys = [key for key, entry in DESTINATIONS[app].items()
                if match["topic"] in (entry.title.lower(), *entry.aliases)]
        if len(keys) != 1 or (app, keys[0]) in routes:
            return ()
        if routes:
            prior = routes[-1][1]
            if app == "code":
                if prior not in SIDEBAR and prior not in PANELS and not (prior in CODE_FIELDS and keys[0] in CODE_FIELDS):
                    return ()
            elif app not in OFFICE or not prior.startswith("tab"):
                return ()  # A popup or a dialog must end the request.
        routes.append((app, keys[0]))
    return tuple(routes)


QUESTION = re.compile(rf"where (?:can|do|would|should) i (?P<goal>[a-z]+(?: [a-z]+){{1,16}}) in (?P<app>{APP})\??")


def question(text, app):
    # Descriptions for these apps must pass the cue-filtered goal_views parser.
    if app in DIALOG_APPS or type(text) is not str or not text.isprintable() or len(text) > 130:
        return None
    match = QUESTION.fullmatch(" ".join(text.lower().split()))
    if not match or match["app"] not in SCOPES[app]:
        return None
    if re.search(r"\b(run|write|execute|save|publish|push|commit|terminal|build|launch|debug|close|shell|send)\b",
                 match["goal"]):
        return None
    return app, match["goal"]


def select(router, app, goal):
    menu = DESTINATIONS[app]
    if app == "code":
        # Only exact commands or cue-filtered choices may target individual fields.
        menu = {key: item for key, item in menu.items() if key not in CODE_FIELDS}
    options = "\n".join(f"{key}: {item.title} ({', '.join(item.aliases)})" for key, item in menu.items())
    prompt = ("Select the single matching view in " + NAMES[app] + ". Only opening a view is possible. "
              "For ambiguity, unrelated requests, changes or running commands choose abstain.\n" +
              options + "\nabstain: no clear match\nWhere can I " + goal + "?")
    key, _ = router.choose(prompt, [*menu, "abstain"])
    return (app, key) if key in menu else None
