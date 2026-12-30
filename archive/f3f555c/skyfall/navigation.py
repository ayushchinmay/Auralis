"""Verified navigation for one named or picked window. The native helper receives fixed action IDs."""
from contextlib import ExitStack, closing, contextmanager, nullcontext
from pathlib import Path
from dataclasses import dataclass, field, replace
import os
import re
import subprocess
from time import monotonic
from typing import Callable

from .interruption import DispatchGuard, DispatchNotice
from .windows import compiled_helper
from . import chrome_intent, chrome_status, editors, nav_process


APPLICATIONS = {"chrome": "chrome", "google chrome": "chrome", "edge": "msedge", "microsoft edge": "msedge"}
APP_NAMES = {"chrome": "Chrome", "msedge": "Edge", **editors.NAMES}
PERMISSIONS = {
    "siteprefs": ("Site settings", "site permissions", "website permissions"),
    "cameraprefs": ("Camera settings", "camera permissions", "camera permission"),
    "micprefs": ("Microphone settings", "microphone permissions", "mic permissions"),
    "locationprefs": ("Location settings", "location permissions", "location permission"),
    "jsprefs": ("JavaScript settings", "javascript permissions", "java script settings"),
    "imageprefs": ("Image settings", "images settings", "image permissions", "images permissions"),
    "popupprefs": ("Pop-up settings", "popups settings", "popup settings", "pop up settings", "pop ups settings",
                   "popup permissions", "popups permissions", "pop ups and redirects", "popups and redirects"),
    "notificationprefs": ("Notification settings", "notification permissions", "notifications settings"),
}
SECTIONS = {
    **PERMISSIONS,
    "appearance": ("Appearance", "appearance", "theme", "themes", "font size", "page zoom"),
    "languages": ("Languages", "language", "languages", "spell check", "spellcheck"),
    "accessibility": ("Accessibility", "accessibility"),
    "downloadprefs": ("Download settings", "download", "download location", "downloads folder", "download folder"),
    "defaultbrowser": ("Default browser", "default browser"),
    "privacy": ("Privacy", "privacy", "privacy and security", "privacy search and services"),
    "startup": ("Startup", "startup", "on startup", "startup pages", "start home and new tab page"),
    "system": ("System", "system", "system and performance"),
    "performance": ("Performance", "performance", "memory saver", "energy saver"),
    "search": ("Search engine", "search engine", "default search engine"),
    "engines": ("Manage search engines and site search", "manage search engines and site search",
                "manage search engines", "search engines", "site search", "site search shortcuts"),
    "fonts": ("Customize fonts", "customize fonts", "customise fonts", "fonts", "font"),
}
LABELS = {"tasks": "Browser Task Manager", "extensions": "Extensions", "settings": "Settings", "tabtitle": "Browser tab",
          "apptab": "Application tab", "favorites": "Favorites", "bookmarks": "Bookmark Manager",
          "findpage": "Find on page", "downloads": "Downloads", "history": "Browsing history", "website": "Website", **{key: value[0] for key, value in SECTIONS.items()},
          "videoresult": "Video page", "questionresult": "Question", "repositoryresult": "Repository",
          "webguide": "Documentation",
          **{key: item.title for group in editors.DESTINATIONS.values() for key, item in group.items()}}
ALIASES = {alias: key for key, (_, *terms) in SECTIONS.items() if key not in PERMISSIONS for alias in terms}
COMMAND = re.compile(
    r"(?:please )?(?:open|go to|take me to|bring up|navigate to|where(?: is| are|'s)|where can i find) "
    r"(?:(?:the|my) )?(?:(?P<prefix>(?:google )?chrome|(?:microsoft )?edge)(?:'s)? )?"
    r"(?:browser )?(?P<topic>[a-z ]+?)"
    r"(?: (?:in|on|for) (?P<suffix>(?:google )?chrome|(?:microsoft )?edge))?[?.!]?"
)
QUESTION = re.compile(
    r"where (?:can|do|would|should) i (?P<goal>[a-z]+(?: [a-z]+){1,17})"
    r" in (?P<app>(?:google )?chrome|(?:microsoft )?edge)\??"
)
PRIVATE_OR_COMPOUND = re.compile(
    r"\b(?:login|log in|sign|autofill|credentials?|passwords?|passcodes?|cookies?|secret|"
    r"codes?|tokens?|account|card|payment|pin|address|email|bank|history|billing|"
    r"delete|remove|clear|reset|upload|submit|end|install|ignore|instead|not|never|"
    r"then|also|and|or|chrome|edge|firefox|windows|extensions?|task manager)\b"
)


def intent(text, image):
    if not isinstance(text, str) or not text.isprintable() or len(text) > 160 or not isinstance(image, str):
        return None
    browser = {"chrome.exe": "chrome", "msedge.exe": "msedge"}.get(image.lower())
    if browser == "chrome":
        text = re.sub(r"\bpop-ups?\b", lambda m: m[0].replace("-", " "), text, flags=re.I)
    match = COMMAND.fullmatch(" ".join(text.lower().replace("’", "'").split()))
    if not browser or not match or match["prefix"] and match["suffix"]:
        return None
    app = match["prefix"] or match["suffix"]
    if app and APPLICATIONS[app] != browser:
        return None
    topic = match["topic"]
    if browser == "msedge" and topic in ("favorites", "favourites", "favorites manager"):
        return browser, "favorites"
    if topic in ("find on page", "find in page", "find bar", "find on this page", "find in this page"):
        return browser, "findpage"
    if topic in ("history", "browsing history"):
        return browser, "history"
    if browser == "chrome" and topic in ("bookmarks", "bookmark manager", "bookmarks manager"):
        return browser, "bookmarks"
    if browser == "chrome":
        for key, (label, *phrases) in PERMISSIONS.items():
            if topic == label.lower() or topic in phrases:
                return browser, key
    action = {"task manager": "tasks", "settings": "settings", "extensions": "extensions",
              "manage extensions": "extensions", "extension manager": "extensions", "downloads": "downloads",
              "downloads settings": "downloadprefs"}.get(topic)
    if action is None:
        action = ALIASES.get(topic.removesuffix(" settings"))
        if not action or topic == "download":
            return None
        if browser == "msedge" and action == "performance":
            action = "system"
        if browser == "msedge" and action in ("search", "engines", "fonts"):
            return None
        if browser == "chrome" and topic.startswith(("system and performance", "privacy search", "start home")):
            return None
    return browser, action


_DEVICE_PAIR = re.compile(
    r"(?:please )?(?:open|check|read|review|show me|where (?:can|do) i (?:check|review|manage)) "
    r"(?:(?:the|my) )?(?:(?:google )?chrome(?:'s)? )?"
    r"(camera|webcam|mic|microphone|location|notification) and (?:my )?"
    r"(camera|webcam|mic|microphone|location|notification) "
    r"(?:permissions|permission settings|settings)(?: (?:in|on) (?:google )?chrome)?[?.!]?"
)


DEVICE_PREVIEW = ("Check the default {first} and {second} permissions in a running Chrome window. "
                  "The pages may show site names. No permission changes.")


PERMISSION_NAMES = {"cameraprefs": "Camera", "micprefs": "Microphone",
                    "locationprefs": "Location", "notificationprefs": "Notification"}
CONTENT_NAMES = {"jsprefs": "JavaScript", "imageprefs": "Images", "popupprefs": "Pop-ups"}
DEFAULT_NAMES = {**PERMISSION_NAMES, **CONTENT_NAMES}


def valid_default(key, value):
    return (type(value) is str and key in DEFAULT_NAMES and
            value in ("block", "allow" if key in CONTENT_NAMES else "ask"))


_CONTENT_STATUS = re.compile(
    r"(?:please )?(?:is (java ?script)|are (images|pop[- ]?ups)) "
    r"(?:enabled|disabled|blocked|allowed)(?: by default)?(?: (?:in|on) (?:google )?chrome)?[?.!]?"
)
_SINGLE_DEVICE = re.compile(
    r"(?:please )?(?:check|review|read|what (?:is|are)) (?:(?:the|my) )?"
    r"(?:(?:google )?chrome(?:'s)? )?(?:default )?(camera|webcam|microphone|mic|location|notification|java ?script|images?|pop[- ]?ups?) "
    r"(?:permissions?|permission defaults?|access default)(?: (?:in|on) (?:google )?chrome)?[?.!]?"
)


def _permission_route(name):
    name = name.replace("-", "").replace(" ", "")
    name = {"webcam": "camera", "microphone": "mic", "javascript": "js",
            "images": "image", "popups": "popup"}.get(name, name)
    return "chrome", name + "prefs"


def single_device(text):
    if type(text) is not str or len(text) > 240 or not text.isprintable():
        return ()
    phrase = " ".join(text.lower().replace("\u2019", "'").split())
    status = _CONTENT_STATUS.fullmatch(phrase)
    if status:
        return (_permission_route(status[1] or status[2]),)
    match = _SINGLE_DEVICE.fullmatch(phrase)
    if match and phrase.count("chrome") <= 1:
        return (_permission_route(match[1]),)
    return ()


def paired_request(text, *, reading=False):
    if type(text) is not str or len(text) > 240 or not text.isprintable():
        return ()
    phrase = " ".join(text.lower().replace("\u2019", "'").split())
    if reading and not phrase.removeprefix("please ").startswith(("check ", "review ", "read ")):
        return ()
    match = _DEVICE_PAIR.fullmatch(phrase)
    if not match or phrase.count("chrome") > 1:
        return ()
    routes = tuple(map(_permission_route, match.groups()))
    return routes if device_pair(routes) else ()


def device_report(text, routes):
    if len(routes) == 2:
        return routes == paired_request(text, reading=True)
    return len(routes) == 1 and routes == single_device(text)


def device_preview(text, routes):
    if device_report(text, routes):
        if device_pair(routes):
            return DEVICE_PREVIEW.format(first=PERMISSION_NAMES[routes[0][1]], second=PERMISSION_NAMES[routes[1][1]])
        name = LABELS[routes[0][1]].removesuffix(" settings")
        return (f"Read the {name} default in Chrome. The page may show site names. "
                "No permission changes.")


def device_pair(routes):
    return (len(routes) == 2 and routes[0] != routes[1] and
            all(app == "chrome" and key in PERMISSION_NAMES for app, key in routes))


def fixed_plan(text, image):
    """Resolve the whole request before the first UI action. Never dispatch a partial parse."""
    if not isinstance(text, str) or not text.isprintable() or len(text) > 240:
        return ()
    if isinstance(image, str) and image.lower() in editors.IMAGES:
        return editors.plan(text, editors.IMAGES[image.lower()])
    if isinstance(image, str) and image.lower() == "chrome.exe":
        if switches := chrome_status.request(text):
            return chrome_status.routes(switches)
        if permissions := single_device(text) or paired_request(text):
            return permissions
    parts = re.split(r",?\s+(?:and\s+)?then\s+", text.strip(), flags=re.I)
    if len(parts) > 4:
        return ()
    routes = []
    for part in parts:
        item = intent(part, image)
        if not item and routes:
            item = intent("open " + part, image)
        if (item and item[1] == "downloads" and routes and routes[-1][1] == "settings"
                and part.casefold() in ("downloads", "go to downloads")):
            item = item[0], "downloadprefs"
        if item and item[1] == "findpage" and len(parts) != 1:
            return ()
        if not item or item in routes or (routes and routes[-1][1] == "tasks"):
            return ()
        if routes and routes[-1][1] == "settings" and item[1] in SECTIONS:
            routes.pop()  # Opening a section already includes the Settings menu.
        routes.append(item)
    return tuple(routes)


@dataclass(frozen=True, repr=False)
class ToolContext:
    app: str
    pid: int
    handle: int
    created: float = field(default_factory=monotonic)
    choices: tuple = ()
    views: tuple = ()
    permission_read: bool = False
    switch_read: bool = False

    def record_views(self, routes, *, permission_read=False, switch_read=False):
        """Keep only two distinct, verified tool IDs. Never capture OS or browser history."""
        views = self.views
        for app, key in routes:
            if app != self.app or key not in LABELS:
                views = ()
            elif views[-1:] != (key,):
                views = (*views[-1:], key)
        return replace(self, views=views, permission_read=permission_read, switch_read=switch_read)

    def after_success(self, pid, handle, goals, routes, *, permission_read=False, switch_read=False):
        """Carry only verified destination IDs forward within one window."""
        from .goal_views import valid_routes
        fresh = ToolContext(self.app, pid, handle)
        if (pid, handle) != (self.pid, self.handle):
            return fresh.record_views(routes)
        fresh = replace(fresh, views=self.views).record_views(routes, permission_read=permission_read,
                                                             switch_read=switch_read)
        saved = dict(self.choices)
        if goals and valid_routes(goals, routes):
            for goal, (_, key) in zip(goals, routes, strict=True):
                if not goal.exact:
                    saved[choice_key(goal)] = key
        return replace(fresh, choices=tuple(saved.items())[-8:])


def choice_key(goal):
    from hashlib import sha256
    import json
    # Include the entire candidate list. A different menu requires a new choice.
    return sha256(json.dumps((goal.app, goal.phrase, goal.choices)).encode()).digest()


PREVIOUS_VIEW = "Now open the previous view"


PERMISSION_FOLLOWUPS = {
    "What about the camera": "Check camera permissions",
    "What about the microphone": "Check microphone permissions",
    "What about location": "Check location permissions",
    "What about notifications": "Check notification permissions",
    "What about JavaScript": "Check JavaScript permissions",
    "What about images": "Check images permissions",
    "What about popups": "Check popups permissions",
}


def permission_followup(text):
    if type(text) is str and len(text) <= 80 and text.isascii() and text.isprintable():
        phrase = re.sub(r"[?.]$", "", text.strip().lower())
        return next((command for key, command in PERMISSION_FOLLOWUPS.items() if key.lower() == phrase), None)


def continuing(text):
    return type(text) is str and (text.strip().lower().startswith(("now open ", "now show me "))
                                  or bool(permission_followup(text) or chrome_status.followup(text)))


def recent_tool(context):
    return (type(context) is ToolContext and context.app in APP_NAMES
            and 0 <= monotonic() - context.created < 120)


def repeated_goals(context, text, *, ai):
    """An explicit app name can repeat verified descriptions in that same window."""
    if (type(text) is not str or continuing(text) or not text.isprintable() or len(text) > 240
            or not recent_tool(context) or not context.choices):
        return ()
    from . import goal_views, launch
    # Never reinterpret an app launch, fixed command or settings question as
    # a cached follow-up. Require explicit scope even when only one app is open.
    if launch.request(text):
        return ()
    group = goal_views.descriptive_group(text, context.app + ".exe")
    if not group:
        return ()
    narrowed = reuse_goals(group, dict(context.choices), ai=ai)
    return narrowed if narrowed != group else ()


def next_goals(context, text, *, ai):
    """Ground descriptive follow-ups only in the previously verified app."""
    if not continuing(text):
        return repeated_goals(context, text, ai=ai)
    if not recent_tool(context) or not text.strip().lower().startswith("now show me "):
        return ()
    from .goal_views import groups
    plans = groups(text.strip()[4:], picked=context.app) if text.isprintable() and len(text) <= 240 else ()
    if len(plans) != 1:
        return ()
    return reuse_goals(plans[0], dict(context.choices), ai=ai)


def reuse_goals(goals, saved, *, ai):
    """Restrict verified clauses to their prior IDs. Leave new choices for the router."""
    result = []
    for goal in goals:
        if not goal.exact:
            key = saved.get(choice_key(goal))
            if key in LABELS and key in dict(goal.choices):
                goal = replace(goal, exact=key, choices=((key, LABELS[key]),))
            elif ai is not True:
                return ()
        result.append(goal)
    return tuple(result)


def automatic_views(context, text, limit):
    """Reprice a fully resolved same-window request without consulting a model."""
    from .goal_views import valid_routes
    goals = next_goals(context, text, ai=False)
    if (not goals or not any(p.phrase for p in goals)
            or any(not p.exact or p.permission_read or p.exact == "audtiming" for p in goals)):
        return False
    routes = tuple((p.app, p.exact) for p in goals)
    return valid_routes(goals, routes) and cost(routes) <= limit


def next_tool(context, text):
    """Only resolve complete, fixed navigation requests in the last verified app."""
    if (not continuing(text) or not text.isprintable() or len(text) > 240
            or not recent_tool(context)):
        return ()
    if command := chrome_status.followup(text):
        if (context.app == "chrome" and context.switch_read and context.views and
                context.views[-1] in {page for page, _, _ in chrome_status.CHECKS.values()}):
            return chrome_status.routes(chrome_status.request(command))
        return ()
    if check := permission_followup(text):
        if (context.app != "chrome" or not context.permission_read or not context.views
                or context.views[-1] not in DEFAULT_NAMES):
            return ()
        return single_device(check)
    if text.strip().lower() == PREVIOUS_VIEW.lower():
        if len(context.views) != 2:
            return ()
        previous, current = context.views
        if previous == current or previous not in LABELS:
            return ()
        route = fixed_plan("Open " + LABELS[previous], context.app + ".exe")
        return route if route == ((context.app, previous),) else ()
    command = text.strip()[4:]
    if command.lower().startswith("show me "):
        return plan(command, context.app + ".exe") or fixed_plan("Open " + command[8:], context.app + ".exe")
    return fixed_plan(command, context.app + ".exe")


def plan(text, image):
    routes = fixed_plan(text, image)
    if routes or not isinstance(image, str) or type(text) is not str or len(text) > 240:
        return routes
    from .view_phrases import route
    return route(text, image)


def settings_question(text, image):
    """Only a browser-scoped navigation question can enter optional local inference."""
    if type(text) is not str or not text.isprintable() or len(text) > 130 or not isinstance(image, str):
        return None
    match = QUESTION.fullmatch(" ".join(text.lower().split()))
    if not match or PRIVATE_OR_COMPOUND.search(match["goal"]):
        return None
    browser = APPLICATIONS[match["app"]]
    from .goal_views import live_usage, permission_choices
    # Use the same constrained purpose planner for named and picked Chrome
    # permissions. Do not fall back to general Settings after a refusal.
    if browser == "chrome" and permission_choices(match["goal"]) is not None:
        return None
    if image.lower() == browser + ".exe" and not live_usage(match["goal"]):
        return browser, match["goal"]


def navigation_question(text, image):
    if isinstance(image, str) and image.lower() in editors.IMAGES:
        query = editors.question(text, editors.IMAGES[image.lower()])
        if query and query[0] == "code":
            from .goal_views import code_setting_choices
            # Use the same constrained planner and verified replay as picked requests.
            if code_setting_choices(query[1]) is not None:
                return None
        return query if query and not PRIVATE_OR_COMPOUND.search(query[1]) else None
    return settings_question(text, image)


def named_app(text, *, ai=False):
    """An explicit app name and exactly one complete plan. Never infer the app."""
    if type(text) is not str or not text.isprintable() or len(text) > 240:
        return None
    parts = re.split(r",? (?:and )?then ", " ".join(text.lower().replace("’", "'").split()))
    if len(parts) > 4:
        return None
    if "chrome" in text.lower() and (chrome_status.request(text) or
                                     (ai is True and chrome_intent.question(text, "chrome.exe")) or single_device(text) or
                                     device_pair(fixed_plan(text, "chrome.exe"))):
        return "chrome"
    from .explorer_goals import sequence_file
    if sequence_file(text):
        return None
    from .goal_views import split_scope
    scoped = {app for part in parts if (app := split_scope(part.rstrip("?.!"))[0])}
    if len(scoped) == 1:
        app, = scoped
        if plan(text, app+".exe"):
            return app
    matches = []
    for app in APP_NAMES:
        image = app + ".exe"
        pattern = editors.COMMAND if app in editors.NAMES else COMMAND
        def explicit(step):
            match = pattern.fullmatch(step) or pattern.fullmatch("open " + step)
            return match and (match["prefix"] or match["suffix"])
        if any(map(explicit, parts)) and plan(text, image):
            matches.append(app)
        elif ai is True and navigation_question(text, image):
            matches.append(app)
    if not matches and ai is True:
        from .goal_views import groups
        plans = groups(text)
        if len(plans) == 1:
            return plans[0][0].app
    return matches[0] if len(matches) == 1 else None


def preview_path(app, key):
    if app == "msedge" and key in ("downloads", "favorites"):
        return f"{LABELS[key]} \u2192 Open {LABELS[key]} page"
    if key == "history":
        return "History \u2192 Open history page"
    if app == "chrome" and key == "bookmarks":
        return "Bookmarks and lists → Open bookmarks manager"
    if (app, key) == ("audacity", "audtiming"):
        return editors.AUDACITY[key].path + " (read project rate, default rate and buffer length)"
    if app in editors.DESTINATIONS:
        return editors.DESTINATIONS[app][key].path
    if key in PERMISSIONS:
        path = "Settings → Privacy and security → Site settings"
        leaf = {"notificationprefs": "Notifications", "imageprefs": "Images", "popupprefs": "Pop-ups and redirects"}.get(
            key, LABELS[key].removesuffix(" settings"))
        return path if key == "siteprefs" else path + " → " + leaf
    if key in ("engines", "fonts"):
        parent = "Search engine" if key == "engines" else "Appearance"
        return f"Settings → {parent} → {LABELS[key]}"
    if key in SECTIONS:
        return "Settings → " + LABELS[key]
    if key in ("tasks", "extensions", "findpage"):
        from .app_guide import WINDOWS_BROWSER_PATHS
        title = "Google Chrome" if app == "chrome" else "Microsoft Edge"
        command = {"tasks": "Browser task manager", "extensions": "Manage extensions",
                   "findpage": "Find on page"}[key]
        return next(path for name, path, *_ in WINDOWS_BROWSER_PATHS[title] if name == command)
    return LABELS[key]


def select_section(router, question):
    """Map an unfamiliar phrase to one destination. No window data enters the prompt."""
    browser, goal = question
    if browser in editors.DESTINATIONS:
        return editors.select(router, browser, goal)
    sections = {
        "appearance": "theme, font size, zoom or toolbar",
        "languages": "preferred languages, spell checking or translation",
        "accessibility": "captions, reading assistance and assistive features",
        "downloadprefs": "where to save downloads, ask for a location",
        "defaultbrowser": "which browser opens links",
        "privacy": "site permissions, tracking protection or security",
        "startup": "which pages open at launch, restore tabs",
        "system": "background processes and hardware graphics acceleration",
    }
    if browser == "chrome":
        sections.update(search="search provider", performance="memory saver or energy saver")
    else:
        sections["system"] += ", memory or energy savings"
    prompt = ("Choose only the browser settings section where a person could do this. "
              "For ambiguous, unrelated or unsupported requests choose abstain. "
              "Return a target from this list.\n" +
              "\n".join(f"{key}: {detail}" for key, detail in sections.items()) +
              "\nabstain: anything else\nQuestion: Where can I " + goal + "?")
    key, _ = router.choose(prompt, [*sections, "abstain"])
    return (browser, key) if key in sections else None


def field_followup(previous, current):
    # EditorNav can continue only from a still-visible verified control.
    # One scroll is reserved, plus a sibling selection if the category changes.
    fields = editors.CODE_FIELDS
    if previous in fields and current in fields and previous != current:
        return 1 + int(fields[previous].field_category != fields[current].field_category)


def cost(routes):
    routes = tuple(routes)
    # The helper requires the exact first permission page before it can
    # go back to Site settings and follow the second device link.
    if device_pair(routes):
        return 8
    if routes and all(app == "code" for app, _ in routes):
        return sum((field_followup(routes[i-1][1], key) if i else None) or editors.DESTINATIONS["code"][key].cost
                   for i, (_, key) in enumerate(routes))
    return sum(editors.DESTINATIONS[app][key].cost if app in editors.DESTINATIONS
               else 3 if app == "msedge" and key in ("downloads", "favorites")
               else 3 if (app, key) == ("chrome", "findpage")
               else 7 if key in ("jsprefs", "imageprefs", "popupprefs")
               else 6 if key == "fonts" else 5 if key in ("siteprefs", "engines") else 6 if key in PERMISSIONS
               else 4 if key in SECTIONS else 3 if key in ("tasks", "extensions", "bookmarks", "history") else 2
               for app, key in routes)


def preference_page(routes):
    """Only a complete, terminal preference route can cross into an owned modal."""
    from .ollama import ProbeError
    for app, key in routes:
        entry = editors.DESTINATIONS.get(app, {}).get(key)
        if entry and (entry.preference_path or app == "audacity"):
            if len(routes) != 1 or app not in ("pcbnew", "eeschema", "audacity"):
                raise ProbeError("tabs_invalid_request")
            return entry


@contextmanager
def checked_image(routes, pid, handle):
    from .ollama import ProbeError
    app = routes[0][0]
    if any(owner != app for owner, _ in routes):
        raise ProbeError("named_changed")
    if app not in editors.OFFICE and app != "vlc":
        yield
        return
    from . import launch, named_window, target
    with launch.executable(app, named_window.Desktop()) as image, target.bind(pid, handle) as check:
        if Path(check.image_path() or "") != image:
            raise ProbeError("launch_untrusted")
        yield


@dataclass(frozen=True)
class TabReading:
    row: int
    value: int
    pid: int
    count: int
    tied: bool
    metric: str = "memory"
    missing: int = 0
    manager: int = field(default=0, repr=False, compare=False)

    # Extra visible rows are transient. Only the leader reaches the cursor badge.
    ranking: tuple[tuple[int, int, int], ...] | None = field(default=None, repr=False)

    def _line(self, row, value, pid):
        amount = f"{value/10:.1f}% CPU" if self.metric == "cpu" else f"{value/1024:,.1f} MiB"
        return f"row {row} \u00b7 {amount} \u00b7 PID {pid}"

    def __str__(self):
        if self.ranking is not None:
            label = f"Top {1 + len(self.ranking)} of {self.count} visible tab readings"
            if self.missing:
                label += f" ({self.missing} unavailable)"
            rows = ((self.row, self.value, self.pid), *self.ranking)
            return "\n".join([label, *(self._line(*row) for row in rows)])
        label = "Tied for highest" if self.tied else "Highest"
        label = "Only visible tab" if self.count == 1 else f"{label} of {self.count} visible tabs"
        if self.missing:
            label = "Only numeric reading" if self.count == 1 else label.replace("visible tabs", "readings")
            label += f" ({self.missing} unavailable)"
        return label + " \u00b7 " + self._line(self.row, self.value, self.pid)


@dataclass(frozen=True)
class TabComparison:
    cpu: TabReading
    memory: TabReading
    manager: int = field(default=0, repr=False, compare=False)

    def __str__(self):
        return f"{self.cpu}\n{self.memory}"


RANKED_METRICS = {"topcpu": "cpu", "topmemory": "memory"}


def usage_summary(data, metric="memory"):
    ranked = metric in RANKED_METRICS
    metric = RANKED_METRICS.get(metric, metric)
    if metric == "both":
        # A single row index and PID bind both measurements. Apply the
        # existing column-specific checks to the exact same set of rows.
        if not data or len(data) > 3400:
            return None
        cpu, memory = [], []
        for item in data.split(b" "):
            fields = item.split(b",")
            if len(fields) != 4:
                return None
            row, usage, amount, pid = fields
            cpu.append(b",".join((row, usage, pid)))
            memory.append(b",".join((row, amount, pid)))
        first = usage_summary(b" ".join(cpu), "cpu")
        second = usage_summary(b" ".join(memory), "memory")
        return TabComparison(first, second) if first and second else None
    if metric not in ("cpu", "memory") or not data or len(data) > 2800:
        return None
    rows = []
    last = missing = 0
    number = rb"(?:-|0|[1-9][0-9]{0,4})" if metric == "cpu" else rb"[1-9][0-9]{0,11}"
    for item in data.split(b" "):
        if not re.fullmatch(rb"[1-9][0-9]{0,2}," + number + rb",[1-9][0-9]{0,9}", item):
            return None
        index, value, process = item.split(b",")
        row, pid = int(index), int(process)
        if not last < row <= 100 or pid > 0xffffffff:
            return None
        last = row
        if value == b"-":
            missing += 1
        else:
            rows.append((row, int(value), pid))
    if not rows:
        return None
    # Sort only after validating the whole response. Stable ties keep UI order.
    if ranked:
        rows.sort(key=lambda sample: sample[1], reverse=True)
    row, value, pid = rows[0] if ranked else max(rows, key=lambda sample: sample[1])
    return TabReading(row, value, pid, len(rows), sum(v == value for _, v, _ in rows) > 1, metric, missing,
                      ranking=tuple(rows[1:3]) if ranked else None)


@dataclass
class _TabReport:
    metric: str
    on_read: Callable[[], None] | None = field(default=None, repr=False)
    answer: TabReading | TabComparison | None = field(default=None, repr=False)


def tab_usage(run, pid, handle, app, boundary, stop, verify, *, metric, focus=None, other=None, open_routes=(),
              on_read=None, discover=False):
    column = RANKED_METRICS.get(metric, metric)
    if stop.is_set() or app not in ("chrome", "msedge") or column not in ("cpu", "memory", "both"):
        return None
    if type(discover) is not bool or (discover and other is None):
        return None
    if open_routes:
        if (other is not None or focus is None or open_routes[-1] != (app, "tasks")
                or any(owner != app for owner, _ in open_routes)):
            return None
        report = _TabReport(metric, on_read)
        states = navigate_many(run, pid, handle, open_routes, boundary, stop, verify,
                               focus=focus, tab_report=report)
        if (stop.is_set() or len(states) != len(open_routes)
                or any(state not in ("opened", "present") for state in states)):
            return None
        return report.answer
    paired = other is not None
    if paired and (focus is not None or type(other) is not int or not other or other == handle):
        return None
    if not paired and focus is None:
        return None
    with (DispatchGuard(boundary, stop, target_focus=handle if focus else None) as guard,
          compiled_helper(run, "BrowserNav") as program):
        manager = None

        def classified(receipt=None):
            nonlocal manager
            from .named_window import Desktop, focus_window
            from .ollama import ProbeError
            if manager is not None:
                raise ProbeError("named_changed")
            if discover:
                # No focus capability until the native helper identifies one
                # of the two leased windows as the unique TaskManagerView.
                if receipt not in (f"manager {handle}", f"manager {other}"):
                    raise ProbeError("named_changed")
                manager = handle if receipt == f"manager {handle}" else other
            else:
                manager = handle
            verify(stop)
            guard.check()
            with guard.lock:
                guard.target_focus = manager
            focus_window(Desktop(), manager, stop, guard)
            verify(stop)
            guard.check()
            if guard.boundary[1] != manager:
                raise ProbeError("named_focus")
            if on_read:
                on_read()
                guard.check()

        if focus is not None:
            verify(stop)
            guard.check()
            focus(guard)
            guard.check()
            if guard.boundary[1] != handle:
                return None
            manager = handle
        verify(stop)
        guard.check()
        mode = ("locate" if discover else "paired" if paired else "existing") + column
        gate = {"on_task" if discover else "on_ready": classified} if paired else {}
        if not paired and on_read:
            on_read()
            guard.check()
        try:
            result = nav_process.run([program, str(pid), str(handle), app, mode,
                                      guard.signal.key, str(other if paired else guard.boundary[1])],
                                     stop=stop, timeout=(4 if column == "memory" else 6) + (4 if paired else 0),
                                     **gate)
        except subprocess.TimeoutExpired:
            return None
        verify(stop)
        guard.check()
        if not manager or guard.boundary[1] != manager or result.returncode != 0:
            return None
        answer = usage_summary(result.stdout.removesuffix(b"\r\n"), metric)
        return replace(answer, manager=manager) if answer else None


class _HubGuard(DispatchGuard):
    """Permit only the selected Edge window's transient Downloads, Favorites or History UI on unchanged input."""

    def __init__(self, boundary, stop, handle, pid):
        super().__init__(boundary, stop, target_focus=handle)
        self.browser, self.pid = handle, pid
        self.hub_notice = None
        self.hub = None

    def _hub_owner(self, hwnd):
        import ctypes as c
        from ctypes import wintypes as w
        from .named_window import Desktop, CHROMIUM
        desktop = Desktop()
        owner = w.DWORD()
        thread = desktop.identity(self.browser, c.byref(owner))
        if not thread or owner.value != self.pid:
            return None
        name = c.create_unicode_buffer(80)
        for depth in range(2):
            if (not hwnd or desktop.identity(hwnd, c.byref(owner)) != thread or owner.value != self.pid
                    or not desktop.visible(hwnd) or not desktop.window_class(hwnd, name, len(name))):
                return None
            if depth == 0 and name.value == "Chrome_RenderWidgetHostHWND":
                # Edge briefly activates the hub's embedded renderer. Never
                # accept a child of the regular page or another popup.
                ancestor = c.WinDLL("user32", winmode=0x800).GetAncestor
                ancestor.argtypes, ancestor.restype = [w.HWND, c.c_uint], w.HWND
                hwnd = ancestor(hwnd, 2)  # GA_ROOT
                if not hwnd or hwnd == self.browser or (self.hub and self.hub != hwnd):
                    return None
                continue
            if name.value != CHROMIUM:
                return None
            return hwnd if desktop.owner(hwnd, 4) == self.browser else None
        return None

    def _allows_focus(self, hwnd):
        if super()._allows_focus(hwnd):
            return True
        if not self.hub_notice or not hwnd or hwnd == self.boundary[1] or not self.hub_notice.is_set():
            return False
        if hwnd == self.browser:
            return self.hub is not None
        hub = self._hub_owner(hwnd)
        if not hub or self.hub not in (None, hub):
            return False
        self.hub = hub
        return True

    def hub_result(self, reply):
        self.check()
        with self.lock:
            notice, self.hub_notice = self.hub_notice, None
            if not notice.is_set():
                return "verify" if reply.startswith("opened") else reply
            match = re.fullmatch(r"opened ([1-9][0-9]{0,18})", reply)
            if match and self.boundary[1] == self.browser:
                hub = int(match[1])
                if hub != self.browser and self.hub in (None, hub):
                    return "opened"
            return "verify"


class _PopupReceipt:
    """Only a native receipt for the same popup can confirm a handoff."""

    def result(self, reply):
        self.check()
        with self.lock:
            match = re.fullmatch(r"opened ([1-9][0-9]{0,18})", reply)
            if match and self.dispatched.is_set():
                self.confirmed = int(match[1])
                if self.confirmed != self.origin and self.popup in (None, self.confirmed):
                    return "opened"
            if self.popup is not None or match or reply == "opened" or self.dispatched.is_set():
                return "verify"
            return reply


class _TaskGuard(_PopupReceipt, _HubGuard):
    """Allow one tentative browser-to-Task-Manager transition after final dispatch."""

    def __init__(self, boundary, stop, handle, pid, dispatched):
        super().__init__(boundary, stop, handle, pid)
        self.origin = handle
        self.dispatched = dispatched
        self.popup = self.confirmed = None
        self.read_state = None
        self.prior_roots = None

    def pin_browser_windows(self):
        """A shortcut already has an exact browser HWND, even with siblings."""
        from .named_window import Desktop, CHROMIUM
        from .ollama import ProbeError
        roots = {h: thread for pid, h, thread in Desktop().roots(CHROMIUM) if pid == self.pid}
        with self.lock:
            if (self.browser not in roots or self.prior_roots is not None
                    or self.dispatched.is_set() or self.popup is not None):
                raise ProbeError("named_changed")
            self.prior_roots = roots

    def authorize_read(self, receipt, verify, on_read=None):
        """Keep the same input watcher from navigation through the last sample."""
        from .ollama import ProbeError
        if self.read_state is not None:
            raise ProbeError("named_changed")
        state = self.result(receipt)
        if state not in ("opened", "present"):
            raise ProbeError("named_changed")
        verify(self.stop if state == "present" else None)
        if state == "opened" and not self._candidate(self.confirmed):
            raise ProbeError("named_changed")
        self.check()
        with self.lock:
            if not self.boundary[1] or self.boundary[1] not in (self.origin, self.confirmed):
                raise ProbeError("named_focus")
            self.read_state = state
        if on_read:
            on_read()
        self.check()

    def finish_read(self, raw, report, verify):
        """Publish only complete numeric samples for the window that earned the grant."""
        if self.read_state is None or not raw.endswith(b"\r\n"):
            return "verify"
        self.check()
        answer = usage_summary(raw.removesuffix(b"\r\n"), report.metric)
        if not answer or (self.confirmed is not None and not self._candidate(self.confirmed)):
            return "verify"
        verify(self.stop if self.read_state == "present" else None)
        self.check()
        if self.boundary[1] == self.confirmed or self.read_state == "present":
            answer = replace(answer, manager=self.boundary[1])
        report.answer = answer
        return self.read_state

    def _candidate(self, hwnd):
        from .named_window import Desktop, CHROMIUM
        desktop = Desktop()
        # The native helper proves the accessible TaskManagerView. This
        # preliminary check never authorizes input to the candidate window.
        roots = [(h, thread) for pid, h, thread in desktop.roots(CHROMIUM) if pid == self.pid]
        if self.prior_roots is not None:
            # Only the new, same-thread window may receive the focus handoff.
            # Its exact HWND must also match the native TaskManagerView receipt.
            return (hwnd not in self.prior_roots
                    and dict(roots) == self.prior_roots | {hwnd: self.prior_roots[self.browser]}
                    and desktop.ready(hwnd))
        return (len(roots) == 2 and {h for h, _ in roots} == {self.browser, hwnd}
                and roots[0][1] == roots[1][1] and desktop.ready(hwnd))

    def _allows_focus(self, hwnd):
        if self.read_state is not None:
            return False
        if super()._allows_focus(hwnd):
            return True
        if (not hwnd or hwnd == self.boundary[1] or self.boundary[1] != self.browser
                or self.popup is not None or not self.dispatched.is_set()
                or (self.confirmed is not None and hwnd != self.confirmed) or not self._candidate(hwnd)):
            return False
        self.popup = hwnd
        return True


class _KiCadGuard(_PopupReceipt, DispatchGuard):
    """Observe one KiCad dialog or viewer. Never grant it a follow-up action."""

    def __init__(self, boundary, stop, handle, pid, dispatched, action):
        super().__init__(boundary, stop, target_focus=handle)
        self.origin, self.pid, self.dispatched = handle, pid, dispatched
        self.popup = self.confirmed = None
        self.viewer = action in ("viewer", "simulator", "footbrowser", "symbolbrowser")

    def _candidate(self, hwnd):
        import ctypes as c
        from ctypes import wintypes as w
        from .named_window import Desktop, WX
        desktop = Desktop()
        parent, child = w.DWORD(), w.DWORD()
        thread = desktop.identity(self.origin, c.byref(parent))
        name = c.create_unicode_buffer(64)
        if (not thread or parent.value != self.pid or desktop.identity(hwnd, c.byref(child)) != thread
                or child.value != self.pid or not desktop.visible(hwnd) or not desktop.enabled(hwnd)
                or not desktop.window_class(hwnd, name, len(name))):
            return False
        owner = desktop.owner(hwnd, 4)
        if self.viewer:
            return name.value == WX and not owner
        return name.value == "#32770" and owner == self.origin

    def _allows_focus(self, hwnd):
        if super()._allows_focus(hwnd):
            return True
        if (not hwnd or hwnd in (self.origin, self.boundary[1]) or self.popup is not None
                or not self.dispatched.is_set() or self.confirmed not in (None, hwnd)
                or not self._candidate(hwnd)):
            return False
        self.popup = hwnd
        return True


class _VlcVideoGuard(DispatchGuard):
    """Accept one focus handoff to VLC's owned effects tool on the player thread."""
    def __init__(self, boundary, stop, handle, pid):
        super().__init__(boundary, stop, target_focus=handle)
        self.player, self.pid = handle, pid
        self.opening = False

    def _allows_focus(self, hwnd):
        if super()._allows_focus(hwnd):
            return True
        if not self.opening or not hwnd or self.boundary[1] != self.player or hwnd == self.player:
            return False
        import ctypes as c
        from ctypes import wintypes as w
        from .named_window import Desktop
        desktop = Desktop()
        owner, child = w.DWORD(), w.DWORD()
        thread = desktop.identity(self.player, c.byref(owner))
        name = c.create_unicode_buffer(80)
        if (not thread or owner.value != self.pid or desktop.identity(hwnd, c.byref(child)) != thread
                or child.value != self.pid or desktop.owner(hwnd, 4) != self.player
                or not desktop.shown(hwnd) or not desktop.enabled(hwnd)
                or not desktop.window_class(hwnd, name, len(name)) or name.value != "Qt5QWindowToolSaveBits"):
            return False
        title = c.WinDLL("user32", winmode=0x800).GetWindowTextW
        title.argtypes = [w.HWND, w.LPWSTR, c.c_int]
        return bool(title(hwnd, name, len(name)) and name.value == "Adjustments and Effects")


def navigate_many(run, pid, handle, routes, boundary, stop, verify, *, focus=None, spare=0, defaults=None,
                  timing=None, switches=None, tab_report=None):
    """One input boundary across the batch, one new observation per destination."""
    from .ollama import ProbeError
    if tab_report is not None and (
            type(tab_report) is not _TabReport or tab_report.answer is not None
            or tab_report.metric not in ("memory", "cpu", "both", *RANKED_METRICS)
            or not routes or routes[-1] not in (("chrome", "tasks"), ("msedge", "tasks"))
            or any(owner != routes[-1][0] for owner, _ in routes) or focus is None
            or defaults is not None or switches is not None or timing is not None):
        raise ProbeError("tabs_invalid_request")
    if switches is not None and (type(switches) is not dict or not switches or
            any(value is not None for value in switches.values()) or chrome_status.routes(tuple(switches)) != routes
            or defaults is not None or timing is not None):
        raise ProbeError("tabs_invalid_request")
    if page := preference_page(routes):
        from .tree_navigation import navigate_preference
        app, action = routes[0]
        options = {"timing": timing} if timing is not None else {}
        state = navigate_preference(run, app, page, pid, handle, boundary, stop, verify, focus, **options)
        run.emit(dict(event="editor_navigation", editor=app, action=action, status=state))
        return [state]
    sample_devices = defaults is not None and (
        device_pair(routes) or (len(routes) == 1 and routes[0][0] == "chrome" and routes[0][1] in DEFAULT_NAMES))
    results = []
    editor = routes[0][0] in editors.DESTINATIONS
    effects = (len(routes) == 1 and routes[0][0] == "vlc" and
               (routes[0][1] in editors.VLC_EFFECT_PAGES or routes[0][1] in ("vlcvideo", "vlceffects", "vlcsync")))
    task = routes[-1] in (("chrome", "tasks"), ("msedge", "tasks"))
    kicad = len(routes) == 1 and routes[0][0] in ("pcbnew", "eeschema")
    hubs = {("msedge", "downloads"), ("msedge", "favorites"), ("msedge", "history")}.intersection(routes)
    if (any(key == "tasks" for _, key in routes[:-1]) or
            (len(routes) > 1 and any(key == "findpage" for _, key in routes))):
        raise ProbeError("tabs_invalid_request")
    from .annotations import pointer_batch, pointer_stream
    with (closing(DispatchNotice()) if task or kicad else nullcontext() as dispatched,
          ExitStack() as notices,
          (_KiCadGuard(boundary, stop, handle, pid, dispatched, routes[0][1]) if kicad else
           _TaskGuard(boundary, stop, handle, pid, dispatched) if task else
           _HubGuard(boundary, stop, handle, pid) if hubs else
           _VlcVideoGuard(boundary, stop, handle, pid) if effects else
           DispatchGuard(boundary, stop, target_focus=handle)) as guard,
          pointer_batch(run, stop, len(routes)),
          checked_image(routes, pid, handle),
          compiled_helper(run, "EditorNav" if editor else "BrowserNav") as program):
        for index, (app, action) in enumerate(routes):
            verify(stop)
            guard.check()
            if focus is not None and not index:
                focus(guard)
                guard.check()
                verify(stop)
                guard.check()
            args = [program, str(pid), str(handle), app, action, guard.signal.key]
            if index:
                args.append(routes[index-1][1])
            # Sidebar routes normally cost one selection. View and an overflow
            # menu each need another action. Reserve all later steps first.
            extra = spare if app == "code" and type(spare) is int else 0
            sidebar = action in editors.SIDEBAR
            alternate = sidebar and extra > 0
            overflow_cost = 1 + int(sidebar)
            overflow = extra >= overflow_cost
            if overflow:
                args.append("allow-overflow")
            elif alternate:
                args.append("allow-view")
            via_menu = None
            if effects:
                guard.opening = True
            stream = pointer_stream(run, stop)
            env = dict(os.environ, OCU_GUIDE_MOTION=getattr(run, "motion", "standard"))
            env.pop("OCU_CHROME_READ", None)
            if switches is not None:
                keys = tuple(k for k in switches if chrome_status.CHECKS[k][0] == action)
                env["OCU_CHROME_READ"] = " ".join(keys)
            env.pop("OCU_DEVICE_DEFAULT", None)
            if sample_devices:
                env["OCU_DEVICE_DEFAULT"] = "1"
            env.pop("OCU_POINTER_STREAM", None)
            env.pop("OCU_TASK_DISPATCH", None)
            env.pop("OCU_KICAD_DISPATCH", None)
            env.pop("OCU_HUB_DISPATCH", None)
            if (app, action) in hubs:
                notice = notices.enter_context(closing(DispatchNotice()))
                with guard.lock:
                    guard.hub = None
                    guard.hub_notice = notice
                env["OCU_HUB_DISPATCH"] = notice.key
            if task and index == len(routes) - 1:
                env["OCU_TASK_DISPATCH"] = dispatched.key
            if kicad:
                env["OCU_KICAD_DISPATCH"] = dispatched.key
            if stream is not None:
                env["OCU_POINTER_STREAM"] = guard.signal.key
            reporting = tab_report is not None and index == len(routes) - 1
            options = {}
            if reporting:
                args[4] = "opentab" + RANKED_METRICS.get(tab_report.metric, tab_report.metric)
                options["on_task"] = lambda receipt: guard.authorize_read(receipt, verify, tab_report.on_read)
            try:
                result = nav_process.run(args, stop=stop, env=env, stream=stream,
                                         timeout=16 if reporting else 10, **options)
            except subprocess.TimeoutExpired:
                state = "timeout"
            else:
                if reporting:
                    state = guard.finish_read(result.stdout, tab_report, verify) if result.returncode == 0 else "verify"
                else:
                    state = result.stdout.strip().decode("ascii", "replace")
                if switches is not None and result.returncode == 0:
                    sample = chrome_status.parse(state, keys)
                    if sample:
                        state, values = sample
                        switches.update(values)
                    else:
                        state = "verify"
                if sample_devices and result.returncode == 0:
                    sample = re.fullmatch(r"(opened|present) (ask|allow|block)", state)
                    if sample and valid_default(action, sample[2]):
                        state, defaults[action] = sample.groups()
                    elif state in ("opened", "present"):
                        state = "verify"
                if (app, action) in hubs and result.returncode == 0:
                    state = guard.hub_result(state)
                if not reporting and (task or kicad) and index == len(routes) - 1 and result.returncode == 0:
                    state = guard.result(state)
                if (app == "code" and not index and extra > 0 and (sidebar or action in ("output", "problems"))
                        and result.returncode == 0 and state == "opened-docked"):
                    spare -= 1
                    via_menu = "dock"
                    state = "opened"
                elif overflow and result.returncode == 0 and state == "opened-overflow":
                    spare -= overflow_cost
                    via_menu = "overflow"
                    state = "opened"
                elif alternate and result.returncode == 0 and state == "opened-menu":
                    spare -= 1
                    via_menu = "view"
                    state = "opened"
                if result.returncode == 0 and state in ("opened", "present"):
                    verify(None)
                elif state not in ("window", "toolbar", "menu", "submenu", "section", "verify", "changed",
                                   "layout", "budget"):
                    state = "unavailable"
            # Record each verified step even if input cancels the rest of the batch.
            event = dict(event="editor_navigation", editor=app) if editor else dict(event="browser_navigation", browser=app)
            if via_menu:
                event["via"] = via_menu
            run.emit(dict(event, action=action, status=state))
            results.append(state)
            if state not in ("opened", "present"):
                guard.check()
                break
    return results


def navigate(run, pid, handle, route, boundary, stop, verify):
    return navigate_many(run, pid, handle, (route,), boundary, stop, verify)[0]
