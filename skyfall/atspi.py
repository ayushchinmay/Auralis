"""Optional Linux AT-SPI preview. Enumerate app PIDs, then inspect only the requested app."""

from .ollama import ProbeError
from .tabs import Strip


class LinuxTabs:
    def __init__(self, pid, *, api=None):
        if type(pid) is not int or not 0 < pid < 2**31:
            raise ProbeError("tabs_window")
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

    def read(self):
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
        return Strip(len(items), active[0])
