"""Follow named links or locate a topic within a verified documentation section."""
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


# Typed scopes can only narrow a visit on an already open documentation
# page. No site discovery, arbitrary URL, port, query or browser startup.
_SCOPE = re.compile(r"on ([a-z0-9.-]+(?:/[A-Za-z0-9_.-]+)*/?),? ((?:follow|find|how|where) .+)", re.I)
_PROJECT = r"(?!xn--)[a-z][a-z0-9-]{0,46}[a-z0-9]"
_DOC_HOST = re.compile(rf"(?:docs\.{_PROJECT}\.(?:org|io|dev|com|net)|{_PROJECT}\.readthedocs\.io)")
_SECTION = re.compile(r"(?:[a-zA-Z0-9][A-Za-z0-9_-]{0,47}|v?[0-9]{1,3}(?:\.[0-9]{1,3}){1,2})")
_PRIVATE = re.compile(r"(?:^|[/_.-])(?:dashboard|console|manage|settings|profile|password|tokens?|"
                      r"secrets?|private|session|invite|callback|redirect|connect|authorize|login|logout|"
                      r"delete|remove|submit|upload|download|billing|checkout|admin)(?:[/_.#-]|$)", re.I)


def _scope(site):
    if type(site) is not str or len(site) > 128 or not site.endswith("/"):
        return False
    host, *parts = site[:-1].split("/")
    return (host != "docs.google.com" and bool(_DOC_HOST.fullmatch(host)) and len(parts) <= 6
            and all(_SECTION.fullmatch(part) for part in parts)
            and not _RESERVED.search(site) and not _PRIVATE.search(site))


def _valid(label):
    return (type(label) is str and 2 <= len(label) <= 64 and public_topic(label) == label
            and re.fullmatch("[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+){0,8}", label) and not _EXCLUDE.search(label))


def valid_sections(via):
    return (type(via) is tuple and len(via) <= 2
            and all(_valid(s) and not re.search(r"\b(?:find|and|or)\b", s, re.I) for s in via)
            and len(set(s.lower() for s in via)) == len(via))


@dataclass(frozen=True, repr=False)
class Guide:
    app: str
    site: str
    steps: tuple = ()
    current: bool = False
    discover: bool = False
    via: tuple = ()
    query = ""

    def __post_init__(self):
        if (self.app not in BROWSERS.values() or type(self.site) is not str
                or (self.scoped and (not self.current or not _scope(self.site))) or type(self.steps) is not tuple
                or type(self.discover) is not bool or (self.discover and len(self.steps) != 1)
                or not valid_sections(self.via) or (self.via and not self.discover)
                or type(self.current) is not bool or (self.current and not self.steps)
                or len(self.steps) > 3 or not all(map(_valid, self.steps))):
            raise ValueError("Invalid guide")

    @property
    def scoped(self):
        return self.site not in GUIDES

    @property
    def count(self):
        return (3 if self.discover else len(self.steps)) + int(not self.current)

    @property
    def prefix(self):
        return "https://" + (self.site if self.scoped else GUIDES[self.site][0])

    @property
    def url(self):
        if self.scoped:
            return self.prefix
        start = GUIDES[self.site][1]
        return self.prefix.rstrip("/") if start is None else self.prefix + start

    def instruction(self):
        mode = "scoped" if self.scoped else "current" if self.current else "open"
        if self.discover:
            mode = "seek" if self.current else "start"
        via = f" {len(self.via)}" if self.via else ""
        return f"guide {mode} {self.prefix} {self.url} {self.count - int(not self.current)}{via}"


@dataclass(frozen=True, repr=False)
class Page:
    guide: Guide
    tail: str

    def __post_init__(self):
        if (type(self.guide) is not Guide or not self.guide.steps or type(self.tail) is not str
                or not 1 <= len(self.tail) <= 320 or not _PATH.fullmatch(self.tail) or _RESERVED.search(self.tail)
                or ((self.guide.scoped or self.guide.discover) and _PRIVATE.search(self.tail))):
            raise ValueError("Invalid documentation path")

    @property
    def url(self):
        return self.guide.prefix + self.tail


def request(command, app):
    if type(command) is not str or not command.isascii() or not command.isprintable() or len(command) > 240:
        return None
    match = _START.fullmatch(command)
    if match and (site := ALIASES.get(match[2].lower())) is not None:
        current = match[1].lower() in ("in", "on")
        tail = match[3]
    elif scoped := _SCOPE.fullmatch(command):
        host, _, section = scoped[1].partition("/")
        site = (host.lower() + "/" + section).rstrip("/") + "/"
        current, tail = True, " " + scoped[2]
    else:
        return None
    steps = []
    if tail:
        first = re.match(r",? " if current else r",? (?:and then |then |and )", tail, re.I)
        if not first:
            return None
        route = tail[first.end():]
        via = ()
        parts = re.split(r",? (?:and )?then ", route, flags=re.I)
        if len(parts) > 1 and parts[-1].lower().startswith(("find ", "how ", "where ")):
            for part in parts[:-1]:
                step = _STEP.fullmatch(part)
                if not step:
                    return None
                via += (step[1],)
            if not valid_sections(via):
                return None
            route = parts[-1]
        if route.lower().startswith(("find how to ", "how ", "where ")):
            from .guide_topics import discovery
            return discovery(app, site, current, route, via=via)
        if topic := re.fullmatch(r"find (.+)", route, re.I):
            if not _valid(topic[1]) or re.search(r"\b(?:find|and|or)\b", topic[1], re.I):
                return None
            try:
                return Guide(app, site, (topic[1],), current, discover=True, via=via)
            except ValueError:
                return None
        for part in parts:
            step = _STEP.fullmatch(part)
            if not step:
                return None
            steps.append(step[1])
    try:
        return Guide(app, site, tuple(steps), current)
    except ValueError:
        return None


def observe(guide, send, receive, activate, check, submit, progress, *, scroll_budget=0):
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
        # Each hop pursues the original request. A page cannot supply a new goal.
        labels = guide.via + guide.steps * (3 - len(guide.via)) if guide.discover else guide.steps
        first_search = int(not guide.current) + len(guide.via)
        alternate = None
        recovered = False
        for index, label in enumerate(labels, start=int(not guide.current)):
            failure = "guide_missing"
            searching = guide.discover and index >= first_search
            if progress:
                progress((index, guide.count, "Finding topic" if searching else "Checking guide link"))
            reply = exchange("find " + b64encode(label.encode("ascii")).decode("ascii"))
            # The helper can request one reveal per page. Authorize only a
            # validated, unvisited path. A scroll never grants a navigation.
            revealed = None
            if reply.startswith("reveal "):
                revealed = Page(guide, reply[7:])
                if revealed.url in seen:
                    return failure
                if scroll_budget <= 0:
                    return "limit"
                scroll_budget -= 1
                if progress:
                    progress((index, guide.count, "Scrolling to guide link"))
                reply = exchange("scroll")
            if reply == "ambiguous":
                return "guide_ambiguous"
            if revealed is None and guide.discover and reply == "present" and index == first_search:
                return "topic_reached"
            kind, _, tail = reply.partition(" ")
            branch = kind == "branch"
            if kind != "candidate" and not (branch and searching and index + 1 < guide.count):
                return failure
            dest = Page(guide, tail)
            if alternate is not None and dest.url != alternate.url:
                return failure
            alternate = None
            if ((revealed is not None and dest != revealed) or dest.url in seen or
                    exchange("check " + dest.url) != "stable"):
                return failure
            check()
            submit(dest)
            failure = "guide_unverified"
            result = exchange("observe")
            if (result.startswith("recover ") and searching and not recovered
                    and index + 1 < guide.count and scroll_budget > 0):
                alternate = Page(guide, result[8:])
                if alternate.url in seen or alternate.url == dest.url:
                    return failure
                if progress:
                    progress((index, guide.count, "Returning to guide"))
                scroll_budget -= 1
                if exchange("return") != "page":
                    return failure
                recovered = True
                seen.add(dest.url)
                continue
            if searching and not branch:
                return "topic_reached" if result == "found" else failure
            if result != "page":
                return failure
            seen.add(dest.url)
        return failure if guide.discover else "guide_opened"
    except (OSError, ProbeError, ValueError):
        return failure
