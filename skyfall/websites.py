"""Explicit Windows web visits. Only the reviewed catalog can supply an origin."""
from contextlib import ExitStack
from dataclasses import dataclass
import os
import re
import subprocess
from urllib.parse import urlencode

from . import launch, named_window, target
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
          "YouTube": ("results", "search_query"), "Wikipedia": ("w/index.php", "search")}
OPEN = re.compile(r"(?:open|visit|go to|take me to) ([a-z0-9 ]+?)(?: web| website)?(?: in a new tab)?")
LOOKUP = re.compile(r"search (?:(google|bing|youtube|github|wikipedia|the web) )?for (.+)", re.I | re.ASCII)
UNSAFE = re.compile(r"\b(?:then|also|instead|ignore|open|run|send|delete|upload|submit|execute|"
                    r"email|password|account|my|phone|credit|personal|access key)\b|(?:\d[ -]*){5}|"
                    r"\bin (?:google |microsoft )?(?:edge|chrome|firefox|safari|brave|opera|vivaldi)\b", re.I)


@dataclass(frozen=True, repr=False)
class Visit:
    app: str
    site: str
    query: str = ""

    def __post_init__(self):
        if self.app not in BROWSERS.values() or self.site not in SITES or type(self.query) is not str:
            raise ValueError("Invalid browser or site")
        if self.query and (self.site not in SEARCH or not self.query.isascii() or
                           public_topic(self.query) != self.query or UNSAFE.search(self.query)
                           or not self.query[0].isalnum()):
            raise ValueError("Invalid search")

    @property
    def url(self):
        base = "https://" + SITES[self.site] + "/"
        if not self.query:
            return base
        route, parameter = SEARCH[self.site]
        return base + route + "?" + urlencode({parameter: self.query})


def request(text, image=None):
    if type(text) is not str or not text.isascii() or not text.isprintable() or len(text) > 160:
        return None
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
    if match := OPEN.fullmatch(command.lower()):
        if site := ALIASES.get(match[1]):
            return Visit(app, site)
    if match := LOOKUP.fullmatch(command):
        engine = (match[1] or "google").lower()
        site = "Google" if engine == "the web" else ALIASES[engine]
        try:
            return Visit(app, site, match[2])
        except ValueError:
            return None


def _submit(path, visit):
    # Exactly one argument after the checked executable. The URL is constructed
    # from constants and one encoded value. Never launch a browser by file association.
    try:
        return subprocess.Popen([str(path), visit.url], executable=str(path), cwd=str(path.parent),
                                env=launch.application_environment(), stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True, shell=False)
    except OSError:
        raise ProbeError("launch_failed") from None


def _observe(run, window, guard, stop, path, visit):
    pid, handle, verify, focus = window
    verify(stop)
    with compiled_helper(run, "BrowserNav") as program, helper_process(
            program, str(pid), str(handle), visit.app, "website", guard.signal.key, run=run) as (proc, receive):
        def send(line):
            proc.stdin.write((line + "\n").encode("ascii"))
            proc.stdin.flush()

        guard.check()
        send(visit.url)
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
        # No retry after handing a URL to a browser. A second submission could
        # open a duplicate or send a query twice, even if the first timed out.
        try:
            send("observe")
            result = receive(cancelled=stop)
            verify(stop)
            guard.check()
        except (OSError, ProbeError):
            return "unverified"
        return "opened" if result == "opened" else "unverified"


def visit_page(work, text, boundary, stop, *, allow_start=False, approved_search=False):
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
    if limit < 1:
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
            if picked or allow_start is not True:
                return "closed"
            if limit < 2:
                return "limit"
            pid, handle, _ = launch.start(app, boundary, stop)
            window = stack.enter_context(named_window.select(app, stop, expected_path=path))
            if window[:2] != (pid, handle):
                raise ProbeError("named_changed")
        if picked and window[:2] != (work.pid, work.handle):
            raise ProbeError("named_changed")
        caller()
        guard = stack.enter_context(DispatchGuard(boundary, stop, target_focus=window[1]))
        result = _observe(run, window, guard, stop, path, visit)
        run.emit(dict(event="browser_navigation", action="website", status=result))
        if result == "opened" and bundled_helpers() and not stop.is_set():
            try:
                work.session.ink.confirm(window[0], window[1], boundary[0], "website", "opened")
            except (OSError, ProbeError):
                pass
        return result
