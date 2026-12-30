"""Exact desktop settings paths and scoped discovery requests."""
from dataclasses import dataclass
import re

from . import meaning, tab_explore
from .advice import SENSITIVE


_LABEL = re.compile(r"[a-z][a-z0-9]*(?:[ -][a-z0-9]+){0,5}")
_REQUEST = re.compile(r"(?:please )?(?:open|where is|show(?: me)?|go to|select) (?:the )?(.+)")
_BLOCK = re.compile(
    r"\b(?:tree|items?|pages?|under|above|below|into|in|from|to|with|the|please|where|when|"
    r"either|both|nor|neither|if|also|plus|after|before|no|avoid|skip|first|last|next|previous|"
    r"open|select|show|hide|switch|navigate|close|exit|new|cancel|stop|start|change|modify|edit|"
    r"apply|save|load|turn|reset|disable|enable|unlock|remove|replace|discard|destroy|empty|"
    r"copy|paste|cut|print|undo|redo|uninstall|update|commands?|scripts?|override|bypass|invoke|"
    r"shutdown|shut down|restart|reboot|kill|quit|accept|deny|expand|collapse|connect|disconnect|"
    r"reply|post|invite|order|keys?|auth|pass|sign|accounts?|username|emails?|clipboard|wallet|ssn|"
    r"personal|card|credit|banking|payments?|permissions?|security|administrator|cmd|pwsh|"
    r"https?|www|url|website|browser|chrome|edge|firefox|explorer|tabs?|links?|buttons?|"
    r"task manager|address bar|downloads|bookmarks|history)\b")

# Image checks only narrow an existing picked-window grant. They cannot establish trust.
_EXCLUDED = frozenset("wt sh zsh fish wsl wslhost cmd pwsh hyper kitty putty edge tor arc zen "
                      "safari palemoon keeper enpass reg mmc control dism consent logonui "
                      "mshta msiexec rundll32 taskmgr msmpeng avp mstsc update searchhost".split())
_FAMILY = re.compile(
    r"browser|chrome|chromium|msedge|webview|firefox|waterfox|librewolf|brave|vivaldi|opera|duckduckgo|"
    r"explorer|shell|terminal|bash|mintty|alacritty|wezterm|conhost|console|xterm|wscript|cscript|"
    r"winlogon|startmenuexperiencehost|applicationframehost|systemsettings|regedit|regedt32|"
    r"credential|password|keepass|bitwarden|lastpass|dashlane|nordpass|protonpass|roboform|authenticator|vault|"
    r"install|setup|unins|updater|security|sechealth|defender|firewall|antivirus|malware|norton|"
    r"mcafee|kaspersky|avast|^eset|veracrypt|bitlocker|procexp|procmon")


def eligible(image) -> bool:
    if (type(image) is not str or not 5 <= len(image) <= 128 or not image.isascii()
            or not re.fullmatch(r"[a-z0-9][a-z0-9+_. -]*\.exe", image, re.I)
            or image[:-4].endswith((" ", ".")) or ".exe" in image[:-4].lower()):
        return False
    image = image.lower()
    stem = re.sub(r"[^a-z0-9]", "", image[:-4])
    return (image in ("pcbnew.exe", "eeschema.exe")
            or (tab_explore.eligible(image) and stem not in _EXCLUDED and not _FAMILY.search(stem)))


def _label(label):
    if (type(label) is not str or not 2 <= len(label) <= 48 or not _LABEL.fullmatch(label)
            or re.search(r"\d(?:[ -]?\d){3}", label) or SENSITIVE.search(label)):
        return False
    words = re.sub(r"[0-9-]+", " ", label).strip()
    return meaning.permitted(words) and not _BLOCK.search(words)


@dataclass(frozen=True, repr=False)
class Goal:
    labels: tuple[str, ...]

    def __post_init__(self):
        if type(self.labels) is not tuple or not 1 <= len(self.labels) <= 5 or not all(map(_label, self.labels)):
            raise ValueError("Invalid settings tree path")

    def command(self) -> str:
        return "Open settings tree " + " > ".join(label.title() for label in self.labels)


_KICAD = {"pcbnew.exe": "pcb editor", "eeschema.exe": "schematic editor"}
_PAGES = {"colors": "colors", "color settings": "colors", "color preferences": "colors",
          "colour settings": "colors", "display options": "display options"}

@dataclass(frozen=True)
class Dialog:
    def command(self) -> str:
        return "Open app preferences"


_DIALOG = re.compile(r"(?:please )?(?:open|show(?: me)?|where are|where can i find) (?:the )?"
                     r"(?:(?:app|application) (?:preferences|settings|options)|preferences)")
_MENU = re.compile(r"(?:please )?open (?:the )?(?:app )?(?:settings|preferences|options) "
                   r"(?:(?:and|then) (?:find|show me|open) (?:the )?(.+)|to (.+))")


def menu_body(text, image):
    """A picked window and an explicit request to open its settings are both required."""
    if (not eligible(image) or image.lower() in _KICAD or type(text) is not str or not text.isascii()
            or not text.isprintable() or len(text) > 180):
        return None
    phrase = re.sub(r"[.?!]$", "", " ".join(text.lower().split()))
    if phrase in ("open preferences and read sample rate and buffer size",
                  "open preferences and read buffer size and sample rate"):
        return "read sample rate and buffer size in preferences"
    if _DIALOG.fullmatch(phrase):
        return "dialog"
    match = _MENU.fullmatch(phrase)
    if not match:
        return None
    if match[2]:
        return "where can i " + match[2]
    if " page under " in match[1]:
        return "open " + match[1]
    return "find " + match[1] + " in settings"


def menu_command(goal):
    if type(goal) is Dialog:
        return goal.command()
    if type(goal) is Goal:
        return ("Open preferences and find the " + goal.labels[-1].title() + " page under " +
                " under ".join(name.title() for name in reversed(goal.labels[:-1])))
    if goal.read_audio:
        return "Open preferences and read sample rate and buffer size"
    if goal.control:
        return "Open preferences and find " + goal.command().removeprefix("Find ").removesuffix(" in preferences")
    title = goal.labels[0].title() + (" page" if len(goal.labels) == 1 else "")
    return "Open preferences and find " + title


def is_continuation(text):
    return (type(text) is str and len(text) <= 140 and text.isascii() and text.isprintable()
            and text.lstrip().lower().startswith("now "))


def _continuation(text, image):
    """A follow-up can search only the previously verified dialog."""
    from . import page_goals
    from .page_intent import Purpose
    if not eligible(image) or image.lower() in _KICAD or image.lower() == "audacity.exe":
        return None
    phrase = " ".join(text.lower().split())[4:]
    if phrase.startswith(("where ", "how ")):
        return page_goals.request(phrase, image)
    match = re.fullmatch(r"(?:open|show(?: me)?|find|go to) (?:the )?(.+)", phrase)
    if match:
        body = menu_body("Open preferences and find " + match[1], image)
        # The scope above was synthesized, not spoken. Do not reinterpret
        # an app follow-up like "Now open Search" as a literal control.
        goal = _destination(body, image, literal=False) if body else None
        if type(goal) in (Goal, page_goals.Search) or (type(goal) is Purpose and goal.control):
            return goal


def request(text, image=None):
    from . import page_goals
    if is_continuation(text):
        return _continuation(text, image)
    if body := menu_body(text, image):
        if body == "dialog":
            return Dialog()
        return _destination(body, image)
    return _path(text, image) or page_goals.request(text, image)


def _destination(body, image, *, literal=True):
    from . import page_goals
    if body.startswith("open "):
        path = _path(body, image)
        return path if path and len(path.labels) >= 2 and len(menu_command(path)) <= 180 else None
    return page_goals.request(body, image, literal=literal)


def _path(text, image=None) -> Goal | None:
    if type(text) is not str or not 1 <= len(text) <= 300 or not text.isascii() or not text.isprintable():
        return None
    phrase = " ".join(text.lower().split())
    if type(image) is str and image.lower() in _KICAD:
        local = re.fullmatch(r"(?:please )?(?:open|show(?: me)?|where (?:are|is)) (?:the )?([a-z ]+)[.?!]?", phrase)
        if local and local[1] in _PAGES:
            return Goal((_KICAD[image.lower()], _PAGES[local[1]]))
    match = _REQUEST.fullmatch(re.sub(r"[.?!]$", "", phrase))
    if not match:
        return None
    subject = match[1]
    if subject.startswith("settings tree "):
        labels = tuple(part.strip() for part in subject.removeprefix("settings tree ").split(">"))
    else:
        leaf, *parents = subject.split(" under ")
        if leaf.endswith(" tree item"):
            label = leaf.removesuffix(" tree item")
        elif parents and leaf.endswith(" page"):
            label = leaf.removesuffix(" page")
        else:
            return None
        labels = tuple(part.removeprefix("the ") for part in reversed(parents)) + (label,)
    try:
        return Goal(labels)
    except ValueError:
        return None


def vocabulary() -> dict[str, str]:
    """Only fixed public phrases enter speech recognition."""
    phrases = (
        "Open the Colors page under Appearance", "Open the Fonts page under Appearance",
        "Open the Colors page under Display", "Open the Units page under Display",
        "Open the Units page under Display under Preferences",
        "Open the Colors page under PCB Editor", "Open the Colors page under Schematic Editor",
        "Open the General tree item", "Open the Appearance tree item", "Open the Display tree item",
        "Open the Colors tree item", "Open the Hotkeys tree item",
    )
    return {text.lower(): text for text in phrases}
