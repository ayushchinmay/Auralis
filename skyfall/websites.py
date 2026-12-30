"""Explicit Windows web visits. Only the reviewed catalog can supply an origin."""
from base64 import b64encode
from contextlib import ExitStack
from dataclasses import dataclass
from functools import partial
import os
import re
import subprocess
from urllib.parse import urlencode

from . import guide_topics, launch, named_window, target, web_guides
from .app_guide import public_topic
from .interruption import DispatchGuard
from .ollama import ProbeError
from .tab_titles import BROWSERS, SCOPE, selection_result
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
KINDS = {"YouTube": "video", "Stack Overflow": "question", "GitHub": "repository"}
REPOSITORY = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}")
ORDINALS = ("first", "second", "third")
OPEN = re.compile(r"(?:open|visit|go to|take me to) ([a-z0-9 ]+?)(?: web| website)?(?: in a new tab)?")
LOOKUP = re.compile(r"search (?:(google|bing|youtube|github|wikipedia|stack overflow|the web) )?for (.+)", re.I | re.ASCII)
FOLLOW = re.compile(r"(.+?) (?:and|then) open (?:the )?(first|second|third) (video|question|repository|result)", re.I | re.ASCII)
TITLE = re.compile(r"(.+?) (?:and|then) open (?:the )?(video|question|repository|result) (?:titled|containing|about) (.+)",
                   re.I | re.ASCII)
DIRECT = re.compile(r"open (?:the )?(first|second|third) (youtube|stack overflow|github) (video|question|repository|result) for (.+)",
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
    reuse: bool = False

    def __post_init__(self):
        if self.app not in BROWSERS.values() or self.site not in SITES or type(self.query) is not str:
            raise ValueError("Invalid browser or site")
        if type(self.reuse) is not bool or self.reuse and (self.query or len(self.site) < 2):
            raise ValueError("Invalid tab fallback")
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
        if self.reuse:
            return "reuse " + b64encode(self.site.encode("ascii")).decode("ascii") + " " + self.url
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
        if self.search.site == "GitHub":
            if not REPOSITORY.fullmatch(self.key) or self.key.lower().endswith((".git", ".")):
                raise ValueError("Invalid repository")
            return
        pattern = r"[a-zA-Z0-9_-]{11}" if self.search.site == "YouTube" else r"[1-9][0-9]{0,9}"
        if not re.fullmatch(pattern, self.key):
            raise ValueError("Invalid result ID")

    @property
    def url(self):
        if self.search.site == "GitHub":
            return "https://github.com/" + self.key
        if self.search.site == "YouTube":
            return "https://www.youtube.com/watch?v=" + self.key
        return "https://stackoverflow.com/questions/" + self.key + "/"


def _follow(app, provider, topic, position, kind, title=""):
    site = ALIASES[provider.lower()]
    if site == "GitHub" and kind.lower() != "repository":
        return None
    if site in KINDS and kind.lower() in (KINDS[site], "result"):
        return Visit(app, site, topic, ORDINALS.index(position.lower()) + 1 if position else 0, title)


def request(text, image=None):
    if type(text) is not str or not text.isascii() or not text.isprintable() or len(text) > 240:
        return None
    length = len(text)
    text = " ".join(text.split()).removesuffix(".")
    if text.lower().startswith("please "):
        text = text[7:]
    question = text.endswith("?")
    if question:
        text = text[:-1]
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
    if task := guide_topics.request(command, app, picked=image is not None):
        return task
    if task := web_guides.request(command, app):
        return task if not question or isinstance(task, guide_topics.Discovery) else None
    if question:
        return None
    if length > 160:
        return None
    if match := re.fullmatch(r"switch to (?:(?:my|the) )?([a-z0-9 ]+) tab or open it", command.lower()):
        site = ALIASES.get(match[1])
        if site and site.lower() == match[1] and len(site) >= 2:
            return Visit(app, site, reuse=True)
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
    # from catalog entries or a verified documentation scope and validated components.
    try:
        return subprocess.Popen([str(path), visit.url], executable=str(path), cwd=str(path.parent),
                                env=launch.application_environment(), stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True, shell=False)
    except OSError:
        raise ProbeError("launch_failed") from None


def _observe(run, window, guard, stop, path, visit, progress, *, work=None, scroll_budget=0):
    pid, handle, verify, focus = window
    verify(stop)
    with compiled_helper(run, "BrowserNav") as program, helper_process(
            program, str(pid), str(handle), visit.app, "website", guard.signal.key, run=run) as (proc, receive):
        def send(line):
            proc.stdin.write((line + "\n").encode("ascii"))
            proc.stdin.flush()

        if isinstance(visit, (web_guides.Guide, guide_topics.Article)):
            def check():
                guard.check()
                verify(stop)
                guard.check()
            if isinstance(visit, guide_topics.Article):
                return guide_topics.observe(visit, send, lambda: receive(cancelled=stop), lambda: focus(guard),
                                            check, lambda item: _submit(path, item))
            return web_guides.observe(visit, send, lambda: receive(cancelled=stop), lambda: focus(guard),
                                      check, lambda item: _submit(path, item), progress, scroll_budget=scroll_budget)

        guard.check()
        send(visit.instruction())
        state = receive(cancelled=stop)
        if visit.reuse and state == "ambiguous":
            return "ambiguous"
        if visit.reuse and state == "reuse":
            verify(stop)
            focus(guard)
            guard.check()
            verify(stop)
            guard.check()
            work.title_receipt = None
            send("select")
            reply = receive(cancelled=stop)
            verify(stop)
            guard.check()
            check, _, result = reply.partition(" ")
            if check not in ("verified", "wrong"):
                return "tab_uncertain"
            selected, receipt = selection_result(result, (visit.app, pid, handle), None, False)
            if selected not in ("opened", "present"):
                return "tab_uncertain"
            work.title_receipt = receipt
            return "wrong_site" if check == "wrong" else "reused"
        if state != ("absent" if visit.reuse else "ready"):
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
        if visit.reuse:
            work.title_receipt = None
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


def _topic(work, task, boundary, stop, *, ai, allow_start, allow_tools, progress):
    from . import app_sequence, navigation
    from .ask import Review

    def reply(title, detail, state="abstain"):
        return Review("navigation", title, detail, state)

    if task.editor and (allow_tools is not True or work.pid is not None):
        raise ProbeError("tabs_window")
    work.app_replay = None
    if not task.exact and ai is not True:
        return reply("Local AI is off", "Use a chapter name or enable local AI for unfamiliar phrases.")
    if not task.exact and progress:
        progress((0, 2 if task.editor else 1, "Choosing a chapter locally"))
    article = guide_topics.resolve(task, work, boundary, stop, ai=ai)
    if not article:
        return reply("No clear topic", "Try a chapter name. No address was sent.")
    steps = [app_sequence.Step(task.app)]
    prepared = [((), False)]
    routes = task.route(article.key)
    if routes:
        label = navigation.LABELS[routes[0][1]]
        if navigation.plan("Open " + label, task.editor + ".exe") != routes:
            raise ProbeError("named_changed")
        steps.append(app_sequence.Step(task.editor))
        prepared.append((routes, not task.exact))
    limit = work.session.config["safety"]["max_batch"]
    run = work.session.run
    title = article.chapter.title
    browser_verified = False
    try:
        with app_sequence.destinations(
                steps, prepared, boundary, stop, startup=allow_start is True and work.pid is None,
                explicit=False, limit=limit, article_app=task.app) as (acquire, spare):
            if progress:
                progress((0, len(steps), title))
            browser, _, path = acquire(task.app, boundary, None)
            if work.pid is not None:
                work._verify(stop)
                if browser[:2] != (work.pid, work.handle):
                    raise ProbeError("named_changed")
            with DispatchGuard(boundary, stop, target_focus=browser[1]) as guard:
                status = _observe(run, browser, guard, stop, path, article, None)
                if status in ("opened", "present"):
                    guard.check()
                    if guard.boundary[1] != browser[1]:
                        raise ProbeError("named_focus")
            run.emit(dict(event="browser_navigation", action="website", status=status))
            if status == "unavailable":
                return reply("Browser unavailable", "Use one normal window with visible tabs. No address sent.", status)
            if status not in ("opened", "present"):
                return reply("Check the topic", "Could not verify the address and title together. Check for redirects. "
                             "No further steps ran.", "unverified")
            browser_verified = True
            if stop.is_set():
                return reply("Stopped after the guide", title, "interrupted")
            if not routes:
                if bundled_helpers():
                    try:
                        work.session.ink.confirm(*browser[:2], boundary[0], "webguide", status)
                    except (OSError, ProbeError):
                        pass
                if work.pid is None and not stop.is_set():
                    work.app_replay = guide_topics.replay(article)
                return reply("Topic opened" if status == "opened" else "Topic already open",
                             f"{task.site} · {title}\nVerified the address and title.", status)
            if progress:
                progress((1, 2, label))
            current = (boundary[0], browser[1])
            window, _, _ = acquire(task.editor, current, browser)
            pid, handle, verify, focus = window
            result = work._navigate(prepared[1], pid, handle, verify, current, stop,
                                    partial(focus, previous=browser), spare=spare if task.editor == "code" else 0)
            if result.outcome not in ("opened", "present"):
                return reply("Stopped after the guide", f"{title}\n{result.detail}", result.outcome)
            if not stop.is_set():
                work.app_replay = guide_topics.replay(article)
            return reply("Guide and tool opened", f"{title}\n{launch.CATALOG[task.editor].title} · {label}", "opened")
    except ProbeError as error:
        if browser_verified:
            return reply("Stopped after the guide", f"{title}\nCould not confirm the tool.", "interrupted")
        if str(error) == "sequence_limit":
            return reply("Batch limit", "The guide, tools and startup exceed the action limit.", "limit")
        if str(error) == "named_missing":
            return reply("App closed", "Open the required apps or enable Start apps if needed.", "closed")
        raise


def visit_page(work, text, boundary, stop, *, allow_start=False, approved_search=False,
               approved_links=False, ai=False, allow_tools=False, progress=None):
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
    discovery = visit if isinstance(visit, guide_topics.Discovery) else None
    if approved_links is not True and (discovery or
            (isinstance(visit, web_guides.Guide) and (visit.scoped or visit.discover))):
        raise ProbeError("tabs_window")
    if isinstance(visit, guide_topics.Topic):
        return _topic(work, visit, boundary, stop, ai=ai, allow_start=allow_start,
                      allow_tools=allow_tools, progress=progress)
    app = visit.app
    limit = work.session.config["safety"]["max_batch"]
    guide = isinstance(visit, (web_guides.Guide, guide_topics.Discovery))
    if not guide and visit.reuse and allow_tools is not True:
        raise ProbeError("tabs_window")
    steps = visit.count if guide else (2 if visit.follow else 1)
    if limit < steps:
        return "limit"
    # Reserve every possible destination tab even if discovery ends early.
    spare = limit - steps
    if discovery:
        from .ask import Review
        if ai is not True:
            return Review("navigation", "Local AI is off", "Enable local AI or use Find with the page title.", "abstain")
        choice = work.guide_meanings.pop(discovery.key(), None)
        if choice not in discovery.choices:
            if progress:
                progress((0, steps, "Choosing a topic locally"))
            choice = guide_topics.resolve_discovery(discovery, work, boundary, stop)
        if choice is None:
            return Review("navigation", "No clear topic", "Try a specific page title. No address was sent.", "abstain")
        visit = discovery.guide(choice)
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
            spare -= 1
            window = stack.enter_context(named_window.select(app, stop, expected_path=path))
            if window[:2] != (pid, handle):
                raise ProbeError("named_changed")
        if picked and window[:2] != (work.pid, work.handle):
            raise ProbeError("named_changed")
        caller()
        guard = stack.enter_context(DispatchGuard(boundary, stop, target_focus=window[1]))
        result = _observe(run, window, guard, stop, path, visit, progress, work=work, scroll_budget=spare)
        if discovery and result == "topic_reached" and not stop.is_set():
            guard.check()
            if len(work.guide_meanings) >= 16:
                work.guide_meanings.pop(next(iter(work.guide_meanings)))
            work.guide_meanings[discovery.key()] = choice
        confirmed = result in ("opened", "followed", "guide_opened", "topic_reached", "reused")
        status = "unverified" if result in ("wrong_site", "tab_uncertain") else result
        run.emit(dict(event="browser_navigation", action="website", status="opened" if confirmed else status))
        if confirmed and bundled_helpers() and not stop.is_set():
            try:
                action = KINDS[visit.site] + "result" if result == "followed" else ("webguide" if guide else "website")
                work.session.ink.confirm(window[0], window[1], boundary[0], action, "opened")
            except (OSError, ProbeError):
                pass
        return result
