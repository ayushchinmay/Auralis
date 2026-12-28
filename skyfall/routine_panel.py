"""Save only successful named navigation. Local records never grant permission to run."""

from dataclasses import dataclass, replace
import os
import re

from . import system_status
from .interruption import input_boundary
from .ollama import ProbeError


def routine_request(text):
    return type(text) is str and re.search(r"\brun\s+routine\b", text, re.I) is not None


_REQUEST = re.compile(
    r"(?:if free (ram|disk space|vram) (?:exceeds|is above) ([1-9][0-9]{0,3}) (gb|gib),? )?"
    r"run routine ([a-z]+(?: [a-z]+){0,3})(?:,? otherwise run routine ([a-z]+(?: [a-z]+){0,3}))?",
    re.I | re.ASCII)


@dataclass(frozen=True)
class Requirement:
    kind: str
    amount: int
    unit: str

    @property
    def clause(self):
        label = "disk space" if self.kind == "disk" else self.kind.upper()
        return f"If free {label} exceeds {self.amount} {self.unit}"

    def met(self):
        sample = system_status.read(self.kind)
        if type(sample) is not system_status.Capacity or sample.kind != self.kind:
            return None
        return sample.available > self.amount * (10**9 if self.unit == "GB" else 1 << 30)


def parse_request(text):
    match = _REQUEST.fullmatch(text) if type(text) is str and len(text) <= 160 else None
    if not match:
        return (), None
    resource, amount, unit, name, other = match.groups()
    names = tuple(n.lower() for n in (name, other) if n)
    if (any(len(n) > 32 for n in names) or
            (other and (not resource or names[0] == names[1]))):
        return (), None
    requirement = None
    if resource:
        requirement = Requirement(resource.lower().split()[0], int(amount), "GB" if unit.lower() == "gb" else "GiB")
    return names, requirement


def _routes(item):
    # A reviewed pair stays ordered. Never flatten its two sets of steps.
    return item if type(item) is tuple else (item,)


def _explicit(item):
    return any(flag for _, flag, _ in item.steps)


class RoutinePanel:
    def clear_routine_permissions(self):
        self.approved_routines.clear()
        if os.name == "nt":
            self.routine_button.configure(text="Routines")

    def routine_scope(self):
        return (os.name == "nt" and self.ask_mode.get() is True and self.work.pid is None
                and self.work.check is None and not self.pid_text.get().strip() and not self.target_image)

    def routine_items(self):
        if self.routine_store is not None:
            try:
                return self.routine_store.read()[1]
            except (OSError, ValueError, ProbeError, RecursionError):
                self.clear_routine_permissions()
        return ()

    def enable_routine(self, item, value):
        # Bound to all steps, including whether each app was explicitly requested.
        if value is True:
            self.approved_routines[item.name.lower()] = item
        else:
            self.approved_routines.pop(item.name.lower(), None)
        count = len(self.approved_routines)
        self.routine_button.configure(text=f"Routines · {count} enabled" if count else "Routines")

    def routine_enabled(self, item):
        return self.approved_routines.get(item.name.lower()) == item

    def open_routines(self):
        if (self.busy or self.closing or self.applying or self.drawing or self.countdown is not None
                or not self.routine_scope()):
            return
        self.reset()
        if self.routine_store is None:
            return self.message("Routines unavailable", "Use the installed panel with its default data folder.")
        from .routine_dialog import RoutineDialog
        return RoutineDialog(self.root, self.routine_store, self.work.app_replay, self.preview_routine,
                             self.enable_routine, self.routine_enabled, startup=self.allow_start.get())

    def preview_routine(self, item, requirement=None):
        if self.busy or self.closing or not self.routine_scope():
            return
        prefix = requirement.clause + ", run routine " if requirement else "Run routine "
        routes = _routes(item)
        self.text.set(prefix + ", otherwise run routine ".join(route.name for route in routes))
        self.entry.focus_set()
        self.entry.icursor("end")
        startup = self.allow_start.get() is True
        lines = routes[0].describe(startup).splitlines()
        if len(routes) == 2:
            lines.insert(0, f"{requirement.clause}: {routes[0].name}")
            lines.append(f"Otherwise: {routes[1].name}")
            lines.extend(routes[1].describe(startup).splitlines())
            lines.append("If capacity is unavailable, skip both.")
        elif requirement:
            lines.insert(0, requirement.clause + ", run once. Otherwise skip all steps.")
        self.detail.configure(height=max(3, sum(1 + len(line)//45 for line in lines)))
        self.message("Review routine", "\n".join(lines))
        self.reviewed_routine = (item, startup, requirement)
        self.controls()

    def request_routine(self, *, automatic, origin=None):
        """Resolve only the whole alias. Unapproved speech and Enter always stop at preview."""
        if self.busy or self.closing:
            return
        if not self.routine_scope():
            return self.message("Use Ask without a window", "Disconnect the selected window to run a routine.")
        from .routines import lookup
        text = self.text.get().strip()
        names, requirement = parse_request(text)
        if names:
            if automatic and all(name in self.approved_routines for name in names):
                routes = tuple(self.approved_routines[name] for name in names)
                item = routes if len(routes) == 2 else routes[0]
                return self.run_routine(item, automatic=True, origin=origin)
            saved = self.routine_items()
            routes = tuple(lookup(saved, name) for name in names)
            if all(routes):
                return self.preview_routine(routes if len(routes) == 2 else routes[0], requirement)
        self.reviewed_routine = None
        self.controls()
        self.message("Check the routine", "Choose Routines for saved names and steps. No action ran.")

    def run_routine(self, item, *, automatic, origin=None):
        """Run at most one reviewed route under a fresh foreground and input boundary."""
        if self.busy or self.closing or not self.routine_scope() or self.routine_store is None:
            return
        startup = self.allow_start.get() is True
        routes = _routes(item)
        request = self.text.get().strip()
        names, requirement = parse_request(request)
        if names != tuple(route.name.lower() for route in routes):
            return
        if automatic:
            if (not all(self.routine_enabled(route) for route in routes) or self.auto_open.get() is not True or
                    (any(map(_explicit, routes)) and not startup)):
                return self.preview_routine(item, requirement)
        elif self.reviewed_routine != (item, startup, requirement):
            return self.preview_routine(item, requirement)
        self.reviewed_routine = None
        try:
            boundary = input_boundary()
        except ProbeError:
            self.controls()
            return self.message("Stopped", "Could not monitor input. Preview the routine again.")
        if origin is not None and (self.stop.is_set() or boundary != origin):
            self.controls()
            return self.message("Voice action paused", "Input changed. Preview the routine before running it.")
        if origin is None:
            self.stop.clear()
        self.message("Checking routine…", "Move the mouse or press Esc to stop.")

        def check_input():
            if self.stop.is_set() or input_boundary() != boundary:
                raise ProbeError("tabs_cancelled")

        def navigate(selected):
            from .routines import lookup
            try:
                saved = self.routine_store.read()[1]
                current = tuple(lookup(saved, name) for name in names)
            except (OSError, ValueError, ProbeError, RecursionError):
                return None
            if routes != current:
                return None
            command = selected.command()
            explicit = _explicit(selected)
            check_input()
            if len(selected.steps) == 1:
                return self.work.navigate_named(command, boundary=boundary, stop=self.stop, ai=False,
                                                allow_start=startup or explicit)
            return self.work.navigate_sequence(
                command, boundary=boundary, stop=self.stop, ai=False, allow_start=startup, explicit=explicit,
                progress=lambda done, count, app: self.app_updates.put((done, count, app)))

        def execute():
            if not requirement:
                return navigate(routes[0])
            from .ask import Review
            self.work.tool_context = self.work.tab_context = self.work.app_replay = None
            check_input()
            met = requirement.met()
            check_input()
            if met is None:
                return Review("navigation", "Routine skipped", "Capacity unavailable. No steps ran.", "abstain")
            if not met and len(routes) == 1:
                return Review("navigation", "Routine skipped",
                              f"Free capacity must exceed {requirement.amount} {requirement.unit}. No steps ran.",
                              "abstain")
            # Resolve the saved steps after sampling. Never expose a bare replay on partial completion.
            try:
                selected = routes[0] if met else routes[1]
                result = navigate(selected)
                verified = result and result.outcome == "opened" and self.work.app_replay
            finally:
                self.work.tool_context = self.work.tab_context = self.work.app_replay = None
            if verified and not self.stop.is_set():
                self.work.app_replay = request
            summary = "Capacity check passed. " if met else "Threshold not exceeded. "
            if len(routes) == 2:
                summary += f"Selected {selected.name}. "
            return replace(result, detail=summary + result.detail) if result else None

        def done(result):
            if result is None:
                for route in routes:
                    self.enable_routine(route, False)
                self.message("Routine changed", "Check the saved steps in Routines before trying again.")
            else:
                self.message(result.title, result.detail)
        self.dispatch(execute, done, cancellable=True)
