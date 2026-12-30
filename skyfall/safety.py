"""Fixture-only execution boundary. No OS input, filesystem or shell actuator."""

from dataclasses import dataclass, replace
import re
from threading import Event, Lock
import time
from typing import Protocol


class Blocked(RuntimeError):
    pass


class Overlay(Protocol):
    """A native adapter must be click-through and must never take keyboard focus."""

    def show(self, target_id: str, route: str) -> None: ...
    def hide(self) -> None: ...


class BargeIn:
    """One-way cancellation latch. Rearming requires a new session."""

    def __init__(self, double_esc_ms: int):
        self.cancelled = Event()
        self._gap = double_esc_ms / 1000
        self._last_esc = None
        self._lock = Lock()

    def physical_input(self):
        self.cancelled.set()

    def escape(self, *, now=None):
        """Receive distinct Esc down edges, excluding auto-repeat and injected events."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if self._last_esc is not None and 0 <= now - self._last_esc <= self._gap:
                self.cancelled.set()
            self._last_esc = now

    def check(self):
        if self.cancelled.is_set():
            raise Blocked("cancelled")


RISK = {"inspect": "read", "activate": "ui_nav", "save_fixture": "file_write",
        "request_privilege": "registry_or_sudo"}
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")


@dataclass(frozen=True)
class Action:
    op: str
    risk: str
    target: str
    window: str
    revision: int

    @classmethod
    def parse(cls, row):
        if type(row) is not dict or set(row) != {"op", "risk", "target", "window", "revision"}:
            raise Blocked("bad action fields")
        for key in ("op", "risk", "target", "window"):
            if type(row[key]) is not str or not IDENTIFIER.fullmatch(row[key]):
                raise Blocked("bad action identifier")
        if type(row["revision"]) is not int or not 0 <= row["revision"] <= 2147483647:
            raise Blocked("bad revision")
        if RISK.get(row["op"]) != row["risk"]:
            raise Blocked("risk mismatch")
        return cls(**row)


@dataclass(frozen=True)
class Control:
    id: str
    password: bool | None = None
    tree: bool = False
    shortcut: bool = False
    # An adapter must positively attest that this crop and its neighbors are safe.
    safe_roi: tuple[int, int] | None = None

    def route(self):
        if self.password is not False:
            raise Blocked("protected or unknown target")
        if self.tree:
            return "tree"
        if self.shortcut:
            return "shortcut"
        if self.safe_roi and len(self.safe_roi) == 2 and all(
            type(dim) is int and 0 < dim <= 512 for dim in self.safe_roi
        ):
            return "roi"
        raise Blocked("no safe grounding")


@dataclass(frozen=True)
class Fixture:
    window: str
    controls: tuple[Control, ...]
    revision: int = 0
    active: str | None = None
    saved: bool = False

    def resolve(self, action: Action):
        if (action.window, action.revision) != (self.window, self.revision):
            raise Blocked("stale window or revision")
        matches = [c for c in self.controls if c.id == action.target]
        if len(matches) != 1:
            raise Blocked("missing or ambiguous target")
        return matches[0].route()

    def apply(self, action: Action):
        if action.op == "inspect":
            return self
        if action.op == "activate":
            return replace(self, active=action.target, revision=self.revision + 1)
        if action.op == "save_fixture":
            return replace(self, saved=True, revision=self.revision + 1)
        raise Blocked("unsupported action")


class Sandbox:
    """Single consumer. The immutable fixture is the entire rollback domain."""

    def __init__(self, initial: Fixture, safety, *, overlay: Overlay | None = None):
        self.state = initial
        self.limit = safety["max_batch"]
        self.stop = BargeIn(safety["double_esc_ms"])
        self.overlay = overlay
        self.skills = {}

    def run(self, rows, *, dry_run=True, grants=frozenset(), remember=None):
        if type(rows) not in (list, tuple) or not 1 <= len(rows) <= self.limit:
            raise Blocked("batch size")
        actions = tuple(Action.parse(row) for row in rows)
        if any(a.risk == "registry_or_sudo" for a in actions):
            raise Blocked("privilege disabled")
        if type(dry_run) is not bool:
            raise Blocked("invalid execution mode")
        if not isinstance(grants, (set, frozenset)):
            raise Blocked("invalid grants")
        if not dry_run and any(a.risk != "read" and a.risk not in grants for a in actions):
            raise Blocked("missing grant")
        before = self.state
        preview = before
        routes = []
        undo = []
        try:
            for action in actions:
                self.stop.check()
                current = preview if dry_run else self.state
                route = current.resolve(action)
                if self.overlay and not dry_run:
                    self.overlay.show(action.target, route)
                self.stop.check()
                if not dry_run and self.state != current:
                    raise Blocked("state changed before dispatch")
                preview = current.apply(action)
                if not dry_run:
                    undo.append(current)
                    self.state = preview
                routes.append(route)
                self.stop.check()
            if self.overlay and not dry_run:
                self.overlay.hide()
            self.stop.check()
            if not dry_run and self.state != preview:
                raise Blocked("postcondition failed")
            if remember and not dry_run:
                self.skills[remember] = (before, actions)
            return routes
        except BaseException:
            while undo:
                self.state = undo.pop()
            if self.overlay and not dry_run:
                self.overlay.hide()
            raise

    def replay(self, name, *, dry_run=True, grants=frozenset()):
        entry = self.skills.get(name)
        if not entry or entry[0] != self.state:
            raise Blocked("unknown skill or stale state")
        # Replay still revalidates permissions and every per-step invariant.
        return self.run([vars(action) for action in entry[1]], dry_run=dry_run, grants=grants)
