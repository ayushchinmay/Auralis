"""One visible Windows voice turn from a session shortcut.

The shortcut only opens a prompt. Audio still needs the ordinary one-use
grant for a foreground window owned by this process.
"""

import time
import tkinter as tk

from . import theme
from .interruption import input_boundary
from .ollama import ProbeError
from .voice_popup import VoicePopup
from .voice_shortcut import VoiceShortcut, bring_forward, ready_for_voice


class QuickVoice:
    voice_shortcut = shortcut_popup = shortcut_timer = shortcut_release = None

    def shortcut_scope(self):
        return (not self.closing and self.ask_mode.get() and not self.find_mode.get()
                and not self.view_mode.get() and self.routine_scope())

    def offer_shortcut(self):
        if self.shortcut_scope():
            active = self.voice_shortcut is not None
            self.shortcut_toggle.configure(
                text="Turn off Ctrl+Alt+Space" if active else "Enable Ctrl+Alt+Space for this session")
            self.shortcut_row.pack(before=self.voice_back.master, fill="x", pady=(0, 10))
        else:
            self.shortcut_row.pack_forget()

    def toggle_voice_shortcut(self):
        if (not self.voice_open or self.voice_focus is not None or self.shortcut_popup is not None
                or not self.shortcut_scope()):
            return
        enabling = self.voice_shortcut is None
        if enabling:
            shortcut = VoiceShortcut()
            if not shortcut.start():
                shortcut.stop()
                self.voice_title.configure(text="Shortcut unavailable", fg=theme.ERROR)
                self.voice_detail.configure(text="Windows couldn’t reserve Ctrl+Alt+Space. Another app may use it. "
                                                 "You can still choose Listen once.")
                return
            self.voice_shortcut = shortcut
            self.voice_button.configure(bg=theme.PRIMARY, fg=theme.ON_PRIMARY)
            self.shortcut_timer = self.root.after(40, self.poll_voice_shortcut)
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
            self.voice_button.configure(bg=theme.SELECTED, fg=theme.ACCENT)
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
        if self.shortcut_popup is not None and not self.voice_open:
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
            self.shortcut_popup = popup = VoicePopup(self.root, self.cancel)
            if input_boundary()[1] != hwnd:
                self.cancel()
                return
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
            if not ready_for_voice():
                self.shortcut_release = self.root.after(20, self.await_shortcut_release, popup, deadline)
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
