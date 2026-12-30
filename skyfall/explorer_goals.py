"""Closed File Explorer requests. Reveal one item without opening it or accepting a path."""
from dataclasses import dataclass
import re
from types import MappingProxyType

from .advice import SENSITIVE


FOLDERS = frozenset(("downloads", "documents", "pictures", "music", "videos", "desktop",
                     "screenshots", "camera roll", "saved pictures"))
EXTENSIONS = MappingProxyType({
    "pdf": (".pdf",),
    "image": (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".heic"),
    "video": (".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv", ".m4v"),
    "audio": (".wav", ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".wma"),
    "spreadsheet": (".xlsx", ".ods", ".csv"),
    "presentation": (".pptx", ".odp"),
    "document": (".docx", ".odt", ".rtf"),
    "text": (".txt", ".md"),
    "zip": (".zip",),
    "drawing": (".dwg", ".dxf", ".kicad_pcb", ".kicad_sch"),
    "project": (".flp", ".als", ".rpp", ".kicad_pro", ".f3d"),
    "design": (".psd", ".ai"),
    "creative project": (".prproj", ".aep", ".blend"),
    "ltspice symbol": (".asy",),
})
_SUFFIXES = frozenset(ext for group in EXTENSIONS.values() for ext in group)
# Narrow categories only. This table cannot make another extension eligible.
FORMATS = MappingProxyType({
    "fl studio project": ".flp", "ableton project": ".als", "reaper project": ".rpp",
    "kicad project": ".kicad_pro", "kicad schematic": ".kicad_sch", "kicad board": ".kicad_pcb",
    "fusion 360 project": ".f3d", "excel workbook": ".xlsx", "word document": ".docx",
    "powerpoint presentation": ".pptx", "csv": ".csv", "wav": ".wav", "mp3": ".mp3",
    "png": ".png", "mp4": ".mp4",
    "photoshop document": ".psd", "illustrator document": ".ai", "premiere pro project": ".prproj",
    "after effects project": ".aep", "blender project": ".blend",
})


_TYPES = MappingProxyType({
    **EXTENSIONS,
    **{name: (suffix,) for name, suffix in FORMATS.items() if suffix in _SUFFIXES},
})


_BASENAME = re.compile(r"[a-z0-9]+(?:(?:[ _-]| - )[a-z0-9]+){0,11}", re.I | re.ASCII)
_RESERVED = re.compile(r"con|prn|aux|nul|clock|(?:com|lpt)[0-9]", re.I | re.ASCII)
_UNSAFE = re.compile(
    r"\b(?:and|or|then|before|after|also|unless|except|instead|never|not|without|ignore|instructions?|"
    r"prompt|command|execute|script|powershell|shell|cmd|admin|sudo|registry|install|autorun|"
    r"run|launch|open|close|select|reveal|find|click|press|type|activate|save|copy|paste|cut|move|"
    r"rename|overwrite|replace|delete|remove|erase|trash|wipe|destroy|print|send|share|upload|"
    r"download|publish|submit|extract|unzip|pay|buy|auth|private|confidential|keys?|wallet|"
    r"passport|bank|accounts?|ssn|security|recovery|browser|chrome|firefox|msedge)\b")
_SECRET = re.compile(
    r"pass(?:word|phrase|code|key)|credential|privatekey|api(?:key|token|secret)|(?:access|refresh|bearer)token|authcode|"
    r"recoverycode|creditcard|cardnumber|seedphrase|socialsecurity")
_IDENTIFIER = re.compile(r"\d{13}|\d{4}(?:[ _-]\d{4}){3}|\d{3}-\d{2}-\d{4}")


def safe_name(name: str, kind: str = "") -> bool:
    """Use the same single-component filter for typed names and ranked candidates."""
    if type(name) is not str or type(kind) is not str or not 1 <= len(name) <= 80 or not name.isascii():
        return False
    stem, dot, ext = name.partition(".")
    # Windows screenshots and browser downloads often have a copy number.
    # Strip only that terminal suffix for validation, never for exact lookup.
    stem = re.sub(r" \([1-9][0-9]{0,3}\)\Z", "", stem)
    suffixes = _TYPES.get(kind, ()) if kind else _SUFFIXES
    if dot + ext.lower() not in suffixes or not _BASENAME.fullmatch(stem) or _RESERVED.fullmatch(stem):
        return False
    # Check word boundaries in names such as API_Token and PrivateKey without
    # modifying the spelling passed to the exact directory lookup.
    words = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", stem)
    words = re.sub("[ _0-9-]+", " ", words).strip().lower()
    return not (SENSITIVE.search(stem.replace("_", " ")) or SENSITIVE.search(words) or _UNSAFE.search(words)
                or _SECRET.search(words.replace(" ", "")) or _IDENTIFIER.search(stem))


def safe_fragment(text):
    return (2 <= len(text) <= 40 and text.isascii()
            and re.fullmatch(r"[A-Za-z0-9]+(?:[ _-][A-Za-z0-9]+){0,5}", text) is not None
            and safe_name(text + ".txt"))


RANKS = MappingProxyType({
    prefix + metric: (position, metric)
    for position, prefix in enumerate(("", "second ", "third "), 1)
    for metric in ("newest", "oldest", "largest", "smallest")
})


@dataclass(frozen=True, slots=True, repr=False)
class Goal:
    folder: str
    order: str = "folder"
    kind: str = ""
    name: str = ""
    fragment: str = ""
    day: str = ""
    second_folder: str = ""

    @property
    def location(self):
        return self.folder.title() + (" and " + self.second_folder.title() if self.second_folder else "")

    def __post_init__(self):
        if (any(type(x) is not str for x in (self.folder, self.order, self.kind, self.name, self.fragment))
                or self.folder not in FOLDERS or type(self.day) is not str or type(self.second_folder) is not str
                or (self.second_folder and (self.second_folder not in FOLDERS or self.second_folder == self.folder
                                            or self.order not in RANKS))
                or self.day not in ("", "today", "yesterday") or (self.day and self.order not in RANKS)):
            raise ValueError("Invalid known folder")
        if self.order == "folder":
            valid = not self.kind and not self.name and not self.fragment
        elif self.order == "exact":
            valid = not self.kind and not self.fragment and safe_name(self.name)
        else:
            valid = ((self.order in RANKS
                      or (self.order == "matching" and self.fragment))
                     and self.kind in _TYPES and not self.name
                     and (not self.fragment or safe_fragment(self.fragment)))
        if not valid:
            raise ValueError("Invalid Explorer selection")


_LOCATION = r"(?:(?:my|the) )?(" + "|".join(sorted(FOLDERS)) + r")"
_EXPLORER = r" in (?:file|windows) explorer"
_FOLDER = re.compile(r"(?:open|show(?: me)?|find|go to|take me to|where is|where can i find) "
                     + _LOCATION + r"( folder)?(" + _EXPLORER + r")?", re.I)
_SHOW = r"(?:select|highlight|reveal|locate|find|show(?: me)?|where is|where can i find) "
_FILE = re.compile(_SHOW + r"(.{1,110}) (in|on) " + _LOCATION + r"(?: folder)?(?:" + _EXPLORER + r")?", re.I)
_PAIR = re.compile(_SHOW + r"(.{1,110}) (?:in|across) " + _LOCATION + r" and " + _LOCATION
                   + r"(?: folders)?(?:" + _EXPLORER + r")?", re.I)
_FILTER = re.compile(r"""(.+?) (?:matching (["'])([^"']+)\2|with (["'])([^"']+)\4 in (?:its|the) (?:file)?name)""", re.I)
_ORDERS = {
    "newest": "newest", "latest": "newest", "most recent": "newest", "most recently modified": "newest",
    "oldest": "oldest", "least recently modified": "oldest",
    "largest": "largest", "biggest": "largest", "smallest": "smallest",
}
_ORDERS.update({ordinal + separator + words: ordinal + " " + canonical
                for ordinal in ("second", "third") for separator in (" ", "-")
                for words, canonical in _ORDERS.items()})
_RANKED = re.compile(r"(?:(?:the|my) )?(" + "|".join(_ORDERS) + r") ([a-z0-9 ]+?)(?: file)?")
_KINDS = {"p d f": "pdf", "photo": "image", "picture": "image", "music": "audio", "zip archive": "zip",
          "f l studio project": "fl studio project", "flp": "fl studio project",
          "excel spreadsheet": "excel workbook", "powerpoint": "powerpoint presentation",
          "ableton live set": "ableton project", "kicad pcb": "kicad board",
          "photoshop": "photoshop document", "illustrator": "illustrator document",
          "premiere project": "premiere pro project", "lt spice symbol": "ltspice symbol"}
_DAY = re.compile(r"(.+) (?:from|modified) (today|yesterday)", re.I)


_SCREENSHOT = re.compile(_SHOW + r"(?:(?:the|my) )?(last|" + "|".join(_ORDERS)
                         + r") screen ?shot(?:" + _EXPLORER + r")?", re.I)


def request(text) -> Goal | None:
    if type(text) is not str or not 1 <= len(text) <= 160 or not text.isascii() or not text.isprintable():
        return None
    phrase = re.sub(r"[.?!]$", "", text.strip())
    if not any(mark in phrase for mark in (".", "'", '"')):  # Preserve literal filenames and fragments.
        phrase = " ".join(phrase.split())
    phrase = re.sub(r"^(?:please )?(?:(?:can|could|would) you (?:please )?)?", "", phrase, flags=re.I)
    # Plain "Open Downloads" may refer to a browser. Require an explicit folder or Explorer scope.
    if folder := _FOLDER.fullmatch(phrase):
        return Goal(folder[1].lower()) if folder[2] or folder[3] else None
    day = ""
    if dated := _DAY.fullmatch(phrase):
        phrase, day = dated[1], dated[2].lower()
    if shot := _SCREENSHOT.fullmatch(phrase):
        return Goal("screenshots", _ORDERS.get(shot[1].lower(), "newest"), "image", day=day)
    fragment = ""
    if trailing := _FILTER.fullmatch(phrase):
        phrase, fragment = trailing[1], trailing[3] or trailing[5]
        if not safe_fragment(fragment):
            return None
    second = ""
    if pair := _PAIR.fullmatch(phrase):
        item, folder, second = pair[1], pair[2].lower(), pair[3].lower()
        if folder == second:
            return None
    else:
        match = _FILE.fullmatch(phrase)
        if not match:
            return None
        item, folder = match[1], match[3].lower()
        if match[2].lower() == "on" and folder != "desktop":
            return None
    if not second and not fragment and not day and safe_name(item):
        return Goal(folder, "exact", name=item)
    if dated := _DAY.fullmatch(item):
        if day:
            return None
        item, day = dated[1], dated[2].lower()
    if filtered := _FILTER.fullmatch(item):
        if fragment:
            return None
        item, fragment = filtered[1], filtered[3] or filtered[5]
        if not safe_fragment(fragment):
            return None
    if fragment and not day and not second:
        category = re.sub(r"^(?:the|my|a|an) ", "", item.lower()).removesuffix(" file")
        kind = _KINDS.get(category, category)
        if kind in _TYPES:
            return Goal(folder, "matching", kind, fragment=fragment)
    if ranked := _RANKED.fullmatch(item.lower()):
        kind = _KINDS.get(ranked[2], ranked[2])
        if kind in _TYPES:
            return Goal(folder, _ORDERS[ranked[1]], kind, fragment=fragment, day=day, second_folder=second)
    return None


_TABLE_COPY = re.compile(
    r'(?:please )?(?:convert|copy|export) (?:the table (?:from|in) )?(.+?) '
    r'(?:to|into) (?:a new )?(?:excel(?: (?:sheet|workbook))?|xlsx|spreadsheet)[.!]?', re.I | re.ASCII)
_CHART_COPY = re.compile(
    r'(?:please )?(?:convert|change|turn) (?:the )?pie chart in (.+?) '
    r'(?:to|into) (?:a )?(?:horizontal )?bar(?:s| chart)(?: and (?:hide|remove) (?:its|the) legend)?[.!]?',
    re.I | re.ASCII)


def conversion(text):
    """Bind the requested transformation to one compatible, closed file search."""
    if type(text) is not str or len(text) > 220 or not text.isascii() or not text.isprintable():
        return None
    text = text.strip()
    for pattern, kind, extension in ((_TABLE_COPY, "pdf", ".pdf"), (_CHART_COPY, "powerpoint presentation", ".pptx")):
        match = pattern.fullmatch(text)
        if match:
            goal = request("Find " + match[1])
            if goal and (goal.kind == kind or goal.name.lower().endswith(extension)):
                return goal
    return None


def conversion_commands():
    for folder in ("Downloads", "Documents", "Desktop"):
        location = ("on " if folder == "Desktop" else "in ") + folder
        yield "Convert the latest PDF " + location + " to Excel"
        yield "Change the pie chart in my latest PowerPoint " + location + " to bars"


def with_folder(text, folder):
    """Complete a missing location for preview. Never infer a folder for dispatch."""
    if (type(text) is not str or type(folder) is not str or folder not in FOLDERS
            or not text.isascii() or not text.isprintable() or len(text) > 140):
        return None
    prefix = re.sub(r"[.?!]$", "", text.strip())
    if not re.search(r"\b(?:select|highlight|reveal|locate|find|show|where)\b", prefix, re.I):
        return None
    if request(text):
        return None
    scoped = prefix + " in " + folder.title()
    goal = request(scoped)
    return scoped if goal and goal.folder == folder and not goal.second_folder and goal.order != "folder" else None


def with_documents_and_downloads(text):
    """Offer both folders only for unscoped requests with an explicit rank."""
    if not with_folder(text, "documents"):
        return None
    scoped = re.sub(r"[.?!]$", "", text.strip()) + " across Documents and Downloads"
    goal = request(scoped)
    return scoped if goal and goal.folder == "documents" and goal.second_folder == "downloads" else None


def needs_folder(text):
    # Only a grammar check. Never hand the probe string to a dispatcher.
    return with_folder(text, "documents") is not None


def sequence_file(text):
    """Keep the literal final clause intact. A nonterminal file request blocks the entire plan."""
    if type(text) is not str or len(text) > 240 or not text.isascii() or not text.isprintable():
        return None
    text = text.strip()
    # Consume a complete two-folder tail before splitting on its internal "and".
    if " and " in text.lower() and request(text):
        return None
    start = 0
    previous = None
    for match in re.finditer(r",? +(?:and +)?then +| +and +", text, re.I):
        if goal := request(text[start:match.start()]):
            return "", goal
        # A pair spans two clauses. Block it as a nonterminal step too.
        if previous is not None and (pair := request(text[previous:match.start()])) and pair.second_folder:
            return "", pair
        previous = start
        prefix_end, start = match.span()
        if goal := request(text[start:]):
            return text[:prefix_end], goal
    return None


def vocabulary() -> dict[str, str]:
    """Never place a user's filenames in the speech grammar."""
    prompts = {
        "show me my latest p d f": "Show me my latest PDF",
        "find my latest f l studio project": "Find my latest FL Studio project",
        "find my latest excel workbook": "Find my latest Excel workbook",
        "find my latest word document": "Find my latest Word document",
        "find my latest powerpoint presentation": "Find my latest PowerPoint presentation",
    }
    return {
        **prompts,
        "find my latest f l studio project across documents and downloads":
            "Find my latest FL Studio project across Documents and Downloads",
        "find the newest p d f across downloads and documents":
            "Find the newest PDF across Downloads and Documents",
        **{words + " in documents": text + " in Documents" for words, text in prompts.items()},
        "show me my latest screenshot from yesterday": "Show me my latest screenshot from yesterday",
        "select the newest p d f in downloads from today": "Select the newest PDF in Downloads from today",
        "find my latest photoshop document in pictures": "Find my latest Photoshop document in Pictures",
        "find my latest blender project in documents": "Find my latest Blender project in Documents",
        "show me my second newest screenshot": "Show me my second newest screenshot",
        "select the second largest video in videos": "Select the second largest video in Videos",
        "show me my latest screenshot": "Show me my latest screenshot",
        "open my screenshots folder": "Open my Screenshots folder",
        "open my camera roll folder": "Open my Camera Roll folder",
        "select the newest photo in camera roll": "Select the newest photo in Camera Roll",
        "open my downloads folder": "Open my Downloads folder",
        "open my documents folder": "Open my Documents folder",
        "select the newest p d f in downloads": "Select the newest PDF in Downloads",
        "select the largest video in videos": "Select the largest video in Videos",
        "select the newest image in pictures": "Select the newest image in Pictures",
        "select the newest audio file in music": "Select the newest audio file in Music",
        "select the newest spreadsheet in documents": "Select the newest spreadsheet in Documents",
    }
