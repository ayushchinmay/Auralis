"""Closed File Explorer requests. Reveal one item without opening it or accepting a path."""
from dataclasses import dataclass
import re
from types import MappingProxyType

from .advice import SENSITIVE


FOLDERS = frozenset(("downloads", "documents", "pictures", "music", "videos", "desktop"))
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
})
_SUFFIXES = frozenset(ext for group in EXTENSIONS.values() for ext in group)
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
    suffixes = EXTENSIONS.get(kind, ()) if kind else _SUFFIXES
    if dot + ext.lower() not in suffixes or not _BASENAME.fullmatch(stem) or _RESERVED.fullmatch(stem):
        return False
    # Check word boundaries in names such as API_Token and PrivateKey without
    # modifying the spelling passed to the exact directory lookup.
    words = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", stem)
    words = re.sub("[ _0-9-]+", " ", words).strip().lower()
    return not (SENSITIVE.search(stem.replace("_", " ")) or SENSITIVE.search(words) or _UNSAFE.search(words)
                or _SECRET.search(words.replace(" ", "")) or _IDENTIFIER.search(stem))


@dataclass(frozen=True, slots=True, repr=False)
class Goal:
    folder: str
    order: str = "folder"
    kind: str = ""
    name: str = ""

    def __post_init__(self):
        if (any(type(x) is not str for x in (self.folder, self.order, self.kind, self.name))
                or self.folder not in FOLDERS):
            raise ValueError("Invalid known folder")
        if self.order == "folder":
            valid = not self.kind and not self.name
        elif self.order == "exact":
            valid = not self.kind and safe_name(self.name)
        else:
            valid = (self.order in ("newest", "oldest", "largest", "smallest")
                     and self.kind in EXTENSIONS and not self.name)
        if not valid:
            raise ValueError("Invalid Explorer selection")


_LOCATION = r"(?:(?:my|the) )?(" + "|".join(sorted(FOLDERS)) + r")"
_EXPLORER = r" in (?:file|windows) explorer"
_FOLDER = re.compile(r"(?:open|show(?: me)?|find|go to|take me to|where is|where can i find) "
                     + _LOCATION + r"( folder)?(" + _EXPLORER + r")?", re.I)
_FILE = re.compile(r"(?:select|highlight|reveal|locate|find|show(?: me)?|where is|where can i find) "
                   r"(.{1,80}) (in|on) " + _LOCATION + r"(?: folder)?(?:" + _EXPLORER + r")?", re.I)
_ORDERS = {
    "newest": "newest", "latest": "newest", "most recent": "newest", "most recently modified": "newest",
    "oldest": "oldest", "least recently modified": "oldest",
    "largest": "largest", "biggest": "largest", "smallest": "smallest",
}
_RANKED = re.compile(r"(?:(?:the|my) )?(" + "|".join(_ORDERS) + r") ([a-z ]+?)(?: file)?")
_KINDS = {"p d f": "pdf", "photo": "image", "picture": "image", "music": "audio", "zip archive": "zip"}


def request(text) -> Goal | None:
    if type(text) is not str or not 1 <= len(text) <= 160 or not text.isascii() or not text.isprintable():
        return None
    phrase = re.sub(r"[.?!]$", "", text.strip())
    if "." not in phrase:  # Never collapse spaces inside a literal filename.
        phrase = " ".join(phrase.split())
    phrase = re.sub(r"^please ", "", phrase, flags=re.I)
    # Plain "Open Downloads" may refer to a browser. Require an explicit folder or Explorer scope.
    if folder := _FOLDER.fullmatch(phrase):
        return Goal(folder[1].lower()) if folder[2] or folder[3] else None
    match = _FILE.fullmatch(phrase)
    if not match:
        return None
    item, folder = match[1], match[3].lower()
    if match[2].lower() == "on" and folder != "desktop":
        return None
    if safe_name(item):
        return Goal(folder, "exact", name=item)
    if ranked := _RANKED.fullmatch(item.lower()):
        kind = _KINDS.get(ranked[2], ranked[2])
        if kind in EXTENSIONS:
            return Goal(folder, _ORDERS[ranked[1]], kind)
    return None


def vocabulary() -> dict[str, str]:
    """Never place a user's filenames in the speech grammar."""
    return {
        "open my downloads folder": "Open my Downloads folder",
        "open my documents folder": "Open my Documents folder",
        "select the newest p d f in downloads": "Select the newest PDF in Downloads",
        "select the largest video in videos": "Select the largest video in Videos",
        "select the newest image in pictures": "Select the newest image in Pictures",
        "select the newest audio file in music": "Select the newest audio file in Music",
        "select the newest spreadsheet in documents": "Select the newest spreadsheet in Documents",
    }
