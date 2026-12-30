"""One foreground voice request. The only output is an editable, unapproved draft."""

from contextlib import ExitStack, contextmanager, nullcontext
from dataclasses import dataclass
from functools import cache
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Event, Thread
import time

from .endpoint import Endpoint
from .config import VOICE_DEFAULTS as DEFAULTS, valid_phrase
from .finder import OPERATIONS
from .ollama import ProbeError
from .windows import compiled_helper


NUMBERS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
PREFIXES = ("circle", "point to", "underline", "draw an arrow to")
PUZZLE_HERE = ("Solve Sudoku here", "Next Sudoku move here", "Sudoku hint here", "Check my Sudoku here")
# Keep aligned with SpeechBridge. This bounds the ASCII list, excluding
# the four-byte frame header. Phrase count and length are independent caps.
MAX_GRAMMAR_BYTES = 72 * 1024
MAX_ENTRIES = 2560
MAX_PHRASES = 4096
SPOKEN_ALIASES = {
    "Measure Tool": "ruler", "Route Differential Pair": "differential pair router",
    "Manage Footprint Libraries": "footprint libraries", "Design Rules Checker": "d r c",
    "Manage Design Block Libraries": "design block libraries", "Hotkey list": "keyboard shortcuts",
    "Interactive Router Settings": "router settings", "Board statistics": "board stats",
    "Layers panel": "layers", "Resize and skew": "resize", "Ribbon search": "search",
    "Channel rack": "channels", "Audio clip mixer": "audio mixer",
    "Electrical Rules Checker": "e r c", "Bill of materials": "b o m",
}


@cache
def _shared_kicad_terms():
    from .app_guide import PCB_MENUS
    from .editors import SHARED
    paths = {item.path for item in SHARED.values()}
    return frozenset(name for title, path, _, aliases in PCB_MENUS if path in paths
                     for name in (title, *aliases.split("|"), SPOKEN_ALIASES.get(title)) if name)


def spoken_guide(app, command):
    """English pronunciation for the local catalog, independent of the desktop."""
    names = {"KiCad PCB Editor": "key cad", "FL Studio": "f l studio",
             "KiCad Schematic Editor": "key cad schematic",
             "LTspice": "l t spice", "Notepad++": "notepad plus plus",
             "Microsoft 365": "microsoft three sixty five", "ChatGPT": "chat g p t",
             "VLC media player": "v l c media player", "OBS Studio": "o b s studio",
             "PowerToys": "power toys", "Google Chrome": "chrome", "7-Zip": "seven zip",
             "Microsoft Power BI Desktop": "power b i desktop"}
    name = names.get(app, app.lower())
    # Require the editor name for tools available in both editors.
    if app == "KiCad PCB Editor" and command in _shared_kicad_terms():
        name = "key cad p c b editor"
    if name.startswith(("microsoft ", "adobe ")) and app not in ("Microsoft 365", "Microsoft Store"):
        name = name.split(" ", 1)[1]
    topic = command.lower().replace("3d", "three d").replace("-", " ").replace("drc", "d r c").replace("pcb", "p c b")
    topic = topic.replace("mp3", "m p three")
    plural = topic.endswith("s") and not topic.startswith(
        ("configure ", "cycle ", "find ", "manage ", "open ", "search ", "sync "))
    verb = "are" if plural else "is"
    return f"where {verb} the {topic} in {name}"


def guide_vocabulary():
    from .app_guide import PROFILES
    phrases = {}
    owners = {}
    for app in PROFILES:
        for command, _, aliases in app.commands:
            spoken = spoken_guide(app.title, command)
            variants = [(spoken, command)]
            if command in SPOKEN_ALIASES:
                alias = SPOKEN_ALIASES[command]
                title = alias.replace(" ", "").upper() if alias in ("d r c", "e r c", "b o m") else alias
                variants.append((spoken_guide(app.title, alias), title))
            # Only reviewed catalog aliases. Resolve to the canonical question
            # even when the spoken alias is a verb or has a different plural.
            variants.extend((spoken_guide(app.title, alias), command)
                            for alias in aliases.split("|") if alias)
            for variant, title in variants:
                verb = (spoken if title == command else variant).split()[1]
                for words in (variant, variant.replace(" the ", " ", 1)):
                    if words in owners and owners[words] != (app.title, command):
                        raise ProbeError("voice_engine")
                    owners[words] = (app.title, command)
                    article = "the " if words == variant else ""
                    phrases.setdefault(words, f"Where {verb} {article}{title} in {app.title}?")
    return phrases


def menu_vocabulary():
    """Only bundled labels enter SAPI. The connected app must verify the path."""
    from .app_guide import EDITOR_MENUS, MENU_PATHS
    paths = {tuple(path.split(" → ")) for app in MENU_PATHS.values() for path in app.values()}
    paths.update((*prefix, label) for app in EDITOR_MENUS.values()
                 for prefix, labels in app.items() for label in labels)
    for root, labels in (
        ("File", ("New", "New Window", "Open", "Close", "Save", "Print Preview")),
        ("Project", ("New", "Open", "Close")),
        ("Edit", ("Undo", "Redo", "Cut", "Copy", "Paste", "Find", "Replace")),
        ("View", ("Reset", "Status Bar", "Word Wrap")),
        ("Tools", ("Reset", "Options", "Settings")),
        ("Help", ("About", "Contents")),
    ):
        paths.update((root, label) for label in labels)
    paths.update(("View", "Zoom", label) for label in ("Zoom In", "Zoom Out"))
    phrases = {}
    for path in sorted(paths):
        root, *middle, label = path
        if len(middle) > 1:
            raise ProbeError("voice_engine")
        parent = f"{middle[0]} submenu of {root}" if middle else f"{root} menu"
        spoken = label.lower().replace("3d", "three d").replace("mp3", "m p three")
        spoken = spoken.replace("drc", "d r c").replace("pcb", "p c b")
        plural = spoken.endswith(" settings") or spoken in (
            "settings", "properties", "options", "preferences", "line numbers", "programming languages")
        for verb in (("is", "are") if plural else ("is",)):
            for article in ("", "the "):
                words = f"where {verb} {article}{spoken} in the {parent.lower()}"
                draft = f"Where {verb} {article}{label} in the {parent}?"
                if phrases.setdefault(words, draft) != draft:
                    raise ProbeError("voice_engine")
    return phrases


def named_commands():
    """The spoken app is mandatory. Keep connected-only phrases out of this grammar."""
    from .editors import DESTINATIONS, NAMES, SHARED
    from .launch import CATALOG
    from .navigation import intent
    words = {}
    for app, entries in DESTINATIONS.items():
        for key, entry in entries.items():
            speech = {"pcbnew": "key cad", "eeschema": "key cad schematic"}.get(app, CATALOG[app].spoken)
            if app == "pcbnew" and (key in SHARED or entry.preference_path):
                speech = "key cad p c b editor"
            topic = entry.title.lower().replace("3d", "three d")
            words[f"open {topic} in {speech}"] = f"Open {entry.title} in {NAMES[app]}"
    for app, label in (("chrome", "Chrome"), ("msedge", "Edge")):
        for topic in ("task manager", "find on page", "find bar", "settings", "downloads", "extensions", "favorites", "bookmark manager", "bookmarks", "history", "browsing history",
                      "privacy settings", "appearance settings", "download settings", "site settings",
                      "camera settings", "microphone settings", "location settings", "notification settings",
                      "javascript settings", "image settings", "pop up settings"):
            if intent("Open " + topic, app + ".exe"):
                words[f"open {topic} in {label.lower()}"] = f"Open {topic} in {label}"
    return words


CHROME_SUBPAGES = ("Where can I manage search engines", "Where can I customize fonts",
                   "Show me site search shortcuts")
SITE_QUESTIONS = (
    "Which sites can use my camera", "Which sites can use my microphone",
    "Which sites can see my location", "Which sites can send me notifications",
)
CONTENT_STATUS = ("Is JavaScript enabled", "Are images allowed", "Are popups blocked")
CONTENT_QUESTIONS = (
    "Which sites can run JavaScript", "Which sites can show images", "Which sites can show popups",
)


def follow_up_commands():
    """Speak one goal without repeating the app. The panel still checks window scope."""
    commands = {}
    for text in purpose_commands().values():
        if " then " in text:
            continue
        request = text.rsplit(" in ", 1)[0]
        if request.startswith("Where can I "):
            topic = "where to " + request.removeprefix("Where can I ")
        elif request.startswith("Show me "):
            topic = request.removeprefix("Show me ")
        elif request.startswith("Which sites "):
            topic = request.lower()
        else:
            continue
        command = "Now show me " + topic
        commands[command.lower().replace("javascript", "java script")] = command
    for topic in ("the files changed with Git", "the files changed with Git then open Output",
                  "the keys for commands", "the toolbar themes", "how to reduce battery usage"):
        command = "Now show me " + topic
        commands[command.lower()] = command
    return commands


def purpose_commands():
    """Common spoken goals must resolve to complete, verified routes without model access."""
    phrases = []
    for name in ("Chrome", "Edge"):
        for request in ("Show me where downloads go", "Show me which tabs are using the most memory",
                        "Show me where to change the font size", "Show me how to restore my tabs"):
            phrases.append(request + " in " + name)
    phrases.extend(question + " in Chrome" for question in SITE_QUESTIONS + CONTENT_QUESTIONS + CHROME_SUBPAGES)
    phrases.extend("Where can I manage " + topic + " permissions in Chrome"
                   for topic in ("site", "camera", "microphone", "location", "notification"))
    phrases.extend(("Show me compiler warnings in VS Code", "Show me local changes in VS Code",
                    "Show me where to find keyboard shortcuts in VS Code",
                    "Show me where downloads go in Chrome then show me compiler warnings in VS Code",
                    "Show me where downloads go in Chrome then show me local changes in VS Code",
                    "Show me where to use landscape mode in Word",
                    "Show me where to keep the first row visible in Excel",
                    "Show me where to change slide dimensions in PowerPoint",
                    "Where can I reduce audio latency in Audacity",
                    "Where can I reduce latency for audio recordings in Audacity",
                    "Where can I lower recording latency in Audacity",
                    "Where can I reduce playback latency in Audacity",
                    "Where can I adjust the buffer size in Audacity",
                    "Where can I change the sample rate in Audacity",
                    "Where can I choose my microphone in Audacity",
                    "Where can I choose my headphones in Audacity",
                    "Where can I change keyboard shortcuts in Audacity",
                    "Where can I change page orientation in Word",
                    "Where can I insert page numbers in Word",
                    "Where can I change the paper size in Word",
                    "Where can I add a table of contents in Word",
                    "Where can I freeze the top row in Excel",
                    "Where can I highlight duplicate values in Excel",
                    "Where can I change the slide size in PowerPoint",
                    "Where can I align objects in PowerPoint",
                    "Where can I fix subtitle delay in VLC",
                    "Where can I adjust audio sync in VLC",
                    "Where can I change my toolbar layout in VLC",
                    "Show me which codec this video uses in VLC",
                    "Where can I change video effects in VLC",
                    "Where can I change the editor font size in VS Code",
                    "Show me my uncommitted changes in VS Code",
                    "Show me extension logs in VS Code",
                    "Show me where to search across all files in VS Code"))
    words = {}
    for phrase in phrases:
        spoken = phrase.lower().replace("powerpoint", "power point").replace(" in vlc", " in v l c")
        spoken = spoken.replace("javascript", "java script")
        words[spoken] = phrase
        if spoken.endswith(" in vs code") and len(spoken.replace("vs code", "visual studio code")) <= 80:
            words[spoken.replace("vs code", "visual studio code")] = phrase
    for spoken, editor in (("key cad p c b editor", "PCB Editor"), ("key cad schematic", "Schematic Editor")):
        for goal in ("keyboard shortcuts", "the grid spacing", "colors"):
            words[f"where can i change {goal} in {spoken}"] = f"Where can I change {goal} in KiCad {editor}?"
    return words


WEB_SPOKEN = {"ChatGPT": "chat g p t", "GitHub": "git hub", "GitLab": "git lab",
              "OneDrive": "one drive", "Microsoft 365": "microsoft three sixty five"}


def site_commands(browser):
    from .websites import SITES
    suffixes = (" in Chrome", " in Edge") if browser == "named" else ("",)
    return {"open " + WEB_SPOKEN.get(site, site.lower()) + suffix.lower():
            "Open " + site + suffix for suffix in suffixes for site in SITES}


def documentation_commands(browser):
    forms = {"python docs": "Python docs", "python docs then follow tutorial": "Python docs then follow Tutorial",
             "vs code docs": "VS Code docs", "git hub docs": "GitHub docs",
             "key cad docs": "KiCad docs", "power toys docs": "PowerToys docs"}
    suffixes = (" in Chrome", " in Edge") if browser == "named" else ("",)
    return {"open " + key + suffix.lower(): "Open " + title + suffix
            for suffix in suffixes for key, title in forms.items()}


def guide_questions(browser):
    forms = (
        ("open python docs then follow tutorial then find how to use loops",
         "Open Python docs then follow Tutorial then find how to use loops"),
        ("open python docs and find how to repeat a block of code",
         "Open Python docs and find how to repeat a block of code"),
        ("in the vs code docs how do i remap keys", "In the VS Code docs, how do I remap keys"),
        ("in the f l studio manual how do i reduce audio latency",
         "In the FL Studio manual, how do I reduce audio latency"),
    )
    suffixes = (" in Chrome", " in Edge") if browser == "named" else ("",)
    return {phrase + suffix.lower(): command + suffix for phrase, command in forms for suffix in suffixes}


def topic_commands(browser):
    forms = {
        "find for loops in the python docs": "Find for loops in the Python docs",
        "find how to handle errors in the python docs": "Find how to handle errors in the Python docs",
        "find window layouts in the power toys docs": "Find window layouts in the PowerToys docs",
        "find keyboard shortcuts in the vs code docs": "Find keyboard shortcuts in the VS Code docs",
        "find piano roll in the f l studio manual": "Find piano roll in the FL Studio manual",
        "find layer masks in the photoshop docs": "Find layer masks in the Photoshop docs",
    }
    if browser == "named":
        forms.update({
            "show me how to debug python in vs code with docs": "Show me how to debug Python in VS Code with docs",
            "open keyboard shortcuts in vs code with docs": "Open keyboard shortcuts in VS Code with docs",
            "open source control in vs code with docs": "Open source control in VS Code with docs",
            "open board statistics in key cad p c b editor with docs": "Open board statistics in KiCad PCB Editor with docs",
        })
    suffixes = (" in Chrome", " in Edge") if browser == "named" else ("",)
    return {phrase + suffix.lower(): command + suffix for phrase, command in forms.items() for suffix in suffixes}


def desktop_tab_commands():
    """A fixed vocabulary for a picked desktop app. Never pass live labels to speech recognition."""
    requests = [f"Open the {name} tab" for name in (
        "General", "Playback", "Recording", "Advanced", "Display", "Audio", "Video", "Settings", "Options")]
    requests.extend(f"Open the tab with the {name}" for name in (
        "Monitor button", "Zoom in button", "Channels button", "Mute checkbox", "Preview button", "Search button",
        "Portrait radio button", "Landscape radio button"))
    requests.extend(("Open the tab where Mute is checked",
                     "Open the tab where Mute is unchecked",
                     "Open the tab where the Landscape radio button is selected",
                     "Compare the Mute checkbox on the Playback and Recording tabs",
                     "Is Mute checked on the Recording tab",
                     "Where is the Monitor button on the Recording tab",
                     "Find out if the Mute checkbox is checked on the Playback tab",
                     "Find the Monitor button on the Recording tab",
                     "Find and turn on gridlines on the Display tab",
                     "Find out if the Mute checkbox is checked",
                     "Find out whether the Landscape radio button is selected",
                     "Find out whether the Portrait radio button is selected"))
    requests.extend(f"Find and turn {state} {name}" for name in
                    ("gridlines", "word wrap", "line numbers", "the ruler") for state in ("on", "off"))
    requests.extend(f"Find a setting to {purpose}" for purpose in (
        "make long lines fit in the editor", "show spreadsheet cell boundaries",
        "show the measuring scale", "hide the panel on the side", "show the document outline"))
    requests.extend("Open the tab where I can " + goal for goal in (
        "make things bigger", "make things smaller", "undo the last change", "refresh the page",
        "open settings", "get help", "print the document", "find text"))
    return {text.lower(): text for text in requests}


def passage_commands(browser):
    """Public examples only. No page content or live titles in the grammar."""
    examples = {
        "shipping details": "orders", "delivery time": "shipping",
        "system requirements": "downloads", "installation": "documentation",
        "getting started": "documentation", "keyboard shortcuts": "help",
        "release notes": "downloads", "known issues": "release notes",
        "action items": "meeting notes", "agenda": "meeting notes",
    }
    for suffix in ((" in Chrome", " in Edge") if browser == "named" else ("",)):
        yield ("find the last occurrence of action items in the meeting notes tab" + suffix.lower(),
               'Find the last occurrence of "action items" in the meeting notes tab' + suffix)
        for scope in ("on this page", "in the documentation tab"):
            command = f"Go to the installation section {scope}{suffix}"
            yield command.lower(), command
        for phrase, title in examples.items():
            for scope in ("on this page", f"in the {title} tab"):
                yield f"find {phrase} {scope}{suffix.lower()}", f'Find "{phrase}" {scope}{suffix}'


def title_commands(browser):
    """Only public names go into speech recognition. Never feed it a live tab list."""
    sites = ("YouTube", "Gmail", "Google Drive", "Google Docs", "Google Sheets", "Google Slides",
             "Google Calendar", "Google Maps", "Google Meet", "Google Photos", "Google Translate",
             "Outlook", "OneDrive", "Teams", "Bing", "Copilot", "ChatGPT", "Claude", "Gemini",
             "GitHub", "GitLab", "Stack Overflow", "Wikipedia", "Reddit", "Facebook", "Instagram",
             "LinkedIn", "WhatsApp", "Discord", "Slack", "Zoom", "Netflix", "Spotify", "Twitch",
             "Amazon", "Canva", "Figma", "Notion", "Trello", "Jira")
    suffixes = (" in Chrome", " in Edge") if browser == "named" else ("",)
    return {"switch to " + WEB_SPOKEN.get(site, site.lower()) + " tab" + suffix.lower():
            "Switch to " + site + " tab" + suffix for suffix in suffixes for site in sites}


def vocabulary(finder, *, ask=False, browser=None, routine_names=(), here_app=None, panel_names=()):
    """Keys are spoken forms. Values are ordinary panel requests, never action JSON."""
    if browser == "folder-answer":
        # Never reuse the broad command grammar or accept dictation for a clarification.
        from .explorer_goals import FOLDERS
        return {"in " + folder: folder for folder in sorted(FOLDERS)} | {"cancel": "cancel"}
    continuing = browser == "puzzle"
    if continuing:
        browser = "named"
    if finder:
        targets = {word: word for word in OPERATIONS if word != "abstain"}
    elif ask and browser == "named":
        # There is no selected tab strip to number or annotate. Keep the
        # explicit app and tab-title requests below, including in puzzle mode.
        targets = {}
    else:
        targets = {word + " tab": word + " tab" for word in ("first", "previous", "next", "last")}
        targets.update({"tab " + number: f"tab {i}" for i, number in enumerate(NUMBERS, 1)})
    phrases = {}
    for spoken, text in targets.items():
        if not finder:
            phrases[spoken] = text
        for prefix in PREFIXES:
            phrases[f"{prefix} {spoken}"] = f"{prefix} {text}"
            if not finder and spoken.endswith(" tab"):
                phrases[f"{prefix} the {spoken}"] = f"{prefix} {text}"
    if finder:
        for word in targets:
            phrases[f"show me the {word} button"] = f"point to the {word} button"
    else:
        if targets:
            phrases.update({"which tab": "status", "how many tabs": "status"})
        if ask:
            phrases.update(guide_vocabulary())
            menus = menu_vocabulary()
            if phrases.keys() & menus.keys():
                raise ProbeError("voice_engine")
            from .editors import IMAGES, DESTINATIONS, OFFICE
            if browser == "named":
                # An unscoped menu lookup requires a connected window. Use
                # that space for explicit, closed-vocabulary app requests.
                from .launch import CATALOG
                # The recognizer gets the local alias only. The panel resolves
                # the draft against the current records and session permissions.
                if type(routine_names) is not tuple or len(routine_names) > 12:
                    raise ProbeError("voice_engine")
                for name in routine_names:
                    if (type(name) is not str or len(name) > 32 or
                            not re.fullmatch("[a-zA-Z]+(?: [a-zA-Z]+){0,3}", name)):
                        raise ProbeError("voice_engine")
                    phrases["run routine " + name.lower()] = "Run routine " + name
                    phrases["if free ram exceeds eight gigabytes run routine " + name.lower()] = (
                        "If free RAM exceeds 8 GB, run routine " + name)
                for primary in routine_names:
                    for other in routine_names:
                        if primary.lower() == other.lower() or "otherwise" in (primary + " " + other).lower().split():
                            continue
                        spoken = f"if free ram exceeds eight gigabytes run {primary} otherwise {other}".lower()
                        if len(spoken) <= 80:
                            phrases[spoken] = (f"If free RAM exceeds 8 GB, run routine {primary}, "
                                               f"otherwise run routine {other}")
                tools = named_commands()
                phrases.update(tools)
                for name in ("Chrome", "Edge"):
                    phrases["where is find on page in " + name.lower()] = "Where is Find on page in " + name + "?"
                for spoken, command in tools.items():
                    phrase = spoken.rsplit(" in ", 1)[0]
                    phrases["now " + phrase] = "Now " + command.rsplit(" in ", 1)[0].replace("Open ", "open ", 1)
                phrases.update(purpose_commands())
                phrases.update(follow_up_commands())
                from .navigation import PERMISSION_FOLLOWUPS, PREVIOUS_VIEW
                from .chrome_status import FOLLOWUPS as switch_followups
                phrases.update((phrase.lower(), phrase) for phrase in switch_followups)
                phrases.update((phrase.lower(), phrase) for phrase in PERMISSION_FOLLOWUPS)
                phrases[PREVIOUS_VIEW.lower()] = PREVIOUS_VIEW
                from .workspace_plan import FOLLOW_UPS, LAUNCH_SPOKEN, REPEAT, SPOKEN
                phrases.update((phrase.lower(), phrase) for phrase in FOLLOW_UPS)
                phrases[REPEAT.lower()] = REPEAT
                phrases.update((phrase.lower(), phrase) for phrase in SPOKEN)
                if not continuing:
                    phrases.update((phrase.lower(), phrase) for phrase in LAUNCH_SPOKEN)
                from .system_status import CHECKS, SPOKEN as status_commands
                if not continuing:
                    phrases.update(CHECKS)
                phrases.update((phrase, phrase) for phrase in status_commands)
                from .settings_pages import vocabulary as settings_commands
                phrases.update((phrase, phrase) for phrase in settings_commands())
                from .powertoys import vocabulary as powertoys_commands
                phrases.update(powertoys_commands())
                from .explorer_goals import conversion_commands, vocabulary as explorer_commands
                phrases.update(explorer_commands())
                phrases.update((text.lower(), text) for text in conversion_commands())
                from .sudoku_image import SOURCES
                phrases.update((text.lower(), text) for text in SOURCES)
                for name in ("Chrome", "Edge"):
                    text = "Open and solve the Password Game in " + name
                    phrases[text.lower()] = text
                    for action in ("Open a hard Sudoku", "Open and solve a hard Sudoku",
                                   "Open a new Sudoku", "Open and solve a new Sudoku",
                                   "Open and solve Sudoku", "Open Sudoku", "Solve Sudoku", "Solve this Sudoku",
                                   "Check my Sudoku", "Sudoku hint", "Next Sudoku move", "Fix and solve Sudoku",
                                   "Fix Sudoku mistakes", "Resume Sudoku", "Undo Sudoku"):
                        text = action + " in " + name
                        phrases[text.lower()] = text
                if continuing:
                    phrases.update({"check my sudoku": "Check my Sudoku", "sudoku hint": "Sudoku hint",
                                    "solve sudoku": "Solve Sudoku", "solve this sudoku": "Solve this Sudoku",
                                    "fix and solve sudoku": "Fix and solve Sudoku", "fix sudoku mistakes": "Fix Sudoku mistakes",
                                    "next sudoku move": "Next Sudoku move", "resume sudoku": "Resume Sudoku", "undo sudoku": "Undo Sudoku"})
                from .app_switch import spoken_tools, voice_commands
                phrases.update(voice_commands())
                phrases.update(spoken_tools())
                for app in CATALOG.values():
                    for verb in ("open", "start"):
                        phrases[verb + " " + app.spoken] = "Open " + app.title
                    for other in CATALOG.values():
                        if other != app:
                            pair = f"open {app.spoken} and {other.spoken}"
                            phrases[pair] = f"Open {app.title} and {other.title}"
                            if "vs code" in pair:
                                phrases[pair.replace("vs code", "visual studio code")] = phrases[pair]
                    for name in app.aliases:
                        if name.startswith(("google ", "microsoft ", "visual studio ")):
                            phrases["open " + name] = "Open " + app.title
                for spoken, command in tools.items():
                    phrase, _, app = spoken.rpartition(" in ")
                    action, _, target = command.rpartition(" in ")
                    phrases[f"open {app} then {phrase}"] = f"Open {target} then {action}"
                    if target in OFFICE.values() or target == "VLC":
                        verb = "are" if action.endswith("s") else "is"
                        for article in ("", "the "):
                            question = f"where {verb} {article}" + spoken.removeprefix("open ")
                            phrases[question] = f"Where {verb} {article}" + command.removeprefix("Open ") + "?"
                for first, second in (("VS Code", "Chrome"), ("Chrome", "VS Code"), ("VS Code", "Edge"),
                                      ("Edge", "VS Code"), ("Word", "Excel"), ("Excel", "Word")):
                    command = f"Open {first} and {second} then switch back to {first}"
                    phrases[command.lower()] = command
                    if "VS Code" in command:
                        phrases[command.lower().replace("vs code", "visual studio code")] = command
                    for view in {"Chrome": ("Downloads", "Extensions"), "Edge": ("Extensions",),
                                 "VS Code": ("Search", "Source Control", "Problems")}.get(first, ()):
                        visit = command + " and open " + view
                        phrases[visit.lower()] = visit
                        spoken = visit.lower().replace("vs code", "visual studio code")
                        if len(spoken) <= 80:
                            phrases[spoken] = visit
                phrases["open downloads in chrome then select the newest p d f in downloads"] = (
                    "Open Downloads in Chrome then select the newest PDF in Downloads")
                phrases["open chrome to investigate missing downloads then find newest p d f in downloads"] = (
                    "Open Chrome to investigate missing downloads then select the newest PDF in Downloads")
                phrases["open chrome then show me my latest screenshot"] = "Open Chrome then show me my latest screenshot"
                for first in ("open search in vs code", "open downloads in chrome", "open settings in edge"):
                    for second in ("open task manager in chrome", "open search in vs code", "open settings in edge"):
                        if first.rpartition(" in ")[-1] != second.rpartition(" in ")[-1]:
                            phrases[first+" and "+second] = tools[first]+" then "+tools[second]
            else:
                phrases.update(menus)
            if browser in ("named", "chrome.exe", "msedge.exe"):
                if not continuing:
                    for suffix in ((" in Chrome", " in Edge") if browser == "named" else ("",)):
                        question = "Where is my browsing history" + suffix
                        phrases[question.lower()] = question + "?"
                if browser in ("named", "chrome.exe") and not continuing:
                    from itertools import permutations
                    from .chrome_intent import SPOKEN as behavior_questions
                    from .chrome_status import CONDITIONAL_SPOKEN, SPOKEN as switch_questions
                    phrases.update((q.lower(), q) for q in behavior_questions)
                    names = ("camera", "microphone", "location", "notification")
                    if browser == "named":
                        phrases.update((q.lower(), q) for q in CONDITIONAL_SPOKEN)
                        for topic in ("JavaScript", "images", "popups"):
                            for state in ("allowed", "blocked"):
                                prompt = f"Check {topic} in Chrome then if {state} open Search in VS Code"
                                phrases[prompt.lower()] = prompt
                    for question in CONTENT_STATUS + switch_questions:
                        prompt = question + (" in Chrome" if browser == "named" else "")
                        phrases[prompt.lower()] = prompt
                    for device in (*names, *(" and ".join(pair) for pair in permutations(names, 2))):
                        devices = f"Check {device} permissions" + (" in Chrome" if browser == "named" else "")
                        phrases[devices.lower()] = devices
                if not continuing:
                    phrases.update(passage_commands(browser))
                    for direction in ("next", "previous"):
                        prompt = "Find the " + direction + " one"
                        phrases[prompt.lower()] = prompt
                phrases.update(title_commands(browser))
                for suffix in ((" in Chrome", " in Edge") if browser == "named" else ("",)):
                    for position in ("next", "previous", "second"):
                        for site in ("GitHub", "YouTube", "Google Docs", "Gmail"):
                            spoken = WEB_SPOKEN.get(site, site.lower())
                            phrases[f"switch to the {position} {spoken} tab{suffix.lower()}"] = (
                                f"Switch to the {position} {site} tab{suffix}")
                if browser == "named" and not continuing:
                    for name in ("Chrome", "Edge"):
                        for spoken, site in (("git hub", "GitHub"), ("you tube", "YouTube")):
                            phrases[f"switch to {spoken} tab across {name.lower()} windows"] = (
                                f"Switch to {site} tab across {name} windows")
                            phrases[f"switch to {spoken} tab or open it in {name.lower()}"] = (
                                f"Switch to {site} tab or open it in {name}")
                phrases.update(site_commands(browser))
                phrases.update(documentation_commands(browser))
                phrases.update(topic_commands(browser))
                phrases.update(guide_questions(browser))
            if browser == "desktop-tabs":
                phrases.update(desktop_tab_commands())
                phrases["reopen that menu"] = "Reopen that menu"
                phrases["open that menu again"] = "Open that menu again"
                from .menu_intent import VOICE as menu_questions
                from .menu_path import DISPLAY_OPTIONS, EDITABLE, PANELS, VISIBLE_ITEMS, _custom_panel
                if (type(panel_names) is not tuple or len(panel_names) > 8 or
                        any(type(name) is not str or not _custom_panel(name) for name in panel_names)):
                    raise ProbeError("voice_engine")
                for item in (*PANELS, *(name.title() for name in panel_names)):
                    for verb in ("Open", "Show", "Hide"):
                        prompt = f"{verb} the {item} panel"
                        phrases[prompt.lower()] = prompt
                phrases.update((question.lower(), question) for question in menu_questions)
                for prompt in ("Wrap long lines", "Stop wrapping long lines"):
                    phrases[prompt.lower()] = prompt
                for item in VISIBLE_ITEMS:
                    for verb in ("Show", "Hide"):
                        prompt = f"{verb} {item} in this window"
                        phrases[prompt.lower()] = prompt
                for pronoun in ("it", "that"):
                    for value in ("on", "off"):
                        for prefix in ("Turn", "Now turn"):
                            prompt = f"{prefix} {pronoun} {value}"
                            phrases[prompt.lower()] = prompt
                for option in EDITABLE:
                    for value in ("on", "off"):
                        prompt = f"Turn {value} {option} in the menu"
                        phrases[prompt.lower()] = prompt
                for option in DISPLAY_OPTIONS:
                    verb = "Are" if option in ("Grid Lines", "Line Numbers", "Guides", "Indent Guides") else "Is"
                    for prompt in (f"Open the menu containing {option}", f"Which menu has {option}",
                                   f"Where is the {option} option", f"{verb} {option} on",
                                   f"{verb} {option} checked"):
                        phrases[prompt.lower()] = prompt
                for title in ("View", "Tools", "File", "Window", "Help"):
                    prompt = f"Open the {title} menu"
                    phrases[prompt.lower()] = prompt
                for title in ("Appearance", "Zoom", "Color Themes", "Export", "Options", "Audio Devices",
                              "Toolbars", "Panels", "Workspace", "Font Size", "Playback", "Layout"):
                    for verb in ("Where is", "Find", "Open"):
                        prompt = f"{verb} the {title} menu"
                        phrases[prompt.lower()] = prompt
                for child, parent in (("Appearance", "View"), ("Zoom", "View"), ("Export", "File"),
                                      ("Color Themes", "View"), ("Options", "Tools")):
                    prompt = f"Open the {child} submenu"
                    phrases[prompt.lower()] = prompt
                    prompt = f"Open the {child} submenu of {parent}"
                    phrases[prompt.lower()] = prompt
                for target in ("audio devices", "the sample rate", "the buffer size", "keyboard shortcuts",
                               "the Fonts page", "the Colors page under Display"):
                    text = "Now find " + target
                    phrases[text.lower()] = text
                for text in ("Open preferences", "Open app preferences", "Open app settings", "Where are the app settings"):
                    phrases[text.lower()] = text
                for page in ("Colors", "Units", "Fonts"):
                    text = f"Open preferences and find the {page} page under Display"
                    phrases[text.lower()] = text
            if browser in ("desktop-tabs", "pcbnew.exe", "eeschema.exe"):
                from .tree_goals import vocabulary as tree_commands
                from .page_goals import vocabulary as discovery_commands
                phrases.update(tree_commands())
                phrases.update(discovery_commands(browser))
                if browser != "desktop-tabs":
                    for phrase in ("open color settings", "where are the color settings", "open display options"):
                        phrases[phrase] = phrase.capitalize()
            if browser in IMAGES:
                for item in DESTINATIONS[IMAGES[browser]].values():
                    phrases["open " + item.title.lower().replace("3d", "three d")] = "Open " + item.title
            if browser == "vlc.exe":
                phrases.update({key.removesuffix(" in v l c"): text.removesuffix(" in VLC")
                                for key, text in purpose_commands().items() if key.endswith(" in v l c")})
            if browser in ("named", "audacity.exe") and not continuing:
                question = "What is my buffer length" + (" in Audacity" if browser == "named" else "")
                phrases[question.lower()] = question + "?"
            if browser == "audacity.exe":
                phrases.update({key.removesuffix(" in audacity"): text.removesuffix(" in Audacity")
                                for key, text in purpose_commands().items() if key.endswith(" in audacity")})
                for phrase in ("open preferences and find the buffer size", "open preferences to reduce audio latency"):
                    phrases[phrase] = phrase.capitalize()
            if browser in ("code.exe", "chrome.exe"):
                from .display_turn import FOLLOW, SPOKEN
                for phrase in (*SPOKEN[browser], *FOLLOW):
                    phrases[phrase.lower()] = phrase
            if browser == "code.exe":
                from .code_appearance import COMMANDS, LAYOUT_PHRASES
                phrases.update((phrase.lower(), phrase) for phrase in LAYOUT_PHRASES)
                for phrase in COMMANDS:
                    phrases[phrase] = phrase.capitalize().replace("vs code", "VS Code")
                for verb in ("Open", "Close", "Show", "Hide"):
                    for name in ("side bar", "panel"):
                        prompt = f"{verb} the {name}"
                        phrases[prompt.lower()] = prompt
            if browser in ("chrome.exe", "msedge.exe"):
                from .rule_play import COMMANDS as opening_commands
                for phrase in opening_commands:
                    phrases[phrase] = phrase.capitalize()
                from .navigation import SECTIONS, intent
                if browser == "chrome.exe":
                    from .chrome_appearance import COMMANDS, paired_phrases
                    phrases.update((question.lower().replace("javascript", "java script"), question)
                                   for question in SITE_QUESTIONS + CONTENT_QUESTIONS)
                    phrases.update((text.lower(), text) for text in CHROME_SUBPAGES)
                    for topic in ("site search", "search engines", "font settings", "customize fonts"):
                        phrases["open " + topic] = "Open " + topic
                    for phrase in (*COMMANDS, *paired_phrases()):
                        phrases[phrase] = phrase.capitalize()
                phrases.update({"solve this sudoku": "Solve this Sudoku", "solve sudoku": "Solve Sudoku",
                                "check my sudoku": "Check my Sudoku", "sudoku hint": "Sudoku hint",
                                "fix and solve sudoku": "Fix and solve Sudoku", "fix sudoku mistakes": "Fix Sudoku mistakes",
                                "next sudoku move": "Next Sudoku move", "resume sudoku": "Resume Sudoku", "undo sudoku": "Undo Sudoku"})
                app = "chrome" if browser == "chrome.exe" else "edge"
                phrases["where is find on page"] = "Where is Find on page?"
                topics = [entry[0].lower().replace("-", " ").removesuffix(" settings") + " settings" for entry in SECTIONS.values()]
                for topic in topics:
                    if intent("Open " + topic, browser):
                        phrases["open " + topic] = "Open " + topic
                        question = f"where are the {topic} in {app}"
                        phrases[question] = question.capitalize() + "?"
                for topic in ("task manager", "find on page", "find bar", "extensions", "browser settings", "downloads", "favorites", "bookmark manager", "bookmarks", "history", "browsing history"):
                    if intent("Open " + topic, browser):
                        phrases["open " + topic] = "Open " + topic
    # An existing puzzle session also uses the named grammar but has its own target binding.
    if here_app is not None and ask is True and not finder and browser == "named" and not continuing:
        from .here_commands import commands
        scoped = commands(here_app)
        if here_app in ("chrome", "msedge"):
            scoped.update((text.lower(), text) for text in PUZZLE_HERE)
        if phrases.keys() & scoped.keys():
            raise ProbeError("voice_engine")
        phrases.update(scoped)
    return phrases


@dataclass(frozen=True, repr=False)
class Draft:
    text: str | None
    outcome: str
    audio_ms: int
    finish_ms: float
    streaming: bool
    review_only: bool = False


def grammar_frame(phrases):
    """Length-prefixed ASCII before PCM. Preserve the reply index order."""
    if not 2 <= len(phrases) <= MAX_PHRASES or any(
            not re.fullmatch("[a-z ]{2,80}", word) or not word.strip() for word in phrases):
        raise ProbeError("voice_engine")
    payload = "|".join(phrases).encode("ascii")
    if len(phrases) > MAX_ENTRIES or len(payload) > MAX_GRAMMAR_BYTES:
        # Encode a leading prefix and common app suffixes. Markers are outside the input
        # alphabet. SpeechBridge reconstructs the same phrases in order.
        def compress(word):
            if word.startswith("switch to "):
                return "+" + word[10:].replace(" then open ", ":")
            for prefix, marker in (("where is the ", "~"), ("where are the ", "^"),
                                   ("where is ", "?"), ("open chrome ", "["), ("open edge ", "]"),
                                   ("open ", "!"),
                                   ("where are ", "@"),
                                   ("now open ", ">"), ("now show ", "<"),
                                   ("if free ram exceeds eight gigabytes run ", "="),
                                   ("if free ram exceeds ", "#")):
                if word.startswith(prefix):
                    return marker + word[len(prefix):]
            return word
        # Merge only adjacent, exact article variants in their original order.
        # SAPI already treats the article as optional for these pairs. The
        # bridge restores both entries before matching a recognition index.
        entries = []
        for word in map(compress, phrases):
            if (entries and word.startswith("+") and entries[-1].startswith("+")
                    and entries[-1].count(",") < 3 and len(entries[-1]) + len(word) <= 80):
                # Preserve recognition indices when the active editor also
                # needs its own commands and explicit rejection phrases.
                entries[-1] += "," + word[1:]
                continue
            if entries and word.startswith("="):
                # Consecutive routine choices share their entire condition
                # and first action. Keep every explicit fallback in order.
                head, sep, other = word.partition(" otherwise ")
                prior = entries[-1]
                if (sep and other.strip() and prior.startswith(head + sep)
                        and prior.count(",") < 2 and len(prior) + 1 + len(other) <= 80):
                    entries[-1] += "," + other
                    continue
            if entries and word[0] in "?@":
                full, pair = ("~", "$") if word[0] == "?" else ("^", "%")
                if entries[-1] == full + word[1:]:
                    entries[-1] = pair + word[1:]
                    continue
            entries.append(word)
        if len(entries) > MAX_ENTRIES:
            raise ProbeError("voice_engine")
        # Preserve word order and the existing frame limit when the full
        # named grammar includes both application guides and user routines.
        suffixes = (" in chrome", " in edge", " in key cad", " in key cad schematic")
        def compact_app(entry):
            for index, suffix in enumerate(suffixes):
                if entry.endswith(suffix) and len(entry) > len(suffix):
                    return entry[:-len(suffix)] + str(index)
            return entry
        payload = "|".join(map(compact_app, entries)).encode("ascii")
    if len(payload) > MAX_GRAMMAR_BYTES:
        raise ProbeError("voice_engine")
    return len(payload).to_bytes(4, "little") + payload


def decode(reply, phrases, minimum):
    if reply == b"abstain":
        return None
    match = re.fullmatch(rb"match (0|[1-9][0-9]{0,3}) ([0-9]{1,3})", reply)
    if not match or int(match[1]) >= len(phrases) or int(match[2]) > 100:
        raise ProbeError("voice_engine")
    return tuple(phrases.values())[int(match[1])] if int(match[2]) >= minimum else None


def decode_natural(reply, phrases, minimum, ask, confirm=None, *, browser="named"):
    """Only a confident, exact entry in the current grammar can use automatic actions."""
    from .advice import REVIEW, SENSITIVE
    if reply == b"abstain":
        return None, False
    match = re.fullmatch(rb"match (100|[1-9]?[0-9]) ([a-z]+(?:'[a-z]+)?(?: [a-z]+(?:'[a-z]+)?){0,23})", reply)
    if not match or len(match[2]) > 140:
        raise ProbeError("voice_engine")
    score, text = int(match[1]), match[2].decode("ascii")
    if text in phrases and ask and confirm and 50 <= score < max(minimum, 90):
        # Independently decode the whole utterance against the full Windows
        # grammar. Never suggest the candidate to that engine or substitute
        # its answer when the commands differ.
        if confirm() == phrases[text]:
            return phrases[text], False
    if score < minimum:
        return None, False
    if text in phrases:
        return phrases[text], score < 90
    if ask and browser == "desktop-tabs":
        # Unseen panel names are drafts. A verified menu result can add
        # the user's wording to this window's next recognition grammar.
        from .menu_path import panel_command
        if pane := panel_command(text):
            return ("Open" if pane.desired else "Hide") + " the " + pane.panel_title(), True
    # No dictation mode. Admit short navigation questions into the Ask field only.
    if (not ask or not re.match(r"(?:where|how|find|open|show|now show me|go to|switch to|take me to|which tab|which tabs) ", text)
            or SENSITIVE.search(text) or any(re.search(pattern, text) for _, pattern in REVIEW)
            or re.search(r"\b(?:approve|confirm|apply|run|execute|install|uninstall|type|paste|enter)\b", text)):
        return None, False
    if text.startswith("find ") and re.search(r"\b(?:on this page|in the .+ tab)\b", text):
        from .page_text import spoken_request
        command = spoken_request(text, None if browser == "named" else browser)
        return command, command is not None
    return re.sub(r"\bi\b", "I", text.capitalize()), True


def check(stop):
    if stop.is_set():
        raise ProbeError("voice_cancelled")


@contextmanager
def child(program, args, stop, seconds, *, isolated=False):
    """Watch the private pipe in both directions, including a stalled read or write."""
    check(stop)
    options = {}
    if isolated:
        root = os.environ["SystemRoot"]
        options.update(cwd=Path(program).parent, env=dict(SystemRoot=root, WINDIR=root,
                       PATH=str(Path(root) / "System32"), OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1"))
    with subprocess.Popen([program, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, **options) as proc:
        done = Event()
        deadline = time.monotonic() + seconds

        def watch():
            while not done.wait(.015):
                if stop.is_set() or time.monotonic() >= deadline:
                    if proc.poll() is None:
                        proc.kill()
                    return

        thread = Thread(target=watch, daemon=True, name="voice-watch")
        thread.start()
        try:
            yield proc
        finally:
            done.set()
            thread.join()
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=2)


@contextmanager
def microphone(program, focus, stop, update, badge=None):
    """Grant this capture child a single turn, with its own foreground checks."""
    options = (badge,) if badge in ("meter", "still", "folder-meter", "folder-still") else ()
    with child(program, (str(os.getpid()), str(focus), *options), stop, 8) as proc:
        check(stop)
        proc.stdin.write(b"once\n")
        proc.stdin.flush()
        if proc.stdout.read(1) != b"\x01":
            check(stop)
            raise ProbeError("voice_device")
        update("listening")
        try:
            yield iter(lambda: proc.stdout.read(640), b"")
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=.25)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
            update("processing")


def transcribe(program, source, finder, settings, stop, *, ask=False, browser=None, routine_names=(), pack_base=None, panel_names=(),
               run=None, here_app=None):
    """Feed the same frames to the endpoint and local recognizer while capture is active."""
    if browser == "folder-answer" and (ask or finder or routine_names):
        raise ProbeError("voice_cancelled")
    phrases = vocabulary(finder, ask=ask, browser=browser, routine_names=routine_names, here_app=here_app,
                         panel_names=panel_names)
    detector = Endpoint(silence_ms=settings["silence_ms"])
    detected = Event()
    natural = settings.get("vosk") is True
    replay = [] if natural and ask and not finder and run is not None else None

    def confirm():
        check(stop)
        try:
            with compiled_helper(run, "SpeechBridge") as bridge:
                return transcribe(bridge, lambda: nullcontext(iter(replay)), finder, dict(settings, vosk=False),
                                  stop, ask=ask, browser=browser, routine_names=routine_names, here_app=here_app,
                                  panel_names=panel_names).text
        except (ProbeError, OSError, subprocess.SubprocessError):
            check(stop)
            return None

    if natural:
        if os.name != "nt" or sys.maxsize <= 2**32 or not isinstance(pack_base, Path) or not pack_base.is_absolute():
            raise ProbeError("voice_pack")
        args = ("-I", "-B", "-S", Path(__file__).resolve().with_name("speech_worker.py"), pack_base)
        python = Path(sys.executable)
        if python.name.lower() == "pythonw.exe":
            python = python.with_name("python.exe")
        engine = child(python, args, stop, 16, isolated=True)
    else:
        # A constrained recognizer needs a rejection path for a missing
        # "here". Append non-command indices so existing indices never move.
        if phrases.get("solve sudoku here") == "Solve Sudoku here":
            for text in PUZZLE_HERE:
                phrases[text.lower().removesuffix(" here")] = None
            phrases.update({"solve this sudoku": None, "check sudoku": None})
        if here_app and ask is True and not finder and browser == "named":
            from .here_commands import missing_scope
            for text in tuple(missing_scope(here_app, phrases)):
                phrases.setdefault(text, None)
        header = grammar_frame(phrases)
        engine = child(program, (), stop, 16)
    with engine as proc:
        check(stop)
        if not natural:
            try:
                proc.stdin.write(header)
                proc.stdin.flush()
            except OSError:
                check(stop)
                raise ProbeError("voice_engine") from None
        if proc.stdout.readline(64).strip() != b"ready":
            check(stop)
            raise ProbeError("voice_pack" if natural else "voice_engine")
        reply = []

        def read():
            for line in iter(lambda: proc.stdout.readline(192), b""):
                if len(line) == 192 or len(reply) >= 1:
                    reply.append(b"invalid")
                    return
                if line.strip() == b"speech":
                    detected.set()
                else:
                    reply.append(line.strip())

        reader = Thread(target=read, daemon=True, name="speech-results")
        reader.start()
        try:
            check(stop)
            with source() as frames:
                for frame in frames:
                    check(stop)
                    if len(frame) != detector.size:
                        raise ProbeError("voice_device")
                    end = detector.feed(frame)
                    if replay is not None:
                        replay.append(frame)
                    proc.stdin.write(frame)
                    proc.stdin.flush()
                    if end is not None:
                        break
                ended = time.perf_counter()
                streaming = detected.is_set()
            check(stop)
            if detector.state is None:
                raise ProbeError("voice_device")
            proc.stdin.close()
            if proc.wait(timeout=4) != 0:
                check(stop)
                raise ProbeError("voice_engine")
            reader.join(timeout=1)
            check(stop)
            if reader.is_alive() or len(reply) != 1:
                raise ProbeError("voice_engine")
            text, review = None, False
            if detector.state == "end":
                if natural:
                    text, review = decode_natural(reply[0], phrases, settings["min_confidence"], ask and not finder,
                                                  confirm if replay is not None else None, browser=browser)
                else:
                    text = decode(reply[0], phrases, settings["min_confidence"])
            outcome = ("draft" if text else "abstain") if detector.state == "end" else detector.state
            return Draft(text, outcome, detector.elapsed, round((time.perf_counter()-ended)*1000, 3), streaming, review)
        finally:
            if replay is not None:
                replay.clear()
            if proc.poll() is None:
                proc.kill()
            reader.join(timeout=1)


def await_wake(program, phrase, focus, stop, update, badge=None):
    if not valid_phrase(phrase):
        raise ProbeError("voice_cancelled")
    options = ("still",) if badge in ("meter", "still") else ()
    with child(program, (str(os.getpid()), str(focus), *options), stop, 122) as proc:
        check(stop)
        proc.stdin.write(("arm " + phrase.lower() + "\n").encode("ascii"))
        proc.stdin.flush()
        if proc.stdout.readline(32).strip() != b"armed":
            check(stop)
            raise ProbeError("voice_device")
        update("armed")
        result = proc.stdout.readline(32).strip()
        check(stop)
        if result == b"expired":
            return False
        if result != b"awake" or proc.wait(timeout=2) != 0:
            raise ProbeError("voice_cancelled")
        update("awake")
        return True


def listen(run, config, *, approved=False, focus, finder, stop, update, wake=False, ask=False, browser=None,
           routine_names=(), progress=None, origin=None, here_app=None, panel_names=()):
    settings = config.get("voice", DEFAULTS)
    if (approved is not True or settings["activation"] != "once" or settings["device"] != "cpu"
            or (browser == "folder-answer" and (wake or ask or finder or routine_names))
            or type(focus) is not int or not 0 < focus < 2**63):
        raise ProbeError("voice_cancelled")
    check(stop)
    try:
        natural = settings.get("vosk") is True
        pack_base = None
        if natural:
            path = getattr(run, "preferences", None)
            if not isinstance(path, Path) or path.name != "config.local.yaml":
                raise ProbeError("voice_pack")
            pack_base = path.parent
        bridge = nullcontext() if natural else compiled_helper(run, "SpeechBridge")
        badge = None
        if settings.get("cursor_badge", True) is True:
            badge = "still" if config.get("overlay", {}).get("motion") == "instant" else "meter"
            if browser == "folder-answer":
                badge = "folder-" + badge
        with bridge as engine, compiled_helper(run, "VoiceInput") as device:
            if wake:
                with compiled_helper(run, "WakeBridge") as program:
                    if not await_wake(program, settings.get("wake_phrase", DEFAULTS["wake_phrase"]), focus, stop, update, badge):
                        return Draft(None, "timeout", 0, 0, False)
                check(stop)
            # Keep the original input boundary across the end of capture.
            with ExitStack() as pending:
                def stage(name):
                    update(name)
                    if (name == "processing" and badge and progress is not None and not stop.is_set()
                            and type(origin) is tuple and len(origin) == 2 and origin[1] == focus):
                        pending.enter_context(progress.recognizing(origin))

                result = transcribe(engine, lambda: microphone(device, focus, stop, stage, badge), finder, settings, stop,
                                    ask=ask, browser=browser, routine_names=routine_names, pack_base=pack_base,
                                    run=run, here_app=here_app, panel_names=panel_names)
        check(stop)
    except (OSError, subprocess.SubprocessError, ProbeError) as error:
        if stop.is_set() or str(error) == "voice_cancelled":
            run.emit(dict(event="voice", status="interrupted"))
            raise ProbeError("voice_cancelled") from None
        if isinstance(error, ProbeError):
            raise
        raise ProbeError("voice_engine") from None
    run.emit(dict(event="voice", status=result.outcome))
    return result
