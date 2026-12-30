"""The foreground panel owns exactly one target and one reviewable proposal."""

from contextlib import ExitStack, contextmanager, nullcontext
import os
import re
import time
from types import MappingProxyType

from .annotations import Annotations, TaskBadge
from .finder import (Hint, LabelReview, WindowsFinder, choose_label, eligible_label, fallback_allowed,
                     infer_operation, locate, open_finder, parse_target)
from .interruption import DispatchGuard
from .inference import ModelWait
from .local import panel_client
from .ollama import ProbeError, check_model_stop
from .probe import ModelFootprints
from .router import elapsed, router_session
from .safety import BargeIn
from .tabs import Strip, direction, execute, sequence, windows_tabs
from .vision import Request, Review, check_cancelled, ground
from .windows import PreparedHelpers, bundled_helpers
from . import views


def guidance(text):
    """Guidance consumes the request. It can never become a pending selection."""
    if not isinstance(text, str) or not text.isprintable() or len(text) > 240:
        return None, text
    match = re.fullmatch(
        r"(?:(?:please|can you|could you) )*(circle|highlight|point (?:at|to)|show me|"
        r"underline|(?:draw )?an? arrow (?:at|to)) (.+)", " ".join(text.split()), re.I | re.ASCII)
    if not match:
        return None, text
    verb, request = match[1].casefold(), match[2]
    # Capitalization is meaningful only for explicit two-letter button initials.
    if not re.fullmatch(r"(?i:(?:the )?)[A-Z]{2}(?i: button)[?.!]*", request, re.ASCII):
        request = request.casefold()
    tool = ("arrow" if "arrow" in verb else "pen" if verb == "underline" else
            "ring" if verb in ("circle", "highlight") else "point")
    return tool, request


class Practice:
    """In-memory onboarding. No OS, model or application is required."""

    def __init__(self):
        self.active = 1
        self.previous = None

    def read(self):
        return Strip(5, self.active)

    def select(self, target, *, boundary=None):
        if target == "undo":
            if self.previous is None:
                raise ProbeError("tabs_stale")
            self.active, self.previous = self.previous, None
        else:
            self.active, self.previous = target, self.active
        return self.active


class Session:
    def __init__(self, config, run):
        self.config, self.run = config, run
        self.app, self.inference = ExitStack(), ExitStack()
        self.models = ModelWait()
        self.footprints = ModelFootprints()
        self.helpers = None
        self.ink = Annotations(run)
        self.task_badge = (TaskBadge(run) if os.name == "nt"
                           and config.get("overlay", {}).get("task_badge") is True else None)
        self.backend = Practice()
        self.pending = None
        self.guiding = False
        self.finding = False
        self.settings = False
        self.linux_actions = False
        self.hints = {}
        self.grid_reading = None
        self.to_review = None
        self.fallback_request = self.active_review = None
        self.router = None
        self.model_phase = None
        self._preferred_cuda = None
        self.release_at = None
        self.pid = None
        self.can_undo = False
        self.last_route = None
        self.completed = 0
        self.verified_view = None

    def disconnect(self, error=None):
        self.forget_hints()
        if self.pid is None:
            self.ink.dismiss()
        self.pending = None
        self.guiding = False
        self.finding = False
        self.settings = False
        self.linux_actions = False
        self.can_undo = False
        self.last_route = None
        self.verified_view = None
        self.backend = None
        self.pid = None
        if error is None:
            self.app.close()
        else:
            # Report the provider's actual refusal, even if the bridge also exited nonzero.
            self.app.__exit__(type(error), error, error.__traceback__)

    def prepare_model(self, *, helpers=False, allow_wait=False):
        """Use the normal router's synthetic admission checks, with no user request."""
        self.models.available()
        if self.router is not None:
            raise ProbeError("daemon_busy")
        def prepare():
            if helpers and os.name == "nt" and self.helpers is None and not bundled_helpers():
                self.helpers = PreparedHelpers(self.run, self.models.preparation.signal.cancelled)
                self.run.prepared_helpers = self.helpers
                try:
                    self.helpers.start()
                except RuntimeError:
                    self.run.prepared_helpers = self.helpers = None
            self._infer(lambda router: None)
        return self.models.prepare(prepare, self._unload, allow_wait=allow_wait)

    def release_model(self):
        if self.models.preparation:
            self.models.preparation.cancel()
        self.models.join()
        self._unload()
        self.models.available()

    def _unload(self):
        self.router = None
        self.release_at = None
        try:
            self.inference.close()
        except BaseException:
            self.models.failed.set()
            raise
        finally:
            if self.helpers is not None:
                helpers = self.helpers
                self.run.prepared_helpers = self.helpers = None
                helpers.close()

    def model_call(self, compute, cancelled=None, *, check=None):
        if check is None and cancelled is not None:
            def check():
                check_cancelled(cancelled)
        badge = self.task_badge
        show = badge and (badge.prepared or bundled_helpers())
        with badge.thinking() if show else nullcontext():
            return self.models.call(compute, check, self._unload)

    def close(self):
        try:
            if self.task_badge:
                self.task_badge.close()
            self.ink.close()
        finally:
            try:
                self.disconnect()
            finally:
                self.release_model()

    def discard(self):
        self.to_review = None
        self.fallback_request = self.active_review = None
        self.pending = None
        self.guiding = False
        if self.pid is not None:
            self.backend.clear()
        else:
            self.ink.dismiss()

    def clear_marks(self):
        try:
            self.ink.clear()
        finally:
            self.discard()

    def remember_hint(self, expected):
        if not self.finding or expected is None or self.to_review is not expected:
            raise ProbeError("control_stale")
        self.to_review = None
        self.hints[expected.request] = expected
        if len(self.hints) > 24:
            self.hints.pop(next(iter(self.hints)))

    def forget_hints(self):
        self.hints.clear()
        self.grid_reading = None
        self.to_review = None
        self.fallback_request = self.active_review = None

    def attach(self, pid, handle=0, *, find=False, settings=False, writable=None, defer_ready=False):
        self.disconnect()
        if settings:
            if find:
                raise ProbeError("view_request")
            self.settings = True
            if pid is None:
                return None
            try:
                self.backend = self.app.enter_context(views.connect(self.run, pid, handle, writable=writable))
                self.pid = pid
                return self.backend.read()
            except Exception as error:
                self.disconnect(error)
                raise
        if find:
            self.finding = True
            if pid is not None:
                bridge = (open_finder(self.run, pid, handle, defer_ready=True) if defer_ready
                          else open_finder(self.run, pid, handle))
                self.backend = self.app.enter_context(bridge)
                self.pid = pid
            return None
        if pid is None:
            if writable and os.name != "nt":
                return None
            self.backend = Practice()
        elif os.name == "nt":
            allow = writable is None or writable is True
            self.backend = self.app.enter_context(windows_tabs(self.run, pid, apply=allow, handle=handle))
        else:
            if writable is True:
                from .linux_tabs import X11Tabs
                self.backend = X11Tabs(pid, run=self.run)
                self.linux_actions = True
            else:
                from .atspi import LinuxTabs
                self.backend = LinuxTabs(pid, run=self.run)
            self.app.callback(self.backend.close)
        self.pid = pid
        try:
            return self.backend.read()
        except Exception as error:
            self.disconnect(error)
            raise

    def _suggest(self, text):
        interpret = infer_operation if self.finding else direction
        return self._infer(lambda router: interpret(router, text))

    def _infer(self, route):
        self.models.available()
        try:
            if self.release_at is not None and time.monotonic() >= self.release_at:
                self._unload()
            check_model_stop()
            if self.router is None:
                self.model_phase = ("Loading and checking local AI", time.monotonic())
                stop = BargeIn(self.config["safety"]["double_esc_ms"])
                # Consume the hint before admission. A failed load must not
                # keep steering later attempts toward the same runtime.
                preferred, self._preferred_cuda = self._preferred_cuda, None
                self.router = self.inference.enter_context(router_session(
                    None, self.config, self.run.directory.parent, self.run.emit, stop,
                    source=panel_client(self.config["ollama"], preferred=preferred), footprints=self.footprints))
                library = self.router.client.private_cuda
                if library in ("cuda_v12", "cuda_v13") and self.router.row["vram_spill"] is False:
                    self._preferred_cuda = library
            check_model_stop()
            self.model_phase = ("Thinking locally", time.monotonic())
            result = route(self.router)
            check_model_stop()
            ttl = int(self.config["roles"]["reflex_router"]["keep_alive"][:-1])
            self.release_at = time.monotonic() + max(.25, ttl - 1)
            return result
        except Exception:
            self._unload()
            raise
        finally:
            self.model_phase = None

    def walkthrough(self, steps, guard, progress=None, *, ai=False):
        from .tours import play
        from .meaning import infer
        if not self.finding or self.backend is None:
            raise ProbeError("tabs_window")
        self.to_review = self.pending = self.active_review = self.fallback_request = None
        status = "interrupted"
        try:
            def suggest(phrases):
                return self._infer(lambda router: infer(router, phrases))
            result = play(self.backend, steps, guard, progress=progress, suggest=suggest if ai is True else None,
                          wait=self.model_call)
            status = result["result"]
            return result
        finally:
            self.run.emit(dict(event="tour", status=status))

    def preview(self, text, ai, labels=(), *, cancelled=None, progress=None, _hint_checkpoint=None):
        if self.pending is not None or self.guiding or self.fallback_request or self.active_review:
            self.discard()
        if self.backend is None:
            raise ProbeError("tabs_window")
        if self.settings:
            def suggest(request):
                return self.model_call(lambda: self._infer(lambda router: views.infer(request, router)), cancelled)
            try:
                result = self.backend.preview(text, self.config["safety"], suggest=suggest if ai else None,
                                              cancelled=cancelled)
                self.pending = self.backend.pending
                self.run.emit(dict(event="views", status=result["result"]))
                return result
            finally:
                self.can_undo = self.backend.undo is not None
        def suggest(phrase):
            return self.model_call(lambda: self._suggest(phrase), cancelled)
        tool, request = guidance(text)
        if self.finding:
            self.to_review = None
            if not isinstance(request, str):
                raise ProbeError("control_query")
            if re.search(r"\bthen\b", text, re.I):
                from .tours import monitor, parse
                steps = parse(text, self.config.get("safety", {}).get("max_batch", 8))
                if not steps:
                    return {"result": "missing"}
                with monitor(cancelled) as guard:
                    return self.walkthrough(steps, guard, progress, ai=ai)
            known = self.hints.get(request)
            start = time.perf_counter_ns()
            try:
                result = locate(self.backend, request, tool or "point",
                                suggest=suggest if ai else None, cancelled=cancelled, remembered=known,
                                checkpoint=_hint_checkpoint)
            except ProbeError as error:
                if isinstance(self.backend, WindowsFinder) and self.backend.closed:
                    # Reap a retired reader before reporting cancellation. No
                    # preview or cached hint can outlive this connection.
                    self.disconnect(error)
                raise
            self.guiding = result["result"] == "scheduled"
            if (result["result"] == "missing" and not result.get("positioned") and not result.get("menu_lookup")
                    and not result.get("literal") and not result.get("question") and not result.get("scoped")
                    and isinstance(self.backend, WindowsFinder)):
                _, name = parse_target(request)
                if (fallback_allowed(name) and re.fullmatch(r"[\w .'+-]{1,60}", name)
                        and not re.search(r"\d{4,}", name)):
                    self.fallback_request = Request(name, tool or "point")
            if result.get("inferred"):
                self.to_review = Hint(request, result["suggestion"], result["kind"])
            elif known and not result.get("replayed"):
                self.hints.pop(request, None)
            self.run.emit(dict(event="control", status=result["result"], lookup_ms=elapsed(start)))
            return result
        if isinstance(text, str) and (re.search(r"\bthen\b", text, re.I) or text.strip().casefold() == "replay"):
            return self._route(text)
        proposal = execute(self.backend, request, suggest=suggest if ai else None)
        if tool:
            target = proposal.get("target")
            if type(target) is not int:
                return {"result": "abstain"}
            self.guiding = self._guide(target, tool, labels)
            return dict(proposal, result="guide" if self.guiding else "hidden")
        if proposal.get("target") == "undo" and not self.can_undo:
            return {"result": "no_undo"}
        if proposal.get("target") == proposal.get("active") and "active" in proposal:
            proposal["result"] = "unchanged"
        if proposal["result"] in ("suggestion", "preview"):
            if not self.linux_actions and type(proposal["target"]) is int and (self.pid is None or os.name == "nt"):
                self._guide(proposal["target"], "ring", labels)
            self.arm_tabs(proposal, guide=True)
        return proposal

    def arm_tabs(self, proposal, *, guide=False):
        if self.linux_actions:
            path = proposal["targets"] if "targets" in proposal else (proposal["target"],)
            self.backend.prepare(path, guide=guide)
        elif self.pid is not None and os.name != "nt":
            return
        self.pending = MappingProxyType(proposal.copy())

    def _route(self, text):
        # Keep compound requests away from the single-action model even on a parse failure.
        replay = text.strip().casefold() == "replay"
        limit = self.config.get("safety", {}).get("max_batch", 8)
        if replay:
            if self.last_route is None:
                raise ProbeError("tabs_replay_stale")
            origin, targets = self.last_route
            view = self.backend.read(replay=targets) if self.pid is not None else self.backend.read()
            if origin != view or len(targets) > limit:
                raise ProbeError("tabs_replay_stale")
        else:
            view = self.backend.read()
            targets = sequence(text, limit, view)
        result = dict(result="sequence", count=view.count, active=view.active,
                      targets=targets, replayed=replay)
        if replay and len(targets) > 1:
            safety = self.config["safety"]
            result["replay_pause_ms"] = safety.get("replay_pause_ms", safety.get("step_pause_ms", 800))
        self.arm_tabs(result)
        return result

    def _take_request(self, ticket, cancelled):
        request, self.fallback_request = self.fallback_request, None
        if (ticket is None or ticket is not request or not self.finding
                or not isinstance(self.backend, WindowsFinder)):
            raise ProbeError("crop_stale")
        check_cancelled(cancelled)
        return request

    def review_labels(self, ticket, cancelled=None):
        request = self._take_request(ticket, cancelled)
        if not eligible_label(request.name):
            raise ProbeError("control_query")
        try:
            labels = self.backend.choices()
            check_cancelled(cancelled)
            if not labels:
                raise ProbeError("labels_missing")
        except ProbeError:
            if not self.backend.closed:
                self.backend.clear()
            raise
        self.active_review = LabelReview(request.name, request.tool, labels, time.monotonic() + 30)
        return self.active_review

    def analyze_labels(self, review, *, approved=False, cancelled=None):
        prior, self.active_review = self.active_review, None
        if (not self.finding or not isinstance(self.backend, WindowsFinder)
                or type(review) is not LabelReview or review is not prior or approved is not True
                or time.monotonic() >= review.expires):
            raise ProbeError("control_stale")
        try:
            def route(router):
                check_cancelled(cancelled)
                if time.monotonic() >= review.expires + 45:
                    raise ProbeError("control_stale")
                return choose_label(router, review)

            check_cancelled(cancelled)
            start = time.perf_counter_ns()
            selected = self.model_call(lambda: self._infer(route), cancelled)
            check_cancelled(cancelled)
            state = "abstain" if selected is None else self.backend.choice(review.tool, selected)
            check_cancelled(cancelled)
            self.guiding = state == "scheduled"
            self.run.emit(dict(event="labels", status=state, lookup_ms=elapsed(start)))
            return dict(result=state, label=selected.text if selected and state != "stale" else "")
        finally:
            if not self.guiding and not self.backend.closed:
                self.backend.clear()

    def capture_crop(self, ticket, cancelled=None):
        request = self._take_request(ticket, cancelled)
        self.run.emit(dict(event="crop", status="preview"))
        crop = self.backend.capture()
        check_cancelled(cancelled)
        self.active_review = Review(request, crop, time.monotonic() + 30)
        return self.active_review

    @contextmanager
    def _vision_slot(self):
        """Consume a live router once. Never keep a vision turn warm."""
        try:
            live = self.release_at is not None and time.monotonic() < self.release_at
            yield self.router if live else None
        finally:
            self._unload()

    def analyze_crop(self, review, *, approved=False, ai=False, cancelled=None):
        prior, self.active_review = self.active_review, None
        if (not self.finding or not isinstance(self.backend, WindowsFinder)
                or type(review) is not Review or review is not prior or approved is not True
                or time.monotonic() >= prior.expires):
            raise ProbeError("crop_stale")
        try:
            check_cancelled(cancelled)
            start = time.perf_counter_ns()
            reading, self.grid_reading = self.grid_reading, None
            state, point, grid = self.backend.ocr(review)
            self.run.emit(dict(event="ocr", status=state, ocr_ms=elapsed(start)))
            check_cancelled(cancelled)
            source = "ocr"
            fallback = state in ("missing", "unavailable") and ai is True
            keep = None
            if fallback and reading and reading.matches(review.crop, grid):
                source = "reused"
                point = reading.point(grid, review.request.name)
                state = "abstain" if point is None else "found"
                keep = reading
            elif fallback:
                source = "vision"
                # The approval must arrive within 30s. Allow for cold model startup after consent.
                turn = Review(prior.request, prior.crop, prior.expires + 85)
                def vision():
                    readings = []
                    match = ground(None, self.config, self.run, turn, cancelled, grid,
                                   source=panel_client(self.config["ollama"]), readings=readings,
                                   footprints=self.footprints, prepared=self._vision_slot())
                    # Only publish after the model has been successfully evicted.
                    return match, readings[0] if readings else None
                point, keep = self.model_call(vision, cancelled)
                state = "abstain" if point is None else "found"
            check_cancelled(cancelled)
            if point is not None:
                state = self.backend.mark(review.request.tool, point)
                check_cancelled(cancelled)
                self.guiding = state == "scheduled"
            if state in ("scheduled", "hidden", "abstain"):
                self.grid_reading = keep
            return dict(result=state, source=source)
        finally:
            if not self.guiding and not self.backend.closed:
                self.backend.clear()

    def _guide(self, target, tool, labels):
        if self.pid is not None:
            return self.backend.highlight(target, tool)
        if len(labels) == 5:
            try:
                return self.ink.guide(labels[target - 1], target, tool)
            except ProbeError:
                # Practice remains available without the optional Windows compiler.
                pass
        return False

    def monitor(self, boundary, stop):
        if self.linux_actions:
            from .linux_input import X11Guard
            return X11Guard(boundary, stop)
        return DispatchGuard(boundary, stop)

    def confirm(self, expected, boundary=None, *, stop=None, progress=None, _guard=None):
        # Consume the proposal even on failure. Never retry a potentially dispatched call.
        proposal, self.pending = self.pending, None
        self.completed = 0
        self.verified_view = None
        if self.finding or proposal is None or expected is not proposal or self.backend is None:
            raise ProbeError("tabs_stale")
        if self.pid is None:
            self.ink.dismiss()
        elif boundary is None or (os.name != "nt" and not self.linux_actions):
            raise ProbeError("tabs_input_unavailable")
        if _guard is not None and (_guard.boundary is not boundary or _guard.stop is not stop):
            raise ProbeError("tabs_input_unavailable")
        if self.settings:
            start = time.perf_counter_ns()
            status = "failed"
            try:
                result = self.backend.confirm(proposal, boundary, self.config["safety"], stop=stop,
                                              progress=progress, _guard=_guard)
                status = "verified"
                return result
            except ProbeError as error:
                if str(error) == "tabs_cancelled":
                    status = "interrupted"
                raise
            finally:
                self.completed = self.backend.completed
                self.verified_view = self.backend.current
                self.can_undo = self.backend.undo is not None
                self.last_route = self.backend.replay
                self.run.emit(dict(event="views", status=status, steps=len(proposal.changes),
                                   completed=self.completed, view_ms=elapsed(start)))
        return self._dispatch(proposal, boundary, stop, progress, _guard)

    def _dispatch(self, proposal, boundary, stop, progress, shared):
        targets = proposal["targets"] if "targets" in proposal else (proposal["target"],)
        safety = self.config.get("safety", {})
        if not 1 <= len(targets) <= safety.get("max_batch", 8):
            raise ProbeError("tabs_sequence")
        origin = Strip(proposal["count"], proposal["active"])
        view = origin
        start = time.perf_counter_ns()
        try:
            monitor = self.monitor(boundary, stop) if shared is None else nullcontext(shared)
            with monitor as guard:
                for index, target in enumerate(targets):
                    if index:
                        guard.dwell(proposal.get("replay_pause_ms", safety.get("step_pause_ms", 800)) / 1000)
                    step_start = time.perf_counter_ns()
                    guard.check()
                    if self.pid is None:
                        if self.backend.read() != view:
                            raise ProbeError("tabs_stale")
                        selected = self.backend.select(target)
                        if len(targets) > 1:
                            self.backend.previous = origin.active if selected != origin.active else None
                    else:
                        selected = self.backend.guarded(targets, index, guard)
                    if target != "undo" and selected != target:
                        raise ProbeError("tabs_postcondition")
                    view = self.verified_view = Strip(origin.count, selected)
                    self.completed = index + 1
                    self.can_undo = target != "undo" and selected != origin.active
                    if self.pid is not None:
                        self.run.emit(dict(event="tabs", status="verified", tab_ms=elapsed(step_start)))
                    if progress:
                        progress(view, index + 1, len(targets))
                    # Retain verified progress for Undo, but never promote a stopped turn to Replay.
                    guard.check()
        except BaseException as error:
            if proposal.get("replayed") or self.completed:
                self.last_route = None
            if self.pid is not None:
                if isinstance(error, ProbeError) and str(error) == "tabs_cancelled":
                    self.backend.clear()
                else:
                    self.can_undo = False
                self.run.emit(dict(event="batch", status="interrupted" if str(error) == "tabs_cancelled"
                                   else "failed", completed=self.completed, steps=len(targets)))
            raise
        if len(targets) > 1 or (self.pid is not None and targets != ("undo",)):
            self.last_route = (origin, targets)
            if self.pid is not None and len(targets) > 1:
                self.run.emit(dict(event="batch", status="verified", completed=self.completed,
                                   steps=len(targets), batch_ms=elapsed(start), replayed=proposal["replayed"]))
        return view
