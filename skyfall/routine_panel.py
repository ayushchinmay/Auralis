"""Save only successful named navigation. Local records never grant permission to run."""

import os
import re

from .interruption import input_boundary
from .ollama import ProbeError


def routine_request(text):
    return type(text) is str and re.match(r"run\s+routine\b", text.strip(), re.I) is not None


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

    def preview_routine(self, item):
        if self.busy or self.closing or not self.routine_scope():
            return
        self.text.set("Run routine " + item.name)
        self.entry.focus_set()
        self.entry.icursor("end")
        startup = self.allow_start.get() is True
        lines = item.describe(startup).splitlines()
        self.detail.configure(height=max(3, sum(1 + len(line)//45 for line in lines)))
        self.message("Review routine", "\n".join(lines))
        self.reviewed_routine = (item, startup)
        self.controls()

    def request_routine(self, *, automatic, origin=None):
        """Resolve only the whole alias. Unapproved speech and Enter always stop at preview."""
        if self.busy or self.closing:
            return
        if not self.routine_scope():
            return self.message("Use Ask without a window", "Disconnect the selected window to run a routine.")
        from .routines import lookup
        text = self.text.get().strip()
        match = re.fullmatch(r"run routine ([a-z]+(?: [a-z]+){0,3})", text, re.I | re.ASCII)
        if match:
            item = self.approved_routines.get(match[1].lower()) if automatic else None
            if (item and self.auto_open.get() is True and
                    (self.allow_start.get() is True or not any(explicit for _, explicit, _ in item.steps))):
                return self.run_routine(item, automatic=True, origin=origin)
            item = lookup(self.routine_items(), match[1])
            if item:
                return self.preview_routine(item)
        self.reviewed_routine = None
        self.controls()
        self.message("Check the routine", "Choose Routines for saved names and steps. No action ran.")

    def run_routine(self, item, *, automatic, origin=None):
        """Use a single reviewed route under a fresh foreground and input boundary."""
        if self.busy or self.closing or not self.routine_scope() or self.routine_store is None:
            return
        startup = self.allow_start.get() is True
        explicit = any(flag for _, flag, _ in item.steps)
        if self.text.get().strip().lower() != "run routine " + item.name.lower():
            return
        if automatic:
            if (not self.routine_enabled(item) or self.auto_open.get() is not True or
                    (explicit and not startup)):
                return self.preview_routine(item)
        elif self.reviewed_routine != (item, startup):
            return self.preview_routine(item)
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

        def execute():
            from .routines import lookup
            try:
                current = lookup(self.routine_store.read()[1], item.name)
            except (OSError, ValueError, ProbeError, RecursionError):
                return None
            if item != current:
                return None
            command = item.command()
            if self.stop.is_set() or input_boundary() != boundary:
                raise ProbeError("tabs_cancelled")
            if len(item.steps) == 1:
                return self.work.navigate_named(command, boundary=boundary, stop=self.stop, ai=False,
                                                allow_start=startup or explicit)
            return self.work.navigate_sequence(
                command, boundary=boundary, stop=self.stop, ai=False, allow_start=startup, explicit=explicit,
                progress=lambda done, count, app: self.app_updates.put((done, count, app)))

        def done(result):
            if result is None:
                self.enable_routine(item, False)
                self.message("Routine changed", "Check the saved steps in Routines before trying again.")
            else:
                self.message(result.title, result.detail)
        self.dispatch(execute, done, cancellable=True)
