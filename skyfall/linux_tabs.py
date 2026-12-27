"""One approved AT-SPI selection path on a trusted local X11 desktop."""

from dataclasses import dataclass, replace
import os
from pathlib import Path
import select
import time

from .atspi import LinuxTabs
from .linux_ink import visible_owner
from .linux_input import X11Guard, local_display
from .ollama import ProbeError
from .tabs import Strip, path_string


@dataclass(frozen=True, repr=False)
class Snapshot:
    view: Strip
    window: int
    app: object
    strip: object
    items: tuple
    boxes: tuple


@dataclass(frozen=True, repr=False)
class Approval:
    before: Snapshot
    current: Snapshot
    targets: tuple
    expires: float
    index: int = 0
    guard: object = None


def same_user(pid):
    line = next((s for s in Path(f"/proc/{pid}/status").read_text(errors="replace").splitlines()
                 if s.startswith("Uid:")), "")
    return os.getuid() == os.geteuid() != 0 and line.split()[1:] == [str(os.getuid())] * 4


class X11Tabs(LinuxTabs):
    """The normal LinuxTabs adapter has no write operation, even if input monitoring fails."""

    def __init__(self, pid, *, run=None):
        super().__init__(pid, run=run)
        self.display = self.fd = self.observed = self.approval = None
        self.restore = self.replay = None
        try:
            self.display = local_display()
            self.fd = os.pidfd_open(pid)
            self._owner()
        except Exception as exc:
            self.close()
            if isinstance(exc, ProbeError):
                raise
            raise ProbeError("tabs_window") from None

    def _owner(self):
        if (self.fd is None or select.select([self.fd], [], [], 0)[0] or not same_user(self.pid)):
            raise ProbeError("tabs_window")

    def close(self):
        try:
            super().close()
        finally:
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None
            if self.display is not None:
                self.display.close()
                self.display = None
            self.restore = self.replay = self.observed = self.approval = None

    def clear(self):
        self.observed = self.approval = None
        super().clear()

    def _snapshot(self):
        try:
            self._owner()
            monitors = self.display.screen().root.xrandr_get_monitors(True).monitors
            if len(monitors) != 1 or monitors[0].x or monitors[0].y:
                raise ProbeError("tabs_preview_only")
            view = super().read()
            _, items = self.pending
            flags = self.api.StateType
            states = self.strip.get_state_set()
            if ("Selection" not in self.strip.get_interfaces() or states.contains(flags.MULTISELECTABLE)
                    or states.contains(flags.EDITABLE) or states.contains(flags.DEFUNCT)
                    or not states.contains(flags.SHOWING) or not states.contains(flags.ENABLED)):
                raise ProbeError("tabs_protected")
            if (len({item.path for item in items}) != view.count or self.strip.get_n_selected_children() != 1
                    or self.strip.get_selected_child(0) != items[view.active - 1]):
                raise ProbeError("tabs_unverified")
            boxes, owner = [], None
            for index, item in enumerate(items):
                state = item.get_state_set()
                if (item.get_parent() != self.strip or item.get_index_in_parent() != index
                        or state.contains(flags.DEFUNCT) or not state.contains(flags.SHOWING)
                        or not state.contains(flags.VISIBLE) or not state.contains(flags.SELECTABLE)):
                    raise ProbeError("tabs_unverified")
                area = item.get_extents(self.api.CoordType.SCREEN)
                box = (area.x, area.y, area.width, area.height)
                client = visible_owner(self.display, box, None, self.pid)
                if not client or (owner is not None and client != owner):
                    raise ProbeError("tabs_hidden")
                owner = client
                if index and box in boxes:
                    raise ProbeError("tabs_unverified")
                boxes.append(box)
            self._owner()
            return Snapshot(view, owner, self.application, self.strip, items, tuple(boxes))
        except ProbeError:
            raise
        except Exception:
            raise ProbeError("tabs_provider") from None

    def read(self, *, replay=None):
        self.clear()
        self.observed = self._snapshot()
        if replay is not None and self.replay != (self.observed, replay):
            raise ProbeError("tabs_replay_stale")
        return self.observed.view

    def verify_current(self):
        if self.observed is None or self._snapshot() != self.observed:
            raise ProbeError("tabs_stale_after")

    def _destination(self, snapshot, target):
        if target == "undo":
            if self.restore is None or self.restore[0] != snapshot:
                raise ProbeError("tabs_stale")
            target = self.restore[1]
        if type(target) is not int or not 1 <= target <= snapshot.view.count or target == snapshot.view.active:
            raise ProbeError("tabs_sequence")
        return target

    def prepare(self, targets, *, guide=False):
        self.approval = None
        path_string(targets)
        before = self.observed
        if before is None or before != self._snapshot():
            raise ProbeError("tabs_stale")
        state = before
        for entry in targets:
            number = self._destination(state, entry)
            state = replace(state, view=Strip(state.view.count, number))
        if guide:
            target = self._destination(before, targets[0])
            self._hint(before.items[target - 1], "ring", index=target,
                       active=before.view.active, count=before.view.count)
        self.approval = Approval(before, before, targets, time.monotonic() + 30)

    def _select(self, current, target, guard, deadline):
        api, strip = self.api, current.strip
        item = current.items[target - 1]
        x, y, width, height = current.boxes[target - 1]
        area = item.get_extents(api.CoordType.SCREEN)
        if ((area.x, area.y, area.width, area.height) != current.boxes[target - 1]
                or strip.get_accessible_at_point(x + width // 2, y + height // 2, api.CoordType.SCREEN) != item
                or strip.get_child_at_index(target - 1) != item or item.get_process_id() != self.pid
                or item.get_role() != api.Role.PAGE_TAB or item.get_state_set().contains(api.StateType.EDITABLE)
                or not item.get_state_set().contains(api.StateType.ENABLED)
                or strip.get_selected_child(0) != current.items[current.view.active - 1]
                or visible_owner(self.display, current.boxes[target - 1], None, self.pid) != current.window):
            raise ProbeError("tabs_stale")
        self._owner()
        guard.check()
        if time.monotonic() >= deadline:
            raise ProbeError("tabs_stale")
        # One call on the pinned strip. Never retry a possibly completed selection.
        if not strip.select_child(target - 1):
            raise ProbeError("tabs_postcondition")
        expected = replace(current, view=Strip(current.view.count, target))
        end = time.monotonic() + .65
        while True:
            after = self._snapshot()
            if after == expected:
                return after
            if after != current:
                raise ProbeError("tabs_stale_after")
            if time.monotonic() >= end:
                raise ProbeError("tabs_postcondition")
            time.sleep(.015)

    def guarded(self, targets, index, guard):
        ticket, self.approval = self.approval, None
        if (ticket is None or ticket.targets != targets or ticket.index != index or type(index) is not int
                or not isinstance(guard, X11Guard) or (index and ticket.guard is not guard)):
            raise ProbeError("tabs_stale")
        self.guide.dismiss()
        guard.check()
        if self._snapshot() != ticket.current:
            raise ProbeError("tabs_stale")
        target = self._destination(ticket.current, targets[index])
        # If a provider call fails after dispatch its effect may be unknown.
        # Keep the prior undo only when a guard stops us before the call.
        try:
            after = self._select(ticket.current, target, guard, ticket.expires)
        except ProbeError as error:
            if str(error) != "tabs_cancelled":
                self.restore = None
            raise
        except Exception:
            self.restore = None
            raise ProbeError("tabs_provider") from None
        self.observed = after
        self.restore = None if targets == ("undo",) or after == ticket.before else (after, ticket.before.view.active)
        if index + 1 < len(targets):
            self.approval = replace(ticket, current=after, index=index + 1, guard=guard)
        elif targets != ("undo",):
            self.replay = (ticket.before, targets)
        return after.view.active
