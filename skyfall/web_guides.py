"""Follow user-named links on a public documentation site. No arbitrary addresses."""
from base64 import b64encode
from dataclasses import dataclass
import re

from .app_guide import public_topic
from .ollama import ProbeError
from .tab_titles import BROWSERS


# Root (always ends in /), optional initial document or None to omit
# the final slash on a guide's landing page. Only the root can supply an origin.
GUIDES = {
    "Python": ("docs.python.org/3/", ""),
    "VS Code": ("code.visualstudio.com/docs/", None),
    "Git": ("git-scm.com/docs/", None),
    "GitHub": ("docs.github.com/en/", None),
    "Rust": ("doc.rust-lang.org/book/", ""),
    "MDN": ("developer.mozilla.org/en-US/docs/Web/", None),
    "KiCad": ("docs.kicad.org/", ""),
    "PowerShell": ("learn.microsoft.com/en-us/powershell/", ""),
    "PowerToys": ("learn.microsoft.com/en-us/windows/powertoys/", ""),
    "Photoshop": ("helpx.adobe.com/photoshop/", "desktop.html"),
    "FL Studio": ("www.image-line.com/fl-studio-learning/fl-studio-online-manual/", None),
}
ALIASES = {key.lower(): key for key in GUIDES}
ALIASES.update({"visual studio code": "VS Code", "vscode": "VS Code", "git hub": "GitHub",
                "power toys": "PowerToys", "adobe photoshop": "Photoshop", "python 3": "Python"})
_START = re.compile(r"(open|visit|in|on) (?:the )?([a-z0-9 ]+?) (?:docs|documentation|manual)(.*)", re.I)
_STEP = re.compile(r"(?:follow|open) (?:the )?(?:link (?:to |called |for )?)?([a-z0-9]+(?:[ -][a-z0-9]+){0,8})", re.I)
_EXCLUDE = re.compile(r"\b(?:then|also|instead|ignore|open|follow|click|select|press|type|enter|send|execute|"
                      r"delete|upload|submit|email|password|account|my|phone|credit|personal|access key|"
                      r"sign in|log in|sign out|log out|pay|buy|download|downloads|chrome|edge|firefox|"
                      r"safari|brave|opera|vivaldi|run)\b|(?:\d[ -]*){5}", re.I)
# Only short documentation slugs, optional directory versions, HTML pages
# and heading fragments. No URL decoding, user info, query strings or dot steps.
_PATH = re.compile(r"(?:(?:[A-Za-z0-9_-]{1,80}|v?[0-9]{1,3}(?:\.[0-9]{1,3}){1,2})/){0,12}"
                   r"[A-Za-z0-9_-]{1,96}(?:\.html?|/)?(?:#[A-Za-z0-9_-]{1,80})?")
_RESERVED = re.compile(r"(?:^|/)(?:login|logout|sign-in|sign-out|signin|signout|auth|oauth|accounts?|"
                       r"users?|admin|redirect|download|downloads|register|billing|payment|checkout|"
                       r"delete|edit|upload|submit|raw)(?:[./#]|$)", re.I)


def _valid(label):
    return (type(label) is str and 2 <= len(label) <= 64 and public_topic(label) == label
            and re.fullmatch("[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+){0,8}", label) and not _EXCLUDE.search(label))


@dataclass(frozen=True, repr=False)
class Guide:
    app: str
    site: str
    steps: tuple = ()
    current: bool = False
    query = ""

    def __post_init__(self):
        if (self.app not in BROWSERS.values() or self.site not in GUIDES or type(self.steps) is not tuple
                or type(self.current) is not bool or (self.current and not self.steps)
                or len(self.steps) > 3 or not all(map(_valid, self.steps))):
            raise ValueError("Invalid guide")

    @property
    def count(self):
        return len(self.steps) + int(not self.current)

    @property
    def prefix(self):
        return "https://" + GUIDES[self.site][0]

    @property
    def url(self):
        start = GUIDES[self.site][1]
        return self.prefix.rstrip("/") if start is None else self.prefix + start

    def instruction(self):
        mode = "current" if self.current else "open"
        return f"guide {mode} {self.prefix} {self.url} {len(self.steps)}"


@dataclass(frozen=True, repr=False)
class Page:
    guide: Guide
    tail: str

    def __post_init__(self):
        if (type(self.guide) is not Guide or not self.guide.steps or type(self.tail) is not str
                or not 1 <= len(self.tail) <= 320 or not _PATH.fullmatch(self.tail) or _RESERVED.search(self.tail)):
            raise ValueError("Invalid documentation path")

    @property
    def url(self):
        return self.guide.prefix + self.tail


def request(command, app):
    if type(command) is not str or not command.isascii() or not command.isprintable() or len(command) > 240:
        return None
    match = _START.fullmatch(command)
    if not match or (site := ALIASES.get(match[2].lower())) is None:
        return None
    current = match[1].lower() in ("in", "on")
    tail = match[3]
    steps = []
    if tail:
        first = re.match(r",? " if current else r",? (?:and then |then |and )", tail, re.I)
        if not first:
            return None
        for part in re.split(r",? (?:and )?then ", tail[first.end():], flags=re.I):
            step = _STEP.fullmatch(part)
            if not step:
                return None
            steps.append(step[1])
    try:
        return Guide(app, site, tuple(steps), current)
    except ValueError:
        return None


def observe(guide, send, receive, activate, check, submit, progress):
    """The helper retains tab, document and link identity through each handoff."""
    def exchange(command):
        check()
        send(command)
        reply = receive()
        check()
        return reply

    failure = "unavailable"
    try:
        first = exchange(guide.instruction())
        if first == "wrong-guide":
            return "wrong_guide"
        if first != "ready":
            return failure
        activate()
        if exchange("check") != "stable":
            return "wrong_guide" if guide.current else failure
        seen = set()
        if not guide.current:
            check()
            submit(guide)
            failure = "guide_unverified"
            if exchange("observe") != "page":
                return failure
            seen.add(guide.url)
        for index, label in enumerate(guide.steps, start=int(not guide.current)):
            failure = "guide_missing"
            if progress:
                progress((index, guide.count, "Checking guide link"))
            reply = exchange("find " + b64encode(label.encode("ascii")).decode("ascii"))
            if reply == "ambiguous":
                return "guide_ambiguous"
            if not reply.startswith("candidate "):
                return failure
            dest = Page(guide, reply[10:])
            if dest.url in seen or exchange("check " + dest.url) != "stable":
                return failure
            check()
            submit(dest)
            failure = "guide_unverified"
            if exchange("observe") != "page":
                return failure
            seen.add(dest.url)
        return "guide_opened"
    except (OSError, ProbeError, ValueError):
        return failure
