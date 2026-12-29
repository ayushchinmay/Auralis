"""Offline defaults and menu lookup hints. This module has no dispatch capability."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Profile:
    title: str
    binaries: tuple[str, ...]
    keywords: str
    commands: tuple[tuple[str, str, str], ...]
    context: str = ""
    website: str = ""


OFFICE_HOME = (
    ("Copy", "Home → Clipboard → Copy", "copy button"),
    ("Cut", "Home → Clipboard → Cut", "cut button"),
    ("Paste", "Home → Clipboard → Paste", "paste button"),
    ("Format Painter", "Home → Clipboard → Format Painter", "copy formatting|format painter button"),
)


# English menus read from a blank standalone PCB Editor 10.0.3 window.
# Keep the familiar command name separate from the provider's exact label.
PCB_MENUS = (
    ("Hotkey list", "Help → List Hotkeys", "Ctrl+F1", "keyboard shortcuts|hotkeys|list hotkeys|see all shortcuts"),
    ("Search panel", "View → Panels → Search", "Ctrl+G", "search|search the board"),
    ("Properties panel", "View → Panels → Properties", "", "properties|see object properties"),
    ("Appearance panel", "View → Panels → Appearance", "", "appearance|change layer visibility"),
    ("Net Inspector", "View → Panels → Net Inspector", "", "net inspector panel|inspect nets"),
    ("Design Blocks", "View → Panels → Design Blocks", "", "design blocks panel|browse design blocks"),
    ("3D Viewer", "View → 3D Viewer", "Alt+3", "3d view|board viewer|view my board in 3d|see the board in 3d"),
    ("Footprint Library Browser", "View → Footprint Library Browser", "", "footprint browser|browse footprints"),
    ("Zoom to Fit", "View → Zoom to Fit", "Home", "fit board|fit the board on screen"),
    ("Flip Board View", "View → Flip Board View", "", "flip view|flip the board view"),
    ("Design Rules Checker", "Inspect → Design Rules Checker", "", "drc|design rule check|design rules check|check design rules|run drc|run the drc"),
    ("Board statistics", "Inspect → Show Board Statistics", "", "show board statistics|board stats|see board statistics"),
    ("Measure Tool", "Inspect → Measure Tool", "Ctrl+Shift+M", "measure|ruler|measure distances|measure a distance"),
    ("Clearance Resolution", "Inspect → Clearance Resolution", "", "clearance|check clearance"),
    ("Route Single Track", "Route → Route Single Track", "X", "route track|single track|route a single track|route a trace"),
    ("Route Differential Pair", "Route → Route Differential Pair", "6", "differential pair|diff pair|differential pair router|diff pair router|route a differential pair|route a diff pair"),
    ("Interactive Router Settings", "Route → Interactive Router Settings", "Ctrl+<", "router settings|change router settings"),
    ("Calculator Tools", "Tools → Calculator Tools", "", "calculator|open the calculator"),
    ("DRC Rule Editor", "Tools → DRC Rule Editor", "", "rule editor|edit drc rules"),
    ("Footprint Editor", "Tools → Footprint Editor", "", "edit footprints|edit a footprint"),
    ("Zone Manager", "Tools → Zone Manager", "", "zones|manage zones"),
    ("Configure Paths", "Preferences → Configure Paths", "", "paths|configure library paths"),
    ("Manage Footprint Libraries", "Preferences → Manage Footprint Libraries", "", "footprint libraries|manage my footprint libraries"),
    ("Manage Design Block Libraries", "Preferences → Manage Design Block Libraries", "", "design block libraries|manage my design block libraries"),
)
PCB_PATHS = {title: path for title, path, _, _ in PCB_MENUS}

# Standalone Schematic Editor 10.0.3, blank profile, English menus.
SCHEMATIC_MENUS = (
    ("Hierarchy Navigator", "View → Panels → Hierarchy Navigator", "Ctrl+H", "hierarchy|sheet tree|sheet navigator"),
    ("Net Navigator", "View → Panels → Net Navigator", "", "net navigation|browse nets"),
    ("Symbol Library Browser", "View → Symbol Library Browser", "", "symbol browser|browse symbols"),
    ("Hidden pins", "View → Show Hidden Pins", "", "show hidden pins|see hidden pins"),
    ("Hidden fields", "View → Show Hidden Fields", "", "show hidden fields|see hidden fields"),
    ("Operating point voltages", "View → Show OP Voltages", "", "show op voltages|op voltages"),
    ("Operating point currents", "View → Show OP Currents", "", "show op currents|op currents"),
    ("Symbol placement", "Place → Place Symbols", "A", "place symbols|add a symbol|insert a component"),
    ("Power symbols", "Place → Place Power Symbols", "P", "place power symbols|add a power symbol"),
    ("Wire tool", "Place → Draw Wires", "W", "wire|draw wires|draw a wire|wire tool shortcut"),
    ("Bus tool", "Place → Draw Buses", "B", "draw buses|draw a bus"),
    ("Bus entries", "Place → Place Wire to Bus Entries", "Z", "wire to bus entries|place wire to bus entries"),
    ("No connect flags", "Place → Place No Connect Flags", "Q", "no connect|place no connect flags"),
    ("Junctions", "Place → Place Junctions", "J", "place junctions|add a junction"),
    ("Net labels", "Place → Place Net Labels", "L", "place net labels|local labels|add a net label"),
    ("Global labels", "Place → Place Global Labels", "Ctrl+L", "place global labels|add a global label"),
    ("Directive labels", "Place → Place Directive Labels", "", "place directive labels|add a directive label"),
    ("Hierarchical labels", "Place → Place Hierarchical Labels", "H", "place hierarchical labels|sheet labels"),
    ("Hierarchical sheets", "Place → Draw Hierarchical Sheets", "S", "draw hierarchical sheets|add a sheet"),
    ("Sheet pins", "Place → Place Pins from Sheet", "", "place pins from sheet|import sheet pins"),
    ("Text tool", "Place → Draw Text", "T", "draw text|add text"),
    ("Bus syntax help", "Inspect → Show Bus Syntax Help", "", "show bus syntax help|bus syntax"),
    ("Electrical Rules Checker", "Inspect → Electrical Rules Checker", "", "erc|electrical rules check|run erc"),
    ("Simulator", "Inspect → Simulator", "", "spice simulator|simulation|simulate my circuit"),
    ("Symbol comparison", "Inspect → Compare Symbol with Library", "", "compare symbol with library"),
    ("Symbol Editor", "Tools → Symbol Editor", "", "edit a symbol|edit symbols"),
    ("Symbol fields", "Tools → Bulk Edit Symbol Fields", "", "bulk edit symbol fields|edit symbol fields"),
    ("Schematic annotation", "Tools → Annotate Schematic", "", "annotate schematic|annotate my schematic"),
    ("Footprint assignment", "Tools → Assign Footprints", "", "assign footprints|assign a footprint"),
    ("Bill of materials", "Tools → Generate Bill of Materials", "", "bom|generate bom|generate bill of materials"),
    ("PCB Editor switch", "Tools → Switch to PCB Editor", "", "switch to pcb editor|open pcb editor"),
    ("Symbol libraries", "Preferences → Manage Symbol Libraries", "", "manage symbol libraries|library manager"),
)
EDITOR_PATHS = {
    "KiCad PCB Editor": PCB_PATHS,
    "KiCad Schematic Editor": {title: path for title, path, _, _ in SCHEMATIC_MENUS},
}

# Image-Line's Windows defaults. FL Studio can use custom-drawn menus,
# so an offline path alone never establishes a live match.
FL_MENUS = (
    ("Mixer", "View → Mixer", "F9", "audio mixer"),
    ("Piano roll", "View → Piano roll", "F7", ""),
    ("Playlist", "View → Playlist", "F5", ""),
    ("Channel rack", "View → Channel rack", "F6", "channels"),
    ("Browser", "View → Browser", "Alt+F8", "sample browser|file browser"),
    ("Plugin picker", "View → Plugin picker", "F8", "plugin chooser"),
    ("Tempo tapper", "View → Tempo tapper", "", "tap tempo|tempo tap"),
    ("Plugin performance monitor", "View → Plugin performance monitor", "", "performance monitor|plugin cpu usage"),
    ("MIDI settings", "Options → MIDI settings", "F10", "midi setup"),
    ("Audio settings", "Options → Audio settings", "", "audio setup|audio device settings|buffer settings"),
    ("File settings", "Options → File settings", "", "sample folders|browser search folders"),
    ("Plugin manager", "Options → Manage plugins", "", "manage plugins|plugin scan"),
    ("Metronome", "Options → Metronome", "Ctrl+M", "metronome switch"),
    ("Recording precount", "Options → Recording precount", "Ctrl+P", "count in|precount"),
    ("Wave export", "File → Export → Wave file", "Ctrl+R", "wav export|export wav|export wave|wave file"),
    ("MP3 export", "File → Export → mp3 file", "Ctrl+Shift+R", "export mp3|mp3 file"),
    ("MIDI export", "File → Export → MIDI file", "Ctrl+Shift+M", "export midi|midi file"),
)
VLC_EFFECT_PAGES = {
    "vlcequalizer": ("Equalizer", "Audio Effects", "Equalizer", "audio equalizer|graphic equalizer"),
    "vlccompressor": ("Compressor", "Audio Effects", "Compressor", "audio compressor"),
    "vlcspatializer": ("Spatializer", "Audio Effects", "Spatializer", "audio spatializer"),
    "vlcwidener": ("Stereo Widener", "Audio Effects", "Stereo Widener", "audio stereo widener"),
    "vlcaudioadvanced": ("Advanced Audio Effects", "Audio Effects", "Advanced", "advanced audio|advanced audio settings"),
    "vlcessential": ("Essential Video Effects", "Video Effects", "Essential", "video essential|basic video effects"),
    "vlccrop": ("Video Crop", "Video Effects", "Crop", "crop|crop settings|video cropping"),
    "vlccolors": ("Video Colors", "Video Effects", "Colors", "color adjustment|video colours|video color settings"),
    "vlcgeometry": ("Video Geometry", "Video Effects", "Geometry", "geometry|video rotation|rotation settings"),
    "vlcoverlay": ("Video Overlay", "Video Effects", "Overlay", "overlay|video overlay settings"),
    "vlcvideoadvanced": ("Advanced Video Effects", "Video Effects", "Advanced", "advanced video|advanced video settings"),
}
VLC_TOOLS = (
    ("Preferences", "Tools → Preferences", "settings|player settings"),
    ("Effects and Filters", "Tools → Effects and Filters", "effects|filters|audio effects|adjustments and effects"),
    ("Video Effects", "Tools → Effects and Filters → Video Effects", "video filters"),
    ("Track Synchronization", "Tools → Track Synchronization",
     "track sync|synchronization|audio sync|subtitle sync|audio delay|subtitle delay|subtitle timing"),
    ("Media Information", "Tools → Media Information", "media info|current media information"),
    ("Codec Information", "Tools → Codec Information", "codec info|codecs|codec details"),
    ("Customize Interface", "Tools → Customize Interface", "toolbars editor|toolbar editor|toolbar layout"),
    *((title, f"Tools → Effects and Filters → {group} → {tab}", aliases)
      for title, group, tab, aliases in VLC_EFFECT_PAGES.values()),
)
# English Windows menu registrations in VS Code 1.143.1. The menu bar can
# be hidden or rendered by Electron without exposing a native menu tree.
CODE_MENUS = (
    ("Command palette", "View → Command Palette", "Ctrl+Shift+P", "commands"),
    ("Quick open", "Go → Go to File", "Ctrl+P", "go to file|find file"),
    ("Settings", "File → Preferences → Settings", "Ctrl+,", "user settings"),
    ("Keyboard Shortcuts", "File → Preferences → Keyboard Shortcuts", "Ctrl+K Ctrl+S", "keybindings"),
    ("Word Wrap", "View → Word Wrap", "Alt+Z", "wrap lines"),
    ("Minimap", "View → Appearance → Minimap", "", "mini map"),
    ("Breadcrumbs", "View → Appearance → Breadcrumbs", "", ""),
    ("Sticky Scroll", "View → Appearance → Sticky Scroll", "", ""),
    ("Status Bar", "View → Appearance → Status Bar", "", ""),
    ("Primary Side Bar", "View → Appearance → Primary Side Bar", "Ctrl+B", "sidebar"),
    ("Secondary Side Bar", "View → Appearance → Secondary Side Bar", "Ctrl+Alt+B", ""),
    ("Panel", "View → Appearance → Panel", "Ctrl+J", "bottom panel"),
    ("Zen Mode", "View → Appearance → Zen Mode", "Ctrl+K Z", "distraction free mode"),
    ("Full Screen", "View → Appearance → Full Screen", "F11", "fullscreen"),
    ("Render Whitespace", "View → Appearance → Render Whitespace", "", "whitespace"),
    ("Zoom In", "View → Appearance → Zoom In", "Ctrl+=", ""),
    ("Zoom Out", "View → Appearance → Zoom Out", "Ctrl+-", ""),
    ("Reset Zoom", "View → Appearance → Reset Zoom", "Ctrl+NumPad0", ""),
    ("New Terminal", "Terminal → New Terminal", "Ctrl+Shift+`", "create terminal"),
    ("Split Terminal", "Terminal → Split Terminal", "Ctrl+Shift+5", ""),
)
MENU_PATHS = {**EDITOR_PATHS, "FL Studio": {title: path for title, path, _, _ in FL_MENUS},
              "Visual Studio Code": {title: path for title, path, _, _ in CODE_MENUS}}


# See docs/app-guide.md for the sources and scope of each default.
BROWSER_NAVIGATION = (
    ("Address bar", "Alt+D", "location bar|url bar|omnibox"),
    ("Reload", "Ctrl+R", "refresh|refresh button|reload button|refresh page|reload page"),
    ("Back", "Alt+Left", "back button|go back"),
    ("Forward", "Alt+Right", "forward button|go forward"),
)

# English Windows defaults. Only the menu button itself is checked live.
WINDOWS_BROWSER_PATHS = {
    "Google Chrome": (
        ("Browser task manager", "More tools → Task manager", "Shift+Esc", "task manager"),
        ("Manage extensions", "Extensions → Manage extensions", "", "extensions|extension manager"),
        ("Find on page", "Find and edit → Find", "Ctrl+F", "find in page|find bar"),
        ("Browser settings", "Settings", "", "settings"),
        ("Print page", "Print", "Ctrl+P", "print dialog"),
    ),
    "Microsoft Edge": (
        ("Browser task manager", "More tools → Browser task manager", "", "task manager"),
        ("Manage extensions", "Extensions → Manage extensions", "", "extensions|extension manager"),
        ("Find on page", "Find on page", "Ctrl+F", "find in page|find bar"),
        ("Browser settings", "Settings", "", "settings"),
        ("Print page", "Print", "Ctrl+P", "print dialog"),
        ("Favorites", "Favorites", "Ctrl+Shift+O", "favourites"),
    ),
}


def _browser_commands(title):
    for command, path, keys, aliases in WINDOWS_BROWSER_PATHS[title]:
        yield command, "Menu → " + path + ("  ·  " + keys if keys else ""), aliases


PROFILES = (
    Profile("Google Chrome", ("chrome.exe",), "chrome browser", (
        *_browser_commands("Google Chrome"),
        ("Downloads", "Ctrl+J", ""),
        ("History", "Ctrl+H", "browsing history"),
        ("Bookmark manager", "Ctrl+Shift+O", "bookmarks"),
        ("Bookmarks bar", "Ctrl+Shift+B", ""),
        *BROWSER_NAVIGATION,
    )),
    Profile("Chromium", ("chromium",), "linux browser", (
        ("Downloads", "Ctrl+J", ""),
        ("History", "Ctrl+H", "browsing history"),
        *BROWSER_NAVIGATION,
    ), "Linux default. Check custom bindings."),
    Profile("Microsoft Word", ("winword.exe",), "office word", (
        ("Ribbon search", "Alt+Q", "search|tell me|find command"),
        ("Home tab", "Alt+H", "home"),
        *OFFICE_HOME,
    )),
    Profile("Microsoft Excel", ("excel.exe",), "office excel", (
        ("Ribbon search", "Alt+Q", "search|tell me|find command"),
        ("Home tab", "Alt+H", "home"),
        *OFFICE_HOME,
    )),
    Profile("Microsoft PowerPoint", ("powerpnt.exe",), "office powerpoint", (
        ("Ribbon search", "Alt+Q", "search|tell me|find command"),
        ("Home tab", "Alt+H", "home"),
        *OFFICE_HOME,
    )),
    Profile("Microsoft Outlook", ("outlook.exe",), "office outlook classic", (
        ("Search mail", "Ctrl+E", "search|find mail"),
        ("Calendar", "Ctrl+2", ""),
    ), "Classic Outlook for Windows"),
    Profile("Microsoft OneNote", ("onenote.exe",), "office onenote", (
        ("Search all notebooks", "Ctrl+E", "search"),
        ("Find on page", "Ctrl+F", "find"),
    )),
    Profile("Microsoft Teams", ("ms-teams.exe", "teams.exe"), "office teams", (
        ("Search", "Ctrl+E", ""),
    ), "Desktop app, personal account"),
    Profile("Paint", ("mspaint.exe",), "ms paint microsoft paint", (
        ("Gridlines", "Ctrl+G", "grid|show gridlines"),
        ("Resize and skew", "Ctrl+W", "resize|resize image"),
    ), "Classic Paint. Check the current version."),
    Profile("File Explorer", ("explorer.exe",), "windows explorer", (
        ("Address bar", "Alt+D", "location bar"),
        ("Preview pane", "Alt+P", "preview"),
        ("Search", "Ctrl+E", "search box"),
        ("Parent folder", "Alt+Up", "up one level"),
    ), "In a File Explorer window"),
    Profile("Adobe Photoshop", ("photoshop.exe",), "photoshop ps", (
        ("Layers panel", "F7", "layers"),
        ("Color panel", "F6", "color"),
        ("Info panel", "F8", "info"),
    )),
    Profile("Adobe Illustrator", ("illustrator.exe",), "illustrator", (
        ("Layers panel", "F7", "layers"),
        ("Color settings", "Ctrl+Shift+K", ""),
    )),
    Profile("Adobe Premiere Pro", ("adobe premiere pro.exe",), "premiere premiere pro", (
        ("Effect controls", "Shift+5", "effects|effect controls panel"),
        ("Audio clip mixer", "Shift+6", "mixer|audio mixer"),
        ("Keyboard shortcuts", "Ctrl+Alt+K", "hotkeys"),
    )),
    Profile("Adobe After Effects", ("afterfx.exe",), "after effects", (
        ("Project panel", "Ctrl+0", "project"),
        ("Effects and presets", "Ctrl+5", "effects|presets"),
        ("Effect controls", "F3", ""),
    ), "Effect controls requires a selected layer."),
    Profile("Adobe Acrobat", ("acrobat.exe", "acrord32.exe"), "reader acrobat pdf", (
        ("Find in PDF", "Ctrl+F", "find|search"),
    )),
    Profile("FL Studio", ("fl64.exe", "fl.exe"), "fruity loops fl studio",
            tuple((title, key or path, aliases) for title, path, key, aliases in FL_MENUS),
            "Windows defaults. Check your version and bindings."),
    Profile("Windows Settings", ("systemsettings.exe",), "windows settings", (
        ("Open Settings", "Win+I", "settings"),
        ("Search settings", "Ctrl+E", "search|find a setting"),
    ), "Focus Settings before using search."),
    Profile("Autodesk Fusion", ("fusion360.exe",), "fusion 360 fusion360", (
        ("Model toolbox", "S", "toolbox|command search"),
        ("Browser", "Ctrl+Alt+B", "model browser"),
        ("Cycle documents", "Ctrl+Tab", "next document"),
    ), "Model workspace"),
    Profile("KiCad PCB Editor", ("pcbnew.exe",), "kicad pcb editor",
            tuple((title, key or path, aliases) for title, path, key, aliases in PCB_MENUS),
            "PCB Editor 10.0.3. Other editors can differ."),
    Profile("KiCad Schematic Editor", ("eeschema.exe",), "kicad schematic eeschema circuit",
            tuple((title, key or path, aliases) for title, path, key, aliases in SCHEMATIC_MENUS),
            "Schematic Editor 10.0.3. Other editors can differ."),
    Profile("LTspice", ("ltspice.exe", "ltspicexvii.exe", "xviix64.exe"), "lt spice", (
        ("SPICE log", "Ctrl+L", "error log|log"),
        ("Zoom area", "Z", "zoom"),
    ), "LTspice 26 schematic editor"),
    Profile("Visual Studio Code", ("code.exe", "code - insiders.exe"), "vs code vscode", (
        *((title, key or path, aliases) for title, path, key, aliases in CODE_MENUS),
        ("Recent editors", "Ctrl+Tab", "cycle editors"),
    ), "Windows defaults. Menu visibility and keybindings can vary."),
    Profile("PowerToys", ("powertoys.exe", "powertoys.settings.exe", "powertoys.powerlauncher.exe"), "power toys microsoft powertoys", (
        ("PowerToys Run", "Alt+Space", "run|launcher"),
        ("Command palette", "Win+Alt+Space", "commands"),
    ), "The utility must be enabled and running."),
    Profile("Steam", ("steam.exe", "steamwebhelper.exe"), "steam valve", (
        ("In-game overlay", "Shift+Tab", "overlay|steam overlay"),
        ("Overlay settings", "Steam → Settings → In Game", "in game settings"),
    ), "The overlay shortcut requires a supported game."),
    Profile("Microsoft Edge", ("msedge.exe",), "edge browser", (
        *_browser_commands("Microsoft Edge"),
        ("History", "Ctrl+H", "browsing history"),
        ("Downloads", "Ctrl+J", ""),
        *BROWSER_NAVIGATION,
    )),
    Profile("Mozilla Firefox", ("firefox.exe",), "firefox browser", (
        ("Address bar", "Alt+D", ""),
        ("Bookmark page", "Ctrl+D", ""),
    )),
    Profile("Brave", ("brave.exe",), "brave browser", (
        ("Keyboard shortcuts", "Settings → System → Shortcuts", "hotkeys"),
        ("Previous tab", "Ctrl+Shift+Tab", ""),
    )),
    Profile("Opera", ("opera.exe",), "opera browser", (
        ("Downloads", "Ctrl+J", ""),
    )),
    Profile("Windows Terminal", ("windowsterminal.exe",), "terminal", (
        ("Command palette", "Ctrl+Shift+P", "commands"),
    )),
    Profile("Notepad", ("notepad.exe",), "windows notepad", (
        ("Page setup", "File → Page Setup", "headers|footers"),
    ), "Classic Notepad menus"),
    Profile("Snipping Tool", ("snippingtool.exe",), "snip screenshot", (
        ("Screenshot tool", "Win+Shift+S", "snip"),
        ("Recording tool", "Win+Shift+R", "screen recording"),
    )),
    Profile("Task Manager", ("taskmgr.exe",), "windows processes", (
        ("Open Task Manager", "Ctrl+Shift+Esc", "processes"),
    )),
    Profile("Windows Calculator", ("calculatorapp.exe",), "windows calculator", (
        ("Scientific mode", "Menu → Scientific", "scientific"),
        ("Programmer mode", "Menu → Programmer", "programmer"),
    )),
    Profile("Microsoft Photos", ("photos.exe",), "windows photos", (
        ("Next picture", "Right arrow", ""),
        ("Previous picture", "Left arrow", ""),
        ("Thumbnails", "Filmstrip", ""),
    ), "Photo viewing mode"),
    Profile("OneDrive", ("onedrive.exe",), "cloud microsoft", (
        ("Sync folders", "Settings → Account → Choose folders", "choose folders"),
    ), "Use the OneDrive cloud icon first."),
    Profile("Microsoft Store", ("winstore.app.exe",), "windows store", (
        ("App library", "Library", "my library"),
    )),
    Profile("Spotify", ("spotify.exe",), "music spotify", (
        ("Search", "Ctrl+L", ""),
        ("Help", "Ctrl+/", "shortcuts"),
    )),
    Profile("WhatsApp Desktop", ("whatsapp.exe",), "whatsapp desktop", (
        ("Chat search", "Ctrl+Shift+F", "search chat"),
    )),
    Profile("Discord", ("discord.exe",), "discord desktop", (
        ("Quick switcher", "Ctrl+K", "channel search"),
    )),
    Profile("Zoom Workplace", ("zoom.exe",), "zoom meetings", (
        ("Keyboard shortcuts", "Settings → Keyboard shortcuts", "hotkeys"),
    )),
    Profile("Slack Desktop", ("slack.exe",), "slack desktop", (
        ("Keyboard shortcuts", "Ctrl+/", "hotkeys"),
    )),
    Profile("VLC media player", ("vlc.exe",), "videolan vlc", (
        *VLC_TOOLS,
        ("Preferences shortcut", "Ctrl+P", ""),
    )),
    Profile("OBS Studio", ("obs64.exe",), "open broadcaster software", (
        ("Setup wizard", "Tools → Auto-Configuration Wizard", "auto configuration"),
        ("Audio meters", "Audio Mixer", "audio mixer"),
    )),
    Profile("Blender", ("blender.exe",), "3d blender", (
        ("Menu search", "F3", "search|operator search"),
    ), "Default Blender keymap"),
    Profile("GIMP", ("gimp-3.0.exe", "gimp-2.10.exe"), "image editor", (
        ("Keyboard shortcuts", "Edit → Keyboard Shortcuts", "hotkeys"),
    )),
    Profile("Inkscape", ("inkscape.exe",), "svg vector", (
        ("Keyboard shortcuts", "Edit → Preferences → Interface → Keyboard Shortcuts", "hotkeys"),
        ("Icon theme", "Edit → Preferences → Interface → Icon theme", ""),
    )),
    Profile("Notepad++", ("notepad++.exe",), "notepad plus plus", (
        ("Find in files", "Ctrl+Shift+F", "search files"),
    )),
    Profile("Visual Studio", ("devenv.exe",), "microsoft visual studio ide", (
        ("Go to all", "Edit → Go To → Go To All", "go to"),
        ("Code search", "Ctrl+T", "search"),
    )),
    Profile("PyCharm", ("pycharm64.exe",), "jetbrains python", (
        ("Search everywhere", "Shift twice", "search"),
        ("Find action", "Ctrl+Shift+A", "commands"),
        ("Go to file", "Ctrl+Shift+N", "find file"),
    )),
    Profile("IntelliJ IDEA", ("idea64.exe",), "jetbrains java", (
        ("Search everywhere", "Shift twice", "search"),
        ("Keymap", "Settings → Keymap", "shortcuts"),
    )),
    Profile("Docker Desktop", ("docker desktop.exe",), "docker containers", (
        ("Quick search", "Dashboard → Search", "search"),
        ("Volumes", "Dashboard → Volumes", ""),
    )),
    Profile("GitHub Desktop", ("githubdesktop.exe",), "github desktop", (
        ("Options", "Ctrl+,", "settings"),
    )),
    Profile("Audacity", ("audacity.exe",), "audio recording", (
        ("Preferences", "Ctrl+P", "settings"),
    )),
    Profile("Krita", ("krita.exe",), "digital painting", (
        ("Freehand brush", "B", "brush"),
    )),
    Profile("Adobe Lightroom Classic", ("lightroom.exe",), "photos catalog", (
        ("Grid view", "G", "library grid"),
    )),
    Profile("Adobe InDesign", ("indesign.exe",), "publishing layouts", (
        ("Links panel", "Window → Links", "links"),
    )),
    Profile("Figma Desktop", ("figma.exe",), "design prototype", (
        ("Actions menu", "Ctrl+K", "quick actions"),
    ), "In a design file"),
    Profile("Notion Desktop", ("notion.exe",), "workspace notes", (
        ("Search", "Ctrl+P", "quick find"),
    )),
    Profile("Obsidian", ("obsidian.exe",), "markdown notes", (
        ("Command palette", "Ctrl+P", "commands"),
    )),
    Profile("LibreOffice Writer", ("soffice.bin", "soffice.exe"), "documents", (
        ("Navigator", "F5", ""),
        ("Formula bar", "F2", ""),
    ), "In a Writer document"),
    Profile("Mozilla Thunderbird", ("thunderbird.exe",), "email inbox", (
        ("Quick filter", "Ctrl+Shift+K", "filter messages"),
    )),
    Profile("Microsoft Power BI Desktop", ("pbidesktop.exe",), "data analytics", (
        ("Visual menu", "Alt+Shift+F10", ""),
    ), "Focus a report visual first"),
    Profile("Vivaldi", ("vivaldi.exe",), "browser tabs", (
        ("Quick commands", "F2", "command palette"),
    )),
    Profile("WebStorm", ("webstorm64.exe",), "jetbrains javascript", (
        ("Search everywhere", "Shift twice", "search"),
    )),
    Profile("Sublime Text", ("sublime_text.exe",), "editor", (
        ("Command palette", "Ctrl+Shift+P", "commands"),
    )),
    Profile("Postman", ("postman.exe",), "api client", (
        ("Command palette", "Ctrl+Shift+P", "commands"),
        ("Search", "Ctrl+K", ""),
    )),
    Profile("7-Zip", ("7zfm.exe",), "archives file manager", (
        ("Options", "Tools → Options", "settings"),
    )),
    Profile("WinRAR", ("winrar.exe",), "archives", (
        ("Settings", "Options → Settings", "preferences"),
    )),
    Profile("Windows Magnifier", ("magnify.exe",), "accessibility zoom", (
        ("Settings", "Win+Ctrl+M", ""),
    )),
    Profile("Windows Narrator", ("narrator.exe",), "accessibility screen reader", (
        ("Settings", "Win+Ctrl+N", ""),
    )),
    Profile("Google Search", (), "google search engine", (
        ("Advanced search", "Results → Tools → Advanced Search", "filters"),
    ), website="google.com"),
    Profile("YouTube", (), "youtube videos", (
        ("Keyboard shortcuts", "Profile → Keyboard shortcuts", "hotkeys"),
    ), website="youtube.com"),
    Profile("Gmail", (), "google mail gmail", (
        ("All settings", "Settings → See all settings", "settings"),
        ("Keyboard shortcuts", "Settings → See all settings → General", ""),
    ), website="mail.google.com"),
    Profile("Google Drive", (), "drive files", (
        ("Search", "/", "file search"),
    ), website="drive.google.com"),
    Profile("Google Docs", (), "documents", (
        ("Tool finder", "Alt+/", "menu search"),
        ("Keyboard shortcuts", "Ctrl+/", "hotkeys"),
    ), website="docs.google.com/document"),
    Profile("Google Sheets", (), "spreadsheet", (
        ("Tool finder", "Alt+/", "menu search"),
        ("Keyboard shortcuts", "Ctrl+/", "hotkeys"),
    ), website="docs.google.com/spreadsheets"),
    Profile("Google Slides", (), "presentations", (
        ("Tool finder", "Alt+/", "menu search"),
        ("Keyboard shortcuts", "Ctrl+/", "hotkeys"),
    ), website="docs.google.com/presentation"),
    Profile("Google Calendar", (), "calendar", (
        ("Search", "/", "search calendar"),
    ), "Enable Calendar keyboard shortcuts first.", website="calendar.google.com"),
    Profile("Google Maps", (), "directions", (
        ("Satellite view", "Layers → Satellite", "layers"),
    ), website="maps.google.com"),
    Profile("Google Meet", (), "video meetings", (
        ("Keyboard shortcuts", "Shift+?", "hotkeys"),
    ), "During a video meeting", website="meet.google.com"),
    Profile("Google Photos", (), "photo library", (
        ("Photo search", "Search → people, places or things", "search"),
    ), website="photos.google.com"),
    Profile("Google Translate", (), "translator", (
        ("Document translation", "Documents → Browse", "documents"),
        ("Website translation", "Websites", "websites"),
    ), website="translate.google.com"),
    Profile("Microsoft 365", (), "office web", (
        ("Office apps", "App launcher", "launcher"),
    ), website="microsoft365.com"),
    Profile("Outlook on the web", (), "hotmail outlook web", (
        ("Mail search", "Search at top of page", "search|people"),
    ), website="outlook.live.com"),
    Profile("OneDrive web", (), "microsoft web files", (
        ("File permissions", "Select file → Share → Manage access", "manage access"),
    ), website="onedrive.live.com"),
    Profile("Teams web", (), "teams browser", (
        ("Search", "Ctrl+Alt+E", ""),
    ), "Personal Teams web app", website="teams.microsoft.com"),
    Profile("Bing", (), "bing search microsoft", (
        ("File type", "Search with filetype:pdf", "pdf search"),
        ("Site search", "Search with site:example.com", "domain search"),
    ), website="bing.com"),
    Profile("Microsoft Copilot", (), "bing chat", (
        ("Conversation history", "Upper-left sidebar → History", "history"),
    ), website="copilot.microsoft.com"),
    Profile("ChatGPT", (), "openai chatgpt", (
        ("Chat search", "Ctrl+K", "search|history"),
    ), website="chatgpt.com"),
    Profile("Claude", (), "anthropic claude", (
        ("Projects", "Library → Projects", "project list"),
        ("New project", "Create → Project", ""),
    ), website="claude.ai"),
    Profile("Gemini", (), "google gemini", (
        ("Recent chats", "Menu → Recent", "history"),
    ), website="gemini.google.com"),
    Profile("Perplexity", (), "perplexity search", (
        ("History search", "Ctrl+K", "history|search"),
    ), website="perplexity.ai"),
    Profile("GitHub", (), "github web code", (
        ("Find file", "T in a repository", "file finder|go to file"),
    ), "When viewing repository files", website="github.com"),
    Profile("GitLab", (), "gitlab web", (
        ("Keyboard shortcuts", "Help → Keyboard shortcuts", "hotkeys"),
    ), website="gitlab.com"),
    Profile("Stack Overflow", (), "stack overflow code", (
        ("Tag search", "Search using [tag]", "tags"),
    ), website="stackoverflow.com"),
    Profile("Wikipedia", (), "wikipedia encyclopedia", (
        ("Article search", "Search box → article title", "search"),
    ), website="wikipedia.org"),
    Profile("Reddit", (), "reddit communities", (
        ("Find a community", "Sidebar → Explore Communities", "communities"),
        ("Search", "Top search bar", ""),
    ), website="reddit.com"),
    Profile("Facebook", (), "meta facebook", (
        ("Activity log", "Settings and privacy → Activity log", "activity"),
    ), website="facebook.com"),
    Profile("Instagram", (), "instagram meta", (
        ("Find accounts", "Search → account or hashtag", "hashtags|search"),
    ), website="instagram.com"),
    Profile("X", (), "twitter x social", (
        ("Advanced search", "Results → Search filters → Advanced search", "filters"),
    ), website="x.com"),
    Profile("LinkedIn", (), "linkedin jobs", (
        ("Saved jobs", "Jobs → Job tracker → Saved", "jobs"),
    ), website="linkedin.com"),
    Profile("WhatsApp Web", (), "whatsapp web", (
        ("Search messages", "Chats → Search", "search"),
    ), website="web.whatsapp.com"),
    Profile("Discord web", (), "discord web", (
        ("Author search", "Search with from:", "from"),
        ("Channel search", "Search with in:", "channel"),
    ), website="discord.com"),
    Profile("Slack web", (), "slack web", (
        ("Channel search", "Search with in:", "channel"),
        ("Author search", "Search with from:", "from"),
    ), website="app.slack.com"),
    Profile("Zoom web", (), "zoom web meetings", (
        ("Upcoming meetings", "Meetings → Upcoming", "meetings"),
    ), website="zoom.us"),
    Profile("Netflix", (), "netflix streaming", (
        ("Play or pause", "Space", "pause"),
        ("Exit full screen", "Esc", "exit fullscreen"),
    ), "While playing a video", website="netflix.com"),
    Profile("Prime Video", (), "amazon prime video", (
        ("Subtitles", "Playback controls → Subtitles", "captions"),
    ), "For titles with subtitles", website="primevideo.com"),
    Profile("Spotify web", (), "spotify web", (
        ("Artist search", "Search with artist:", "artist"),
        ("Album search", "Search with album:", "album"),
    ), website="open.spotify.com"),
    Profile("Twitch", (), "twitch livestream", (
        ("Theater mode", "Player → icon beside Settings", "theater"),
    ), website="twitch.tv"),
    Profile("Amazon", (), "amazon shopping", (
        ("Package tracking", "Your Orders → Track package", "track package"),
    ), website="amazon.com"),
    Profile("eBay", (), "ebay shopping", (
        ("Advanced search", "Advanced beside search", "filters"),
    ), website="ebay.com"),
    Profile("Canva", (), "design canva", (
        ("Select all", "Ctrl+A", ""),
    ), "Focus the editor first.", website="canva.com"),
    Profile("Figma", (), "design figma", (
        ("Actions menu", "Ctrl+K", "quick actions|actions"),
    ), website="figma.com"),
    Profile("Notion", (), "notes notion", (
        ("Workspace search", "Ctrl+P", "search"),
    ), "Outside a text block", website="notion.so"),
    Profile("Trello", (), "atlassian trello", (
        ("Board search", "B", "boards"),
    ), "While viewing a board", website="trello.com"),
    Profile("Jira", (), "atlassian jira", (
        ("Quick search", "/", "search"),
    ), website="atlassian.net"),
    Profile("Confluence", (), "atlassian wiki", (
        ("Advanced search", "Search → Enter", "search"),
    ), website="atlassian.net/wiki"),
    Profile("Dropbox", (), "dropbox files", (
        ("Search by folder", "Search → Folder", "folder filter"),
    ), website="dropbox.com"),
    Profile("Adobe Acrobat web", (), "pdf online", (
        ("Export PDF", "Export a PDF → format", "convert pdf"),
    ), website="acrobat.adobe.com"),
    Profile("Pinterest", (), "pinterest pins", (
        ("Find boards", "Search → Boards", "boards"),
    ), website="pinterest.com"),
)


def search(query):
    """Filter by app and command together. Preserve context for duplicates."""
    terms = query.casefold().split()
    preferred = ALIASES.get(" ".join(terms), " ".join(terms)).casefold()
    for app in sorted(PROFILES, key=lambda p: p.title.casefold() != preferred):
        matches = []
        for title, keys, aliases in app.commands:
            path = MENU_PATHS.get(app.title, {}).get(title, "")
            haystack = f"{app.title} {app.keywords} {app.website} {title} {keys} {aliases} {path}".casefold()
            if all(term in haystack for term in terms):
                matches.append((title, keys))
        if matches:
            yield app, matches


ALIASES = {"chrome": "Google Chrome", "edge": "Microsoft Edge", "word": "Microsoft Word",
           "excel": "Microsoft Excel", "powerpoint": "Microsoft PowerPoint", "outlook": "Microsoft Outlook",
           "teams": "Microsoft Teams", "ms paint": "Paint", "photoshop": "Adobe Photoshop",
           "illustrator": "Adobe Illustrator", "premiere": "Adobe Premiere Pro", "premiere pro": "Adobe Premiere Pro",
           "after effects": "Adobe After Effects", "acrobat": "Adobe Acrobat", "fusion 360": "Autodesk Fusion",
           "fusion360": "Autodesk Fusion", "kicad": "KiCad PCB Editor", "lt spice": "LTspice",
           "eeschema": "KiCad Schematic Editor", "kicad schematic": "KiCad Schematic Editor",
           "schematic editor": "KiCad Schematic Editor", "kicad pcb": "KiCad PCB Editor",
           "vs code": "Visual Studio Code", "vscode": "Visual Studio Code", "power toys": "PowerToys",
           "vlc": "VLC media player", "twitter": "X", "docs": "Google Docs", "sheets": "Google Sheets"}


_TITLES = {p.title.casefold(): p for p in PROFILES}
_BINARIES = {name: p for p in PROFILES for name in p.binaries}
_WHERE = (r"(?:where (?:is|are)|where['’]s|where (?:can|do|would) I(?: (?:find|locate))?"
          r"|how (?:do|can) I (?:find|locate)|which menu (?:has|contains|lets me))")


def lookup(binary, topic):
    """Prefer an explicitly named profile. Never guess a website from a browser PID."""
    topic = " ".join(topic.casefold().split()).removeprefix("the ")
    command, sep, name = topic.rpartition(" in ")
    if sep and name == "kicad":
        # Generic KiCad questions must have a unique answer across the two editors.
        apps = [_TITLES[title.casefold()] for title in EDITOR_PATHS]
        topic = command
    elif sep and (named := _TITLES.get(ALIASES.get(name, name).casefold())):
        apps = [named]
        topic = command
    elif type(binary) is str and binary.casefold() in _BINARIES:
        apps = [_BINARIES[binary.casefold()]]
    else:
        return None
    found = [(app, title, keys) for app in apps for title, keys, aliases in app.commands
             if topic and topic in (title.casefold(), *aliases.split("|"))]
    return found[0] if len(found) == 1 else None


# These English GTK paths were observed on blank lab profiles. Never display
# them as live results until the connected menu provider has verified them.
EDITOR_MENUS = {
    "geany": {
        ("File",): ("Save As", "Page Setup", "Properties", "Print"),
        ("Project",): ("Properties",),
        ("Edit",): ("Preferences", "Select All"),
        ("Edit", "Format"): ("Join Lines", "Increase Indent", "Decrease Indent", "Smart Line Indent"),
        ("Edit", "Commands"): ("Select Current Paragraph",),
        ("View",): ("Zoom In", "Zoom Out"),
        ("Document", "Set Filetype"): ("Programming Languages",),
    },
    "mousepad": {
        ("View",): ("Line Numbers", "Menubar", "Toolbar", "Statusbar", "Fullscreen"),
        ("View", "Color Scheme"): ("Solarized Dark", "Solarized Light"),
        ("Search",): ("Find Next", "Find Previous", "Highlight All", "Incremental Search"),
        ("Edit", "Convert"): ("To Lowercase", "To Uppercase", "Tabs to Spaces", "Strip Trailing Spaces"),
        ("Edit", "Move"): ("One Line Up", "One Line Down"),
    },
}


@dataclass(frozen=True, repr=False)
class Destination:
    label: str
    prefix: tuple[str, ...]
    default: tuple | None = None
    alternatives: tuple[str, ...] = ()
    ribbon: tuple[str, str] | None = None
    menu_only: bool = False
    tool: str | None = "ring"


def _location_term(text):
    if type(text) is str and len(text) <= 120 and text.isprintable():
        match = re.fullmatch(_WHERE + r" (?:(?:the|my) )?([\w '+-]{1,48})\??",
                             " ".join(text.split()), re.I)
        if match:
            return match[1]


def _editor_choice(text, topic, image_name, editor, choices):
    """Clarify only when the question and connected editor agree."""
    if not callable(image_name):
        return None
    if topic is None:
        term = (_location_term(text) or "").casefold()
    else:
        term, _, name = topic.casefold().rpartition(" in ")
        if name != "kicad" and ALIASES.get(name, name).casefold() != editor:
            return None
        term = term.removeprefix("the ")
    if term in choices and (topic is None or _named_topic(text) == topic):
        binary = image_name()
        if type(binary) is str and binary.casefold() in _TITLES[editor].binaries:
            return choices[term]


def schematic_choices(text, topic, image_name):
    return _editor_choice(text, topic, image_name, "kicad schematic editor", {
        "labels": "Net Labels, Global Labels, Directive Labels or Hierarchical Labels",
        "symbols": "Symbol Placement, Symbol Library Browser or Symbol Editor",
        "buses": "Bus Tool, Bus Entries or Bus Syntax Help",
        "sheets": "Hierarchy Navigator, Hierarchical Sheets or Sheet Pins",
    })


def pcb_choices(text, topic, image_name):
    return _editor_choice(text, topic, image_name, "kicad pcb editor", {
        "routing": "Route Single Track or Route Differential Pair",
        "footprint tool": "Footprint Editor, Footprint Library Browser or Manage Footprint Libraries",
        "design rules": "Design Rules Checker or DRC Rule Editor",
        "libraries": "Manage Footprint Libraries or Manage Design Block Libraries",
    })


BROWSER_GUIDES = {"Google Chrome", "Chromium", "Microsoft Edge", "Mozilla Firefox", "Opera", "Brave"}
_BROWSER_NAMES = {name.casefold() for name in BROWSER_GUIDES}
_BROWSER_TERMS = {term.casefold() for profile in PROFILES if profile.title in BROWSER_GUIDES
                  for title, _, aliases in profile.commands for term in (title, *aliases.split("|")) if term}


def browser_location(text, topic, image_name):
    """A browser guide entry must never fall through to a page label search."""
    if not callable(image_name) or type(text) is not str or not text.isprintable() or len(text) > 240:
        return None
    tool = None
    if topic is not None:
        if _named_topic(text) != topic:
            return None
        match = lookup(None, topic)
        if not match or match[0].title not in BROWSER_GUIDES:
            return None
        binary = image_name()
    else:
        from .session import guidance
        tool, target = guidance(text)
        target = re.sub(r"^(?:(?:please|could you|can you) )+", "", " ".join(target.split()),
                        flags=re.I).rstrip("?.! ")
        term = _location_term(target)
        if not term:
            direct = re.fullmatch(r"(?:locate|find|show) (.+)", target, re.I)
            term = direct[1] if direct else target if tool else None
        if not term:
            return None
        term = re.sub(r"^(?:the|my) ", "", term, flags=re.I)
        command, sep, app = term.casefold().rpartition(" in ")
        if term.casefold() in _BROWSER_TERMS:
            command, sep = term.casefold(), ""
        if command not in _BROWSER_TERMS:
            return None
        if sep and ALIASES.get(app, app).casefold() not in _BROWSER_NAMES:
            return None
        binary = image_name()
        match = lookup(binary, term)
        if sep and match and (type(binary) is not str or binary.casefold() not in match[0].binaries):
            return Destination(match[1], (), match, tool=None)
    if (match and match[0].title in BROWSER_GUIDES and type(binary) is str
            and binary.casefold() in match[0].binaries):
        return Destination(match[1], (), match, tool=tool or "ring")


def location(text, image_name):
    """Match a single location question against only the connected app."""
    topic = _location_term(text)
    if not callable(image_name) or not topic:
        return None
    from .finder import container_label
    if not container_label(topic) or lookup(None, topic):
        return None
    binary = image_name()
    if type(binary) is not str:
        return None
    if binary in EDITOR_MENUS:
        matches = [Destination(label, prefix)
                   for prefix, labels in EDITOR_MENUS[binary].items() for label in labels
                   if topic.casefold() in (label.casefold(), f"{prefix[0]} {label}".casefold())]
        if len(matches) > 1:
            # Recheck all branches rather than choosing a duplicate by insertion order.
            return Destination(matches[0].label, (), alternatives=tuple(
                f"{m.prefix[0]} {m.label}" for m in matches))
        return matches[0] if matches else None
    default = lookup(binary, topic)
    if not default:
        return None
    profile, command, keys = default
    if binary.casefold() not in profile.binaries or not container_label(command):
        return None
    if path := MENU_PATHS.get(profile.title, {}).get(command):
        *parents, label = path.split(" → ")
        window = profile.title == "FL Studio" and command in FL_WINDOWS
        return Destination(label, tuple(parents), default, menu_only=not window)
    path = keys.split(" → ")
    if (binary.casefold() in ("winword.exe", "excel.exe", "powerpnt.exe")
            and path == ["Home", "Clipboard", command]):
        return Destination(command, (), default, ribbon=("Home", "Clipboard"))
    if len(path) > 1 and all(container_label(part) for part in path):
        return Destination(path[-1], tuple(path[:-1]), default)
    return Destination(command, (), default)


FL_WINDOWS = ("Mixer", "Piano roll", "Playlist", "Channel rack")


def default_note(profile, command, keys):
    if profile.title in WINDOWS_BROWSER_PATHS and keys.startswith("Menu → "):
        return f"{keys}\nDefault path. No keys sent."
    if path := MENU_PATHS.get(profile.title, {}).get(command):
        note = path if keys == path else f"{path}  ·  {keys}"
        return f"{note}\n{profile.context} No keys sent."
    return f"{command}  ·  {keys}\n{profile.context or 'Windows default. Check custom bindings.'} No keys sent."


def _named_topic(text):
    text = " ".join(text.split())
    first = re.fullmatch(r"in ([^,]+), " + _WHERE + r" (.+?)\??", text, re.I)
    if first:
        name, command = first.groups()
    else:
        last = re.fullmatch(_WHERE + r" (.+) in (.+?)\??", text, re.I)
        if not last:
            return None
        command, name = last.groups()
    if name.casefold() in ALIASES or name.casefold() in _TITLES or name.casefold() in EDITOR_MENUS:
        return re.sub(r"^my ", "", command, flags=re.I) + " in " + name


def named_location(text, topic, image_name):
    """Use only the explicitly named desktop profile in a matching connection."""
    if not callable(image_name) or _named_topic(text) != topic:
        return None
    command, _, name = topic.rpartition(" in ")
    editor = name.casefold()
    if editor in EDITOR_MENUS:
        binaries = (editor,)
    else:
        match = lookup(None, topic)
        if not match or not match[0].binaries:
            return None
        binaries = match[0].binaries
    binary = image_name()
    if type(binary) is str and binary.casefold() in binaries:
        return location("Where is " + command, lambda: binary)


def editor_hint(topic):
    """The Linux editor catalog requires a live connection to verify paths."""
    command, sep, name = topic.rpartition(" in ")
    editor = name.casefold()
    if sep and editor in EDITOR_MENUS and location("Where is " + command, lambda: editor):
        title = {"geany": "Geany", "mousepad": "Mousepad"}[editor]
        return f"Connect to {title} in Ask, then ask again to verify its current menu."


def question(text):
    if type(text) is str and text.isprintable() and len(text) <= 120:
        match = re.fullmatch(r"(?:(?:what is|what's) (?:the )?)?(?:shortcut|hotkey|keyboard shortcut|guide) for (.+?)\??",
                             text.strip(), re.I)
        if match:
            return match[1]
        return _named_topic(text)


def public_topic(text):
    """Never append a PID, process name, screenshot, page URL or inferred text."""
    from .advice import SENSITIVE
    if (not isinstance(text, str) or not 2 <= len(text) <= 100 or not text.isprintable()
            or not re.fullmatch(r"[\w +#-]+", text) or SENSITIVE.search(text)
            or re.search(r"\d{5}|\w{25}|\b(?:private|bank|address|recovery|auth|bearer|cookie|ssn)\b", text, re.I)):
        return None
    topic = " ".join(text.split())
    return topic if len(topic) >= 2 else None


def web_query(text):
    topic = public_topic(text)
    return f"{topic} Windows help" if topic else None


def search_preview(text, browser):
    """Return only a plain, reviewable search that Ask parses without reinterpretation."""
    from .websites import Visit, request
    name = {"chrome": "Chrome", "msedge": "Edge"}.get(browser)
    words = web_query(text)
    if not name or not words:
        return None
    command = f"Search Google for {words} in {name}"
    task = request(command)
    if isinstance(task, Visit) and task.app == browser and task.site == "Google" and task.query == words and not task.follow:
        return command
    return None


def search_web(text, approve):
    from urllib.parse import urlencode
    import webbrowser
    query = web_query(text)
    if not query:
        return "invalid"
    if approve(query) is not True:
        return "cancelled"
    try:
        opened = webbrowser.open_new_tab("https://www.google.com/search?" + urlencode({"q": query}))
    except (OSError, webbrowser.Error):
        opened = False
    return "requested" if opened else "failed"


class GuideDialog:
    """Search shipped defaults without enumerating installed or open apps."""

    def __init__(self, parent, initial="", *, preview_topic=None, open_tool=None, allow_start=False):
        import tkinter as tk
        from tkinter import messagebox, ttk
        from . import theme
        from .preferences import FONT, label
        from .theme import ACCENT, BASE, LINE, MUTED, NAV, SURFACE, TEXT

        win = self.win = tk.Toplevel(parent, bg=BASE)
        win.withdraw()
        win.transient(parent)
        win.title("Open Computer Use · App guide")
        theme.settings_controls(win)
        scale = min(1.6, max(1, win.winfo_fpixels("1i") / 96))
        win.geometry(f"{min(int(785*scale), win.winfo_screenwidth()-32)}x"
                     f"{min(int(560*scale), win.winfo_screenheight()-84)}")
        header = tk.Frame(win, bg=NAV, padx=22, pady=16)
        header.pack(fill="x")
        label(header, "App guide", 17, TEXT, True).pack(side="left")
        mode = self.mode = tk.StringVar(master=win, value="Shortcuts")
        self.tool_buttons = {}
        browser = tk.StringVar(master=win, value="chrome")

        def segments(parent, variable, choices):
            group = tk.Frame(parent, bg=BASE)
            for text, value in choices:
                tk.Radiobutton(group, text=text, value=value, variable=variable, indicatoron=False,
                               font=(FONT, 10, "bold"), cursor="hand2", padx=13, pady=6, bd=0,
                               relief="flat", highlightthickness=0, selectcolor=theme.SELECTED,
                               bg=SURFACE, fg=ACCENT, activebackground=theme.HOVER,
                               activeforeground=TEXT).pack(side="left", padx=1)
            return group

        if preview_topic:
            tabs = ("Shortcuts", "Tools", "Docs") if open_tool else ("Shortcuts", "Docs")
            segments(header, mode, [(tab, tab) for tab in tabs]).pack(side="right")
        else:
            label(header, "APPS & WEBSITES", 9, ACCENT, True).pack(side="right")
        bar = tk.Frame(win, bg=BASE, padx=20, pady=14)
        bar.pack(fill="x")
        prompt = label(bar, "Find an app, site or command", 10, TEXT, True)
        prompt.pack(side="left", padx=(0, 14))
        query = self.query = tk.StringVar(master=win, value=initial)
        entry = tk.Entry(bar, textvariable=query, width=15, relief="flat", font=(FONT, 11),
                         bg=theme.FIELD, fg=TEXT, insertbackground=TEXT, selectbackground=theme.SELECTED,
                         selectforeground=ACCENT, highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
        entry.pack(side="left", fill="x", expand=True, ipady=7)
        tk.Button(bar, text="Clear", font=(FONT, 10, "bold"), bd=0, bg=BASE, fg=ACCENT, cursor="hand2",
                  activebackground=theme.HOVER, activeforeground=TEXT,
                  command=lambda: query.set("")).pack(side="right", padx=(10, 0))
        footer = tk.Frame(win, bg=BASE, padx=20, pady=13)
        footer.pack(side="bottom", fill="x")
        tk.Button(footer, text="Close", bg=theme.PRIMARY, fg=theme.ON_PRIMARY, bd=0, padx=18, pady=7, cursor="hand2",
                  activebackground=ACCENT, activeforeground=theme.ON_PRIMARY,
                  command=win.destroy, font=(FONT, 10, "bold")).pack(side="right")
        shortcuts_note = "Default shortcuts. No keys sent. Searches require review."
        if preview_topic:
            shortcuts_note = "Review public terms in Ask before sending."
        note = label(footer, shortcuts_note, 9, MUTED, wraplength=int((225 if preview_topic else 375)*scale))
        note.pack(side="left")

        def browse():
            if preview_topic:
                command = search_preview(query.get(), browser.get())
                if not command:
                    note.configure(text="Use a short public topic. Omit private data, URLs and instructions.")
                    return
                win.destroy()
                preview_topic(command)
                return

            def approve(words):
                return messagebox.askyesno("Search Google in your browser?",
                    f"Send this search to Google?\n\n{words}\n\nYour browser may save it in history. "
                    "Check for personal information first.", parent=win, default="no")
            state = search_web(query.get(), approve)
            note.configure(text={"invalid": "Enter a short, public topic using words. Omit URLs and personal data.",
                                 "cancelled": "Cancelled. No search was sent.",
                                 "requested": "Search requested in your default browser.",
                                 "failed": "Could not open your browser."}[state])
        web = tk.Button(footer, text="Review web search", command=browse, cursor="hand2", bd=0, bg=BASE,
                        activebackground=theme.HOVER, activeforeground=TEXT,
                        fg=ACCENT, padx=8, pady=7, font=(FONT, 10, "bold"))
        web.pack(side="right", padx=6)
        browsers = segments(footer, browser, (("Chrome", "chrome"), ("Edge", "msedge")))
        if preview_topic:
            browsers.pack(side="right", padx=6)
        body = tk.Frame(win, bg=BASE)
        body.pack(fill="both", expand=True, padx=20)
        side = tk.Frame(body, bg=SURFACE)
        side.pack(side="left", fill="y", padx=(0, 12))
        count = label(side, "", 9, MUTED, True)
        count.pack(anchor="w", padx=14, pady=11)
        apps = self.apps = tk.Listbox(side, bg=SURFACE, fg=TEXT, bd=0, width=25, font=(FONT, 11),
                                     activestyle="none", exportselection=False, selectbackground=theme.SELECTED,
                                     selectforeground=ACCENT, highlightthickness=0, selectborderwidth=4)
        scroll = ttk.Scrollbar(side, command=apps.yview, style="OCU.Vertical.TScrollbar")
        scroll.pack(side="right", fill="y")
        apps.configure(yscrollcommand=scroll.set)
        apps.pack(side="left", fill="both", expand=True)
        viewport = self.viewport = tk.Canvas(body, bg=SURFACE, highlightthickness=0, width=1, height=1)
        detail_scroll = ttk.Scrollbar(body, command=viewport.yview, style="OCU.Vertical.TScrollbar")
        detail_scroll.pack(side="right", fill="y")
        viewport.configure(yscrollcommand=detail_scroll.set, yscrollincrement=12)
        viewport.pack(fill="both", expand=True)
        detail = tk.Frame(viewport, bg=SURFACE, padx=18, pady=14)
        card = viewport.create_window(0, 0, anchor="nw", window=detail)
        viewport.bind("<Configure>", lambda e: viewport.itemconfigure(card, width=e.width))
        detail.bind("<Configure>", lambda e: viewport.configure(scrollregion=viewport.bbox("all")))

        def wheel(event):
            if event.widget is viewport or str(event.widget).startswith(str(viewport)+"."):
                up = event.num == 4 or event.delta > 0
                viewport.yview_scroll(-4 if up else 4, "units")
                return "break"
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            win.bind(sequence, wheel)
        for sequence, direction in (("<Prior>", -1), ("<Next>", 1)):
            win.bind(sequence, lambda e, d=direction: viewport.yview_scroll(d, "pages"))
        matches = []

        def show_docs(site, keys):
            from . import guide_topics
            from .web_guides import GUIDES

            def prepare(key, editor="", dialog=""):
                command = guide_topics.command_for(site, key, browser.get(), editor, dialog)
                win.destroy()
                preview_topic(command)

            def option(row, text, command):
                tk.Button(row, text=text, command=command, cursor="hand2", bd=0, bg=theme.SELECTED,
                          fg=ACCENT, activebackground=theme.HOVER, activeforeground=TEXT,
                          padx=10, pady=6, font=(FONT, 9, "bold")).pack(side="left", padx=(0, 6))

            label(detail, site, 15, TEXT, True).pack(anchor="w")
            label(detail, GUIDES[site][0].split("/")[0], 9, MUTED).pack(anchor="w", pady=(3, 0))
            for key in keys:
                chapter = guide_topics.INDEX[site][key]
                tk.Frame(detail, bg=LINE, height=1).pack(fill="x", pady=(14, 10))
                label(detail, chapter.title, 11, TEXT, True, wraplength=int(375*scale)).pack(anchor="w")
                label(detail, chapter.description, 10, MUTED, wraplength=int(375*scale)).pack(anchor="w", pady=(4, 8))
                row = tk.Frame(detail, bg=SURFACE)
                row.pack(anchor="w")
                option(row, "Preview page", lambda k=key: prepare(k))
                for i, (editor, dialog, tool) in enumerate(guide_topics.companions(site, key)):
                    if i:
                        row = tk.Frame(detail, bg=SURFACE)
                        row.pack(anchor="w", pady=(4, 0))
                    option(row, "With " + tool, lambda k=key, e=editor, d=dialog: prepare(k, e, d))

        def show_tools(name, tools):
            from .chrome_status import CHECKS
            reading = tools[0].app == "chrome" and tools[0].key in CHECKS
            label(detail, name, 15, TEXT, True).pack(anchor="w")
            hint = (("Read opens the settings page and checks the switch without changing it. " +
                     ("Chrome can start if needed." if allow_start else "Chrome must be running.")) if reading
                    else "Open goes directly to Windows Settings." if tools[0].app == "windows"
                    else "Open uses PowerToys running in the tray. It leaves switches unchanged." if tools[0].app == "powertoys"
                    else "Open can start this app if needed." if allow_start
                    else "Open uses a running app. Enable app startup in Ask to launch it.")
            label(detail, hint, 9, MUTED, wraplength=int(380*scale)).pack(anchor="w", pady=(4, 0))

            def choose(tool, preview):
                win.destroy()
                if preview:
                    preview_topic(tool.command)
                else:
                    open_tool(tool)

            for tool in tools:
                tk.Frame(detail, bg=LINE, height=1).pack(fill="x", pady=(10, 7))
                row = tk.Frame(detail, bg=SURFACE)
                row.pack(fill="x")
                buttons = {}
                for caption in ("Read" if reading else "Open", "Preview"):
                    primary = caption != "Preview"
                    button = tk.Button(row, text=caption, cursor="hand2", bd=0, padx=10, pady=6,
                                       bg=theme.PRIMARY if primary else BASE,
                                       fg=theme.ON_PRIMARY if primary else ACCENT,
                                       activebackground=theme.HOVER, activeforeground=TEXT,
                                       font=(FONT, 10, "bold"),
                                       command=lambda t=tool, p=not primary: choose(t, p))
                    button.pack(side="right", padx=3)
                    buttons[caption] = button
                self.tool_buttons[tool.app, tool.key] = buttons
                label(row, tool.title, 10, TEXT, True, wraplength=int(210*scale)).pack(side="left")
                if tool.path != tool.title:
                    label(detail, tool.path, 9, MUTED, wraplength=int(375*scale)).pack(anchor="w")

        def show(_=None):
            self.tool_buttons.clear()
            viewport.yview_moveto(0)
            for child in detail.winfo_children():
                child.destroy()
            if not apps.curselection():
                label(detail, "No local match", 14, TEXT, True).pack(anchor="w")
                hint = ("Try an app or topic such as Python, keyboard shortcuts or mixing." if mode.get() == "Docs"
                        else "Try a shorter name, or use Review web search to look up this topic in a new tab.")
                if preview_topic:
                    hint = ("Try fewer words, or choose Chrome or Edge and select Review web search. "
                            "Ask will show the Google query before you send it.")
                label(detail, hint, 10, MUTED, wraplength=int(350*scale)).pack(anchor="w", pady=8)
                return
            profile, commands = matches[apps.curselection()[0]]
            if mode.get() == "Tools":
                return show_tools(profile, commands)
            if mode.get() == "Docs":
                return show_docs(profile, commands)
            label(detail, profile.title, 15, TEXT, True).pack(anchor="w")
            subtitle = "  ·  ".join(filter(None, (profile.website, profile.context)))
            if subtitle:
                label(detail, subtitle, 9, MUTED, wraplength=int(400*scale)).pack(anchor="w", pady=(5, 0))
            for title, binding in commands:
                tk.Frame(detail, bg=LINE, height=1).pack(fill="x", pady=(14, 8))
                row = tk.Frame(detail, bg=SURFACE)
                row.pack(fill="x")
                badge = tk.Frame(row, bg=BASE, padx=9, pady=5)
                badge.pack(side="right")
                label(badge, binding, 10, ACCENT, True, wraplength=int(215*scale)).pack()
                label(row, title, 10, TEXT, True, wraplength=int(161*scale)).pack(side="left")
                path = MENU_PATHS.get(profile.title, {}).get(title)
                if path and binding != path:
                    label(detail, path, 9, MUTED, wraplength=int(360*scale)).pack(anchor="w")
            import sys
            if sys.platform == "win32":
                from .voice import spoken_guide
                words = spoken_guide(profile.title, commands[0][0])
                example = f'In Ask → Voice, try “{words.capitalize()}?”'
            else:
                example = f'In Ask, try “Guide for {commands[0][0].lower()} in {profile.title}”.'
            label(detail, example,
                  9, MUTED, wraplength=int(375*scale)).pack(anchor="w", pady=(20, 0))

        def refresh(*_):
            if preview_topic:
                note.configure(text=shortcuts_note)
            docs = mode.get() == "Docs"
            if mode.get() == "Tools":
                from . import guide_tools
                matches[:] = guide_tools.browse(query.get())
                count.configure(text=f"{sum(len(rows) for _, rows in matches)} tools")
            elif docs:
                from . import guide_topics
                matches[:] = guide_topics.browse(query.get())
                count.configure(text=f"{sum(len(rows) for _, rows in matches)} chapters")
            else:
                matches[:] = search(query.get()[:120])
                count.configure(text=f"{len(matches)} of {len(PROFILES)} guides")
            apps.delete(0, "end")
            for profile, _ in matches:
                apps.insert("end", "  " + (profile if mode.get() != "Shortcuts" else profile.title))
            if matches:
                apps.selection_set(0)
                apps.see(0)
            show()

        def change_mode(*_):
            docs = mode.get() == "Docs"
            prompt.configure(text="Find a tool or setting" if mode.get() == "Tools" else
                             "Find a guide or topic" if docs else "Find an app, site or command")
            refresh()
            entry.focus_set()

        mode.trace_add("write", change_mode)
        query.trace_add("write", refresh)
        apps.bind("<<ListboxSelect>>", show)
        win.bind("<Escape>", lambda _: win.destroy())
        win.bind("<Control-f>", lambda _: entry.focus_set())
        entry.bind("<Down>", lambda _: apps.focus_set())
        refresh()
        theme.titlebar(win)
        win.deiconify()
        theme.titlebar(win)
        win.grab_set()
        win.after_idle(entry.focus_set)
