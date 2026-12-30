"""Resolve one request, inspect only the required adapters and require a fresh human review."""

from contextlib import ExitStack, closing
from dataclasses import dataclass, field, replace
from hashlib import sha256
import os
import re
import sys
import time

from . import filtering, target
from .interruption import input_boundary
from .ollama import ProbeError
from .requests import Request, plan
from .router import elapsed
from .session import Session
from .finder import WindowsFinder
from .workflows import Workflow
from .windows import bundled_helpers


@dataclass(frozen=True, repr=False)
class Review:
    kind: str
    title: str
    detail: str
    outcome: str
    inferred: bool = False
    permission_default: str = field(default="", repr=False, compare=False)
    remaining: str = field(default="", repr=False, compare=False)
    switch_reading: tuple = field(default=(), repr=False, compare=False)
    app_options: tuple = field(default=(), repr=False, compare=False)


@dataclass(frozen=True, repr=False)
class _ViewBinding:
    phrase: str
    route: tuple
    restored: bool = False


@dataclass(frozen=True, repr=False)
class _PageMeaning:
    lease: object
    pid: int
    handle: int
    topic: str


def _summary(kind, result, session, inferred):
    state = result["result"]
    if kind == "find":
        if result.get("scoped"):
            from .finder import scoped_note
            if note := scoped_note(result):
                return Review(kind, "No clear match", note, "abstain")
        if result.get("question"):
            from .control_questions import summary
            return Review(kind, *summary(result), state if "answer" in result else "abstain")
        if result.get("menu_path") or result.get("menu_lookup"):
            from .finder import menu_note
            if result.get("menu_lookup"):
                return Review(kind, "No clear menu path", menu_note(result), "abstain")
            return Review(kind, "Menu path", menu_note(result), state)
        if result.get("tour"):
            from .tours import summary
            return Review(kind, *summary(result), "abstain" if state in ("hidden", "preview") else state,
                          bool(result.get("inferred")))
        label = result.get("kind") or "control"
        if label == "searchbox":
            label = "search box"
        if label == "any":
            label = "control"
        if result.get("inferred") or result.get("partial") and result.get("suggestion"):
            label = result["suggestion"].title() + " " + label
        key = result.get("shortcut")
        note = {
            "hidden": "The control is covered or offscreen.",
            "preview": "Text preview only.",
            "scheduled": "A temporary hint was requested.",
            "missing": "No eligible match. Try the exact control label and role.",
            "ambiguous": "Try a role or position, such as “circle the second Copy button”.",
            "stale": "The app changed. Preview again.",
        }.get(state, "No eligible match.")
        found = state in ("scheduled", "preview", "hidden") and bool(result.get("kind"))
        if found and result.get("partial"):
            return Review(kind, "Possible match · " + label, note + " Nothing activated.", state)
        return Review(kind, "Found " + label if found else "No clear match",
                      note + (" Reported shortcut · " + key if key else " Nothing activated."),
                      state, result.get("inferred", False))
    if state == "unchanged":
        return Review(kind, "Already set", "No changes needed.", state, inferred)
    if kind == "views" and session.pending is not None:
        return Review(kind, "Review display changes", "\n".join(session.pending.lines()), state, inferred)
    if state in ("guide", "hidden", "observed"):
        detail = {"guide": "Visual hint only.", "hidden": "Hint unavailable. No change.",
                  "observed": "Current selection."}[state]
        number = result.get("target", result["active"])
        return Review(kind, f"Tab {number} of {result['count']}", detail, state)
    if state in ("sequence", "preview", "suggestion") and kind == "tabs":
        path = result["targets"] if "targets" in result else (result["target"],)
        if path == ("undo",):
            return Review(kind, "Restore previous tab", f"Leave tab {result['active']} and return to the starting tab.", state)
        route = " → ".join(map(str, (result["active"], *path)))
        if "replay_pause_ms" in result:
            route += f" · {result['replay_pause_ms']} ms between moves"
        return Review(kind, "Review tab navigation", "Tab " + route, state, inferred)
    return Review(kind, "No move available", "Check the request and tab count.", state)


class Workspace:
    """One explicit process grant. An adapter change drops all prior action tickets."""

    def __init__(self, session):
        from .workspace_plan import PlanMemory
        self.plan_memory = PlanMemory()
        self.session = session
        self.lease, self.adapters = ExitStack(), ExitStack()
        self.flow = None
        self.pid = self.handle = self.kind = self.check = self.pending = self.ticket = self.listing = None
        self.writable = self.restore = False
        self._view_binding = self._pending_phrase = None
        self.completed = 0
        self.tool_context = self.tab_context = None
        self.app_replay = None
        self.tab_replay = ""
        self.tree_replay = ""
        self.preference_heading = None
        self.preference_trail = None
        self.last_menu = None
        self.menu_meanings = {}
        self.panel_names = ()
        self.menu_offer = self.menu_receipt = None
        self.menu_hints = None
        self.settings_dialog = None
        self.tree_standby = None
        self.page_meanings = {}
        self.page_hints = None
        self.skipped_pages = set()
        self.windows_meanings = {}
        self.view_meanings = {}
        self.switch_meanings = {}
        self._button_meanings = {}
        self.guide_meanings = {}
        self.page_categories = {}
        self.category_hints = None
        self.tried_categories = set()
        self.sudoku_target = None
        self.sudoku_receipt = None
        self.chrome_receipt = None
        self.code_receipt = None
        self.display_reading = None
        self.rule_receipt = None
        self.title_receipt = None
        self.passage = None
        self.suggestions = None

    @property
    def can_undo(self):
        if self.flow:
            return self.flow.can_undo
        return self.restore and not self.listing.closed if self.kind == "filter" else self.session.can_undo

    @property
    def can_replay(self):
        if self.tree_replay:
            return True
        if self.flow:
            return self.flow.can_replay
        if self.kind == "tabs" and self.tab_replay:
            return True
        return self.kind in ("tabs", "views") and self.session.last_route is not None

    @property
    def linux_actions(self):
        return self.flow.linux_actions if self.flow else self.session.linux_actions

    @property
    def hint_result(self):
        return self.flow.outcome if self.flow else ""

    def report(self):
        n = self.completed
        title = f"Verified {n} change" + ("s" if n != 1 else "")
        detail = {"scheduled": "Temporary hint requested.", "preview": "Text hint only.",
                  "missing": "No matching control.", "ambiguous": "Multiple controls matched.",
                  "stale": "Control changed.", "hidden": "Control hidden or covered."}.get(self.hint_result, "")
        if self.can_undo:
            detail += " Review undo to restore the previous state."
        return title, detail.strip()

    def clear_tab_hints(self):
        from .tabs import WinTabs
        self._button_meanings.clear()
        if self.kind == "tabs" and isinstance(getattr(self.session, "backend", None), WinTabs):
            self.session.backend.control_routes.clear()

    def _drop_adapter(self):
        self.clear_tab_hints()
        self.tab_replay = ""
        self.tree_replay = ""
        self._view_binding = self._pending_phrase = None
        self.kind = self.pending = self.ticket = self.listing = None
        self.flow = None
        self.restore = False
        try:
            self.adapters.close()
        finally:
            self.session.disconnect()

    def close(self):
        self.tool_context = self.tab_context = None
        self.app_replay = None
        self.plan_memory.clear()
        self.preference_heading = None
        self.preference_trail = None
        self.last_menu = None
        self.menu_meanings.clear()
        self.panel_names = ()
        self.menu_offer = self.menu_receipt = None
        self.menu_hints = None
        self.settings_dialog = None
        if self.tree_standby is not None:
            self.tree_standby.close()
            self.tree_standby = None
        self.page_meanings.clear()
        self.page_hints = None
        self.skipped_pages.clear()
        self.windows_meanings.clear()
        self.view_meanings.clear()
        self.switch_meanings.clear()
        self.guide_meanings.clear()
        self.page_categories.clear()
        self.category_hints = None
        self.tried_categories.clear()
        self.sudoku_target = None
        self.sudoku_receipt = None
        self.chrome_receipt = None
        self.code_receipt = None
        self.display_reading = None
        self.rule_receipt = None
        self.title_receipt = None
        self.passage = None
        self.suggestions = None
        self.pid = self.handle = self.check = None
        self.writable = False
        try:
            self._drop_adapter()
        finally:
            self.lease.close()

    def load_menu_hints(self, data):
        from .menu_hints import MenuHints
        from .tree_goals import eligible
        if data is None or not self.handle or not self.writable or not eligible(self.check.image_name()):
            return
        try:
            self.menu_hints = MenuHints.read(data, self.check)
            self.preference_heading = self.menu_hints.saved
        except (OSError, ValueError, ProbeError, RecursionError):
            # Optional ordering must never prevent normal window verification.
            self.menu_hints = self.preference_heading = None
        from .category_hints import CategoryHints
        try:
            self.category_hints = CategoryHints.read(data, self.check)
        except (OSError, ValueError, ProbeError, RecursionError):
            self.category_hints = None
        from .page_hints import PageHints
        try:
            self.page_hints = PageHints.read(data, self.check)
        except (OSError, ValueError, ProbeError, RecursionError):
            self.page_hints = None

    def connect(self, pid, handle=0, *, writable=False):
        self.close()
        if pid is None:
            return
        self.check = self.lease.enter_context(target.bind(pid, handle))
        self.pid, self.handle, self.writable = pid, handle, writable is True
        if handle and os.name == "nt" and bundled_helpers():
            # Only start the pinned read-only bridge. Its constructor checks
            # ownership but never requests a tree, menu or screenshot.
            try:
                self.session.attach(pid, handle, find=True, defer_ready=True)
                self.kind = "find"
                self._verify(None)
            except BaseException:
                self.close()
                raise

    def discard(self):
        self.menu_offer = None
        self._pending_phrase = None
        self.pending = self.ticket = None
        if self.flow:
            self.flow.discard()
        elif self.kind == "filter":
            if self.listing:
                self.listing.pending = None
        elif self.kind:
            self.session.discard()

    def _verify(self, stop):
        if stop is not None and stop.is_set():
            raise ProbeError("tabs_cancelled")
        if self.check is None:
            raise ProbeError("tabs_window")
        self.check()

    def _ready_finder(self, bridge, stop):
        # Preview rechecks cancellation and the lease after this wait.
        if isinstance(bridge, WindowsFinder) and bridge.starting:
            try:
                bridge.ready(stop)
            except ProbeError as error:
                self.kind = None
                self.session.disconnect(error)
                raise

    def _open(self, request, stop=None):
        kind = request.kind
        if kind == "workflow" and self.flow and self.flow.reusable(request.steps):
            return
        if kind == self.kind and kind != "workflow":
            if kind == "filter" and self.can_undo:
                raise ProbeError("filter_occupied")
            bridge = self.listing if kind == "filter" else self.session.backend
            if bridge is not None and getattr(bridge, "closed", False) is not True:
                self._ready_finder(bridge, stop)
                if kind == "filter":
                    self.listing.clear()
                return
        self._drop_adapter()
        if kind == "workflow":
            self.flow = Workflow(self.session, self.pid, self.handle, self.writable, self._verify)
            self.adapters.callback(self.flow.close)
        elif kind == "filter":
            self.listing = self.adapters.enter_context(filtering.connect(
                self.session.run, self.pid, self.writable, handle=self.handle))
        elif kind == "find" and stop is not None and os.name == "nt":
            self.session.attach(self.pid, self.handle, find=True, defer_ready=True)
            self._ready_finder(self.session.backend, stop)
        else:
            self.session.attach(self.pid, self.handle, find=kind == "find",
                                settings=kind == "views", writable=self.writable)
        self.kind = kind

    def _location(self, destination, stop):
        from .atspi import LinuxFinder
        from .app_guide import BROWSER_GUIDES, BROWSER_NAVIGATION, default_note
        if destination.default and destination.default[0].title in BROWSER_GUIDES:
            profile, command, keys = destination.default
            note = default_note(profile, command, keys)
            backend = self.session.backend
            browser = {"Google Chrome": "chrome", "Microsoft Edge": "msedge"}.get(profile.title)
            navigation = any(command == entry[0] for entry in BROWSER_NAVIGATION)
            chromium = profile.title == "Chromium" and isinstance(backend, LinuxFinder)
            if chromium or (browser and isinstance(backend, WindowsFinder)):
                if chromium:
                    status = backend.chromium_hint(command, stop, destination.tool)
                else:
                    status = backend.browser_menu(browser, command, stop, destination.tool)
                self._verify(stop)
                if status == "scheduled":
                    self.session.guiding = True
                    if navigation:
                        return Review("find", profile.title + " toolbar", note, status)
                    return Review("find", profile.title + " menu", "Open the highlighted menu. " + note, status)
            if navigation:
                note += " The address bar may be unavailable." if command == "Address bar" else " The button may be unavailable."
            return Review("reference", profile.title + " · Default", note, "preview")
        # Only fixed guide labels enter these requests. No inferred operations,
        # keyboard injection or retries against a different app.
        if destination.ribbon:
            tab, group = destination.ribbon
            query = f"Where is the {destination.label} button in the {group} group on the {tab} tab"
            result = self.session.preview(query, False, cancelled=stop)
            self._verify(stop)
            if not result.get("scoped"):
                return Review("find", "Ribbon unavailable", "Check the selected window.", "abstain")
            if result["result"] == "missing":
                profile, command, keys = destination.default
                return Review("reference", profile.title + " · Default",
                              "No live match. " + default_note(profile, command, keys), "preview")
            review = _summary("find", result, self.session, False)
            if result["result"] in ("scheduled", "hidden", "preview"):
                return Review("find", "Ribbon path", f"{tab} → {group} → {destination.label}\n" + review.detail,
                              review.outcome)
            return review
        if destination.prefix or destination.default is None:
            query = "Where is the " + destination.label + " menu item"
            if destination.prefix:
                query += " under " + " > ".join(destination.prefix)
            result = self.session.preview(query, False, cancelled=stop)
            self._verify(stop)
            if destination.alternatives and result["result"] == "ambiguous":
                return Review("find", "Which menu?",
                              "Ask for " + " or ".join(destination.alternatives) + ".", "abstain")
            if result["result"] != "missing" or not destination.default:
                review = _summary("find", result, self.session, False)
                # A live root can hide a useful guide shortcut. Keep it separate
                # from the provider's shortcut and never pass it to dispatch.
                path = (*destination.prefix, destination.label)
                if (destination.default and result["result"] in ("scheduled", "preview")
                        and result.get("requested_path") == path and not result.get("shortcut")
                        and result.get("menu_path") in (path[:i] for i in range(1, len(path)))):
                    keys = destination.default[2]
                    if "→" not in keys:
                        return replace(review, detail=review.detail + f"\nWindows default · {keys} (may vary)")
                return review
            if destination.menu_only:
                return Review("reference", destination.default[0].title + " · Default",
                              "No live match. " + default_note(*destination.default), "preview")
        result = self.session.preview('"' + destination.label + '"', False, cancelled=stop)
        self._verify(stop)
        if result["result"] != "missing":
            return _summary("find", result, self.session, False)
        profile, command, keys = destination.default
        return Review("reference", profile.title + " · Default",
                      "No live match. " + default_note(profile, command, keys), "preview")

    def _follow_menu(self, text, start, stop):
        from .app_guide import Destination, EDITOR_MENUS, location
        from .atspi import LinuxFinder
        from .finder import menu_request
        from .linux_menus import hint
        image = getattr(self.check, "image_name", None)
        head, sep, topic = text.strip().lower().partition(" for ")
        destination = None
        if sep and head == "follow menu":
            query = "Where is " + topic
            scope = menu_request(query)
            if scope is None:
                destination = location(query, image)
            elif scope and callable(image):
                leaf, prefix = scope
                editor = image()
                entries = EDITOR_MENUS.get(editor, {}) if type(editor) is str else {}
                matches = [Destination(label, parents) for parents, labels in entries.items()
                           if tuple(p.casefold() for p in parents) == tuple(p.casefold() for p in prefix)
                           for label in labels if label.casefold() == leaf.casefold()]
                if len(matches) == 1:
                    destination, = matches
        if not destination or not destination.prefix or destination.default is not None:
            return Review("find", "No unique editor path",
                          "Connect to Geany or Mousepad and name one command, such as Follow menu for Join Lines.",
                          "abstain")
        self._verify(stop)
        self._open(Request("find", text))
        backend = self.session.backend
        if not isinstance(backend, LinuxFinder):
            return Review("find", "Menu tracking unavailable", "Use a local X11 editor.", "abstain")
        try:
            result = hint(backend, destination.label, "point", lambda: self._verify(stop),
                          destination.prefix, follow=True)
            self._verify(stop)
        except BaseException:
            backend.clear()
            raise
        if not result or result["result"] != "scheduled":
            return Review("find", "Menu tracking unavailable",
                          "Check that the editor and its menu bar are visible on a local X11 display.", "abstain")
        self.session.guiding = True
        self.session.run.emit(dict(event="control", status="scheduled", lookup_ms=elapsed(start)))
        return Review("find", "Follow the menu", " → ".join(result["menu_path"]) +
                      "\nOpen the menus yourself. The pointer follows for up to 8 seconds.", "scheduled")

    def visit(self, text, *, boundary, stop, allow_start=False, approved_search=False,
              approved_links=False, ai=False, allow_tools=False, progress=None):
        from .websites import visit_page
        self.discard()
        state = visit_page(self, text, boundary, stop, allow_start=allow_start, approved_search=approved_search,
                           approved_links=approved_links, ai=ai, allow_tools=allow_tools, progress=progress)
        if isinstance(state, Review):
            return state
        title, detail = {
            "opened": ("Website opened", "Verified the new tab and destination address. Check the page before signing in."),
            "reused": ("Existing tab verified", "The title and site address match. No new tab was opened."),
            "ambiguous": ("Several tabs match", "Specify a longer title with Switch tab. No address was sent."),
            "wrong_site": ("Check the address", "The title matched but the site could not be verified. No address was sent."),
            "tab_uncertain": ("Check the tab", "Could not verify the selection. No address was sent."),
            "multiple": ("Several browser windows", "A website request requires one visible browser window."),
            "closed": ("Browser closed", "Open the browser first. For new visits you can enable Start apps if needed."),
            "limit": ("Batch limit", "Startup, each new tab and each guide scroll need one step. Try a shorter request."),
            "topic_reached": ("Topic found", "Verified the active documentation address and the requested words in its title."),
            "guide_opened": ("Guide opened", "Verified the final documentation address. Earlier tabs remain open."),
            "wrong_guide": ("Check the current tab", "Open the named guide in the active tab first. No address sent."),
            "guide_missing": ("Stopped at the guide", "Could not verify a matching link in view. Check the page or use more title words."),
            "guide_ambiguous": ("Several links match", "Use more title words. The cursor left the current page open."),
            "guide_unverified": ("Check the guide", "The last address was sent once. Check for redirects before trying again."),
            "followed": ("Result opened", "Verified the search and result addresses in two new tabs. Check the page contents."),
            "no_result": ("Search opened", "Could not verify a stable, visible result. No result address was sent."),
            "several_results": ("Several results match", "The search is open. Use more title words to identify one result."),
            "result_unverified": ("Check the result", "The search opened. The result address was sent once but could not be verified."),
            "unavailable": ("Browser unavailable", "Use one normal window with visible horizontal tabs. No address sent."),
            "unverified": ("Check the browser", "The address was sent once. A redirect, interruption or different profile "
                           "may have prevented verification. Check before retrying."),
        }[state]
        return Review("navigation", title, detail, state)

    def browser_here(self, text, window, *, boundary, stop, ai=False, refinement=None):
        """One approved local tab switch or text search on the shortcut's browser."""
        from . import page_text, tab_titles
        if os.name != "nt" or not boundary or stop is None or stop.is_set():
            raise ProbeError("tabs_cancelled")
        tab_titles.captured_image(self, window)
        task = page_text.browser_task(window.app, text, ai=ai)
        if not task or (refinement is not None and task not in ("topic", "find")):
            raise ProbeError("tabs_invalid_request")
        if self.session.config["safety"]["max_batch"] < (2 if task in ("find_tab", "topic_tab") else 1):
            return Review("navigation", "Batch limit", "Try one action at a time.", "abstain")
        self.discard()
        self.last_menu = self.tool_context = self.tab_context = self.app_replay = None
        if task in ("switch", "undo_tab"):
            state = tab_titles.switch(self, text, boundary, stop, window=window)
            if state in ("opened", "undone", "uncertain"):
                self.passage = None
            if state == "opened":
                return Review("navigation", "Tab selected", "Type “Undo tab switch” to go back.", state)
            return self._tab_review(state)
        state = page_text.locate(self, text, boundary, stop, window=window, ai=ai, refinement=refinement)
        if state == "ambiguous" and isinstance(self.passage, page_text.AmbiguousSection):
            return Review("navigation", "Several headings match",
                          "In Quick bar, type Under followed by the parent heading within two minutes.", state)
        return self._page_review(text, state)

    def locate_text(self, text, *, boundary, stop, ai=False):
        from .page_text import locate
        self.discard()
        state = locate(self, text, boundary, stop, ai=ai)
        return self._page_review(text, state)

    def _page_review(self, text, state):
        from .page_text import is_heading, is_topic, topic_text
        if topic_text(text):
            result = {
                "opened": ("Text found", "Scrolled to the phrase in a suggested section. Check the match."),
                "present": ("Text found", "The phrase is visible in a suggested section. Check the match."),
                "missing": ("No match in the suggested section", "Try another description or use an exact heading."),
                "ambiguous": ("Several sections match", "Include a parent heading to narrow the search."),
            }.get(state)
            if result:
                return Review("navigation", *result, state)
        if is_topic(text):
            result = {
                "no_ai": ("Describe a section", "Enable local AI for unfamiliar phrases or give the exact heading."),
                "abstain": ("No clear suggestion", "Try a shorter description or give the exact heading."),
                "opened": ("Possible section found", "Scrolled to the only matching heading. Check the underlined text."),
                "present": ("Possible section in view", "Check the underlined heading for the topic you meant."),
                "missing": ("No matching heading", "Try a different description or give the exact heading."),
                "ambiguous": ("Several possible sections", "No scrolling. Try a more specific topic or an exact heading."),
            }.get(state)
            if result:
                return Review("navigation", *result, state)
        if is_heading(text):
            section = {
                "opened": ("Section found", "Scrolled to the heading and verified it stayed in view."),
                "present": ("Section in view", "The matching heading is already visible."),
                "missing": ("Heading not found", "Check the full heading. Only accessible, read-only labels are searched."),
                "ambiguous": ("Several sections match", "No scrolling. Try finding a phrase unique to that section."),
                "limit": ("Page too large", "Could not verify a unique heading within the search limit."),
                "changed": ("Section changed", "The heading could not be verified after scrolling. Check the page."),
            }.get(state)
            if section:
                return Review("navigation", *section, state)
        title, detail = {
            "tab_missing": ("No matching tab", "Check the title of the open tab. No page was searched."),
            "tab_ambiguous": ("Several tabs match", "Use more title words or specify the first or second tab."),
            "tab_stale": ("Tabs changed", "Check the browser and try again."),
            "tab_uncertain": ("Check the browser", "Could not verify the tab selection. Search stopped."),
            "tab_unavailable": ("Tabs unavailable", "Use a regular window with visible horizontal tabs."),
            "opened": ("Text found", "Scrolled to the requested match and underlined it."),
            "present": ("Text found", "Underlined the matching passage in view."),
            "first": ("Already at the first match", "Try Find the next one."),
            "stale": ("Start a new search", "The previous search expired or the page changed. Include the phrase again."),
            "limit": ("Search limit reached", "The page has too many elements or matches. Try a numbered occurrence."),
            "missing": ("No match in checked text", "Try fewer words. Forms and some page content are skipped."),
            "ambiguous": ("Several sections match", "Use a unique heading to narrow the text search."),
            "changed": ("Check the page", "The match moved or could not be verified after scrolling."),
            "unavailable": ("Page unavailable", "Use one normal browser window with accessible, read-only text."),
        }[state]
        if self.passage and state in ("opened", "present"):
            detail += ' For two minutes, try "Find the next one" or "Find the previous one".'
        return Review("navigation", title, detail, state)

    def switch_tab(self, text, *, boundary, stop):
        from .tab_titles import switch
        self.discard()
        state = switch(self, text, boundary, stop)
        return self._tab_review(state)

    @staticmethod
    def _tab_review(state):
        title, detail = {
            "opened": ("Tab selected", "Verified the switch. Choose Review undo to go back."),
            "present": ("Already selected", "The requested title matches the selected tab."),
            "ambiguous": ("Several tabs match", "Add title words or specify a position in one window, "
                          "such as “Switch to the second Project tab in Chrome”."),
            "missing": ("No matching tab", "Try another word from the title. No page was opened."),
            "closed": ("Browser unavailable", "Switching by title requires an existing browser window."),
            "stale": ("Tabs changed", "Check the original browser window, tab order and titles before retrying."),
            "unavailable": ("Tabs unavailable", "Use a normal window with a visible horizontal tab strip."),
            "uncertain": ("Check the browser", "Could not verify the switch. Check the selected tab before retrying."),
            "undone": ("Tab restored", "Verified the original selection."),
        }[state]
        return Review("navigation", title, detail, state)

    def check_display(self, text, *, boundary, stop):
        from . import display_turn
        self.discard()
        status = display_turn.inspect(self, text, boundary, stop)
        row = self.display_reading
        if status == "present" and row:
            self.session.run.emit(dict(event="editor_navigation" if row.image == display_turn.CODE
                                       else "browser_navigation", status="present"))
            hint = "Show it on new tabs only" if row.key == "bar" else "Turn it off" if row.value else "Turn it on"
            return Review("navigation", row.describe(row.value),
                          f'No setting changed. Say “{hint}” to review a change in this window.', status)
        if status == "limit":
            return Review("navigation", "Action limit reached", "The display check needs more navigation steps.", status)
        return Review("navigation", "Setting unavailable", "Could not verify the control. No setting changed.", status)

    def change_checked(self, text, approval, *, boundary, stop):
        from . import display_turn
        self._verify(stop)
        verified = display_turn.review(self, text, self.check.image_name())
        self.display_reading = None
        if not verified or verified != approval:
            return Review("navigation", "Review expired", "Check the setting again. No change sent.", "stale")
        row, desired = verified
        if row.image == display_turn.CODE:
            return self.code_appearance(text, boundary=boundary, stop=stop, checked=verified)
        return self.chrome_appearance(text, boundary=boundary, stop=stop, checked=verified)

    def code_appearance(self, text, *, boundary, stop, checked=None):
        from .code_appearance import OPTIONS, request, run_option
        self.discard()
        self.display_reading = None
        self._verify(stop)
        task = (checked[0].key, checked[1]) if checked else request(text, self.check.image_name())
        if task is None:
            return Review("code_appearance", "Unavailable", "Pick a VS Code window.", "abstain")
        state = run_option(self, task, boundary, stop, reference=checked[0] if checked else None)
        self.session.run.emit(dict(event="code_appearance", status=state))
        if checked and state == "stale":
            return Review("code_appearance", "Setting changed", "Check the VS Code option again. No change sent.", state)
        if state == "changed":
            title = "Change verified"
            old = OPTIONS[task[0]][1][self.code_receipt.before]
            note = f"VS Code confirmed the new setting. Choose Review undo to restore “{old}”."
            if task[0] == "layout":
                title = "Layout verified"
                sidebar = "visible" if task[1] & 1 else "hidden"
                panel = "visible" if task[1] & 2 else "hidden"
                note = f"Side bar {sidebar} · Panel {panel}. Choose Review undo to restore both."
        else:
            title, note = {
                "present": ("Already set", "The menu already shows this value. No setting changed."),
                "undone": ("Restored", "Verified the previous VS Code setting."),
                "limit": ("Batch limit", "This request exceeds the menu action budget."),
                "interrupted": ("Stopped", "No setting change was sent. The View menu may still be open."),
                "stale": ("Cannot restore", "The window, menu or setting no longer matches the last change."),
                "unavailable": ("Control unavailable", "Check the English View menu and the custom title bar."),
                "uncertain": ("Check View → Appearance", "Some changes may have taken effect. Nothing will be retried."),
            }[state]
        if task[0] == "layout" and state == "present":
            title, note = "Layout already set", "The side bar and panel already match your request."
        return Review("code_appearance", title, note, state)

    def chrome_appearance(self, text, *, boundary, stop, progress=None, checked=None):
        from .chrome_appearance import UNDO, describe, plan, run_plan, targets_for
        self.discard()
        self.display_reading = None
        self._verify(stop)
        tasks = ((checked[0].key, checked[1]),) if checked else plan(text, self.check.image_name())
        if tasks is None:
            return Review("chrome_appearance", "Unavailable", "Pick a Chrome window.", "abstain")
        state = run_plan(self, tasks, boundary, stop, progress, reference=checked[0] if checked else None)
        if checked and state == "stale":
            return Review("chrome_appearance", "Check Appearance", "The tab or setting changed. No change sent.", state)
        if state == "changed":
            old = targets_for(UNDO, self.chrome_receipt)
            title = "Change verified" if len(tasks) == 1 else f"{len(tasks)} verified · {len(old)} changed"
            note = f"Keep Appearance open. Review undo can restore {describe(old)}."
        else:
            title, note = {
                "present": ("Already set", "Verified all requested values. Nothing changed."),
                "undone": ("Restored", "Verified the previous Chrome preferences."),
                "stale": ("Setting unavailable", "Undo requires the original Appearance tab and matching settings."),
                "limit": ("Batch limit", "This request needs more steps than allowed. Try fewer settings."),
                "unavailable": ("Control unavailable", "Check Chrome's language, zoom and managed preferences."),
                "interrupted": ("Stopped", "No preference change was sent."),
                "partial": ("Stopped after changes", "Check Appearance. The full request could not be verified."),
                "uncertain": ("Check Appearance", "A change may have taken effect. No unverified action will be repeated."),
            }[state]
            if state in ("partial", "uncertain") and self.chrome_receipt:
                note += " Review undo covers only the remaining verified changes."
        return Review("chrome_appearance", title, note, state)

    def solve_game_here(self, window, *, boundary, stop):
        from .rule_play import solve_here
        self.discard()
        return self._rule_result(solve_here(self, window, boundary, stop), temporary=True)

    def play_rules(self, text, *, boundary, stop, progress=None):
        from .rule_play import new_game, request, run
        self.discard()
        task = request(text)
        if app := new_game(text):
            from . import game_browser
            if self.pid is not None or self.check is not None:
                raise ProbeError("tabs_window")
            self.app_replay = self.rule_receipt = None
            state = game_browser.run(self, app, boundary, stop, progress)
        elif task is None:
            return Review("rule_play", "Check the request", "Try “Play the Password Game”.", "abstain")
        else:
            state = run(self, task, boundary, stop, progress=progress)
        return self._rule_result(state, temporary=bool(app) or (task == "solve" and not self.rule_receipt))

    def _rule_result(self, state, *, temporary):
        self.session.run.emit(dict(event="rule_play", status=state))
        title, note = {
            "page": ("Check the page", "Pick the original game tab on neal.fun. Challenges and other sites are excluded."),
            "editor": ("Editor unavailable", "Use a blank, visible game editor. This browser layout may be unsupported."),
            "changed": ("Game changed", "Could not verify the game. No further actions will run."),
            "paused": ("No new rule", "Check the game. You can review undo or continue if the next rule appears."),
            "limit": ("Move limit reached", "Review the game, then use “Finish puzzle opening” for one edit or “Continue puzzle opening” for steps."),
            "stale": ("Game changed", "The page, editor or text no longer matches. No edits were sent."),
            "uncertain": ("Check the game", "An edit may have gone through. No automatic retry."),
            "interrupted": ("Stopped", "No more moves queued. Check the editor before continuing."),
            "handoff": ("Rule 10 visible", "Take over for human verification and the remaining rules."),
            "undone": ("Editor cleared", "Verified that the game editor is empty. Game progress may remain."),
        }[state]
        if temporary:
            if state == "handoff":
                note = "Take over for human verification and the remaining rules. No further input is queued."
            elif state in ("page", "changed", "editor"):
                note = "I couldn’t verify the game window or blank editor. No further input is queued."
            elif state == "paused":
                note = "The game text is in place. I couldn’t confirm Rule 10. Check the window before continuing."
            elif state == "interrupted":
                note = "I stopped. Check the game window before continuing."
            elif state == "uncertain":
                note = "I stopped. The entry may be partial. Check the game before continuing."
        return Review("rule_play", title, note, state)

    def sudoku_here(self, task, window, *, boundary, stop, progress=None):
        """One approved Quick bar action on the browser that opened it."""
        from . import puzzle_window
        self.discard()
        self.last_menu = self.tool_context = self.tab_context = self.app_replay = None
        status, count = puzzle_window.run_here(self, task, window, boundary, stop, progress=progress)
        return self._sudoku_review(status, count)

    def sudoku(self, text, *, boundary, stop, preview=False, progress=None):
        from . import puzzle_window
        from .sudoku import request, run_board
        self.discard()
        if os.name != "nt":
            raise ProbeError("tabs_window")
        if self.pid is None:
            command = puzzle_window.request(text, self.sudoku_target)
            if not command:
                return Review("sudoku", "Unavailable", "Name Chrome or Edge in the puzzle request.", "abstain")
            status, count = puzzle_window.run(self, command, boundary, stop, preview=preview, progress=progress)
            if (command.grid or command.fresh) and status in ("page", "grid", "stale"):
                return Review("sudoku", "Board not verified", "The new window did not show the expected playable board. "
                              "Check the puzzle and zoom. No entries made.", status)
        else:
            self._verify(stop)
            task = request(text, (self.check.image_name() or "").lower())
            if not task:
                return Review("sudoku", "Unavailable", "Choose a Chrome or Edge puzzle window.", "abstain")
            status, count = run_board(self, task, boundary, stop, preview=preview, progress=progress)
        return self._sudoku_review(status, count)

    def _sudoku_review(self, status, count):
        from .sudoku import Inspection
        if isinstance(count, Inspection):
            return Review("sudoku", count.title, count.detail, status)
        detail = {
            "hard": ("Hard Sudoku", "Generate a puzzle with one solution that needs more than simple singles. "
                     "Its starting digits appear in the browser command line."),
            "fresh": ("New Sudoku", "A random puzzle with one verified solution will be generated on approval. "
                      "Its starting digits appear in the browser command line."),
            "practice": ("Offline Sudoku", "Open board starts a new browser window. The puzzle appears in process arguments."),
            "opened": ("Sudoku ready", "Verified the offline board. Ask “Solve Sudoku” or “Next Sudoku move”."),
            "page": ("Unsupported page", "Use Open Sudoku or the direct east.websudoku.com board."),
            "grid": ("Board unavailable", "Keep all 81 cells visible. Check the zoom and pencil marks."),
            "stale": ("Board changed", "The window, puzzle and previous entries must still match. No edits made."),
            "ambiguous": ("Multiple solutions", "The fixed clues allow several solutions. No edits made."),
            "invalid": ("No solution", "Check existing digits for mistakes. No edits made."),
            "limit": ("Search limit reached", "Could not verify a unique answer. No edits made."),
            "complete": ("Sudoku already solved", "All rows, columns and boxes are valid."),
            "unique": ("One solution", f"Ready to fill {count} empty cells. No changes yet."),
            "restore": ("Undo available", f"Ready to restore {count} entries to their previous state."),
            "undone": ("Restored original entries", f"Restored {count} verified cells."),
            "filled": ("Filled one cell", "Request Undo Sudoku to restore it."),
            "corrected": ("Mistakes corrected", f"Corrected {count}. Blank cells stayed empty. "
                          "Undo Sudoku restores your original entries."),
            "repaired": ("Sudoku solved", f"Verified all 81 cells. Updated {count}. Undo Sudoku restores the original entries."),
            "solved": ("Sudoku solved", f"Verified all 81 cells. Filled {count}. Use Undo Sudoku to restore."),
        }
        title, note = detail.get(status, (f"Stopped after {count} verified",
                                         "Check the board. Try Undo Sudoku before continuing."))
        if status == "filled" and self.sudoku_receipt:
            from .sudoku import explain_step
            note = explain_step(self.sudoku_receipt) + " Undo Sudoku restores it."
        elif status == "repaired" and self.sudoku_receipt:
            original, final = self.sudoku_receipt.before, self.sudoku_receipt.after
            corrections = sum(a not in ("0", b) for a, b in zip(original, final))
            note = (f"Corrected {corrections} and filled {original.count('0')} blanks. Verified all 81 cells. "
                    "Undo Sudoku restores your original entries.")
        elif status == "solved" and self.sudoku_receipt:
            total = sum(a != b for a, b in zip(self.sudoku_receipt.before, self.sudoku_receipt.after))
            if total > count:
                note = f"Verified all 81 cells. Filled {count} more. Undo Sudoku restores all {total} entries."
        elif status == "interrupted" and self.sudoku_receipt and self.sudoku_receipt.unfinished:
            note = "Ask Resume Sudoku to continue on this unchanged board, or Undo Sudoku to restore it."
        return Review("sudoku", title, note, status)

    def navigate_sequence(self, text, *, boundary, stop, ai=False, allow_start=False, explicit=False, progress=None,
                          workspace=False, automatic=False, selection=None):
        """One approved multi-app turn. Keep all window leases out of the connected workspace."""
        from .app_sequence import execute, parse
        if (os.name != "nt" or self.pid is not None or self.check is not None or
                not boundary or stop is None):
            raise ProbeError("tabs_window")
        from . import app_choice, workspace_plan
        if not workspace and (options := app_choice.plans(text)):
            return app_choice.run(self, options, boundary, stop, progress, selection, ai=ai)
        if selection is not None:
            raise ProbeError("named_changed")
        follow = workspace_plan.follow_steps(self, text) if workspace else ()
        self.tool_context = self.tab_context = self.app_replay = None
        if follow:
            if explicit is not False:
                raise ProbeError("named_changed")
            return execute(self, follow, boundary, stop, ai=False, startup=False, explicit=False,
                           progress=progress, automatic=automatic)
        verified = ()
        partial = ()
        if workspace:
            if workspace_plan.repeat_request(text):
                fixed = self.plan_memory.repeat(allow_start)
                if not fixed or explicit is not False:
                    return Review("navigation", "Plan unavailable", "Enable a verified plan first.", "abstain")
                # Never re-arm a permission revoked while the worker was running.
                complete = False
                try:
                    result = execute(self, fixed, boundary, stop, ai=False, startup=allow_start,
                                     explicit=fixed[0].explicit, progress=progress)
                    complete = result.outcome == "opened" and bool(self.app_replay) and not stop.is_set()
                    return result
                finally:
                    if not complete:
                        self.plan_memory.disable()
            steps = workspace_plan.parse(text)
            verified = self.plan_memory.lookup(steps)
            if not verified:
                partial = self.plan_memory.prefill(steps)
                if partial and all(p.exact for s in partial for p in s.purposes):
                    return Review("navigation", "Check the plan", "These views cannot be combined in this order.", "abstain")
            # Check the original inferred plan before substituting fixed routes.
            # A successful past run cannot grant automatic execution.
            if (explicit is not False or (automatic is not False and not workspace_plan.hands_free(steps, allow_start))
                    or (not verified and ai is not True and any(s.purposes for s in steps))):
                return Review("navigation", "Review the plan", "Check the apps and permissions first.", "abstain")
            explicit = bool(steps) and all(s.explicit for s in steps)
        else:
            steps = parse(text, ai=ai)
        if not steps:
            return Review("navigation", "Check the sequence", "Name one supported app per group.", "abstain")
        if verified or partial:
            self.plan_memory.forget(steps)
        on_file_tools = None
        if workspace and steps[-1].file_goal:
            from functools import partial as bind
            on_file_tools = bind(self.plan_memory.remember_tools, steps[:-1])
        result = execute(self, verified or partial or steps, boundary, stop, ai=False if verified else ai,
                         startup=allow_start, explicit=explicit, progress=progress, automatic=automatic,
                         on_file_tools=on_file_tools)
        if workspace and result.outcome == "opened" and self.app_replay and not stop.is_set():
            self.plan_memory.remember(steps, self.app_replay)
        return result

    def _switch_question(self, text, image, boundary, stop):
        from . import chrome_intent
        from .navigation import cost
        clauses = chrome_intent.question(text, image)
        if not clauses:
            return None
        limit = self.session.config["safety"]["max_batch"]
        minimum = min((cost(routes) for routes in chrome_intent.possible_routes(clauses)), default=None)
        if minimum is None:
            return Review("navigation", "Same switch", "Ask about the same setting just once.", "abstain")
        if minimum > limit:
            return Review("navigation", "Batch limit", "This request needs more steps than allowed.", "abstain")
        choice = chrome_intent.resolve(self.session, clauses, self.switch_meanings, boundary, stop)
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        return choice or Review("navigation", "Which Chrome setting?",
                                "Try naming the switch. No settings were read.", "abstain", True)

    def _finish_switch_question(self, choice, result, stop):
        if not choice or result.outcome not in ("opened", "present") or stop.is_set():
            return result
        choice.remember(self.switch_meanings)
        note = "Local AI matched your question to these settings." if choice.inferred else "Rechecked without a model call."
        return replace(result, inferred=choice.inferred, detail=f"{result.detail} {note}")

    def navigate_here(self, text, window, *, boundary, stop, typed=False):
        """Use only the originating window. There is no discovery or launch fallback."""
        from .navigation import cost

        if (os.name != "nt" or self.pid is not None or self.check is not None
                or not boundary or not stop or stop.is_set() or not window or type(typed) is not bool):
            raise ProbeError("tabs_cancelled")
        metric = ""
        if typed:
            # Only a selected canonical command can reach the native worker.
            from . import tool_choices
            routes = tool_choices.routes(window.app, text)
        else:
            from . import here_commands
            routes = here_commands.for_window(window.app, text)
            metric = here_commands.measurement(window.app, text)
        if not routes or any(owner != window.app for owner, _ in routes):
            raise ProbeError("tabs_invalid_request")
        spare = self.session.config["safety"]["max_batch"] - cost(routes)
        if spare < 0:
            return Review("navigation", "Batch limit", "Try one tool at a time.", "abstain")
        with window.trusted_image(stop):
            self.discard()
            self.last_menu = self.tool_context = self.tab_context = self.app_replay = None
            if metric and routes == ((window.app, "tasks"),):
                return self._measure_here(window, routes, metric, boundary, stop)
            # The native helper and DispatchGuard retain the original input clock
            # over the popup-to-app handoff and each verified step of the batch.
            return self._navigate((routes, False), window.pid, window.handle, window.verify,
                                  boundary, stop, window.focus, spare=spare)

    def _measure_here(self, window, routes, metric, boundary, stop):
        from functools import partial
        from . import here_commands, launch, navigation
        from .annotations import TaskBadge

        badge = getattr(self.session, "task_badge", None)
        show = isinstance(badge, TaskBadge)
        step = (boundary[0], 1, 1, launch.CATALOG[window.app].title)

        def focus(guard):
            window.focus(guard)
            guard.pin_browser_windows()

        if show:
            badge.post(*step, "running")
        answer = None
        try:
            answer = navigation.tab_usage(
                self.session.run, window.pid, window.handle, window.app, boundary, stop, window.verify,
                metric=metric, focus=focus, open_routes=routes,
                on_read=partial(badge.sampling, boundary[0], 1, metric) if show else None)
            if stop.is_set():
                return Review("navigation", "Stopped", "Tab comparison interrupted.", "interrupted")
            if not answer:
                return Review("navigation", "Check Task Manager",
                              "I couldn’t confirm the visible tab readings.", "uncertain")
            return Review("navigation", here_commands.MEASURE_LABELS[metric], str(answer), "opened")
        finally:
            if show:
                if not stop.is_set() and answer:
                    badge.post(*step, "verified", reading=answer)
                else:
                    badge.post(*step, "stopped" if stop.is_set() else "check")

    def navigate_named(self, text, *, boundary, stop, ai=False, allow_start=False, repeat=False,
                       replay_context=None):
        """Grant only this request. Never connect the discovered app to other tools."""
        from . import chrome_status, launch
        from .interruption import DispatchGuard
        from .navigation import (ToolContext, continuing, cost, named_app, next_goals, next_tool,
                                 device_report, permission_followup, preference_page, recent_tool, repeated_goals)
        if (os.name != "nt" or self.pid is not None or self.check is not None or
                boundary is None or stop is None):
            raise ProbeError("tabs_window")
        if replay_context is not None:
            from .navigation import automatic_views
            if (self.tool_context is not replay_context or stop.is_set()
                    or not automatic_views(replay_context, text, self.session.config["safety"]["max_batch"])):
                raise ProbeError("named_changed")
            ai, allow_start, repeat = False, False, True
        routes = ()
        goals = repeated_goals(self.tool_context, text, ai=ai)
        prior = self.tool_context if continuing(text) or goals else None
        self.tool_context = self.tab_context = None
        if continuing(text):
            routes = next_tool(prior, text)
            goals = () if routes else next_goals(prior, text, ai=ai)
            if not routes and not goals:
                return Review("navigation", "Name the app", "No matching recent tool. Include the app name.", "abstain")
            explicit, allow_start = None, False
            app = prior.app
            command = permission_followup(text) or chrome_status.followup(text) or text.strip()[4:]
        elif goals:
            explicit, allow_start = None, False
            app, command = prior.app, text
        elif repeat:
            raise ProbeError("named_changed")
        else:
            explicit = launch.request(text)
            app, command = explicit or (named_app(text, ai=ai), text)
        if not app:
            raise ProbeError("tabs_window")
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        self.app_replay = None
        # Resolve before launch. An abstention or over-budget command must
        # have no side effects, including starting the named program.
        choice = None
        if not prior and not explicit and app == "chrome" and ai is True:
            choice = self._switch_question(command, "chrome.exe", boundary, stop)
            if isinstance(choice, Review):
                return choice
            if choice:
                if self.pid is not None or self.check is not None:
                    raise ProbeError("named_changed")
                # Only a switch question can produce this canonical read.
                # Generic AI navigation remains unable to request a value.
                command, ai = choice.command, False
        if prior and goals and all(p.exact for p in goals):
            from .goal_views import valid_routes
            routes = tuple((app, p.exact) for p in goals)
            if not valid_routes(goals, routes):
                return Review("navigation", "No clear plan", "Try naming each view.", "abstain")
        if not prior and command and ai is True:
            from .goal_views import descriptive_group
            goals = descriptive_group(command, app+".exe") or ()
        if goals and not routes:
            prepared = self._resolve_views(goals, boundary, stop, None)
        elif prior:
            # Reuse never turns an inferred route into a permission reading.
            prepared = routes, bool(goals)
            if cost(routes) > self.session.config["safety"]["max_batch"]:
                return Review("navigation", "Batch limit", "Use fewer steps.", "abstain")
        else:
            prepared = self._plan_navigation(command, app+".exe", boundary, stop, ai) if command else ((), False)
        if isinstance(prepared, Review):
            return prepared
        if prior and not recent_tool(prior):
            raise ProbeError("named_changed")
        spare = self.session.config["safety"]["max_batch"] - cost(prepared[0])
        fits = spare >= 1
        options = {"preferences": True} if preference_page(prepared[0]) else {}
        if app in ("chrome", "msedge") and prepared[0]:
            options["browser_route"] = (self.session.run, prepared[0])
        with launch.acquire(app, boundary, stop, allow_start=allow_start is True and fits, **options) as (window, launched):
            pid, handle, verify, focus = window
            if prior:
                if launched or pid != prior.pid or not recent_tool(prior):
                    raise ProbeError("named_changed")
                if handle != prior.handle:
                    if replay_context is not None:
                        raise ProbeError("named_changed")
                    # select() can return the original editor's validated Preferences
                    # dialog after a first request opened it. Check ownership again.
                    from . import named_window
                    if not options.get("preferences") or app not in ("audacity", "pcbnew", "eeschema"):
                        raise ProbeError("named_changed")
                    desktop = named_window.Desktop()
                    if desktop.owner(handle, 4) != prior.handle or desktop.owner(prior.handle, 6) != handle:
                        raise ProbeError("named_changed")
                    verify(stop)
            if command:
                result = self._navigate(prepared, pid, handle, verify, boundary, stop, focus,
                                        spare=spare - int(launched), request=command)
                if result.outcome in ("opened", "present") and not stop.is_set():
                    from .app_sequence import Step, replay_command
                    self.app_replay = replay_command((Step(app, command, explicit=bool(explicit)),), (prepared,))
                    read = not prepared[1] and device_report(command, prepared[0])
                    context = prior or ToolContext(app, pid, handle)
                    switches = not prepared[1] and bool(chrome_status.report(command, prepared[0]))
                    self.tool_context = context.after_success(pid, handle, goals, prepared[0],
                                                              permission_read=read, switch_read=switches)
                    if prior and goals and all(p.exact for p in goals):
                        detail = result.detail.removeprefix("Local AI chose this destination. ")
                        result = replace(result, detail=detail + " Reused the verified route without local AI.")
                return self._finish_switch_question(choice, result, stop)
            with DispatchGuard(boundary, stop, target_focus=handle) as guard:
                verify(stop)
                focus(guard)
                verify(stop)
                guard.check()
                if guard.boundary[1] != handle:
                    raise ProbeError("named_focus")
            state = "opened" if launched else "present"
            self.session.run.emit(dict(event="application", status=state))
            if not stop.is_set():
                self.app_replay = "Open " + launch.CATALOG[app].title
                self.tool_context = ToolContext(app, pid, handle)
            return Review("navigation", launch.CATALOG[app].title,
                          "Started and verified." if launched else "Switched to the open window.", state)

    def show_in_explorer(self, text, *, boundary, stop):
        from . import explorer, explorer_goals
        if self.pid is not None or self.check is not None:
            raise ProbeError("tabs_window")
        goal = explorer_goals.request(text)
        if goal is None:
            return Review("navigation", "Check the request", "Name one supported folder or file.", "abstain")
        self.discard()
        self.app_replay = None
        state = explorer.navigate(self.session.run, goal, stop, boundary)
        self.session.run.emit(dict(event="explorer_navigation", status=state))
        return Review("navigation", *explorer.outcome(goal, state), state)

    def check_capacity(self, text, *, boundary, stop):
        """Sample once, then use the original input boundary for the entire handoff."""
        from . import app_sequence, system_status
        from .interruption import DispatchGuard
        goal = system_status.conditional(text)
        if (os.name != "nt" or not goal or self.pid is not None or self.check is not None
                or not boundary or stop is None):
            raise ProbeError("tabs_window")
        self.discard()
        self.app_replay = self.tab_context = self.tool_context = None
        with DispatchGuard(boundary, stop) as guard:
            guard.check()
            decision = goal.evaluate(system_status.read(goal.kind))
            guard.check()
        if decision is None:
            return Review("navigation", "Reading unavailable", "Nothing opened. Try again.", "abstain")
        matched, summary = decision
        if not matched:
            return Review("navigation", "Condition not met", summary + ". Nothing opened.", "skipped")
        if stop.is_set() or self.pid is not None or self.check is not None:
            raise ProbeError("tabs_cancelled")
        if goal.kind == "disk":
            result = self.open_windows_settings("Open Windows Storage settings", boundary=boundary, stop=stop)
            success = result.outcome == "verified"
        else:
            app = {"Chrome": "chrome", "Edge": "msedge"}[goal.browser]
            step = app_sequence.Step(app, "Open Browser Task Manager", workspace=True, tab_metric="memory")
            if step.routes() != ((app, "tasks"),):
                raise ProbeError("named_changed")
            try:
                result = app_sequence.execute(self, (step,), boundary, stop, ai=False, startup=False,
                                              explicit=False, progress=None)
                success = result.outcome == "opened"
            finally:
                # Do not save an unconditional route or a follow-up to the browser.
                self.app_replay = self.tab_context = self.tool_context = None
        if success and not stop.is_set():
            self.app_replay = text
        return Review(result.kind, result.title, summary + ". Condition met.\n" + result.detail, result.outcome)

    def open_windows_settings(self, text, *, boundary, stop, ai=False):
        from . import powertoys, settings_navigation, settings_pages, settings_intent
        from .interruption import DispatchGuard
        if self.pid is not None or self.check is not None:
            raise ProbeError("tabs_window")
        module = powertoys.request(text)
        page = None if module else settings_pages.request(text)
        goal = settings_intent.question(text) if not module and page is None and ai is True else None
        inferred = False
        if goal:
            if not boundary or stop is None:
                raise ProbeError("tabs_window")
            key = self.windows_meanings.pop(goal.key, None)
            if key not in goal.choices:
                inferred = True
                with DispatchGuard(boundary, stop) as guard:
                    key = settings_intent.choose(self.session, goal, guard)
            if self.pid is not None or self.check is not None or stop.is_set():
                raise ProbeError("tabs_cancelled")
            if key in goal.choices:
                if goal.tools:
                    module = key
                else:
                    page = settings_pages.PAGES[key]
        if not module and page is None:
            product = "PowerToys" if goal and goal.tools else "Windows"
            return Review("navigation", "Check the request", f"Name one {product} settings page.", "abstain", inferred)
        self.discard()
        self.app_replay = None
        from .annotations import TaskBadge
        badge = getattr(self.session, "task_badge", None)
        show = isinstance(badge, TaskBadge) and boundary and stop is not None and not stop.is_set()
        label = "PowerToys" if module else "Windows Settings"
        state = "cancelled"
        if show:
            badge.post(boundary[0], 1, 1, label, "running")
        try:
            if module:
                state = powertoys.navigate(self.session.run, module, stop, boundary)
                result = powertoys.outcome(module, state)
            else:
                follow = (goal is None and page in settings_pages.CHILD_PAGES
                          and self.session.config["safety"]["max_batch"] >= 2)
                state = settings_navigation.navigate(self.session.run, page, stop, boundary, follow=follow)
                result = settings_navigation.outcome(page, state)
        finally:
            if show:
                badge.post(boundary[0], 1, 1, label, "stopped" if stop.is_set() or state == "cancelled"
                           else "verified" if state == "verified" else "check")
        self.session.run.emit(dict(event="windows_settings", status=state))
        if goal and state == "verified" and not stop.is_set():
            self.windows_meanings[goal.key] = key
            if len(self.windows_meanings) > 8:
                self.windows_meanings.pop(next(iter(self.windows_meanings)))
        return Review("navigation", *result, state, inferred)

    def known_page(self, purpose, via_menu, *, continuing=False, verify_saved=False):
        from .page_intent import Purpose
        live = self.session_page(purpose, via_menu, continuing=continuing)
        if (live or continuing or not self.page_hints or type(purpose) is not Purpose
                or not self.check or not self.writable or purpose.key(via_menu) in self.skipped_pages):
            return live
        try:
            topic = self.page_hints.saved(purpose, via_menu)
            if topic:
                if verify_saved:
                    self.page_hints.verify(self)
                return purpose.destination(topic)
        except (OSError, ValueError, RecursionError):
            if verify_saved:
                self.page_hints = None
                raise ProbeError("tabs_stale") from None
        return None

    def session_page(self, purpose, via_menu, *, continuing=False):
        """Reuse only a topic, never an action, control identifier or page position."""
        from .page_intent import Purpose
        if (type(purpose) is not Purpose or not self.writable or self.check is None or
                not purpose.valid()):
            return None
        record = self.page_meanings.get(purpose.key(via_menu, continuing=continuing))
        if (record and record.lease is self.check and record.pid == self.pid and record.handle == self.handle
                and record.topic in purpose.choices):
            return purpose.destination(record.topic)
        return None

    def remember_panel(self, task):
        """Retain only user-supplied names, never discovered menu strings or actions."""
        if task and task.option and task.option.endswith(" panel"):
            stem = task.option.removesuffix(" panel")
            self.panel_names = (stem,) + tuple(n for n in self.panel_names if n != stem)[:7]

    def inspect_menu(self, text, *, boundary, stop, progress=None):
        from . import menu_path
        self.discard()
        self.settings_dialog = None
        self.tree_replay = ""
        result = menu_path.navigate(self, text, boundary, stop, progress, inspect=True)
        if not isinstance(result, menu_path.Snapshot):
            self.session.run.emit(dict(event="menu_appearance", status="unavailable"))
            return Review("navigation", *menu_path.OUTCOMES[result], result)
        trail = result.trail
        task = menu_path.edit_request(text, trail.lease.image_name())
        if not result.matches(self, task):
            raise ProbeError("tabs_stale")
        name = menu_path.display_option(trail.item)
        value = "on" if task.desired else "off"
        if result.before == task.desired:
            self.remember_panel(task)
            self.session.run.emit(dict(event="menu_appearance", status="present"))
            return Review("navigation", f"{name} is already {value}", "Checked twice. No change needed.", "present")
        if len(trail.labels) + 1 > self.session.config["safety"]["max_batch"]:
            return Review("navigation", "Move limit reached", "The path and change exceed the action limit.", "budget")
        self.menu_offer = result
        self.session.run.emit(dict(event="menu_appearance", status="preview"))
        old = "on" if result.before else "off"
        title = f"Turn {name} {value}?"
        if name.startswith("Show "):
            title = ("Show " if task.desired else "Hide ") + name[5:] + "?"
        return Review("navigation", title, menu_path.display_path(trail.labels) +
                      f" → {name} is {old}. The app may save this setting. Apply only in a trusted window.", "review")

    def set_panel(self, text, *, boundary, stop):
        """The explicit panel button requests one visibility state, never a blind toggle."""
        from . import menu_path
        self._verify(stop)
        pane = menu_path.panel_request(text, self.check.image_name())
        if not pane:
            raise ProbeError("tabs_invalid_request")
        result = self.inspect_menu(text, boundary=boundary, stop=stop)
        if result.outcome == "review":
            snapshot = self.menu_offer
            if not snapshot or not snapshot.accepts(self, pane):
                raise ProbeError("tabs_stale")
            result = self.apply_menu(text, snapshot, boundary=boundary, stop=stop)
        if result.outcome in ("changed", "present"):
            state = "on" if pane.desired else "off"
            return Review("navigation", f"{pane.panel_title()} is {state}", result.detail, result.outcome)
        return result

    def apply_menu(self, text, snapshot, *, boundary, stop):
        from . import menu_path
        state = menu_path.apply_mark(self, text, snapshot, boundary, stop)
        if state == "changed":
            self.remember_panel(snapshot.requested)
        self.session.run.emit(dict(event="menu_appearance", status=state))
        title, note = {
            "changed": ("Checkmark changed", "Verified the new checkmark. Review undo can restore it for two minutes."),
            "undone": ("Checkmark restored", "Verified the previous menu checkmark."),
            "budget": ("Move limit reached", "The path and change exceed the action limit."),
            "stale": ("Review expired", "Could not verify the same menu and checkmark. No change sent."),
            "uncertain": ("Check the menu", "A change may have taken effect. It will not be retried."),
        }[state]
        return Review("navigation", title, note, state)

    def open_menu(self, text, *, boundary, stop, progress=None, ai=False):
        from . import menu_path
        self.discard()
        self.settings_dialog = None
        self.tree_replay = ""
        state = menu_path.navigate(self, text, boundary, stop, progress, ai=ai)
        if isinstance(state, menu_path.Checkmark):
            self.session.run.emit(dict(event="tree_navigation", status="located"))
            status = "checked" if state.checked else "unchecked"
            return Review("navigation", f"{menu_path.display_option(state.option)} is {status}",
                          "Verified the menu checkmark. No option was selected.", "located")
        self.session.run.emit(dict(event="tree_navigation", status="unavailable" if state in ("unreadable", "unclear") else state))
        return Review("navigation", *menu_path.OUTCOMES[state], state)

    def navigate_tree(self, text, *, boundary, stop, progress=None, ai=False):
        from . import page_goals, page_intent, tree_goals, tree_navigation
        self.discard()
        self.tree_replay = ""
        image = self.check.image_name() if self.check else None
        goal = tree_goals.request(text, image)
        via_menu = tree_goals.menu_body(text, image) is not None
        continuing = tree_goals.is_continuation(text)
        purpose = goal if isinstance(goal, page_intent.Purpose) else None
        remembered = None
        if purpose:
            previous = self.settings_dialog if continuing else None
            if ai is not True:
                if purpose.control:
                    return Review("navigation", "Name the control", "Try “Find the font size control in preferences”.", "abstain")
                return Review("navigation", "Name the page", "Try “Find the Units page in settings”.", "abstain")
            remembered = self.known_page(purpose, via_menu, continuing=continuing, verify_saved=True)
            # Consume before dispatch. Only a new verified selection may
            # restore the entry, including on interruption or provider loss.
            key = purpose.key(via_menu, continuing=continuing)
            self.page_meanings.pop(key, None)
            if remembered and not continuing and self.page_hints and self.page_hints.saved(purpose, via_menu):
                # A failed or cancelled search must not keep steering this connection.
                self.skipped_pages.add(key)
            if continuing and not remembered and not tree_navigation.dialog_available(self, boundary, stop):
                self.settings_dialog = None
                return Review("navigation", *tree_navigation.OUTCOMES["dialog_missing"], "dialog_missing")
            goal = remembered or page_intent.resolve(self, purpose, boundary, stop)
            if continuing and self.settings_dialog is not previous:
                raise ProbeError("tabs_stale")
            if not goal:
                if purpose.control:
                    return Review("navigation", "Unclear setting", "Name one control in the settings window.", "abstain")
                return Review("navigation", "Unclear page", "Name one page in the settings window.", "abstain")
        if not goal:
            return Review("navigation", "Check the path", "Try “Open settings tree Display > Colors”.", "abstain")
        self._drop_adapter()
        lease = self.check
        options = {"via_menu": True} if via_menu else {}
        if continuing:
            options["continuing"] = True
        state = tree_navigation.navigate(self, goal, boundary, stop, progress, **options)
        reading = state if isinstance(state, tree_navigation.AudioReading) else None
        if reading:
            state = "interrupted" if stop.is_set() else reading.status
        self.session.run.emit(dict(event="tree_navigation", status=state))
        title, detail = tree_navigation.OUTCOMES[state]
        if isinstance(goal, page_goals.Search) and goal.control:
            if state in ("missing", "returned_missing"):
                title, detail = "Setting not found", "I couldn't verify the requested controls."
            elif state in ("ambiguous", "returned_ambiguous"):
                title, detail = "Several matches", "I couldn't identify a unique control."
            if state in ("returned_missing", "returned_ambiguous"):
                detail += " Returned to the starting page."
        if state in ("present", "opened") and not stop.is_set():
            if continuing:
                self.tree_replay = "Now find " + goal.labels[0] if purpose else text
                if purpose and purpose.control:
                    self.tree_replay += " control"
            else:
                self.tree_replay = tree_goals.menu_command(goal) if via_menu else goal.command()
            if isinstance(goal, tree_goals.Dialog):
                title = "Preferences opened" if state == "opened" else "Preferences already open"
                detail = "No values changed. Try “Now find audio devices”."
            if isinstance(goal, page_goals.Search) and goal.control:
                title = "Setting found"
                detail = "The requested control is visible. Its value is unchanged."
                if goal.pair:
                    title = "Both settings found"
                    detail = "Verified both controls on the same page. No values changed."
                if reading:
                    title = "Audio buffer duration"
                    detail = (f"{reading.samples:,} samples at {reading.hz:,} Hz = "
                              f"{1000 * reading.samples / reading.hz:.2f} ms per buffer. "
                              "Total audio latency can differ. No settings changed.")
            if (isinstance(goal, page_goals.Search) and not goal.control and len(goal.labels) > 1
                    and goal.labels[0] in ("audio output", "audio input")):
                title = goal.labels[0].capitalize() + " found"
                detail = "The cursor left the device selection unchanged."
            if purpose and lease is self.check and goal.labels[0] in purpose.choices:
                topic = goal.labels[0]
                if not continuing and self.page_hints and self.page_hints.saved(purpose, via_menu) == topic:
                    self.skipped_pages.discard(key)
                self.page_meanings[key] = _PageMeaning(lease, self.pid, self.handle, topic)
                if len(self.page_meanings) > 8:
                    self.page_meanings.pop(next(iter(self.page_meanings)))
                detail = (f"Verified {topic.title()} again without calling the model." if remembered else
                          f"Local AI chose {topic.title()}. The same question can reuse this topic.")
                if purpose.control:
                    detail = f"Verified {topic.title()}. No value changed." + (
                        " Reused the previous choice." if remembered else " Local AI identified the control.")
        return Review("navigation", title, detail, state, bool(purpose and not remembered))

    def _review_discovered_view(self, goal, reading, view, guard, *, phrase=None):
        """Bind one off-page display change to the exact element found by the tab search."""
        from .views import meaning
        observed, identity = reading
        inferred = phrase is not None
        location = f"Tab {view.active} of {view.count}"
        if goal.tab:
            location = f"{goal.tab.title()} · " + location
        if inferred:
            location += " · Local AI suggestion"
        if observed == "mixed":
            return Review("navigation", location, f"{goal.label.capitalize()} is partly checked. No change prepared.",
                          "abstain", inferred)
        if (observed == "checked") == goal.desired:
            return Review("navigation", location, f"{goal.label.capitalize()} is already {observed}.", "unchanged", inferred)
        self._open(Request("views", ""), guard.stop)
        guard.check()
        self._verify(guard.stop)
        command = ("show " if goal.desired else "hide ") + goal.label
        result = self.session.preview(command, False, cancelled=guard.stop)
        ticket = self.session.pending
        if result.get("result") != "preview" or ticket is None or len(ticket.changes) != 1:
            raise ProbeError("view_stale")
        key, desired = ticket.changes[0]
        if (meaning(key) != goal.label or desired is not goal.desired or
                self.session.backend.ask(f"bind {key} {identity}") != "bound"):
            raise ProbeError("view_stale")
        self._verify(guard.stop)
        guard.check()
        self.pending = Review("views", f"{location} · Review change", ticket.lines()[0], "preview", inferred)
        self.ticket, self.expires = ticket, ticket.expires
        self._pending_phrase = phrase
        return self.pending

    def _can_repeat_display(self, text, ai):
        binding = self._view_binding
        return (binding is not None and binding.restored and ai is True and self.writable
                and self.kind == "views" and type(text) is str and binding.phrase == text
                and binding.route is self.session.last_route and binding.route is self.session.backend.replay
                and not self.session.backend.closed)

    def explore_tabs(self, text, *, boundary, stop, ai=False, progress=None, ocr_approved=False):
        """Open a named tab or find a page by one accessible control. Never invoke the control."""
        from . import named_window, tab_explore
        from .interruption import DispatchGuard

        self.discard()
        self._verify(stop)
        if (os.name != "nt" or not self.writable or not self.handle or boundary is None or stop is None
                or not tab_explore.eligible(self.check.image_name())):
            raise ProbeError("tabs_window")
        query = tab_explore.request(text)
        if ocr_approved is not False or (query and query.painted):
            from .tree_goals import eligible
            if not (ocr_approved is True and query and query.painted and eligible(self.check.image_name())):
                raise ProbeError("tabs_invalid_request")
        if not query or (query.inferred and ai is not True):
            return Review("navigation", "Name a tab or control",
                          "Try “Open the Playback tab” or “Open the tab with the Monitor button”.", "abstain")
        start = time.perf_counter_ns()
        limit = self.session.config["safety"]["max_batch"]
        with DispatchGuard(boundary, stop) as guard:
            if query.inferred and query.role == "checkbox" and self._can_repeat_display(text, ai):
                try:
                    guard.check()
                    review = self.preview("replay", stop=stop)
                    guard.check()
                    if review is not self.pending or review.kind != "views":
                        raise ProbeError("view_stale")
                    self._pending_phrase = text
                    self.pending = replace(review, title="Review previous display change",
                                           detail=review.detail + "\nPreviously approved AI suggestion. No new model call.")
                    return self.pending
                except BaseException:
                    self._view_binding = None
                    self.discard()
                    raise
            key = None
            remembered = None
            if query.inferred and query.role == "button":
                key = sha256(query.label.encode("ascii")).digest()
                if self.kind == "tabs" and not self.session.backend.closed:
                    remembered = self._button_meanings.pop(key, None)
            goal = remembered or tab_explore.resolve(self.session, query, guard)
            if goal is None:
                if query.role == "checkbox":
                    return Review("navigation", "No clear setting", "Try “Find and turn on gridlines”.", "abstain")
                return Review("navigation", "No clear label", "Try the exact name of a button.", "abstain")
            self._verify(stop)
            self._open(Request("tabs", ""), stop)
            self.tab_replay = ""
            self.session.last_route = self.session.verified_view = None
            self.session.can_undo = False
            self.completed = self.session.completed = 0
            try:
                bridge = self.session.backend
                origin = bridge.read()
                guard.check()
                self._verify(stop)
                guard.target_focus = self.handle
                named_window.focus_window(named_window.Desktop(), self.handle, stop, guard)
                result, view, moves = tab_explore.seek(
                    bridge, goal, origin, limit, self.handle, guard, self._verify, progress,
                    ocr_approved=ocr_approved)
                guard.check()
                if goal.desired is not None and isinstance(result, tuple):
                    self.completed = self.session.completed = moves
                    self.session.verified_view = view
                    self.session.can_undo = view != origin
                    self.session.run.emit(dict(event="tabs", status="verified", tab_ms=elapsed(start)))
                    return self._review_discovered_view(goal, result, view, guard,
                                                        phrase=text if query.inferred else None)
            except BaseException as error:
                # Abandon the private bridge, even if it is waiting on a step acknowledgement.
                self.clear_tab_hints()
                self.kind = self.pending = self.ticket = None
                self.session.disconnect(error)
                if (isinstance(error, ProbeError) and str(error) == "tabs_unnamed"
                        and not query.inferred and not goal.painted and not stop.is_set()):
                    from .tree_goals import eligible
                    if eligible(self.check.image_name()) and tab_explore.request(goal.command() + " using windows ocr"):
                        return Review("navigation", "This app draws its own tab labels",
                                      "No image read. Choose Open with OCR to read unnamed tab headers locally "
                                      "for this request and any reviewed undo. No images saved.", "offer_ocr")
                raise
        self.completed = self.session.completed = moves
        self.session.verified_view = view
        if (goal.match_state or goal.question) and result == "unreadable":
            return Review("navigation", "Could not read the control state", "The starting tab is open.", result)
        if goal.second_tab and result == "unreadable":
            return Review("navigation", "Could not read both states", "The starting tab is open.", result)
        if result in ("missing", "ambiguous", "limit"):
            title = {"missing": "No matching tab", "ambiguous": "Multiple matches", "limit": "Tab limit"}[result]
            detail = ("The search needs more steps than allowed." if result == "limit" else
                      "Returned to the starting tab." if moves else "The starting tab is still open.")
            if result == "limit" and moves:
                detail += " Returned to the starting tab."
            if goal.tab and result == "missing":
                title = "Tab or control not found"
            if goal.second_tab and result == "ambiguous":
                title = "Duplicate tab or control"
            if query.inferred and goal.role == "checkbox":
                detail = f"Local AI suggested {goal.label}. " + detail
            return Review("navigation", title, detail, result, query.inferred)
        self.session.can_undo = view != origin
        self.tab_replay = "" if goal.painted else goal.command()
        if key and not stop.is_set():
            self._button_meanings[key] = goal
            if len(self._button_meanings) > 16:
                self._button_meanings.pop(next(iter(self._button_meanings)))
        state = "opened" if view != origin else "present"
        self.session.run.emit(dict(event="tabs", status="verified", tab_ms=elapsed(start)))
        if goal.second_tab:
            def describe(value):
                return {"mixed": "partly checked", "unselected": "not selected"}.get(value, value)
            detail = (f"{goal.tab.title()}: {describe(result[0])}\n"
                      f"{goal.second_tab.title()}: {describe(result[1])}\nStarting tab restored.")
            return Review("navigation", f"{goal.label.title()} comparison", detail, "compared")
        if bundled_helpers() and not stop.is_set():
            try:
                self.session.ink.confirm(self.pid, self.handle, boundary[0], "apptab", state)
            except (OSError, ProbeError):
                pass
        detail = "Verified open." if state == "opened" else "Already open."
        if goal.match_state:
            value = "not selected" if result == "unselected" else result
            detail = f"{goal.label.title()} is {value}. No values changed."
        elif goal.question:
            from .control_questions import answer
            observed = "Not selected" if result == "unselected" else result.title()
            detail = f"“{goal.label}” · {answer(goal.question, observed)}"
        elif goal.role != "tab":
            detail += " Found “" + goal.label + "” without activating it."
        if remembered:
            detail += " Reused the verified label without a model call."
        if goal.tab:
            detail = f"{goal.tab.title()} · " + detail
        if self.session.can_undo:
            detail += " Review undo to return."
        return Review("navigation", f"Tab {view.active} of {view.count}", detail, state, query.inferred)

    def navigate(self, text, *, boundary, stop, ai=False):
        """Run only a recognized navigation request under a fresh interactive grant."""
        self.discard()
        self._verify(stop)
        if os.name != "nt" or not self.writable or not self.handle or boundary is None:
            raise ProbeError("tabs_window")
        from . import goal_views
        from .navigation import choice_key, cost, reuse_goals
        lease, pid, handle = self.check, self.pid, self.handle
        image = lease.image_name()
        choice = self._switch_question(text, image, boundary, stop) if ai is True else None
        if isinstance(choice, Review):
            return choice
        if choice:
            text, ai = choice.command, False
        group = goal_views.descriptive_group(text, image, picked=True) if ai is True else None
        if group:
            # Consume every participating choice before planning. A changed
            # window, partial result or interruption cannot refresh any of them.
            saved = {}
            for purpose in group:
                if purpose.exact:
                    continue
                digest = choice_key(purpose)
                entry = self.view_meanings.pop((pid, handle, digest), None)
                if entry and entry[0] is lease:
                    saved[digest] = entry[1]
            narrowed = reuse_goals(group, saved, ai=True)
            reused = narrowed != group
            if all(p.exact for p in narrowed):
                routes = tuple((p.app, p.exact) for p in narrowed)
                if not goal_views.valid_routes(group, routes):
                    return Review("navigation", "No clear plan", "Try naming each view.", "abstain")
                # Retain inferred-route restrictions even on a zero-token replay.
                prepared = routes, True
            else:
                prepared = self._resolve_views(narrowed, boundary, stop, self._verify)
        else:
            prepared = self._plan_navigation(text, image, boundary, stop, ai, self._verify)
        if isinstance(prepared, Review):
            return prepared
        spare = self.session.config["safety"]["max_batch"] - cost(prepared[0])
        if spare < 0:
            return Review("navigation", "Batch limit", "This request needs more steps than allowed.", "abstain")
        self._verify(stop)
        if self.check is not lease or (self.pid, self.handle) != (pid, handle) or not self.writable:
            raise ProbeError("tabs_window")
        result = self._navigate(prepared, pid, handle, self._verify, boundary, stop, spare=spare, request=text)
        if (group and result.outcome in ("opened", "present") and not stop.is_set() and self.check is lease
                and self.writable and (self.pid, self.handle) == (pid, handle)
                and goal_views.valid_routes(group, prepared[0])):
            for purpose, (_, key) in zip(group, prepared[0], strict=True):
                if not purpose.exact:
                    self.view_meanings[pid, handle, choice_key(purpose)] = (lease, key)
            while len(self.view_meanings) > 8:
                self.view_meanings.pop(next(iter(self.view_meanings)))
            if reused:
                note = (" Reused the verified route without local AI." if all(p.exact for p in narrowed)
                        else " Local AI chose only the new steps.")
                result = replace(result, detail=result.detail.removeprefix("Local AI chose this destination. ") + note)
        if choice:
            self._verify(stop)
            if self.check is not lease or (self.pid, self.handle) != (pid, handle) or not self.writable:
                raise ProbeError("tabs_window")
        return self._finish_switch_question(choice, result, stop)

    def _resolve_views(self, group, boundary, stop, verify):
        from . import goal_views
        options = goal_views.resolve(self.session, (group,), boundary, stop, verify)
        if options:
            return options[0]
        return Review("navigation", "No clear plan", "Try naming each view. No views were opened.", "abstain")

    def _plan_navigation(self, text, image, boundary, stop, ai, verify=None):
        from .interruption import DispatchGuard
        from .navigation import cost, plan as nav_plan, select_section, navigation_question
        routes = nav_plan(text, image)
        question = navigation_question(text, image) if not routes and ai is True else None
        if not routes and not question:
            from . import goal_views
            if ai is True and (group := goal_views.single(text, image, picked=verify is not None)):
                return self._resolve_views(group, boundary, stop, verify)
            return Review("navigation", "Unavailable", "No matching action for this window.", "abstain")
        limit = self.session.config["safety"]["max_batch"]
        if (not question and cost(routes) > limit) or (question and question[0] in ("chrome", "msedge") and limit < 4):
            return Review("navigation", "Batch limit", "This request needs more steps than allowed.", "abstain")
        if question:
            with DispatchGuard(boundary, stop) as guard:
                route = self.session.model_call(
                    lambda: self.session._infer(lambda router: select_section(router, question)), check=guard.check)
                guard.check()
                if verify is not None:
                    verify(stop)
            if route is None:
                return Review("navigation", "No clear destination", "Name a specific view or settings section.", "abstain")
            routes = (route,)
            if cost(routes) > limit:
                return Review("navigation", "Batch limit", "This destination needs more steps than allowed.", "abstain")
        return routes, bool(question)

    def _navigate(self, prepared, pid, handle, verify, boundary, stop, focus=None, *, spare=0, confirm=True, request=None):
        from . import chrome_status
        from .navigation import LABELS, CONTENT_NAMES, DEFAULT_NAMES, device_report, navigate_many
        routes, question = prepared
        defaults = {}
        options = {"defaults": defaults} if not question and device_report(request, routes) else {}
        checks = chrome_status.request(request)
        if checks:
            if question or chrome_status.routes(checks) != routes:
                raise ProbeError("named_changed")
            switches = dict.fromkeys(checks)
            options = {"switches": switches}
        timing = []
        if tuple(routes) == (("audacity", "audtiming"),):
            if question:
                raise ProbeError("named_changed")
            options = {"timing": timing}
        states = navigate_many(self.session.run, pid, handle, routes, boundary, stop, verify,
                               focus=focus, spare=spare, **options)
        if (not states or len(states) > len(routes) or
                (states[-1] in ("opened", "present") and
                 (len(states) != len(routes) or any(s not in ("opened", "present") for s in states)))):
            raise ProbeError("named_changed")
        label, state = LABELS[routes[len(states)-1][1]], states[-1]
        if routes[0][0] in ("chrome", "msedge") and state in ("menu", "submenu"):
            title = "Check the browser menu" if len(states) == 1 else f"Stopped after {len(states)-1} verified"
            return Review("navigation", title,
                          f"Could not verify {label}. Close any unrelated menu and ask again. "
                          "No more actions are queued.", state)
        if checks:
            if state not in ("opened", "present"):
                return Review("navigation", "Couldn’t confirm the switches",
                              f"Check Chrome Settings → {label}. The control may be hidden or managed. "
                              "No settings changed.", state)
            if stop.is_set() or tuple(switches) != checks or not chrome_status.valid(switches):
                raise ProbeError("named_changed")
            if confirm and bundled_helpers():
                try:
                    self.session.ink.chrome_switches(pid, handle, boundary[0], switches)
                except (OSError, ProbeError):
                    pass
            summary = chrome_status.describe(switches)
            return Review("navigation", "Chrome settings", f"{summary}. No settings changed.", state,
                          switch_reading=(checks[0], switches[checks[0]]) if len(checks) == 1 else ())
        if state in ("opened", "present"):
            if "timing" in options:
                if stop.is_set() or len(timing) != 1:
                    raise ProbeError("named_changed")
                sample = timing[0]
                if confirm and bundled_helpers():
                    try:
                        self.session.ink.audio_timing(pid, handle, boundary[0], sample)
                    except (ProbeError, OSError):
                        pass
                return Review("navigation", "Audacity audio timing",
                              f"Buffer {sample.buffer_ms} ms. Project {sample.project:,} Hz. "
                              f"Default {sample.default:,} Hz. No settings changed.", state)
            if options:
                if stop.is_set() or set(defaults) != {key for _, key in routes}:
                    raise ProbeError("named_changed")
                first = routes[0][1]
                if first in CONTENT_NAMES:
                    verb = "allows" if defaults[first] == "allow" else "blocks"
                    subject = {"jsprefs": "JavaScript", "imageprefs": "images",
                               "popupprefs": "pop-ups and redirects"}[first]
                    summary = f"Chrome {verb} {subject} by default"
                else:
                    summary = "  /  ".join(f"{name} {defaults[key].capitalize()}" for key, name in
                                             DEFAULT_NAMES.items() if key in defaults)
                if confirm and focus is not None and bundled_helpers():
                    try:
                        self.session.ink.device_defaults(pid, handle, boundary[0], defaults)
                    except (ProbeError, OSError):
                        pass
                return Review("navigation", "Chrome permission defaults",
                              f"{summary}. "
                              "Individual sites may have exceptions. No settings changed.", state,
                              permission_default=defaults[routes[0][1]] if len(routes) == 1 else "")
            # The named app may cover the panel. Show a passive, self-expiring
            # result only over the verified foreground window. A drawing failure
            # must never cause a successful command to be repeated.
            if confirm and focus is not None and bundled_helpers() and not stop.is_set():
                try:
                    self.session.ink.confirm(pid, handle, boundary[0], routes[-1][1], state)
                except (ProbeError, OSError):
                    pass
            if len(routes) > 1:
                return Review("navigation", f"Verified {len(states)} destinations",
                              " → ".join(LABELS[key] for _, key in routes), state)
            detail = "Verified open." if state == "opened" else "Already open."
            return Review("navigation", label, ("Local AI chose this destination. " if question else "") + detail, state)
        from .editors import OFFICE
        if "timing" in options and state in ("changed", "uncertain", "unavailable"):
            return Review("navigation", "Audio timing unavailable",
                          "Could not verify both rates and buffer length. Check the Audio Settings page.", state)
        if routes[0][0] == "code" and state in ("layout", "budget"):
            reason = ("This layout needs more menu steps. Try opening this view on its own."
                      if state == "budget" else "Show the Activity Bar or application menu and try again.")
            return Review("navigation", "Stopped at "+label, reason, state)
        if routes[0][0] in OFFICE and state == "section":
            return Review("navigation", "Ribbon unavailable", "Could not verify " + label +
                          ". Check that the English ribbon is expanded and the requested controls are visible.", state)
        return Review("navigation", "Stopped" if len(states) == 1 else f"Stopped after {len(states)-1} verified",
                      "Could not verify " + label +
                      ". Check the window before retrying. No more actions are queued.", state)

    def preview(self, text, ai=False, *, stop=None, progress=None):
        start = time.perf_counter_ns()
        self.discard()
        # A separate request ends the conversational menu reference.
        self.last_menu = None
        self.display_reading = None
        self._verify(stop)
        from .app_guide import (browser_location, default_note, editor_hint, location, lookup, named_location,
                                pcb_choices, question, schematic_choices)
        if isinstance(text, str) and text.strip().casefold().startswith("follow menu"):
            return self._follow_menu(text, start, stop)
        topic = question(text)
        image = getattr(self.check, "image_name", None)
        if callable(image) and os.name == "nt" and ai is True:
            from . import chrome_intent, goal_views
            if clauses := chrome_intent.question(text, image()):
                self._verify(stop)
                return Review("navigation", "Chrome settings", chrome_intent.preview(clauses), "preview")
            if group := goal_views.single(text, image(), picked=True):
                self._verify(stop)
                return Review("navigation", "Navigation preview", goal_views.describe(group)
                              + ". Choose Open with AI to continue.", "preview")
        if (callable(image) and os.name == "nt" and type(text) is str and
                text.lower().startswith(("what is ", "what are ", "is ", "are ", "does ", "read ", "check ", "review ", "where", "which ", "open", "show ", "go to", "take me", "bring up", "navigate",
                                         "please", "in ", "help me ", "let me ", "i need ", "i want "))):
            from .navigation import LABELS, SECTIONS, fixed_plan, plan as nav_plan, navigation_question, preview_path
            from .editors import DESTINATIONS, IMAGES, OFFICE
            program = image()
            routes = nav_plan(text, program)
            from . import chrome_status
            if checks := chrome_status.report(text, routes):
                self._verify(stop)
                return Review("navigation", "Chrome settings", chrome_status.preview(checks), "preview")
            from .navigation import device_preview
            if note := device_preview(text, routes):
                self._verify(stop)
                return Review("navigation", "Chrome permission defaults", note, "preview")
            if routes and not fixed_plan(text, program):
                self._verify(stop)
                steps = " → ".join(preview_path(*route) for route in routes)
                return Review("navigation", "Navigation preview", steps + ". Choose Open to navigate.", "preview")
            if isinstance(program, str) and program.lower() in IMAGES:
                if routes and (routes[0][0] in OFFICE or routes[0][0] in ("vlc", "audacity") or
                               DESTINATIONS[routes[0][0]][routes[0][1]].preference_path or
                               len(routes) > 1 or not text.lower().startswith("where")):
                    self._verify(stop)
                    steps = " → ".join(preview_path(app, key) for app, key in routes)
                    return Review("navigation", "Editor preview", steps + ". Choose Open to navigate.", "preview")
                if not routes and ai is True and navigation_question(text, program):
                    self._verify(stop)
                    return Review("navigation", "Editor tools", "Choose Open with AI to open one editor view.", "preview")
            # A process-only or read-only connection can still show the menu
            # hint, but cannot grant navigation in a particular browser window.
            if self.handle and self.writable and routes and routes[0][1] == "findpage":
                self._verify(stop)
                return Review("navigation", "Find on page", preview_path(*routes[0]) +
                              ". The browser may show a previous search. Choose Open to show the bar.", "preview")
            if routes and (len(routes) > 1 or routes[0][1] in SECTIONS):
                self._verify(stop)
                steps = " → ".join(LABELS[key] for _, key in routes)
                return Review("navigation", "Browser preview", steps + ". Choose Open to navigate.", "preview")
            if not routes and ai is True and navigation_question(text, program):
                self._verify(stop)
                return Review("navigation", "Browser settings",
                              "Choose Open with AI to find and open a section. No settings will change.", "preview")
        if choices := schematic_choices(text, topic, image):
            self._verify(stop)
            return Review("find", "Which schematic tool?", f"Did you mean {choices}?\nAsk again with the tool name.", "abstain")
        if choices := pcb_choices(text, topic, image):
            self._verify(stop)
            return Review("find", "Which PCB tool?", f"Did you mean {choices}?\nAsk again with the tool name.", "abstain")
        toolbar_steps = ()
        if type(text) is str and text.isprintable() and len(text) <= 240 and re.search(r"\bthen\b", text, re.I):
            parts = re.split(r",?\s+(?:and\s+)?then\s+", text.strip(), flags=re.I)
            targets = [browser_location(part, question(part), image) for part in parts]
            if any(targets):
                from .tours import browser_steps
                self._verify(stop)
                toolbar_steps = browser_steps(targets, self.session.config["safety"]["max_batch"])
                if not toolbar_steps:
                    return Review("find", "Browser toolbar",
                                  "Use only hints for the same browser in a walkthrough.", "abstain")
        destination = None if toolbar_steps else browser_location(text, topic, image)
        if destination and destination.tool is None:
            self._verify(stop)
            profile, command, keys = destination.default
            return Review("reference", profile.title + " · Default", default_note(profile, command, keys), "preview")
        if destination is None and not toolbar_steps:
            destination = named_location(text, topic, image) if topic is not None else location(text, image)
        if topic is not None and destination is None and not toolbar_steps:
            if hint := editor_hint(topic):
                return Review("reference", "Connect to the editor", hint, "abstain")
            match = lookup(None, topic)
            if not match and callable(image):
                match = lookup(image(), topic)
            self._verify(stop)
            if match is None:
                return Review("reference", "No local match",
                              "Open App guide to review a web search. No keys sent.", "abstain")
            profile, command, keys = match
            note = default_note(profile, command, keys)
            return Review("reference", profile.title + " · Default", note, "preview")
        safety = self.session.config["safety"]

        def infer(route):
            self._verify(stop)
            def check():
                if stop.is_set():
                    raise ProbeError("tabs_cancelled")
            result = self.session.model_call(lambda: self.session._infer(route),
                                             check=check if stop is not None else None)
            self._verify(stop)
            return result

        # A verified undo arms a connection-local alias for the normal replay path.
        repeat = not destination and self._can_repeat_display(text, ai)
        if toolbar_steps:
            request = Request("find", text, steps=toolbar_steps)
        elif repeat:
            request = Request("history", "replay")
        else:
            request = Request("find", text) if destination else plan(
                text, windows=os.name == "nt", limit=safety["max_batch"], infer=infer if ai is True else None,
                image_name=image)
        self._verify(stop)
        if request is None:
            self.session.run.emit(dict(event="ask", status="abstain"))
            if (os.name == "nt" and type(text) is str and re.fullmatch(
                    r"(?:(?:please|could you|can you) )?(?:show|hide|make|add|remove|display) "
                    r"(?:the )?(?:spreadsheet )?cell borders?(?: (?:in)?visible)?[.!?]?", text.strip(), re.I)):
                return Review("", "Gridlines or cell formatting?",
                              "For a display change, say “show gridlines” or “hide gridlines”. "
                              "Editing cell borders isn’t supported.", "abstain")
            return Review("", "No supported action", "Try a tab, a visual hint or a supported local setting.", "abstain")
        history = request.kind == "history"
        if self.tab_replay and history and request.text == "replay":
            return Review("navigation", "Review tab search", self.tab_replay, "preview")
        if not history and request.kind == "tabs":
            self.tab_replay = ""
        if history and not (self.can_undo if request.text == "undo" else self.can_replay):
            return Review("", "No matching history", "Use the same connection and task type.", "abstain")
        try:
            if request.kind == "find" and request.steps:
                from .tours import monitor
                with monitor(stop) as guard:
                    self._open(request, stop)
                    self._verify(stop)
                    result = self.session.walkthrough(request.steps, guard, progress, ai=ai)
                    self._verify(stop)
                return _summary("find", result, self.session, False)
            if not history:
                self._open(request, stop)
            self._verify(stop)
            if destination:
                review = self._location(destination, stop)
                ticket = None
            elif self.flow:
                sequence = self.flow.prepare(request, stop)
                ticket = self.flow.pending
                title = {"undo": "Review undo", "replay": "Review replay"}.get(sequence.mode, "Review sequence")
                review = Review("workflow", title, "\n".join(sequence.lines), "sequence", request.inferred)
            elif self.kind == "filter":
                if history:
                    ticket = self.listing.undo()
                    title, action = "Restore the list", "Clear the filter"
                else:
                    ticket = (self.listing.relative_preview(request.query, request.expression)
                              if request.expression else self.listing.preview(request.query, request.position))
                    title, action = "Review list selection", f'Filter for “{request.query}”'
                match = f"match {ticket.position} " if ticket.position else ""
                review = Review("filter", title, f"{action}\nSelect {match}“{ticket.label}”",
                                "preview", request.inferred)
            else:
                result = self.session.preview(request.text, ai is True and self.kind == "find", cancelled=stop)
                ticket = self.session.pending
                review = _summary(self.kind, result, self.session, request.inferred)
                if repeat:
                    review = replace(review, title="Review previous display change",
                                     detail=review.detail + "\nPreviously approved AI suggestion. No new model call.")
            self._verify(stop)
            if ticket is not None and self.writable and self.kind != "find":
                self.pending, self.ticket = review, ticket
                if (self.kind == "views" and len(ticket.changes) == 1 and
                        (repeat or (request.inferred and ticket.source == "direct"
                                    and " then " not in request.text and type(text) is str
                                    and re.fullmatch("[a-zA-Z' -]{4,120}", text)))):
                    self._pending_phrase = text
                self.expires = ticket.expires if self.flow else time.monotonic() + 30
            self.session.run.emit(dict(event="ask", status=review.outcome, ask_ms=elapsed(start)))
            return review
        except BaseException:
            if repeat:
                self._view_binding = None
            self.discard()
            raise

    def confirm(self, review, boundary, *, stop=None, progress=None):
        phrase, self._pending_phrase = self._pending_phrase, None
        binding, self._view_binding = self._view_binding, None
        pending, self.pending = self.pending, None
        ticket, self.ticket = self.ticket, None
        self.completed = 0
        if (not self.writable or pending is None or review is not pending or ticket is None
                or self.kind != review.kind or time.monotonic() >= self.expires):
            self.discard()
            raise ProbeError("tabs_stale")
        try:
            self._verify(stop)
        except ProbeError:
            self.discard()
            raise
        if self.flow:
            start, status = time.perf_counter_ns(), "failed"
            try:
                self.flow.confirm(ticket, boundary, stop, progress)
                status = "verified" if self.hint_result in ("", "scheduled") else "incomplete"
            except ProbeError as error:
                if str(error) in ("tabs_cancelled", "control_cancelled"):
                    status = "interrupted"
                raise
            finally:
                self.completed = self.flow.completed
                self.session.run.emit(dict(event="workflow", status=status, hint=self.hint_result,
                                           steps=sum(stage.count for stage in ticket.stages),
                                           completed=self.completed, replayed=ticket.mode == "replay",
                                           workflow_ms=elapsed(start)))
        elif self.kind == "filter":
            start = time.perf_counter_ns()
            try:
                self.listing.apply(ticket, boundary, self.session.config["safety"], stop=stop,
                                   progress=(lambda index: progress(index, 2)) if progress else None)
                self.session.run.emit(dict(event="filter", status="verified", filter_ms=elapsed(start)))
            finally:
                self.completed = self.listing.completed
                self.restore = (not self.listing.closed and
                                (ticket.position is not None and self.completed > 0
                                 or ticket.position is None and self.completed == 0))
        else:
            try:
                self.session.confirm(ticket, boundary, stop=stop,
                                     progress=(lambda _, i, n: progress(i, n)) if progress else None)
            finally:
                self.completed = self.session.completed
            if self.kind == "views" and self.completed == 1:
                route = self.session.last_route
                if phrase and route == (ticket.before, ticket.changes):
                    self._view_binding = _ViewBinding(phrase, route)
                elif (ticket.source == "undo" and binding and binding.route is route
                      and not self.session.can_undo and self.session.backend.current == route[0]):
                    self._view_binding = replace(binding, restored=True)
        return self.completed


def command(args, config, run):
    if args.apply and (not sys.stdin.isatty() or not sys.stdout.isatty()):
        raise ProbeError("tabs_invalid_request")
    with closing(Session(config, run)) as session, closing(Workspace(session)) as work:
        work.connect(args.pid, writable=args.apply)
        request = args.task
        success = True
        for _ in range(2):
            review = work.preview(request, args.ai)
            print(f"PID {work.pid}  |  " + ("AI suggestion  |  " if review.inferred else "") + review.title)
            encoding = sys.stdout.encoding or "utf-8"
            detail = review.detail.replace("→", "->").replace("“", '"').replace("”", '"')
            try:
                detail.encode(encoding)
            except UnicodeError:
                # Never approve a filtered label that cannot be displayed as reviewed.
                raise ProbeError("filter_request") from None
            print(detail)
            if not work.pending:
                if review.outcome in ("scheduled", "guide") or (review.kind == "views" and session.pending):
                    time.sleep(3.7)
                return review.outcome in ("scheduled", "guide", "verified", "hidden", "observed", "preview",
                                          "sequence", "suggestion", "unchanged")
            try:
                if input("Trusted app only. Type APPLY within 30 seconds to confirm > ") != "APPLY":
                    return success
            except EOFError:
                return success
            try:
                if work.linux_actions:
                    from .linux_input import X11Boundary
                    with closing(X11Boundary()) as boundary:
                        work.confirm(review, boundary)
                else:
                    work.confirm(review, input_boundary())
            except (ProbeError, KeyboardInterrupt):
                print(f"Stopped after {work.completed} verified steps. Check the app before retrying.", file=sys.stderr)
                raise
            print(*work.report())
            if work.hint_result == "scheduled":
                time.sleep(3.7)
            elif work.hint_result:
                success = False
            if not work.can_undo:
                break
            request = "undo"
        return success
