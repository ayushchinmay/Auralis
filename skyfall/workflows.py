"""One bounded sequence on a pinned app, with a single input monitor and no model at dispatch."""

from contextlib import ExitStack
from dataclasses import dataclass
import os
import re
import time

from .ollama import ProbeError
from .session import Session


@dataclass(frozen=True, repr=False)
class Stage:
    kind: str
    ticket: object
    count: int


@dataclass(frozen=True, repr=False)
class Sequence:
    stages: tuple
    hint: str
    lines: tuple
    expires: float
    mode: str


class Workflow:
    """Helpers retain their own snapshots. Never reconstruct a native grant from text."""

    def __init__(self, session, pid, handle, writable, check):
        self.parent, self.pid, self.handle = session, pid, handle
        self.writable, self.check = writable, check
        self.safety = session.config["safety"]
        self.stack = ExitStack()
        self.clients = {}
        self.restore = []
        self.saved = ()
        self.hint = self.outcome = ""
        self.pending = None
        self.completed = 0

    @property
    def linux_actions(self):
        return "tabs" in self.clients and self.clients["tabs"].linux_actions

    @property
    def can_undo(self):
        return bool(self.restore) and all(self.clients[k].can_undo for k in self.restore)

    @property
    def can_replay(self):
        return bool(self.saved) and all(self.clients[k].last_route is not None for k in self.saved)

    def close(self):
        self.pending = None
        self.stack.close()

    def reusable(self, steps):
        return (not self.saved and not self.restore
                and set(self.clients) == {step.kind for step in steps}
                and all(not getattr(c.backend, "closed", False) for c in self.clients.values()))

    def discard(self):
        self.pending, self.outcome = None, ""
        with ExitStack() as cleanup:
            for client in self.clients.values():
                if not getattr(client.backend, "closed", False):
                    cleanup.callback(client.discard)

    def _open(self, kind):
        client = Session(self.parent.config, self.parent.run)
        self.stack.callback(client.close)
        client.attach(self.pid, self.handle, settings=kind == "views", find=kind == "find",
                      writable=self.writable and kind != "find")
        self.clients[kind] = client

    def _validate(self, plan, finished, stop):
        """Check both sides of a tool transition, even if only one will write next."""
        self.check(stop)
        if time.monotonic() >= plan.expires:
            raise ProbeError("tabs_stale")
        if os.name != "nt":
            # Linux has one write adapter. It checks the prepared snapshot in guarded().
            if finished and self.linux_actions:
                self.clients["tabs"].backend.verify_current()
            return
        for index, stage in enumerate(plan.stages):
            client = self.clients[stage.kind]
            if index >= finished and (stage.ticket is None or client.pending is not stage.ticket):
                raise ProbeError("tabs_stale")
            options = {"undo": plan.mode == "undo"} if stage.kind == "tabs" else {}
            self._window(client.backend.validate(verified=index < finished, **options))
            self.check(stop)
        if plan.hint:
            self._window(self.clients["find"].backend.validate())
            self.check(stop)

    def _window(self, reply):
        if not re.fullmatch(r"window [1-9][0-9]{0,18}", reply):
            raise ProbeError("tabs_window")
        value = int(reply[7:])
        if self.handle and self.handle != value:
            raise ProbeError("tabs_window")
        self.handle = value

    def prepare(self, request, stop):
        mode = request.text if request.kind == "history" else "direct"
        if mode == "undo":
            actions = [(kind, mode) for kind in reversed(self.restore)]
            hint = ""
        elif mode == "replay":
            actions = [(kind, mode) for kind in self.saved]
            hint = self.hint
        else:
            actions = [(s.kind, s.text) for s in request.steps if s.kind != "find"]
            hint = request.steps[-1].text if request.steps[-1].kind == "find" else ""
            for step in request.steps:
                self.check(stop)
                if step.kind not in self.clients:
                    self._open(step.kind)
        expires = time.monotonic() + 30
        lines, stages = [], []
        for kind, text in actions:
            self.check(stop)
            client = self.clients[kind]
            result = client.preview(text, False, cancelled=stop)
            if result["result"] == "unchanged":
                raise ProbeError("workflow_unchanged")
            if result["result"] not in ("sequence", "preview"):
                raise ProbeError("tabs_sequence")
            if kind == "tabs":
                path = result["targets"] if "targets" in result else (result["target"],)
                if path == ("undo",):
                    lines.append(f"Tab {result['active']} → starting tab")
                else:
                    lines.append("Tab " + " → ".join(map(str, (result["active"], *path))))
                    if "replay_pause_ms" in result:
                        lines[-1] += f" · {result['replay_pause_ms']} ms between moves"
                count = len(path)
            else:
                lines.extend(client.pending.lines())
                count = len(client.pending.changes)
                expires = min(expires, client.pending.expires)
            stages.append(Stage(kind, client.pending, count))
        if not stages or sum(s.count for s in stages) + bool(hint) > self.safety["max_batch"]:
            raise ProbeError("tabs_sequence")
        if hint:
            lines.append("If visible, " + hint + " (hint only)")
        plan = Sequence(tuple(stages), hint, tuple(lines), expires, mode)
        self._validate(plan, 0, stop)
        if self.writable and all(stage.ticket is not None for stage in stages):
            self.pending = plan
        return plan

    def confirm(self, plan, boundary, stop, progress):
        pending, self.pending = self.pending, None
        self.completed, self.outcome = 0, ""
        if (not self.writable or pending is None or plan is not pending or boundary is None
                or sum(s.count for s in plan.stages) + bool(plan.hint) > self.safety["max_batch"]):
            raise ProbeError("tabs_stale")
        total = sum(s.count for s in plan.stages)
        monitor = self.clients[plan.stages[0].kind].monitor(boundary, stop)
        try:
            with monitor as guard:
                for index, stage in enumerate(plan.stages):
                    if index:
                        guard.dwell(self.safety.get("step_pause_ms", 800) / 1000)
                    guard.check()
                    self._validate(plan, index, guard.stop)
                    guard.check()
                    if time.monotonic() >= plan.expires:
                        raise ProbeError("tabs_stale")
                    client = self.clients[stage.kind]
                    if not index and plan.mode != "undo":
                        self.restore.clear()
                        self.saved = ()
                    try:
                        client.confirm(stage.ticket, boundary, stop=guard.stop, _guard=guard,
                                       progress=(lambda _, i, n: progress(self.completed + i, total))
                                       if progress else None)
                    finally:
                        self.completed += client.completed
                        if stage.kind in self.restore:
                            self.restore.remove(stage.kind)
                        if client.can_undo:
                            self.restore.append(stage.kind)
                    if client.completed != stage.count:
                        raise ProbeError("tabs_postcondition")
                    guard.check()
                self._validate(plan, len(plan.stages), guard.stop)
                guard.check()
                if plan.hint:
                    # The X11 monitor only sees queued events when explicitly sampled.
                    def checkpoint():
                        guard.check()
                        if time.monotonic() >= plan.expires:
                            raise ProbeError("tabs_stale")

                    result = self.clients["find"].preview(plan.hint, False, cancelled=guard.stop,
                                                          _hint_checkpoint=checkpoint)
                    guard.check()
                    self._validate(plan, len(plan.stages), guard.stop)
                    checkpoint()
                    self.outcome = result["result"]
                if plan.mode != "undo" and self.outcome in ("", "scheduled"):
                    self.saved = tuple(s.kind for s in plan.stages)
                    self.hint = plan.hint
        except BaseException:
            self.discard()
            raise
