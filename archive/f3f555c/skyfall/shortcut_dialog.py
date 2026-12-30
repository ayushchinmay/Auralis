"""Review named text shortcuts and replay selected captions locally."""
import tkinter as tk

from .ollama import ProbeError
from .preferences import BORDER, FONT, INK, MUTED, PAPER, WHITE, card, label
from .reminder_dialog import ReminderDialog
from .text_shortcuts import parse


class ShortcutDialog:
    def __init__(self, parent, store, place=None, request=""):
        self.store, self.place = store, place
        self.pending = self.snapshot = self.shown = None
        self.win = win = tk.Toplevel(parent, bg=PAPER, padx=22, pady=18)
        win.title("Text shortcuts | Open Computer Use")
        win.transient(parent)
        win.bind("<Escape>", lambda _: win.destroy())
        win.resizable(False, False)
        button = ReminderDialog.button
        header = tk.Frame(win, bg=PAPER)
        header.pack(fill="x", pady=(0, 10))
        label(header, "Text shortcuts", 18, INK, True).pack(side="left")
        button(header, "Close", win.destroy).pack(side="right")
        editor = card(win)
        label(editor, "Try “Create a shortcut named 'Mix' that shows the text Check levels.”",
              10, MUTED).pack(anchor="w")
        row = tk.Frame(editor, bg=WHITE)
        row.pack(fill="x", pady=8)
        self.text = tk.StringVar(win, request)
        field = tk.Entry(row, textvariable=self.text, font=(FONT, 11), width=44, bd=0, bg=PAPER, fg=INK)
        field.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 10))
        field.bind("<Return>", lambda _: self.review())
        button(row, "Review", self.review).pack(side="right")
        self.status = label(editor, "", 10, INK, wraplength=470)
        self.status.pack(anchor="w")
        self.save = button(editor, "Save shortcut", self.confirm, True)
        self.save.pack(anchor="e")
        library = card(win)
        label(library, "Saved on this computer", 12, INK, True).pack(anchor="w")
        self.rows = tk.Listbox(library, width=60, height=5, relief="flat", highlightthickness=1,
                               highlightbackground=BORDER, font=(FONT, 10), exportselection=False,
                               selectbackground="#d4eee6", selectforeground=INK, fg=INK)
        self.rows.pack(fill="x", pady=8)
        self.rows.bind("<<ListboxSelect>>", self.select)
        self.output = label(library, "", 14, INK, True, wraplength=455)
        self.output.pack(anchor="w", pady=(0, 8))
        self.show = button(library, "Show text", self.run, True)
        self.show.pack(side="left")
        if place:
            self.draw = button(library, "Use as caption", self.caption)
            self.draw.pack(side="right")
        label(win, "Plain text only. Avoid private information. Shortcuts stay in your data folder.",
              9, MUTED).pack(anchor="w")
        self.text.trace_add("write", lambda *_: self.clear())
        self.reload()
        if request:
            self.review()
        if parent.winfo_viewable():
            win.grab_set()
        field.focus_set()

    def clear(self, message="Review a new message or select a saved shortcut."):
        self.pending = self.shown = None
        self.status.configure(text=message)
        self.output.configure(text="")
        self.save.configure(state="disabled")
        self.show.configure(state="disabled")
        if self.place:
            self.draw.configure(state="disabled")

    def reload(self):
        self.clear()
        self.rows.delete(0, "end")
        self.snapshot = None
        try:
            self.snapshot = self.store.read()
        except (OSError, ValueError, ProbeError, RecursionError):
            self.clear("Cannot verify the shortcut library. Check your local data folder.")
            return
        for item in self.snapshot[1]:
            self.rows.insert("end", item.name)

    def review(self):
        if self.snapshot is None:
            return
        self.rows.selection_clear(0, "end")
        self.clear()
        try:
            item = parse(self.text.get())
        except ValueError:
            self.clear("Use a quoted name up to 40 characters and a non-sensitive message up to 60.")
            return
        if any(item.name.casefold() == other.name.casefold() for other in self.snapshot[1]):
            self.clear("That name is already saved. Choose another name.")
            return
        self.pending = item
        self.status.configure(text=f"{item.name}   ·   Show text\n{item.text}")
        self.save.configure(state="normal")

    def confirm(self):
        if not self.pending:
            return
        try:
            self.store.save(self.pending, self.snapshot, approved=True)
        except (OSError, ValueError, ProbeError, RecursionError):
            self.clear("Save could not be verified. Reopen the library before retrying.")
            return
        self.text.set("")
        self.reload()
        if self.snapshot:
            self.rows.selection_set("end")
            self.rows.see("end")
            self.select()

    def select(self, _=None):
        self.clear()
        if self.rows.curselection():
            self.status.configure(text="Choose Show text to run the selected shortcut.")
            self.show.configure(state="normal")

    def run(self):
        selected = self.rows.curselection()
        if not selected:
            return
        try:
            if self.snapshot != self.store.read():
                raise ValueError("Changed library")
        except (OSError, ValueError, ProbeError, RecursionError):
            self.clear("Library changed. Reopen it to review the latest shortcuts.")
            return
        self.shown = self.snapshot[1][selected[0]].text
        self.output.configure(text=self.shown)
        if self.place:
            self.draw.configure(state="normal")

    def caption(self):
        if self.shown and self.place:
            self.win.destroy()
            self.place(self.shown)
