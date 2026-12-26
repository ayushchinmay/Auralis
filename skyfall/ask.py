"""Resolve one request, inspect only the chosen adapter and require a fresh human review."""

from contextlib import ExitStack, closing
from dataclasses import dataclass
import os
import sys
import time

from . import filtering, target
from .interruption import input_boundary
from .ollama import ProbeError
from .requests import resolve
from .router import elapsed
from .session import Session


@dataclass(frozen=True, repr=False)
class Review:
    kind: str
    title: str
    detail: str
    outcome: str
    inferred: bool = False


def _summary(kind, result, session, inferred):
    state = result["result"]
    if kind == "find":
        label = result.get("kind", "control")
        if result.get("inferred"):
            label = result["suggestion"].title() + " " + label
        key = result.get("shortcut")
        note = {
            "hidden": "The control is covered or offscreen.",
            "preview": "Text preview only.",
            "scheduled": "A temporary hint was requested.",
            "missing": "No eligible match. Try the exact control label and role.",
            "ambiguous": "More than one match. Specify a role with the label.",
            "stale": "The app changed. Preview again.",
        }.get(state, "No eligible match.")
        found = state in ("scheduled", "preview", "hidden")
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
        return Review(kind, "Review tab navigation", "Tab " + route, state, inferred)
    return Review(kind, "No move available", "Check the request and tab count.", state)


class Workspace:
    """One explicit process grant. An adapter change drops all prior action tickets."""

    def __init__(self, session):
        self.session = session
        self.lease, self.filters = ExitStack(), ExitStack()
        self.pid = self.kind = self.check = self.pending = self.ticket = self.listing = None
        self.writable = self.restore = False
        self.completed = 0

    @property
    def can_undo(self):
        return self.restore and not self.listing.closed if self.kind == "filter" else self.session.can_undo

    @property
    def can_replay(self):
        return self.kind in ("tabs", "views") and self.session.last_route is not None

    def _drop_adapter(self):
        self.kind = self.pending = self.ticket = self.listing = None
        self.restore = False
        try:
            self.filters.close()
        finally:
            self.session.disconnect()

    def close(self):
        self.pid = self.check = None
        self.writable = False
        try:
            self._drop_adapter()
        finally:
            self.lease.close()

    def connect(self, pid, handle=0, *, writable=False):
        self.close()
        if pid is None:
            return
        self.check = self.lease.enter_context(target.bind(pid, handle))
        self.pid, self.handle, self.writable = pid, handle, writable is True

    def discard(self):
        self.pending = self.ticket = None
        if self.kind == "filter":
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

    def _open(self, kind):
        if kind == self.kind:
            if kind == "filter" and self.can_undo:
                raise ProbeError("filter_occupied")
            bridge = self.listing if kind == "filter" else self.session.backend
            if getattr(bridge, "closed", False) is not True:
                if kind == "filter":
                    self.listing.clear()
                return
        self._drop_adapter()
        if kind == "filter":
            self.listing = self.filters.enter_context(filtering.connect(
                self.session.run, self.pid, self.writable, handle=self.handle))
        else:
            self.session.attach(self.pid, self.handle, find=kind == "find",
                                settings=kind == "views", writable=self.writable)
        self.kind = kind

    def preview(self, text, ai=False, *, stop=None):
        start = time.perf_counter_ns()
        self.discard()
        self._verify(stop)
        safety = self.session.config["safety"]
        request = resolve(text, windows=os.name == "nt", limit=safety["max_batch"],
                          infer=self.session._infer if ai is True else None)
        self._verify(stop)
        if request is None:
            self.session.run.emit(dict(event="ask", status="abstain"))
            return Review("", "No supported action", "Try a tab, a visual hint or a supported local setting.", "abstain")
        history = request.kind == "history"
        if history and not (self.can_undo if request.text == "undo" else self.can_replay):
            return Review("", "No matching history", "Use the same connection and task type.", "abstain")
        try:
            if not history:
                self._open(request.kind)
            self._verify(stop)
            if self.kind == "filter":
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
            self._verify(stop)
            if ticket is not None and self.writable and self.kind != "find":
                self.pending, self.ticket = review, ticket
                self.expires = time.monotonic() + 30
            self.session.run.emit(dict(event="ask", status=review.outcome, ask_ms=elapsed(start)))
            return review
        except BaseException:
            self.discard()
            raise

    def confirm(self, review, boundary, *, stop=None, progress=None):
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
        if self.kind == "filter":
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
        return self.completed


def command(args, config, run):
    if args.apply and (not sys.stdin.isatty() or not sys.stdout.isatty()):
        raise ProbeError("tabs_invalid_request")
    with closing(Session(config, run)) as session, closing(Workspace(session)) as work:
        work.connect(args.pid, writable=args.apply)
        request = args.task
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
                return review.outcome in ("scheduled", "guide", "hidden", "observed", "preview",
                                          "sequence", "suggestion", "unchanged")
            try:
                if input("Trusted app only. Type APPLY within 30 seconds to confirm > ") != "APPLY":
                    return True
            except EOFError:
                return True
            try:
                if session.linux_actions:
                    from .linux_input import X11Boundary
                    with closing(X11Boundary()) as boundary:
                        work.confirm(review, boundary)
                else:
                    work.confirm(review, input_boundary())
            except (ProbeError, KeyboardInterrupt):
                print(f"Stopped after {work.completed} verified steps. Check the app before retrying.", file=sys.stderr)
                raise
            print(f"Verified {work.completed} steps.")
            if not work.can_undo:
                break
            request = "undo"
        return True
