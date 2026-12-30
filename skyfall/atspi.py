"""Linux AT-SPI observation. Enumerate app PIDs, then inspect only the requested app."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import time

from .annotations import GUIDES
from .finder import Match, valid_within
from .grounding import Candidate, LIMIT, Position, ShortLabel, choose, normalize as _normalize, shortened
from .linux_ink import X11Guide
from .ollama import ProbeError
from .tabs import Strip


class _AtSpi:
    def __init__(self, pid, *, api=None, run=None):
        if type(pid) is not int or not 0 < pid < 2**31:
            raise ProbeError("tabs_window")
        self.guide = X11Guide(run) if api is None else None
        if api is None:
            try:
                import gi
                gi.require_version("Atspi", "2.0")
                from gi.repository import Atspi
                api = Atspi
            except (ImportError, ValueError):
                raise ProbeError("atspi_unavailable") from None
        self.api = api
        self.pid = pid
        self.pending = None

    def clear(self):
        self.pending = None
        if self.guide:
            self.guide.dismiss()

    def close(self):
        self.pending = None
        if self.guide:
            self.guide.close()

    def _hint(self, node, tool, **query):
        if tool not in GUIDES:
            raise ProbeError("control_query")
        if not self.guide or not self.guide.available():
            return "preview"
        try:
            rect = node.get_extents(self.api.CoordType.SCREEN)
            box = [rect.x, rect.y, rect.width, rect.height]
            return self.guide.show(dict(pid=self.pid, path=node.path, box=box, tool=tool, **query))
        except Exception:
            self.close()
            return "hidden"


class LinuxTabs(_AtSpi):
    def read(self):
        self.pending = None
        try:
            return self._read()
        except ProbeError:
            raise
        except Exception:
            # Native GObject errors can include application details.
            raise ProbeError("tabs_provider") from None

    def _read(self):
        budget = 1500

        def children(node):
            nonlocal budget
            count = node.get_child_count()
            if not 0 <= count <= budget:
                raise ProbeError("tabs_unverified")
            budget -= count
            return [node.get_child_at_index(i) for i in range(count)]

        api = self.api
        apps = [app for app in children(api.get_desktop(0)) if app.get_process_id() == self.pid]
        if len(apps) != 1:
            raise ProbeError("tabs_window")
        stack, strips = [apps[0]], []
        while stack:
            node = stack.pop()
            if node.get_process_id() != self.pid:
                continue
            role = node.get_role()
            if role == api.Role.PAGE_TAB_LIST:
                strips.append(node)
            elif role not in (api.Role.PASSWORD_TEXT, api.Role.ENTRY, api.Role.TEXT):
                stack.extend(children(node))
        if len(strips) != 1:
            raise ProbeError("tabs_ambiguous_strip")
        items = children(strips[0])
        active = []
        for i, item in enumerate(items, 1):
            if item.get_process_id() != self.pid or item.get_role() != api.Role.PAGE_TAB:
                raise ProbeError("tabs_unverified")
            state = item.get_state_set()
            if state.contains(api.StateType.EDITABLE) or not state.contains(api.StateType.ENABLED):
                raise ProbeError("tabs_protected")
            if state.contains(api.StateType.SELECTED):
                active.append(i)
        if len(active) != 1:
            raise ProbeError("tabs_unverified")
        view = Strip(len(items), active[0])
        self.application, self.strip = apps[0], strips[0]
        self.pending = (view, tuple(items))
        return view

    def highlight(self, target, tool="ring"):
        prior = self.pending
        if (prior is None or type(target) is not int or not 1 <= target <= prior[0].count
                or tool not in GUIDES):
            return False
        self.read()
        if self.pending != prior:
            return False
        view, items = prior
        return self._hint(items[target - 1], tool, index=target, active=view.active,
                          count=view.count) == "scheduled"


def is_search_box(api, node, flags):
    """Only a fixed placeholder on a non-password, single-line text entry. Never request its name or text."""
    state = api.StateType
    if (node.get_role() not in (api.Role.ENTRY, api.Role.TEXT) or not flags.contains(state.EDITABLE)
            or not flags.contains(state.SINGLE_LINE) or flags.contains(state.MULTI_LINE)
            or flags.contains(state.DEFUNCT) or not flags.contains(state.SHOWING)
            or not flags.contains(state.ENABLED)):
        return False
    attrs = node.get_attributes()
    return (attrs.get("text-input-type", "text") in ("text", "search")
            and _normalize(attrs.get("placeholder-text")) == "search")


def control_roles(role):
    return {role.PUSH_BUTTON: "button", role.CHECK_BOX: "checkbox", role.RADIO_BUTTON: "radio",
            role.MENU_ITEM: "menu", role.LINK: "link", role.PAGE_TAB: "tab"}


@dataclass(frozen=True, repr=False)
class _Scoped:
    name: str
    parent: str
    title: str
    tab: str | None = None

    def parents(self):
        return [self.parent, self.title] + ([self.tab] if self.tab is not None else [])


@dataclass(frozen=True)
class _BrowserPin:
    index: int
    command: str
    lineage: tuple
    box: tuple

    def request(self, pid, tool, **options):
        return dict(pid=pid, tool=tool, chromium=self.command, lineage=list(self.lineage),
                    path=self.lineage[-1], box=list(self.box), **options)


class LinuxFinder(_AtSpi):
    """Match non-editable names or a search placeholder. No input or coordinate fallback."""

    def __init__(self, pid, *, api=None, run=None):
        super().__init__(pid, api=api, run=run)
        self.app = self._application()

    def _application(self):
        try:
            desktop = self.api.get_desktop(0)
            count = desktop.get_child_count()
            if not 0 <= count <= 1200:
                raise ProbeError("control_budget")
            apps = (desktop.get_child_at_index(i) for i in range(count))
            matching = [app for app in apps if app.get_process_id() == self.pid]
            if len(matching) != 1:
                raise ProbeError("tabs_window")
            return matching[0]
        except ProbeError:
            raise
        except Exception:
            raise ProbeError("control_provider") from None

    def chromium_target(self, command, stop=None):
        return self._chromium_targets([command], stop)[0]

    def _chromium_targets(self, commands, stop):
        """Follow only Chromium's native toolbar hierarchy. Never enter web content."""
        role, state = self.api.Role, self.api.StateType
        targets = {"Back": "BackForwardButton", "Forward": "BackForwardButton",
                   "Reload": "ReloadButton", "Address bar": "LocationBarView",
                   "History": "BrowserAppMenuButton", "Downloads": "BrowserAppMenuButton"}
        if not 1 <= len(commands) <= 6 or any(command not in targets for command in commands):
            raise ProbeError("control_query")
        steps = ((role.FRAME, "BrowserRootView"), (role.PANEL, "NonClientView"),
                 (role.PANEL, "BrowserFrameViewLinux"), (role.PANEL, "BrowserView"),
                 (role.PANEL, "TopContainerView"), (role.TOOL_BAR, "ToolbarView"),
                 (role.PANEL, "ToolbarView::ContainerView"))
        deadline = time.monotonic() + 1.5
        missing = [None] * len(commands)

        def children(node, classes):
            node.clear_cache()
            count = node.get_child_count()
            if not 0 <= count <= 64:
                return None
            matches = []
            for i in range(count):
                if stop is not None and stop.is_set():
                    raise ProbeError("tabs_cancelled")
                if time.monotonic() > deadline:
                    return None
                candidate = node.get_child_at_index(i)
                if candidate.get_process_id() != self.pid:
                    continue
                category = candidate.get_role()
                if category not in classes:
                    continue
                flags = candidate.get_state_set()
                if (flags.contains(state.DEFUNCT) or flags.contains(state.EDITABLE)
                        or not flags.contains(state.SHOWING) or not flags.contains(state.ENABLED)
                        or not flags.contains(state.VISIBLE)):
                    continue
                native = candidate.get_attributes().get("class")
                if native not in classes[category]:
                    continue
                matches.append((native, candidate))
            return matches

        node = self.app
        lineage = []
        for category, expected in steps:
            items = children(node, {category: {expected}})
            if not items or len(items) != 1 or not items[0][1].path:
                return missing
            node = items[0][1]
            lineage.append(node.path)

        classes = {}
        for command in commands:
            category = role.PANEL if command == "Address bar" else role.PUSH_BUTTON
            classes.setdefault(category, set()).add(targets[command])
        items = children(node, classes)
        if not items:
            return missing
        found = {}
        for native, candidate in items:
            # Back and Forward share a class. Reload can temporarily become Stop.
            label = candidate.get_name() if native in ("BackForwardButton", "ReloadButton") else None
            key = (native, label)
            found[key] = candidate if key not in found and candidate.path else None
        results = []
        for command in commands:
            key = targets[command], command if command in ("Back", "Forward", "Reload") else None
            target = found.get(key)
            results.append((target, [*lineage, target.path]) if target is not None else None)
        return results

    def chromium_hint(self, command, stop, tool="ring"):
        self.clear()
        try:
            result = self.chromium_target(command, stop)
            if not result:
                return "missing"
            node, lineage = result
            return self._hint(node, tool, chromium=command, lineage=lineage)
        except ProbeError:
            raise
        except Exception:
            return "missing"

    def browser_route(self, browser, commands, guard, check):
        if browser != "chromium" or not 2 <= len(commands) <= 6:
            raise ProbeError("control_query")
        if not self.guide or not self.guide.available():
            return "preview", 1, ()
        check()
        try:
            targets = self._chromium_targets(commands, guard.stop)
        except ProbeError:
            raise
        except Exception:
            return "stale", 1, ()
        pins = []
        for index, (command, target) in enumerate(zip(commands, targets, strict=True), 1):
            check()
            state, pin = self.pin_browser(index, command, target, guard)
            if state != "ready":
                return state, index, ()
            pins.append(pin)
        return "ready", 0, pins

    def pin_browser(self, index, command, result, guard):
        try:
            guard.check()
            if not result:
                return "missing", None
            node, lineage = result
            rect = node.get_extents(self.api.CoordType.SCREEN)
            pin = _BrowserPin(index, command, tuple(lineage), (rect.x, rect.y, rect.width, rect.height))
            guard.check()
            # The separate X11 process checks this same lineage and box before
            # both the probe and each real drawing, then again during display.
            return self.guide.show(pin.request(self.pid, "ring", probe=True)), pin
        except ProbeError:
            raise
        except Exception:
            return "stale", None

    def _search(self, kind, name):
        self.signature, self.rectangles = "", ()
        if kind == "searchbox" and name != "Search":
            raise ProbeError("control_query")
        if self._application() != self.app:
            return Match("stale"), None
        role, state = self.api.Role, self.api.StateType
        roles = control_roles(role)
        excluded = (role.PASSWORD_TEXT, role.ENTRY, role.TEXT, role.COMBO_BOX, role.SPIN_BUTTON)
        scope = name if isinstance(name, _Scoped) else None
        parent_path = tab_path = None
        nested = scope is not None and scope.tab is not None
        if scope:
            if not valid_within(kind, scope.name, scope.parents()):
                raise ProbeError("control_query")
            parent_roles = {"group": (role.PANEL, getattr(role, "GROUPING", role.PANEL)),
                            "toolbar": (role.TOOL_BAR,), "tab": (role.PAGE_TAB,)}[scope.parent]
            parent_title = _normalize(scope.title)
            if nested:
                tab_title = _normalize(scope.tab)
            name = scope.name
        partial = name if isinstance(name, ShortLabel) else None
        position = name if isinstance(name, Position) else None
        target = name.name if partial or position else _normalize(name)
        possible, repeated = None, False
        candidates, nodes, identities = [], [], []
        if (not target or (position and position.kind != kind)
                or (partial and shortened(kind, partial.original) != name)):
            raise ProbeError("control_query")
        deadline = time.monotonic() + 3.5
        stack, budget, result = [(self.app, scope is None, not nested)], 1200, None
        while stack:
            if time.monotonic() > deadline:
                raise ProbeError("control_budget")
            node, inside, in_tab = stack.pop()
            if node.get_process_id() != self.pid:
                continue
            category = node.get_role()
            if kind == "searchbox" and category in (role.ENTRY, role.TEXT):
                if is_search_box(self.api, node, node.get_state_set()):
                    if result is not None:
                        return Match("ambiguous"), None
                    result = (Match("found", kind), node)
                continue
            if category in excluded:
                continue
            flags = node.get_state_set()
            if flags.contains(state.EDITABLE) or flags.contains(state.DEFUNCT):
                continue
            if nested and category == role.PAGE_TAB:
                if (not flags.contains(state.SHOWING) or not flags.contains(state.ENABLED)
                        or not flags.contains(state.SELECTED) or _normalize(node.get_name()) != tab_title):
                    continue
                if tab_path is not None:
                    return Match("ambiguous"), None
                tab_path = node.path
                if type(tab_path) is not str or not tab_path:
                    return Match("stale"), None
                in_tab, inside = True, False
            if scope and in_tab and category in parent_roles:
                if not flags.contains(state.SHOWING) or not flags.contains(state.ENABLED):
                    continue
                if scope.parent == "tab" and not flags.contains(state.SELECTED):
                    continue
                if nested:
                    inside = False
                if _normalize(node.get_name()) == parent_title:
                    if parent_path is not None:
                        return Match("ambiguous"), None
                    parent_path = node.path
                    if type(parent_path) is not str or not parent_path:
                        return Match("stale"), None
                    inside = True
            label = roles.get(category)
            if label:
                wanted = inside and (not scope or label not in ("menu", "tab")) and (
                    kind in ("any", label) or (position and position.anchor and position.anchor_kind in ("any", label)))
                if wanted and flags.contains(state.ENABLED) and flags.contains(state.SHOWING):
                    title = _normalize(node.get_name())
                    if position:
                        grade = position.grade(label, title)
                        if grade:
                            if len(nodes) >= LIMIT:
                                return Match("ambiguous"), None
                            rect = node.get_extents(self.api.CoordType.SCREEN)
                            box = (rect.x, rect.y, rect.width, rect.height)
                            candidates.append(Candidate(label, grade, box))
                            nodes.append(node)
                            identities.append((node.path, title, label, box))
                    elif title == target:
                        if result is not None:
                            return Match("ambiguous"), None
                        result = (Match("found", label), node)
                    elif partial and result is None and not repeated and partial.grade(label, title) == 1:
                        repeated = possible is not None
                        possible = node, title, label
                if label not in ("tab", "menu"):
                    continue
            count = node.get_child_count()
            if not 0 <= count <= budget:
                raise ProbeError("control_budget")
            budget -= count
            stack.extend((node.get_child_at_index(i), inside, in_tab) for i in range(count))
        if scope and result:
            identity = json.dumps((tab_path, parent_path)) if nested else parent_path
            self.signature = sha256(identity.encode("utf8")).hexdigest()
        if position:
            state, index = choose(position, candidates)
            if index is None:
                return Match(state), None
            self.signature = sha256(json.dumps(identities, ensure_ascii=True).encode("ascii")).hexdigest()
            self.rectangles = tuple(c.box for c in candidates)
            return Match("found", candidates[index].role), nodes[index]
        if result is None and possible:
            if repeated:
                return Match("ambiguous"), None
            node, title, actual_role = possible
            rect = node.get_extents(self.api.CoordType.SCREEN)
            box = (rect.x, rect.y, rect.width, rect.height)
            self.signature = sha256(json.dumps((node.path, title, actual_role, box)).encode("ascii")).hexdigest()
            return Match("found", actual_role, partial=True), node
        return result or (Match("missing"), None)

    def _metadata(self, kind, name, match):
        if isinstance(name, _Scoped):
            return dict(kind=kind, name=name.name, within=name.parents(),
                        signature=self.signature, role=match.kind)
        if isinstance(name, ShortLabel):
            return dict(kind=kind, short=asdict(name), signature=self.signature, role=match.kind)
        if isinstance(name, Position):
            return dict(kind=kind, position=asdict(name), signature=self.signature, role=match.kind)
        return dict(kind=kind, name=name, role=match.kind)

    def find(self, kind, name, *, within=None):
        self.pending = None
        try:
            if within is not None:
                if not valid_within(kind, name, within):
                    raise ProbeError("control_query")
                name = _Scoped(name, *within)
            match, node = self._search(kind, name)
            if node is not None:
                if isinstance(name, ShortLabel) and not match.partial:
                    name = name.name
                self.pending = (kind, name, match, node)
            return match
        except ProbeError:
            raise
        except Exception:
            raise ProbeError("control_provider") from None

    def pin(self, index, *, inferred=False):
        if self.pending is None:
            return "stale", None
        kind, name, match, node = self.pending
        try:
            area = node.get_extents(self.api.CoordType.SCREEN)
            pin = (kind, name, match, node, node.path, (area.x, area.y, area.width, area.height),
                   self.signature, inferred)
            state = self._hint(node, "point", probe=True, **self._metadata(kind, name, match))
            return state, pin
        except Exception:
            raise ProbeError("control_provider") from None
        finally:
            self.pending = None

    def show_step(self, tool, index, count, pin, guard):
        if isinstance(pin, _BrowserPin):
            if pin.index != index or tool not in GUIDES or not 1 <= index <= count <= 6:
                raise ProbeError("control_query")
            guard.check()
            return self.guide.show(pin.request(self.pid, tool, step=[index, count]))
        kind, name, old, node, path, box, prior, inferred = pin
        try:
            if (self.find(kind, name) != old or self.pending[-1] != node or node.path != path
                    or self.signature != prior):
                return "stale"
            area = node.get_extents(self.api.CoordType.SCREEN)
            if box != (area.x, area.y, area.width, area.height):
                return "stale"
            guard.check()
            return self.guide.show(dict(pid=self.pid, path=path, box=list(box), tool=tool,
                                        **self._metadata(kind, name, old), step=[index, count], inferred=inferred))
        except ProbeError:
            raise
        except Exception:
            raise ProbeError("control_provider") from None
        finally:
            self.pending = None

    def showing(self):
        return self.guide.showing()

    def explain(self, tool, goal):
        from .linux_ink import indicator
        if self.pending is None:
            return "stale", None
        kind, name, prior, node = self.pending
        try:
            if self.find(kind, name) != prior or self.pending[-1] != node:
                return "stale", None
            meta = self._metadata(kind, name, prior)
            state = indicator(self.api, node, meta)
            if not state:
                return "preview", None
            outcome = self._hint(node, tool, **meta, goal=goal, expected=state)
            return outcome, state if outcome in ("scheduled", "preview") else None
        except ProbeError:
            raise
        except Exception:
            raise ProbeError("control_provider") from None
        finally:
            self.pending = None

    def show(self, tool, *, inferred=False):
        if self.pending is None:
            return "stale"
        kind, name, prior, node = self.pending
        signature = self.signature
        try:
            match = self.find(kind, name)
            if match != prior or self.pending[-1] != node or signature != self.signature:
                return "stale"
            return self._hint(node, tool, inferred=inferred, **self._metadata(kind, name, match))
        finally:
            self.pending = None
