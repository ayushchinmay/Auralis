"""Local reminder review. No content goes to logs, models or the OS notification service."""
from dataclasses import replace
from datetime import datetime
import tkinter as tk

from .ollama import ProbeError
from .preferences import ACCENT, BORDER, FONT, INK, MUTED, PAPER, RED, WHITE, card, label
from .reminders import parse


def due_text(when):
    return when.strftime("%a, %d %b %Y  ·  %H:%M")


class ReminderDialog:
    def __init__(self, parent, store, refresh, request=""):
        self.store, self.refresh = store, refresh
        self.pending = None
        self.win = win = tk.Toplevel(parent, bg=PAPER)
        win.title("Reminders | Open Computer Use")
        win.transient(parent)
        win.bind("<Escape>", lambda _: win.destroy())
        win.resizable(False, False)
        body = tk.Frame(win, bg=PAPER, padx=22, pady=18)
        body.pack(fill="both")
        header = tk.Frame(body, bg=PAPER)
        header.pack(fill="x", pady=(0, 12))
        label(header, "Reminders", 18, INK, True).pack(side="left")
        self.button(header, "Close", win.destroy).pack(side="right")
        composer = card(body)
        label(composer, "Try “Remind me to review the mix tomorrow at 9 AM”", 10, MUTED).pack(anchor="w")
        row = tk.Frame(composer, bg=WHITE)
        row.pack(fill="x", pady=(10, 8))
        self.text = tk.StringVar(win, request)
        field = tk.Entry(row, textvariable=self.text, font=(FONT, 11), width=44, bd=0, bg=PAPER, fg=INK)
        field.pack(side="left", ipady=8, fill="x", expand=True, padx=(0, 10))
        self.button(row, "Review", self.review).pack(side="right")
        field.bind("<Return>", lambda _: self.review())
        self.status = label(composer, "", 10, INK, wraplength=470)
        self.status.pack(anchor="w", pady=(2, 6))
        self.save = self.button(composer, "Save reminder", self.confirm, True)
        self.save.pack(anchor="e")
        self.text.trace_add("write", lambda *_: self.invalidate())
        listing = card(body)
        label(listing, "On this computer", 12, INK, True).pack(anchor="w")
        self.rows = tk.Listbox(listing, width=60, height=6, relief="flat", highlightthickness=1,
                               highlightbackground=BORDER, font=(FONT, 10), exportselection=False,
                               selectbackground="#d4eee6", selectforeground=INK, fg=INK)
        self.rows.pack(fill="x", pady=8)
        self.rows.bind("<<ListboxSelect>>", self.select)
        self.action = self.button(listing, "Review completion", self.change)
        self.action.pack(anchor="e")
        label(body, "The panel shows a due count while open. No background service or calendar sync.\n"
              "History stays in the local data folder as plain text. Avoid private details.", 9, MUTED).pack(anchor="w")
        self.reload()
        if request:
            self.review()
        if parent.winfo_viewable():
            win.grab_set()
        field.focus_set()

    @staticmethod
    def button(parent, text, command, primary=False):
        return tk.Button(parent, text=text, command=command, font=(FONT, 10, "bold"), padx=12, pady=6,
                         relief="flat", bd=0, bg=ACCENT if primary else WHITE, fg=WHITE if primary else ACCENT)

    def invalidate(self, message="Review the title and local time before saving.", error=False):
        self.pending = None
        self.save.configure(state="disabled", text="Save reminder")
        self.status.configure(text=message, fg=RED if error else MUTED)

    def reload(self):
        self.rows.delete(0, "end")
        self.action.configure(state="disabled")
        self.snapshot = None
        try:
            self.snapshot = self.store.read()
        except (OSError, ValueError, ProbeError, RecursionError):
            self.invalidate("Cannot verify local history. Saving disabled.", True)
            return
        self.refresh(self.snapshot[1])
        for item in self.snapshot[1]:
            tag = "Done" if item.done else "Due" if item.due <= datetime.now() else "Open"
            self.rows.insert("end", f"{tag}    {due_text(item.due)}    {item.title}")
        self.invalidate()

    def select(self, _):
        self.invalidate()
        indices = self.rows.curselection()
        if indices:
            item = self.snapshot[1][indices[0]]
            self.action.configure(state="normal", text="Review reopening" if item.done else "Review completion")
            self.status.configure(text=item.title + "\n" + due_text(item.due))
        else:
            self.action.configure(state="disabled")

    def offer(self, item, action):
        self.pending = item, action
        self.status.configure(text=item.title + "\n" + due_text(item.due) + "  ·  Local time", fg=INK)
        self.save.configure(text=action, state="normal")

    def review(self):
        if self.snapshot is None:
            return
        try:
            item = parse(self.text.get(), datetime.now())
        except (ValueError, OverflowError):
            self.invalidate("Include one title, today, tomorrow or YYYY-MM-DD, and a future time with AM or PM.", True)
            return
        if any(i.due == item.due and i.title.casefold() == item.title.casefold() for i in self.snapshot[1]):
            self.invalidate("Already saved. Select it below to update its status.", True)
            return
        self.offer(item, "Save reminder")

    def change(self):
        indices = self.rows.curselection()
        if indices:
            item = self.snapshot[1][indices[0]]
            self.offer(replace(item, done=not item.done), "Reopen" if item.done else "Mark done")

    def confirm(self):
        if not self.pending:
            return
        item, action = self.pending
        self.invalidate()
        now = datetime.now()
        try:
            if action == "Save reminder" and parse(self.text.get(), now) != item:
                raise ValueError("Date changed")
            self.store.save(item, self.snapshot, approved=True, now=now)
        except (OSError, ValueError, ProbeError, RecursionError, OverflowError):
            self.reload()
            self.invalidate("Save unverified. Check the list and review again.", True)
            return
        self.text.set("")
        self.reload()
        if self.snapshot is not None and item in self.snapshot[1]:
            self.status.configure(text="Saved locally.   " + due_text(item.due), fg=ACCENT)
