"""Linux AT-SPI observation. Enumerate app PIDs, then inspect only the requested app."""

import time
import unicodedata

from .annotations import GUIDES
from .finder import Match
from .linux_ink import X11Guide
from .ollama import ProbeError
from .tabs import Strip


class _AtSpi:
    def __init__(self, pid, *, api=None):
        if type(pid) is not int or not 0 < pid < 2**31:
            raise ProbeError("tabs_window")
        self.guide = X11Guide() if api is None else None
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


def _normalize(name):
    if not isinstance(name, str) or len(name) > 160 or not name.isprintable():
        return ""
    name = " ".join(unicodedata.normalize("NFC", name).split())
    return name.removesuffix("...").removesuffix("…").rstrip().casefold()


def control_roles(role):
    return {role.PUSH_BUTTON: "button", role.CHECK_BOX: "checkbox", role.RADIO_BUTTON: "radio",
            role.MENU_ITEM: "menu", role.LINK: "link", role.PAGE_TAB: "tab"}


class LinuxFinder(_AtSpi):
    """Match names only on non-editable, visible controls. No input or coordinate fallback."""

    def __init__(self, pid, *, api=None):
        super().__init__(pid, api=api)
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

    def _search(self, kind, name):
        if self._application() != self.app:
            return Match("stale"), None
        role, state = self.api.Role, self.api.StateType
        roles = control_roles(role)
        excluded = (role.PASSWORD_TEXT, role.ENTRY, role.TEXT, role.COMBO_BOX, role.SPIN_BUTTON)
        target = _normalize(name)
        if not target:
            raise ProbeError("control_query")
        deadline = time.monotonic() + 3.5
        stack, budget, result = [self.app], 1200, None
        while stack:
            if time.monotonic() > deadline:
                raise ProbeError("control_budget")
            node = stack.pop()
            if node.get_process_id() != self.pid:
                continue
            category = node.get_role()
            if category in excluded:
                continue
            flags = node.get_state_set()
            if flags.contains(state.EDITABLE) or flags.contains(state.DEFUNCT):
                continue
            label = roles.get(category)
            if label:
                if (kind in ("any", label) and flags.contains(state.ENABLED)
                        and flags.contains(state.SHOWING) and _normalize(node.get_name()) == target):
                    if result is not None:
                        return Match("ambiguous"), None
                    result = (Match("found", label), node)
                if label not in ("tab", "menu"):
                    continue
            count = node.get_child_count()
            if not 0 <= count <= budget:
                raise ProbeError("control_budget")
            budget -= count
            stack.extend(node.get_child_at_index(i) for i in range(count))
        return result or (Match("missing"), None)

    def find(self, kind, name):
        self.pending = None
        try:
            match, node = self._search(kind, name)
            if node is not None:
                self.pending = (kind, name, match, node)
            return match
        except ProbeError:
            raise
        except Exception:
            raise ProbeError("control_provider") from None

    def pin(self, index):
        if self.pending is None:
            return "stale", None
        kind, name, match, node = self.pending
        try:
            area = node.get_extents(self.api.CoordType.SCREEN)
            pin = (kind, name, match, node, node.path, (area.x, area.y, area.width, area.height))
            state = self._hint(node, "point", kind=kind, name=name, role=match.kind, probe=True)
            return state, pin
        except Exception:
            raise ProbeError("control_provider") from None
        finally:
            self.pending = None

    def show_step(self, tool, index, count, pin, guard):
        kind, name, old, node, path, box = pin
        try:
            if self.find(kind, name) != old or self.pending[-1] != node or node.path != path:
                return "stale"
            area = node.get_extents(self.api.CoordType.SCREEN)
            if box != (area.x, area.y, area.width, area.height):
                return "stale"
            guard.check()
            return self.guide.show(dict(pid=self.pid, path=path, box=list(box), tool=tool,
                                        kind=kind, name=name, role=old.kind, step=[index, count]))
        except ProbeError:
            raise
        except Exception:
            raise ProbeError("control_provider") from None
        finally:
            self.pending = None

    def showing(self):
        return self.guide.showing()

    def show(self, tool):
        if self.pending is None:
            return "stale"
        kind, name, prior, node = self.pending
        try:
            match = self.find(kind, name)
            if match != prior or self.pending[-1] != node:
                return "stale"
            return self._hint(node, tool, kind=kind, name=name, role=match.kind)
        finally:
            self.pending = None
