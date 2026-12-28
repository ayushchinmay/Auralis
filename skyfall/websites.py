"""Explicit Windows web visits. Only the reviewed catalog can supply an origin."""
from base64 import b64encode
from contextlib import ExitStack
from dataclasses import dataclass
import os
import re
import subprocess
from urllib.parse import urlencode

from . import launch, named_window, target, web_guides
from .app_guide import public_topic
from .interruption import DispatchGuard
from .ollama import ProbeError
from .tab_titles import BROWSERS, SCOPE
from .windows import bundled_helpers, compiled_helper, helper_process


# Separate from offline guide entries. No tenant-specific or caller-supplied addresses.
SITES = {
    "Google": "www.google.com", "YouTube": "www.youtube.com", "Gmail": "mail.google.com",
    "Google Drive": "drive.google.com", "Google Docs": "docs.google.com/document",
    "Google Sheets": "docs.google.com/spreadsheets", "Google Slides": "docs.google.com/presentation",
    "Google Calendar": "calendar.google.com", "Google Maps": "www.google.com/maps",
    "Google Meet": "meet.google.com", "Google Photos": "photos.google.com",
    "Google Translate": "translate.google.com", "Microsoft 365": "www.microsoft365.com",
    "Outlook": "outlook.live.com", "OneDrive": "onedrive.live.com", "Teams": "teams.microsoft.com",
    "Bing": "www.bing.com", "Copilot": "copilot.microsoft.com", "ChatGPT": "chatgpt.com",
    "Claude": "claude.ai", "Gemini": "gemini.google.com", "Perplexity": "www.perplexity.ai",
    "GitHub": "github.com", "GitLab": "gitlab.com", "Stack Overflow": "stackoverflow.com",
    "Wikipedia": "www.wikipedia.org", "Reddit": "www.reddit.com", "Facebook": "www.facebook.com",
    "Instagram": "www.instagram.com", "X": "x.com", "LinkedIn": "www.linkedin.com",
    "WhatsApp": "web.whatsapp.com", "Discord": "discord.com", "Slack": "app.slack.com",
    "Zoom": "zoom.us", "Netflix": "www.netflix.com", "Prime Video": "www.primevideo.com",
    "Spotify": "open.spotify.com", "Twitch": "www.twitch.tv", "Amazon": "www.amazon.com",
    "eBay": "www.ebay.com", "Canva": "www.canva.com", "Figma": "www.figma.com",
    "Notion": "www.notion.so", "Trello": "trello.com", "Dropbox": "www.dropbox.com",
    "Adobe Acrobat": "acrobat.adobe.com", "Pinterest": "www.pinterest.com",
}
ALIASES = {name.lower(): name for name in SITES}
ALIASES.update({"google search": "Google", "microsoft teams": "Teams", "microsoft copilot": "Copilot",
                "outlook on the web": "Outlook", "twitter": "X", "git hub": "GitHub", "one drive": "OneDrive"})
SEARCH = {"Google": ("search", "q"), "Bing": ("search", "q"), "GitHub": ("search", "q"),
          "YouTube": ("results", "search_query"), "Wikipedia": ("w/index.php", "search"),
          "Stack Overflow": ("search", "q")}
KINDS = {"YouTube": "video", "Stack Overflow": "question"}
ORDINALS = ("first", "second", "third")
OPEN = re.compile(r"(?:open|visit|go to|take me to) ([a-z0-9 ]+?)(?: web| website)?(?: in a new tab)?")
LOOKUP = re.compile(r"search (?:(google|bing|youtube|github|wikipedia|stack overflow|the web) )?for (.+)", re.I | re.ASCII)
FOLLOW = re.compile(r"(.+?) (?:and|then) open (?:the )?(first|second|third) (video|question|result)", re.I | re.ASCII)
TITLE = re.compile(r"(.+?) (?:and|then) open (?:the )?(video|question|result) (?:titled|containing|about) (.+)",
                   re.I | re.ASCII)
DIRECT = re.compile(r"open (?:the )?(first|second|third) (youtube|stack overflow) (video|question|result) for (.+)",
                    re.I | re.ASCII)
UNSAFE = re.compile(r"\b(?:then|also|instead|ignore|open|run|send|delete|upload|submit|execute|"
                    r"email|password|account|my|phone|credit|personal|access key)\b|(?:\d[ -]*){5}|"
                    r"\bin (?:google |microsoft )?(?:edge|chrome|firefox|safari|brave|opera|vivaldi)\b", re.I)


@dataclass(frozen=True, repr=False)
class Visit:
    app: str
    site: str
    query: str = ""
    rank: int = 0
    title: str = ""

    def __post_init__(self):
        if self.app not in BROWSERS.values() or self.site not in SITES or type(self.query) is not str:
            raise ValueError("Invalid browser or site")
        if (type(self.rank) is not int or not 0 <= self.rank <= len(ORDINALS) or type(self.title) is not str
                or self.follow and (self.site not in KINDS or not self.query)):
            raise ValueError("Invalid result request")
        if self.title and (self.rank or not re.fullmatch(r"[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+){0,8}", self.title)
                           or len(self.title) > 64 or public_topic(self.title) != self.title or UNSAFE.search(self.title)):
            raise ValueError("Invalid result title")
        if self.query and (self.site not in SEARCH or not self.query.isascii() or
                           public_topic(self.query) != self.query or UNSAFE.search(self.query)
                           or not self.query[0].isalnum()):
            raise ValueError("Invalid search")

    @property
    def follow(self):
        return bool(self.rank or self.title)

    def instruction(self):
        if not self.follow:
            return self.url
        selector = "~" + b64encode(self.title.encode("ascii")).decode("ascii") if self.title else str(self.rank)
        return f"{KINDS[self.site]} {selector} {self.url}"

    @property
    def url(self):
        base = "https://" + SITES[self.site] + "/"
        if not self.query:
            return base
        route, parameter = SEARCH[self.site]
        return base + route + "?" + urlencode({parameter: self.query})


@dataclass(frozen=True, repr=False)
class Result:
    """Only a short validated content ID crosses from the search page."""
    search: Visit
    key: str

    def __post_init__(self):
        if type(self.search) is not Visit or not self.search.follow or type(self.key) is not str:
            raise ValueError("No reviewed result request")
        pattern = r"[a-zA-Z0-9_-]{11}" if self.search.site == "YouTube" else r"[1-9][0-9]{0,9}"
        if not re.fullmatch(pattern, self.key):
            raise ValueError("Invalid result ID")

    @property
    def url(self):
        if self.search.site == "YouTube":
            return "https://www.youtube.com/watch?v=" + self.key
        return "https://stackoverflow.com/questions/" + self.key + "/"


def _follow(app, provider, topic, position, kind, title=""):
    site = ALIASES[provider.lower()]
    if site in KINDS and kind.lower() in (KINDS[site], "result"):
        return Visit(app, site, topic, ORDINALS.index(position.lower()) + 1 if position else 0, title)


def request(text, image=None):
    if type(text) is not str or not text.isascii() or not text.isprintable() or len(text) > 240:
        return None
    length = len(text)
    text = " ".join(text.split()).removesuffix(".")
    if text.lower().startswith("please "):
        text = text[7:]
    scope = SCOPE.search(text.lower())
    app = BROWSERS[scope[1]] if scope else None
    if image is not None:
        picked = {"chrome.exe": "chrome", "msedge.exe": "msedge"}.get(image.lower()) if type(image) is str else None
        if not picked or (app and app != picked):
            return None
        app = picked
    if not app:
        return None
    command = text[:scope.start()] if scope else text
    if task := web_guides.request(command, app):
        return task
    if length > 160:
        return None
    if match := OPEN.fullmatch(command.lower()):
        if site := ALIASES.get(match[1]):
            return Visit(app, site)
    try:
        if match := DIRECT.fullmatch(command):
            return _follow(app, match[2], match[4], match[1], match[3])
        if match := LOOKUP.fullmatch(command):
            engine = (match[1] or "google").lower()
            site = "Google" if engine == "the web" else ALIASES[engine]
            if follow := FOLLOW.fullmatch(match[2]):
                return _follow(app, site, *follow.groups())
            if title := TITLE.fullmatch(match[2]):
                return _follow(app, site, title[1], None, title[2], title[3])
            return Visit(app, site, match[2])
    except ValueError:
        return None


def _submit(path, visit):
    # Exactly one argument after the checked executable. The URL is constructed
    # from a fixed catalog and validated components. Never launch by file association.
    try:
        return subprocess.Popen([str(path), visit.url], executable=str(path), cwd=str(path.parent),
                                env=launch.application_environment(), stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True, shell=False)
    except OSError:
        raise ProbeError("launch_failed") from None


def _observe(run, window, guard, stop, path, visit, progress):
    pid, handle, verify, focus = window
    verify(stop)
    with compiled_helper(run, "BrowserNav") as program, helper_process(
            program, str(pid), str(handle), visit.app, "website", guard.signal.key, run=run) as (proc, receive):
        def send(line):
            proc.stdin.write((line + "\n").encode("ascii"))
            proc.stdin.flush()

        if isinstance(visit, web_guides.Guide):
            def check():
                guard.check()
                verify(stop)
                guard.check()
            return web_guides.observe(visit, send, lambda: receive(cancelled=stop), lambda: focus(guard),
                                      check, lambda item: _submit(path, item), progress)

        guard.check()
        send(visit.instruction())
        if receive(cancelled=stop) != "ready":
            return "unavailable"
        verify(stop)
        focus(guard)
        guard.check()
        verify(stop)
        send("check")
        if receive(cancelled=stop) != "stable":
            return "unavailable"
        verify(stop)
        guard.check()
        _submit(path, visit)
        # Each handoff is one-shot. A failed search cannot authorize a follow-up.
        failure = "unverified"
        try:
            send("observe")
            result = receive(cancelled=stop)
            verify(stop)
            guard.check()
            if not visit.follow:
                return "opened" if result == "opened" else failure
            if result != "results":
                return failure
            failure = "no_result"
            if progress:
                progress(KINDS[visit.site])
            send("find")
            candidate = receive(cancelled=stop)
            if candidate == "ambiguous":
                return "several_results"
            if not candidate.startswith("candidate "):
                return failure
            destination = Result(visit, candidate[10:])
            verify(stop)
            guard.check()
            send("check " + destination.url)
            if receive(cancelled=stop) != "stable":
                return failure
            verify(stop)
            guard.check()
            _submit(path, destination)
            failure = "result_unverified"
            send("observe")
            result = receive(cancelled=stop)
            verify(stop)
            guard.check()
            return "followed" if result == "opened" else failure
        except (OSError, ProbeError, ValueError):
            return failure


def visit_page(work, text, boundary, stop, *, allow_start=False, approved_search=False, progress=None):
    if os.name != "nt" or not boundary or stop is None or stop.is_set():
        raise ProbeError("tabs_cancelled")
    picked = work.pid is not None
    if picked:
        work._verify(stop)
        if not work.writable or not work.handle:
            raise ProbeError("tabs_window")
    visit = request(text, (work.check.image_name() or "") if picked else None)
    if not visit or (visit.query and approved_search is not True):
        raise ProbeError("tabs_window")
    app = visit.app
    limit = work.session.config["safety"]["max_batch"]
    guide = isinstance(visit, web_guides.Guide)
    steps = visit.count if guide else (2 if visit.follow else 1)
    if limit < steps:
        return "limit"
    run = work.session.run
    with ExitStack() as stack:
        caller = stack.enter_context(target.caller(boundary[1]))
        path = stack.enter_context(launch.executable(app, named_window.Desktop()))
        try:
            window = stack.enter_context(named_window.select(app, stop, expected_path=path))
        except ProbeError as error:
            if str(error) == "named_ambiguous":
                return "multiple"
            if str(error) != "named_missing":
                raise
            if picked or (guide and visit.current) or allow_start is not True:
                return "closed"
            if limit <= steps:
                return "limit"
            pid, handle, _ = launch.start(app, boundary, stop)
            window = stack.enter_context(named_window.select(app, stop, expected_path=path))
            if window[:2] != (pid, handle):
                raise ProbeError("named_changed")
        if picked and window[:2] != (work.pid, work.handle):
            raise ProbeError("named_changed")
        caller()
        guard = stack.enter_context(DispatchGuard(boundary, stop, target_focus=window[1]))
        result = _observe(run, window, guard, stop, path, visit, progress)
        confirmed = result in ("opened", "followed", "guide_opened")
        run.emit(dict(event="browser_navigation", action="website", status="opened" if confirmed else result))
        if confirmed and bundled_helpers() and not stop.is_set():
            try:
                action = KINDS[visit.site] + "result" if result == "followed" else ("webguide" if guide else "website")
                work.session.ink.confirm(window[0], window[1], boundary[0], action, "opened")
            except (OSError, ProbeError):
                pass
        return result
