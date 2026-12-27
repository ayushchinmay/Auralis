"""One reviewed desktop color preference. Never accept arbitrary keys or values."""
from dataclasses import dataclass
import os
import re
import subprocess
import sys
from time import monotonic

SCHEMA = "org.gnome.desktop.interface"
KEY = "color-scheme"
LABELS = {"default": "System default", "prefer-dark": "Dark", "prefer-light": "Light"}
TASK = re.compile(r"(?:please )?(?:turn on|enable|switch to|use) (?:system )?(dark|light) mode[.!]?", re.I)


class Unavailable(Exception):
    pass


@dataclass(frozen=True)
class State:
    value: str
    explicit: bool

    def __post_init__(self):
        if self.value not in LABELS or type(self.explicit) is not bool:
            raise Unavailable


class Gnome:
    def __init__(self):
        from .linux_ink import X11Guide
        desktops = os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
        if (not X11Guide.available() or "gnome" not in desktops or os.geteuid() == 0
                or not os.environ.get("DBUS_SESSION_BUS_ADDRESS", "").startswith("unix:")
                or os.environ.get("GSETTINGS_BACKEND", "dconf") != "dconf"
                or not os.access("/usr/bin/gsettings", os.X_OK)):
            raise Unavailable
        from gi.repository import Gio
        source = Gio.SettingsSchemaSource.get_default()
        schema = source.lookup(SCHEMA, True) if source else None
        if not schema or not schema.has_key(KEY) or schema.get_key(KEY).get_value_type().dup_string() != "s":
            raise Unavailable
        self.settings = Gio.Settings.new_full(schema, None, None)

    def read(self):
        if not self.settings.is_writable(KEY):
            raise Unavailable
        value = self.settings.get_string(KEY)
        user = self.settings.get_user_value(KEY)
        if value not in LABELS or (user is not None and user.unpack() != value):
            raise Unavailable
        return State(value, user is not None)

    def write(self, state):
        # Bound the wait for dconf. A timeout can leave the change uncertain.
        command = ["set", SCHEMA, KEY, state.value] if state.explicit else ["reset", SCHEMA, KEY]
        subprocess.run(["/usr/bin/gsettings", *command], timeout=2, check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Change:
    def __init__(self, preference, mode):
        if mode not in ("dark", "light"):
            raise Unavailable
        self.preference = preference
        self.before = preference.read()
        self.after = State("prefer-" + mode, True)
        self.phase = "unchanged" if self.before.value == self.after.value else "preview"
        self.deadline = monotonic() + 30

    def commit(self, guard, *, undo=False):
        expected, target = (self.after, self.before) if undo else (self.before, self.after)
        if self.phase != ("applied" if undo else "preview"):
            raise Unavailable
        if self.preference.read() != expected or (not undo and monotonic() >= self.deadline):
            self.phase = "stale"
            raise Unavailable
        guard.check()
        self.phase = "uncertain"
        self.preference.write(target)
        if self.preference.read() != target:
            raise Unavailable
        self.phase = "restored" if undo else "applied"


class AppearanceDialog:
    def __init__(self, parent, mode):
        import tkinter as tk
        from .preferences import ACCENT, FONT, INK, MUTED, PAPER, WHITE, label

        self.change = None
        win = self.win = tk.Toplevel(parent, bg=PAPER, padx=24, pady=20)
        win.title("Desktop appearance")
        win.transient(parent)
        win.resizable(False, False)
        label(win, "DESKTOP APPEARANCE", 9, ACCENT, True).pack(anchor="w")
        label(win, f"{mode.title()} mode", 18, INK, True).pack(anchor="w", pady=(4, 10))
        self.note = label(win, "", 11, MUTED, wraplength=390, width=42, height=5)
        self.note.pack(fill="x")
        row = tk.Frame(win, bg=PAPER)
        row.pack(fill="x", pady=(15, 0))
        close = self.close = tk.Button(row, text="Close", command=win.destroy, bg=WHITE, fg=INK,
                          font=(FONT, 10), relief="flat", padx=14, pady=8)
        close.pack(side="left")
        self.action = tk.Button(row, command=self.confirm, bg=ACCENT, fg=WHITE,
                                font=(FONT, 10, "bold"), relief="flat", padx=16, pady=8)
        win.bind("<Escape>", lambda _: win.destroy())
        if sys.platform == "win32":
            self.note.configure(text=f"In Personalization → Colors, set Choose your mode to {mode.title()}. "
                                     "You make the change in Windows Settings.")
            self.action.configure(text="Open Colors", command=self.open_colors)
            self.action.pack(side="right")
        else:
            try:
                self.change = change = Change(Gnome(), mode)
            except Exception:
                self.note.configure(text="Use your desktop’s Appearance settings. Automatic changes require "
                                         "a writable GNOME color preference on local X11.")
            else:
                if change.phase == "unchanged":
                    self.note.configure(text="GNOME already has this preference. Nothing changed.")
                else:
                    self.note.configure(text=f"GNOME  ·  {LABELS[change.before.value]} → {mode.title()}\n"
                                             "Apply within 30 seconds. This affects compatible apps. "
                                             "You can undo here until you close this window.")
                    self.action.configure(text=f"Apply {mode.title()} mode")
                    self.action.pack(side="right")
        win.grab_set()
        close.focus_set()

    def open_colors(self):
        try:
            os.startfile("ms-settings:colors")
        except OSError:
            self.note.configure(text="Open Settings → Personalization → Colors manually.")
        else:
            self.win.destroy()

    def confirm(self):
        from .linux_input import X11Boundary, X11Guard
        change = self.change
        undo = change.phase == "applied"
        self.action.configure(state="disabled")
        try:
            with X11Guard(X11Boundary(self.win.winfo_id())) as guard:
                change.commit(guard, undo=undo)
        except Exception:
            if change.phase == "uncertain":
                text = ("Could not verify the change. Check GNOME Appearance. "
                        f"Your original preference was {LABELS[change.before.value]}.")
            elif undo and change.phase == "applied":
                text = "Undo stopped before writing. Keep this window focused and choose Undo to retry."
                self.action.configure(state="normal")
            else:
                text = "Stopped before writing. Check focus and the current setting, then preview again."
                if undo:
                    text += f" Original preference was {LABELS[change.before.value]}."
            self.note.configure(text=text)
            return
        if undo:
            self.note.configure(text="Original GNOME preference restored and verified.")
            self.close.configure(text="Close")
            self.action.pack_forget()
        else:
            self.note.configure(text=f"Verified GNOME preference  ·  {LABELS[change.after.value]}\n"
                                     "Closing this window keeps the setting. Select Undo to restore it.")
            self.close.configure(text="Keep and close")
            self.action.configure(text="Undo", state="normal")
