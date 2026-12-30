"""Review local app routines and give session-only permission for a specific sequence."""
import tkinter as tk
from tkinter import messagebox, ttk

from . import routines, theme
from .ollama import ProbeError


_ERRORS = (OSError, ValueError, ProbeError, RecursionError)


class RoutineDialog:
    def __init__(self, parent, store, candidate, preview, enable_voice, enabled, *, startup=False):
        self.store, self.candidate, self.startup = store, candidate, startup
        self.load_preview, self.enable_voice, self.enabled = preview, enable_voice, enabled
        self.snapshot = self.shown = self.pending = self.last = None
        if candidate:
            try:
                self.last = routines.from_command("Morning setup", candidate)
            except ValueError:
                pass
        w = self.window = tk.Toplevel(parent, bg=theme.BASE)
        w.withdraw()
        w.title("Routines | Open Computer Use")
        w.transient(parent)
        w.bind("<Escape>", lambda _: self.close())
        w.protocol("WM_DELETE_WINDOW", self.close)
        theme.settings_controls(w)
        # Cap both padding and glyphs on short screens with large display scaling.
        scale = min(w.winfo_fpixels("1i") / 96, (w.winfo_screenwidth()-32) / 790,
                    (w.winfo_screenheight()-98) / 540)

        def px(n):
            return max(1, round(n * scale))

        def font(size, weight="normal"):
            return "Segoe UI", -px(size), weight

        def label(frame, text, size=14, color=theme.TEXT, weight="normal", **kw):
            return tk.Label(frame, text=text, bg=frame["bg"], fg=color, font=font(size, weight),
                            anchor="w", justify="left", bd=0, padx=0, pady=0, **kw)

        def button(frame, text, command, primary=False):
            return tk.Button(frame, text=text, command=command, cursor="hand2", relief="flat", bd=0,
                             font=font(14, "bold"), padx=px(14), pady=px(8), highlightthickness=1,
                             highlightcolor=theme.ACCENT, highlightbackground=frame["bg"],
                             bg=theme.PRIMARY if primary else theme.SURFACE,
                             fg=theme.ON_PRIMARY if primary else theme.TEXT,
                             disabledforeground=theme.DIM, activebackground=theme.HOVER,
                             activeforeground=theme.ACCENT)

        w.configure(padx=px(22), pady=px(18))
        header = tk.Frame(w, bg=theme.BASE)
        header.pack(fill="x")
        label(header, "Routines", 25, theme.TEXT, "bold").pack(side="left")
        self.close_button = button(header, "Close", self.close)
        self.close_button.pack(side="right")
        composer = tk.Frame(w, bg=theme.SURFACE, padx=px(14), pady=px(12))
        composer.pack(fill="x", pady=px(14))
        intro = tk.Frame(composer, bg=theme.SURFACE)
        intro.pack(side="left")
        label(intro, "Save the last verified steps" if self.last else "Build a routine in Ask",
              15, theme.TEXT, "bold").pack(anchor="w")
        hint = ("Use 1–4 English words, up to 32 characters." if self.last else
                "Open a named app or tool in Ask, then return here to save the steps.")
        label(intro, hint, 13, theme.MUTED).pack(anchor="w", pady=(px(3), 0))
        self.name = tk.StringVar(w)
        field = dict(bg=theme.FIELD, fg=theme.TEXT, relief="flat", bd=0, highlightthickness=1,
                     highlightbackground=theme.LINE, highlightcolor=theme.ACCENT,
                     selectbackground=theme.SELECTED, selectforeground=theme.ACCENT)
        self.entry = tk.Entry(composer, textvariable=self.name, font=font(15), width=24,
                              insertbackground=theme.TEXT, **field)
        self.save_button = button(composer, "Save routine", self.save)
        if self.last:
            self.save_button.pack(side="right")
            self.entry.pack(side="right", padx=px(10), ipady=px(8), fill="x", expand=True)
        else:
            self.entry.configure(state="disabled")

        footer = tk.Frame(w, bg=theme.BASE)
        footer.pack(side="bottom", fill="x", pady=(px(14), 0))
        self.preview_button = button(footer, "Preview in Ask", self.preview, True)
        self.preview_button.pack(side="right")
        self.archive_button = button(footer, "Archive", self.archive)
        self.archive_button.pack(side="right", padx=px(10))
        self.status = label(footer, "", 13, theme.MUTED, wraplength=px(470), height=2)
        self.status.pack(side="left", fill="x", expand=True)

        body = tk.Frame(w, bg=theme.BASE)
        body.pack(fill="both", expand=True)
        saved = tk.Frame(body, bg=theme.BASE)
        saved.pack(side="left", fill="y", padx=(0, px(16)))
        self.count = label(saved, "Saved locally", 14, theme.MUTED, "bold")
        self.count.pack(anchor="w", pady=(0, px(9)))
        self.listbox = tk.Listbox(saved, font=font(15), width=28, height=3, activestyle="none",
                                  exportselection=False, selectmode="browse", **field)
        self.listbox.pack(side="left", fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self.select)
        self._scroll(saved, self.listbox)
        review = tk.Frame(body, bg=theme.BASE)
        review.pack(fill="both", expand=True)
        self.title = label(review, "", 15, theme.ACCENT, "bold", wraplength=px(470))
        self.title.pack(fill="x", pady=(0, px(9)))
        consent = tk.Frame(review, bg=theme.SURFACE, padx=px(12), pady=px(9))
        consent.pack(side="bottom", fill="x", pady=(px(10), 0))
        self.voice = tk.BooleanVar(w, False)
        self.indicators = theme.check_images(w)
        self.voice_toggle = tk.Checkbutton(
            consent, text="Allow voice and Enter this session", command=self.toggle_voice,
            variable=self.voice, font=font(14, "bold"), bg=theme.SURFACE, fg=theme.TEXT,
            activebackground=theme.SURFACE, activeforeground=theme.ACCENT, selectcolor=theme.SURFACE,
            anchor="w", highlightbackground=theme.SURFACE, **self.indicators)
        self.voice_toggle.pack(fill="x")
        self.help = label(consent, "", 13, theme.MUTED, wraplength=px(445))
        self.help.pack(fill="x", pady=(px(4), 0))
        self.detail = tk.Text(review, height=3, width=1, state="disabled", wrap="word", padx=px(12),
                              pady=px(8), spacing3=px(4), font=font(15), **field)
        self.detail.pack(side="left", fill="both", expand=True)
        self._scroll(review, self.detail)
        self.name.trace_add("write", self._draft)
        try:
            self._populate(self.store.read())
        except _ERRORS:
            self._unavailable()
        width, height = px(790), px(540)
        w.geometry(f"{width}x{height}")
        w.minsize(width, height)
        theme.titlebar(w)
        w.deiconify()
        theme.titlebar(w)
        if parent.winfo_viewable():
            w.grab_set()
        (self.entry if self.last and self.snapshot else self.listbox).focus_set()

    @staticmethod
    def _scroll(parent, widget):
        bar = ttk.Scrollbar(parent, style="OCU.Vertical.TScrollbar", command=widget.yview)
        widget.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")

    def _notice(self, text, error=False):
        self.status.configure(text=text, fg=theme.ERROR if error else theme.MUTED)

    def _display(self, item=None, *, saved=False):
        self.shown = item if saved else None
        self.pending = None
        self.voice.set(bool(saved and self.enabled(item)))
        self.save_button.configure(state="disabled")
        for widget in (self.preview_button, self.archive_button, self.voice_toggle):
            widget.configure(state="normal" if saved else "disabled")
        self.preview_button.configure(bg=theme.PRIMARY if saved else theme.SURFACE)
        self.title.configure(text=item.name if saved else "Last verified steps" if item else "Review steps")
        example = item.name if saved else "Morning setup"
        self.help.configure(text=f'Say “Run routine {example}” or type it and press Enter. '
                            "Enable this switch and automatic navigation. Explicit launches also need Start apps.")
        text = (item.describe(startup=self.startup) if item else
                "Select a saved routine to review its steps here." if self.snapshot and self.snapshot[1] else
                "Your verified app steps will appear here.")
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")
        self.detail.yview_moveto(0)

    def _unavailable(self):
        self.snapshot = None
        self.listbox.delete(0, "end")
        self.count.configure(text="Saved locally")
        self.entry.configure(state="disabled")
        self._display()
        self._notice("The library changed or could not be verified. Reopen Routines to review it.", True)

    def _populate(self, snapshot, selected=None):
        self.snapshot = snapshot
        self.listbox.delete(0, "end")
        items = snapshot[1]
        self.count.configure(text=f"Saved locally   ·   {len(items)}")
        for item in items:
            self.listbox.insert("end", item.name)
        self.name.set("")
        if selected or (not self.last and items):
            index = items.index(selected) if selected else 0
            self.listbox.selection_set(index)
            self.listbox.activate(index)
            self.listbox.see(index)
            self.select()

    def _draft(self, *_):
        if self.snapshot is None:
            return
        self.listbox.selection_clear(0, "end")
        self._display(self.last)
        if len(self.snapshot[1]) >= routines.MAX_ROUTINES:
            return self._notice("All 12 slots are full. Archive a routine to make room.")
        if not self.last or not self.name.get():
            self._notice("Routines stay on this computer. Avoid private details in names.")
            return
        if len(self.snapshot[1]) >= routines.MAX_ROUTINES:
            return self._notice("The routine library is full. Archive a routine to make room.", True)
        try:
            item = routines.from_command(self.name.get(), self.candidate)
        except ValueError:
            return self._notice("Use a short public name like “Morning setup” with single spaces.", True)
        if routines.lookup(self.snapshot[1], item.name):
            return self._notice("That name is already saved. Choose a different name.", True)
        self.pending = item
        self.save_button.configure(state="normal")
        self._notice("Review the steps before saving. Saving does not run them.")

    def select(self, event=None):
        indices = self.listbox.curselection()
        if self.snapshot is None:
            return
        if not indices:
            return self._draft()
        item = self.snapshot[1][indices[0]]
        self._display(item, saved=True)
        self._notice("Preview loads these steps in Ask for confirmation.")

    def _matches(self, item):
        return self.detail.get("1.0", "end-1c") == item.describe(startup=self.startup)

    def _selected(self):
        if self.shown is None or self.snapshot is None:
            return None
        try:
            indices = self.listbox.curselection()
            if (indices and self.snapshot[1][indices[0]] == self.shown and self._matches(self.shown)
                    and self.store.read() == self.snapshot):
                return self.shown
        except _ERRORS:
            pass
        self._unavailable()

    def save(self):
        item = self.pending
        if item is None or self.snapshot is None:
            return
        if self.name.get() != item.name or not self._matches(item):
            return self._draft()
        try:
            snapshot = self.store.save(item, self.snapshot, approved=True)
            self._populate(snapshot, item)
        except _ERRORS:
            return self._unavailable()
        self._notice("Routine saved locally. Review before enabling voice and Enter.")

    def preview(self):
        if item := self._selected():
            self.close()
            self.load_preview(item)

    def toggle_voice(self):
        if not (item := self._selected()):
            self.voice.set(False)
            return
        try:
            self.enable_voice(item, self.voice.get())
            self.voice.set(self.enabled(item))
        except _ERRORS:
            return self._unavailable()
        self._notice("Enabled for this session only." if self.voice.get() else "Voice and Enter are off for this routine.")

    def archive(self):
        if not (item := self._selected()):
            return
        if not messagebox.askyesno("Archive routine?", f'Archive “{item.name}”? Its history stays on this computer.',
                                   parent=self.window, default=messagebox.NO):
            return
        try:
            snapshot = self.store.archive(item, self.snapshot, approved=True)
            if self.enabled(item):
                self.enable_voice(item, False)
            self._populate(snapshot)
        except _ERRORS:
            return self._unavailable()
        self._notice("Routine archived. Its local history remains.")

    def close(self):
        self.window.destroy()
