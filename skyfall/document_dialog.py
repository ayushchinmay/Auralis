"""Editable review in memory. Create one new DOCX or static HTML file."""

import os
from pathlib import Path
import sys
from threading import Event
import time
import tkinter as tk
from tkinter import filedialog, messagebox

from . import pages
from .documents import Documents, WRITER, draft, draft_page, quick_draft
from .interruption import DispatchGuard, input_boundary
from .ollama import ProbeError
from .panel import BG, ERRORS, FONT, GRAY, GREEN, INK, MINT


MESSAGES = {
    "document_text": "Use plain text without secrets. Up to 480 characters for a request and 4,000 for the document.",
    "document_name": "Use a simple name of up to 48 letters, numbers, spaces, hyphens or underscores.",
    "document_exists": "That name is already in use. Choose another. Nothing was replaced.",
    "document_stale": "Review expired or changed. Check the document and destination again.",
    "document_writer": "Could not start the installed copy of LibreOffice Writer.",
    "document_unverified": "Could not verify the new file. Inspect the folder before trying again.",
    "page_outline": "Use one heading up to 96 characters, then 1–8 distinct lines up to 320 characters each. No blank lines.",
    "page_browser": "The requested browser is unavailable. You can save without opening it.",
    "invalid_decision": "The model did not produce a usable draft. Try a shorter request.",
    "tabs_cancelled": "Stopped. No further actions will run.",
    "control_cancelled": "Draft cancelled.",
}


class DocumentDialog:
    def __init__(self, panel):
        self.panel = panel
        self.store = Documents()
        self.saved = ""
        self.stop = Event()
        self.win = w = tk.Toplevel(panel.root, bg=BG, padx=20, pady=16)
        w.title("Open Computer Use  /  Write")
        w.transient(panel.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Escape>", lambda _: self.cancel())
        self.review = self.folder = self.timer = None
        self.busy = self.closing = False
        self.task = tk.StringVar(w)
        self.name = tk.StringVar(w, value="Draft")
        self.writer = tk.BooleanVar(w)
        self.page = tk.BooleanVar(w)
        self.browser = tk.BooleanVar(w)
        self.accept = tk.BooleanVar(w)

        def row():
            container = tk.Frame(w, bg=BG)
            container.pack(fill="x", pady=(6, 0))
            return container

        def button(frame, text, fn, primary=False):
            return tk.Button(frame, text=text, command=fn, relief="flat", bd=0, font=(FONT, 10, "bold"),
                             bg=INK if primary else MINT, fg="white" if primary else GREEN,
                             cursor="hand2", padx=12, pady=7)

        title = row()
        panel.label(title, "New document", 16, INK, True).pack(side="left")
        self.prepare_button = button(title, "Prepare AI", panel.toggle_preparation)
        self.prepare_button.pack(side="right")
        self.page_box = tk.Checkbutton(title, text="HTML page", variable=self.page, command=self.format_changed,
                                       bg=BG, fg=GREEN, font=(FONT, 10, "bold"))
        self.page_box.pack(side="right", padx=10)
        self.ai_note = panel.label(w, "", 10, GRAY, wraplength=550, justify="left")
        self.ai_note.pack(fill="x")
        line = row()
        self.entry = tk.Entry(line, textvariable=self.task, font=(FONT, 11), relief="flat",
                              width=40, exportselection=False)
        self.entry.pack(side="left", fill="x", expand=True, ipady=8)
        self.generate = button(line, "Draft with local AI", self.compose)
        self.generate.pack(side="right", padx=(8, 0))
        self.quick = button(line, "Quick draft", self.template)
        self.body = tk.Text(w, height=10, width=56, wrap="word", relief="flat", padx=14, pady=12, spacing1=3,
                            font=(FONT, 11), fg=INK, undo=True, exportselection=False)
        self.body.pack(fill="both", expand=True, pady=(10, 2))
        self.body.bind("<<Modified>>", self.edited)
        line = row()
        self.pick = button(line, "Choose folder", self.choose)
        self.pick.pack(side="left")
        self.extension = panel.label(line, ".docx", 11, GREEN, True)
        self.extension.pack(side="right")
        self.filename = tk.Entry(line, textvariable=self.name, font=(FONT, 11), relief="flat",
                                 width=24, exportselection=False)
        self.filename.pack(side="right", fill="x", expand=True, ipady=7, padx=(12, 3))
        self.destination = panel.label(w, "", 10, GRAY, wraplength=545, justify="left")
        self.destination.pack(fill="x", pady=(5, 0))
        self.launch = tk.Checkbutton(w, text="Open the verified file in LibreOffice Writer", variable=self.writer,
                                     command=self.invalidate, bg=BG, fg=GREEN, font=(FONT, 10, "bold"))
        self.reader = tk.Checkbutton(w, text="Request a private window in " + ("Edge" if os.name == "nt" else "Firefox"),
                                     variable=self.browser, command=self.invalidate, bg=BG,
                                     fg=GREEN, font=(FONT, 10, "bold"))
        self.accept_box = tk.Checkbutton(w, text="I reviewed the text and destination", variable=self.accept,
                                         command=self.controls, bg=BG, fg=GREEN, font=(FONT, 10, "bold"))
        self.accept_box.pack(anchor="w", pady=(5, 0))
        self.status = panel.label(w, "", 10, INK, wraplength=545, justify="left")
        self.status.pack(fill="x", pady=(3, 0))
        line = row()
        self.dismiss = button(line, "Close", self.close)
        self.dismiss.pack(side="left")
        self.save = button(line, "Create DOCX", self.confirm, True)
        self.save.pack(side="right")
        self.inspect = button(line, "Review", self.preview)
        self.inspect.pack(side="right", padx=8)
        for var in (self.name, self.task):
            var.trace_add("write", self.invalidate)
        self.format_changed()
        w.grab_set()
        self.entry.focus_set()

    def format_changed(self):
        self.writer.set(False)
        self.browser.set(False)
        self.quick.pack_forget()
        self.reader.pack_forget()
        self.launch.pack_forget()
        if self.page.get():
            self.explanation = "First line is the heading. Add one bullet per line, up to eight. Only the request goes to local AI."
            if pages.browser():
                self.reader.pack(before=self.accept_box, anchor="w")
            self.extension.configure(text=".html")
            self.save.configure(text="Create HTML")
        else:
            self.quick.pack(side="right", padx=(8, 0))
            self.explanation = ("Quick draft uses offline templates for invites, reminders and thanks. "
                                "Try “Invite Mia to lunch on Friday.” Local AI sees only your request.")
            if sys.platform == "linux" and os.access(WRITER, os.X_OK):
                self.launch.pack(before=self.accept_box, anchor="w")
            self.extension.configure(text=".docx")
            self.save.configure(text="Create DOCX")
        self.ai_note.configure(text=self.explanation)
        self.invalidate()

    def target(self):
        return self.name.get() + (".html" if self.page.get() else ".docx")

    def text(self):
        return self.body.get("1.0", "end-1c")

    def controls(self):
        for widget in (self.pick, self.entry, self.filename, self.body, self.launch, self.page_box, self.reader):
            widget.configure(state="disabled" if self.busy else "normal")
        blocked = self.busy or self.text() or not self.task.get().strip()
        self.generate.configure(state="disabled" if blocked else "normal")
        self.quick.configure(state="disabled" if blocked or self.page.get() else "normal")
        self.inspect.configure(state="normal" if self.folder and self.text().strip() and not self.busy else "disabled")
        ready = self.review and not self.busy
        self.accept_box.configure(state="normal" if ready else "disabled")
        self.save.configure(state="normal" if ready and self.accept.get() else "disabled")
        self.dismiss.configure(text="Stop" if self.busy else "Close", command=self.cancel if self.busy else self.close)
        if self.panel.documents is self:
            self.panel.model_controls()

    def edited(self, _):
        if self.body.edit_modified():
            self.body.edit_modified(False)
            self.invalidate()

    def invalidate(self, *_):
        if self.busy:
            return
        self.store.discard()
        self.review = None
        self.accept.set(False)
        if self.timer:
            self.win.after_cancel(self.timer)
            self.timer = None
        self.destination.configure(text=str(self.folder) if self.folder else "Choose a private, local folder.")
        self.status.configure(text="Review before saving. No files will be replaced. Keep secrets out of the draft.")
        self.controls()

    def choose(self):
        folder = filedialog.askdirectory(parent=self.win, mustexist=True)
        if folder:
            self.folder = Path(folder)
            self.invalidate()

    def template(self):
        if self.busy or self.text() or self.page.get():
            return
        self.invalidate()
        try:
            text = quick_draft(self.task.get())
        except ProbeError:
            self.status.configure(text=MESSAGES["document_text"])
            return
        if not text:
            self.status.configure(text="Try “Invite Mia to lunch”, “Remind Leo about rehearsal” "
                                       "or “Thank Jo for helping”. Use local AI for other requests.")
            return
        self.body.insert("1.0", text)
        self.body.edit_modified(False)
        self.invalidate()
        self.status.configure(text="Template draft. Check the name and details before review. Nothing was sent.")

    def compose(self):
        if self.busy or self.text():
            return
        self.invalidate()
        task = self.task.get()
        generate = draft_page if self.page.get() else draft
        self.submit(lambda: generate(self.panel.session, task, self.stop), "draft")

    def preview(self):
        if self.busy or self.folder is None:
            return
        self.invalidate()
        args = self.folder, self.target(), self.text()
        options = dict(writer=self.writer.get(), page=self.page.get(), browser=self.browser.get())
        self.submit(lambda: self.store.preview(*args, **options), "review")

    def confirm(self):
        r = self.review
        if self.busy or not r or not self.accept.get():
            return
        if (r.folder, r.name, r.text, r.writer, r.page, bool(r.browser)) != (
                self.folder, self.target(), self.text(), self.writer.get(), self.page.get(), self.browser.get()):
            self.invalidate()
            return
        try:
            if os.name == "nt":
                boundary = input_boundary()
                if boundary[1] != int(self.win.wm_frame(), 0):
                    raise ProbeError("tabs_input_unavailable")
                guard = DispatchGuard(boundary, self.stop)
            else:
                from .linux_input import X11Boundary, X11Guard
                guard = X11Guard(X11Boundary(panel=self.win.winfo_id()), self.stop)
        except (ProbeError, tk.TclError, ValueError):
            self.invalidate()
            self.status.configure(text=ERRORS["tabs_input_unavailable"])
            return

        def save():
            with guard:
                return self.store.confirm(r, guard)
        self.win.after_cancel(self.timer)
        self.timer = self.review = None
        self.submit(save, "save")

    def expire(self):
        self.invalidate()
        self.status.configure(text=MESSAGES["document_stale"])

    def submit(self, fn, stage):
        self.busy = True
        self.stop.clear()
        self.controls()
        self.status.configure(text={"draft": "Drafting locally…", "review": "Checking the destination…",
                                    "save": "Creating and verifying the file…"}[stage])
        future = self.panel.executor.submit(fn)

        def poll():
            if not future.done():
                self.win.after(20, poll)
                return
            self.busy = False
            self.controls()
            error = future.exception()
            status = (str(error) if isinstance(error, ProbeError) else "failed" if error else
                      "verified" if stage == "save" else "interrupted" if self.stop.is_set() else "preview")
            self.panel.session.run.emit({"event": "document", "status": status})
            if stage == "save" and self.store.verified:
                self.saved = self.text()
            if self.closing:
                self.close()
            elif error or (self.stop.is_set() and stage != "save"):
                self.invalidate()
                reason = "tabs_cancelled" if self.stop.is_set() else status
                msg = MESSAGES.get(reason, ERRORS.get(reason, "Check the private folder and permissions."))
                if stage == "save" and self.store.created:
                    msg = ("File verified. Check whether the requested app opened." if self.store.verified
                           else MESSAGES["document_unverified"])
                self.status.configure(text=msg)
            elif stage == "draft":
                if self.page.get() and self.name.get() == "Draft":
                    suggestion = pages.suggest_name(self.task.get())
                    if suggestion:
                        self.name.set(suggestion)
                self.body.insert("1.0", future.result())
                self.body.edit_modified(False)
                self.invalidate()
                self.status.configure(text="AI can get facts wrong. Check every line and the filename before saving."
                                      if self.page.get() else "Check names, dates and details. Edit the draft before review.")
            elif stage == "review":
                self.review = r = future.result()
                self.destination.configure(text=str(r.folder / r.name))
                self.status.configure(text="Review expires in 60 seconds. Keep the mouse still after approval.")
                self.timer = self.win.after(max(1, int((r.expires-time.monotonic())*1000)), self.expire)
                self.controls()
            else:
                self.invalidate()
                self.destination.configure(text=str(future.result()))
                if self.page.get():
                    self.status.configure(text="Verified the new HTML file." +
                                          (" Requested a browser window." if self.browser.get() else ""))
                else:
                    self.status.configure(text="Verified the new DOCX." + (" Requested Writer." if self.writer.get() else ""))
        self.win.after(20, poll)

    def cancel(self):
        self.panel.cancel_preparation()
        if self.busy:
            self.stop.set()
            self.status.configure(text="Stopping…")
        else:
            self.invalidate()
            self.status.configure(text="Review discarded. Your text is still here.")

    def close(self):
        if self.busy:
            self.closing = True
            self.cancel()
            return
        if self.text() and self.text() != self.saved and not messagebox.askyesno(
                "Discard this draft?", "This text has unsaved changes. Discard them and close?",
                parent=self.win, default="no"):
            self.closing = False
            if self.panel.closing:
                self.panel.closing = False
                self.panel.stop.clear()
                self.panel.check_idle()
            return
        self.invalidate()
        self.panel.cancel_preparation()
        self.win.destroy()
        self.panel.documents = None
        self.panel.busy = False
        if self.panel.closing:
            self.panel.close()
        else:
            self.panel.reset()
