"""One visible Windows command or voice turn from a session shortcut.

Typing and listening are mutually exclusive. Audio still needs the ordinary
one-use grant for a foreground window owned by this process.
"""

from contextlib import closing
import time
import tkinter as tk

from . import here_commands, theme, voice_target
from .interruption import input_boundary
from .ollama import ProbeError
from .voice_popup import VoicePopup
from .voice_shortcut import VoiceShortcut, bring_forward, ready_for_voice


class QuickVoice:
    voice_shortcut = shortcut_popup = shortcut_timer = shortcut_release = None
    shortcut_target = shortcut_deadline = None
    shortcut_kind = "voice"

    def shortcut_scope(self):
        return (not self.closing and self.ask_mode.get() and not self.find_mode.get()
                and not self.view_mode.get() and self.routine_scope())

    def offer_shortcut(self):
        if self.shortcut_scope():
            active = self.voice_shortcut is not None
            label = "Turn off Ctrl+Alt+Space" if active else "Enable Ctrl+Alt+Space for this session"
            if active and self.shortcut_kind == "type":
                label = "Ctrl+Alt+Space is in use · Turn off Quick bar first"
                self.shortcut_toggle.configure(state="disabled")
            self.shortcut_toggle.configure(text=label)
            self.shortcut_row.pack(before=self.voice_back.master, fill="x", pady=(0, 10))
        else:
            self.shortcut_row.pack_forget()

    def _register_shortcut(self, kind):
        shortcut = VoiceShortcut()
        if not shortcut.start():
            shortcut.stop()
            return False
        self.shortcut_kind = kind
        self.voice_shortcut = shortcut
        self.shortcut_timer = self.root.after(40, self.poll_voice_shortcut)
        return True

    def toggle_tool_shortcut(self):
        if (self.busy or self.drawing or self.voice_open or self.shortcut_popup is not None
                or not self.shortcut_scope()):
            return
        if self.voice_shortcut is not None:
            if self.shortcut_kind == "type":
                self.stop_voice_shortcut()
                self.message("Quick bar off", "Ctrl+Alt+Space is available to other apps again.")
            else:
                self.message("Voice shortcut is on", "Turn off Ctrl+Alt+Space in Voice before enabling Quick bar.")
            return
        self.reset()
        if not self._register_shortcut("type"):
            self.message("Shortcut unavailable", "Windows couldn’t reserve Ctrl+Alt+Space. Another app may use it.")
            return
        self.tool_toggle.configure(text="Quick bar · On", bg=theme.PRIMARY, fg=theme.ON_PRIMARY)
        self.message("Quick bar on for this session", "In Chrome, Edge or VS Code, press Ctrl + left Alt + Space. "
                     "Type a tool name and press Enter to open the highlighted result. Esc cancels.")

    def toggle_voice_shortcut(self):
        if (not self.voice_open or self.voice_focus is not None or self.shortcut_popup is not None
                or not self.shortcut_scope() or self.shortcut_kind == "type"):
            return
        enabling = self.voice_shortcut is None
        if enabling:
            if not self._register_shortcut("voice"):
                self.voice_title.configure(text="Shortcut unavailable", fg=theme.ERROR)
                self.voice_detail.configure(text="Windows couldn’t reserve Ctrl+Alt+Space. Another app may use it. "
                                                 "You can still choose Listen once.")
                return
            self.voice_button.configure(bg=theme.PRIMARY, fg=theme.ON_PRIMARY)
        else:
            self.stop_voice_shortcut()
        self.cancel()
        if enabling:
            self.message("Ctrl+Alt+Space is on", "Release the keys and wait for Listening. "
                         "Each press starts one request. To turn it off, open Voice.")
        else:
            self.message("Voice shortcut off", "Ctrl+Alt+Space is available to other apps again.")

    def stop_voice_shortcut(self):
        if self.shortcut_timer is not None:
            self.root.after_cancel(self.shortcut_timer)
            self.shortcut_timer = None
        if self.voice_shortcut is not None:
            self.voice_shortcut.stop()
            self.voice_shortcut = None
            if self.shortcut_kind == "type":
                self.tool_toggle.configure(text="Quick bar", bg=theme.SELECTED, fg=theme.ACCENT)
            else:
                self.voice_button.configure(bg=theme.SELECTED, fg=theme.ACCENT)
            self.shortcut_kind = "voice"
        if self.shortcut_popup is not None:
            self.cancel()
            self.finish_shortcut()

    def poll_voice_shortcut(self):
        self.shortcut_timer = None
        shortcut = self.voice_shortcut
        if shortcut is None:
            return
        if not self.shortcut_scope() or not shortcut.active:
            self.stop_voice_shortcut()
            return
        if self.shortcut_deadline is not None:
            if not self.here_review_current():
                self.cancel()
        elif self.shortcut_popup is not None and not self.voice_open:
            # Get the topmost prompt out of the way after navigation brings
            # up its target. No subsequent step may raise the panel over it.
            try:
                if input_boundary()[1] != self.shortcut_popup.hwnd():
                    self.finish_shortcut()
            except (OSError, ProbeError, RuntimeError, tk.TclError):
                self.finish_shortcut()
        # Consume and discard presses during work. Never queue another turn.
        hwnd = shortcut.take()
        if hwnd and not self.busy:
            self.shortcut_pressed(hwnd)
        if self.voice_shortcut is shortcut:
            self.shortcut_timer = self.root.after(40, self.poll_voice_shortcut)

    def shortcut_pressed(self, hwnd):
        if (not self.shortcut_scope() or self.busy or self.drawing or self.voice_open
                or self.shortcut_popup is not None or self.voice_shortcut is None
                or not self.voice_shortcut.active
                or self.review_frame is not None or self.countdown is not None):
            return
        try:
            if not hwnd or self.root.grab_current() is not None or input_boundary()[1] != hwnd:
                return
            self.reset()
            self.busy = self.voice_open = True
            self.controls()
            self.shortcut_toggle.configure(state="disabled")
            self.voice_wake.configure(state="disabled")
            self.voice_start.configure(state="disabled")
            if input_boundary()[1] != hwnd:
                self.cancel()
                return
            if not self.work.sudoku_target:
                self.shortcut_target = voice_target.capture(hwnd)
                if input_boundary()[1] != hwnd:
                    self.release_shortcut_target()
                    return self.cancel()
            if self.shortcut_kind == "type":
                if self.shortcut_target is None:
                    self.cancel()
                    self.message("Quick bar unavailable", "Try a regular Chrome, Edge or VS Code window.")
                    return
                from .tool_popup import ToolPopup
                self.stop.clear()
                popup = ToolPopup(self.root, self.cancel, self.shortcut_target.app,
                                  lambda command: self.choose_tool(popup, command))
            else:
                popup = VoicePopup(self.root, self.cancel)
                if self.shortcut_target is not None:
                    popup.here_app = self.shortcut_target.app
            self.shortcut_popup = popup
            popup.show()
            if self.shortcut_popup is not popup:
                return
            focus = popup.hwnd()
            current = input_boundary()[1]
            if current != focus and (current != hwnd or not bring_forward(focus)):
                self.cancel()
                return
            self.await_shortcut_release(popup, time.monotonic() + 1.5)
        except (tk.TclError, OSError, ProbeError, ValueError, RuntimeError):
            if self.voice_open:
                self.release_shortcut_target()
                self.cancel()

    def await_shortcut_release(self, popup, deadline):
        self.shortcut_release = None
        if self.shortcut_popup is not popup:
            return
        try:
            if (not self.shortcut_scope() or self.voice_shortcut is None
                    or not self.voice_shortcut.active or not popup.visible()
                    or input_boundary()[1] != popup.hwnd() or time.monotonic() >= deadline):
                return self.cancel()
            released = ready_for_voice()
            if released is None:
                return self.cancel()
            if not released:
                self.shortcut_release = self.root.after(20, self.await_shortcut_release, popup, deadline)
                return
            if self.shortcut_kind == "type":
                self.shortcut_deadline = time.monotonic() + 60
                popup.activate()
                return
            # Capture the only action boundary after the activating keys come
            # up. Never replace it with a fresh timestamp after recognition.
            origin = input_boundary()
            if origin[1] != popup.hwnd():
                return self.cancel()
            popup.stage("preparing")
            self.start_voice(shortcut_origin=origin)
        except (tk.TclError, OSError, ProbeError, ValueError, RuntimeError):
            self.cancel()

    def finish_shortcut(self, *, review=False):
        self.shortcut_deadline = None
        self.release_shortcut_target()
        if self.shortcut_release is not None:
            self.root.after_cancel(self.shortcut_release)
            self.shortcut_release = None
        popup, self.shortcut_popup = self.shortcut_popup, None
        if popup is None:
            return
        try:
            # Show a draft or local result only if we still own focus. Once
            # navigation has handed off to another app, leave it in front.
            if (review and not self.closing and not self.stop.is_set()
                    and popup.visible() and input_boundary()[1] == popup.hwnd()):
                self.root.deiconify()
                self.root.lift()
                self.entry.focus_set()
        except (tk.TclError, OSError, ProbeError):
            pass
        finally:
            popup.close()

    def release_shortcut_target(self):
        target, self.shortcut_target = self.shortcut_target, None
        if target is not None:
            target.close()

    def here_review_current(self):
        popup = self.shortcut_popup
        try:
            return (self.shortcut_deadline is not None and time.monotonic() < self.shortcut_deadline
                    and self.shortcut_scope() and self.shortcut_target is not None
                    and self.voice_shortcut is not None and self.voice_shortcut.active
                    and not self.stop.is_set() and popup is not None and popup.visible()
                    and input_boundary()[1] == popup.hwnd())
        except (OSError, ProbeError, tk.TclError, RuntimeError):
            return False

    def choose_tool(self, popup, command):
        """One deliberate selection. No raw typing, microphone or Ask draft is used."""
        from . import tool_choices
        if (self.shortcut_popup is not popup or self.shortcut_kind != "type"
                or self.shortcut_deadline is None):
            return
        if (not self.voice_open or not self.busy or self.voice_focus is not None
                or not self.here_review_current()):
            return self.cancel()
        try:
            origin = input_boundary()
            if (origin[1] != popup.hwnd() or not tool_choices.routes(self.shortcut_target.app, command)
                    or self.work.sudoku_target or not ready_for_voice()):
                return self.cancel()
        except (OSError, ProbeError, tk.TclError, RuntimeError):
            return self.cancel()
        self.shortcut_deadline = None
        self.busy = self.voice_open = False
        self.run_here(command, origin, typed=True)

    def open_here(self, text, origin):
        """Resolve 'here' only during the shortcut turn that captured it."""
        from .navigation import LABELS, cost
        popup, target = self.shortcut_popup, self.shortcut_target
        routes = here_commands.for_window(target.app, text) if target is not None else ()
        if (not routes or not origin or not self.shortcut_scope() or not popup or not popup.visible()
                or not self.voice_shortcut or not self.voice_shortcut.active or self.stop.is_set()
                or input_boundary() != origin or origin[1] != popup.hwnd()):
            self.message("Window unavailable", "Press the shortcut again in a supported window.")
            return
        if cost(routes) > self.session.config["safety"]["max_batch"]:
            self.message("Batch limit", "Try one tool at a time.")
            return
        if self.auto_open.get() is True:
            return self.run_here(text, origin)
        # The prompt remains in front for an explicit click. No microphone
        # is open and neither a new utterance nor a timer can approve a move.
        detail = " → ".join(LABELS[key] for _, key in routes)
        popup.review(detail, lambda: self.confirm_here(popup, text))
        self.shortcut_deadline = time.monotonic() + 30
        self.busy = self.voice_open = True
        self.message("Waiting for approval", detail + ". Choose Open in the prompt or press Esc.")

    def confirm_here(self, popup, text):
        if self.shortcut_popup is not popup or self.shortcut_deadline is None:
            return
        if not self.here_review_current() or self.text.get() != text:
            return self.cancel()
        try:
            origin = input_boundary()
            if origin[1] != popup.hwnd():
                return self.cancel()
        except (OSError, ProbeError, tk.TclError, RuntimeError):
            return self.cancel()
        self.shortcut_deadline = None
        self.busy = self.voice_open = False
        self.run_here(text, origin)

    def run_here(self, text, origin, *, typed=False):
        self.shortcut_popup.stage("working")
        self.message("Opening in the same window", "Move the mouse or press Esc to stop.")
        # The popup retires on focus handoff. Give sole ownership of the
        # process handle to the worker until the destination is verified.
        target, self.shortcut_target = self.shortcut_target, None

        def navigate():
            with closing(target):
                return self.work.navigate_here(text, target, boundary=origin, stop=self.stop, typed=typed)

        self.dispatch(navigate, lambda result: self.message(result.title, result.detail), cancellable=True)
