"""One explicit folder grant. The dialog never accepts file paths from the model."""

import os
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event
import time
import tkinter as tk
from tkinter import filedialog

from .interruption import DispatchGuard, input_boundary
from .ollama import ProbeError
from .panel import BG, ERRORS, FONT, GRAY, GREEN, INK, MINT
from .photos import PhotoSession, check_count


MESSAGES = {
    "photo_request": "Include a count, matching range and keep extensions. Use a letter prefix ending in - or _.",
    "photo_count": "The requested count must match every photo in this folder.",
    "photo_changed": "Check the files, permissions and recovery record. Use ordinary local photos only.",
    "photo_stale": "Review expired. Check the folder and preview again.",
    "photo_restored": "All original names are already in place.",
    "photo_declined": "Local AI could not confirm the count. Review the wording.",
    "tabs_cancelled": "Stopped by input or focus change. Check the folder before continuing.",
    "tabs_preview_only": "To apply on Linux, use a supported local X11 desktop.",
}


class PhotoDialog:
    def __init__(self, panel):
        self.panel = panel
        self.session = PhotoSession(panel.session.config["safety"])
        self.stop = Event()
        self.progress = SimpleQueue()
        self.busy = self.closing = False
        self.review = self.folder = self.timer = None
        self.win = w = tk.Toplevel(panel.root, bg=BG, padx=20, pady=16)
        w.title("Open Computer Use  /  Photos")
        w.transient(panel.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Escape>", lambda _: self.cancel())
        self.ai = tk.BooleanVar(master=w)
        self.accept = tk.BooleanVar(master=w)
        self.text = tk.StringVar(master=w, value="Rename 3 photos to lake-01 through lake-03, keep extensions")

        def button(row, name, action, dark=False):
            return tk.Button(row, text=name, command=action, font=(FONT, 10, "bold"), relief="flat",
                             cursor="hand2", bg=INK if dark else MINT, fg="white" if dark else GREEN,
                             activebackground=MINT, padx=12, pady=8, bd=0)

        top = tk.Frame(w, bg=BG)
        top.pack(fill="x")
        panel.label(top, "Rename photos", 16, INK, True).pack(side="left")
        self.pick = button(top, "Choose folder", self.choose)
        self.pick.pack(side="right")
        self.path = panel.label(w, "Select a private local folder. Leave its contents unchanged during review.",
                                10, GRAY, justify="left", wraplength=550)
        self.path.pack(fill="x", pady=(10, 3))
        panel.label(w, f"Only JPG, JPEG, PNG, WebP or HEIC   ·   Up to {self.session.limit} photos   ·   32 MiB each",
                    9, GRAY).pack(fill="x")
        self.entry = tk.Entry(w, textvariable=self.text, font=(FONT, 11), width=60, fg=INK,
                              relief="flat", highlightthickness=1, highlightbackground="#d6dfe6")
        self.entry.pack(fill="x", ipady=8, pady=(12, 6))
        self.text.trace_add("write", lambda *_: self.clear() if not self.busy else None)
        self.entry.bind("<Return>", lambda _: self.preview())
        controls = tk.Frame(w, bg=BG)
        controls.pack(fill="x")
        self.use_ai = tk.Checkbutton(controls, text="Check count with local AI", variable=self.ai,
                                     command=self.clear, bg=BG, fg=GREEN, font=(FONT, 10, "bold"))
        self.use_ai.pack(side="left")
        self.preview_button = button(controls, "Preview", self.preview, True)
        self.preview_button.pack(side="right")
        self.restore = button(controls, "Review undo", self.recover)
        self.restore.pack(side="right", padx=8)
        card = tk.Frame(w, bg="white", padx=12, pady=10)
        card.pack(fill="both", expand=True, pady=(12, 8))
        self.title = panel.label(card, "Review names", 11, INK, True)
        self.title.pack(fill="x")
        row = tk.Frame(card, bg="white")
        row.pack(fill="both", expand=True, pady=6)
        scroll = tk.Scrollbar(row)
        scroll.pack(side="right", fill="y")
        self.listing = tk.Text(row, width=64, height=8, wrap="char", font=(FONT, 10), bg="white",
                               fg=INK, bd=0, state="disabled", yscrollcommand=scroll.set, takefocus=False)
        self.listing.tag_configure("new", foreground=GREEN, font=(FONT, 10, "bold"))
        self.listing.pack(side="left", fill="both", expand=True)
        scroll.configure(command=self.listing.yview)
        self.record = panel.label(card, "", 9, GRAY, wraplength=540, justify="left")
        self.record.pack(fill="x")
        self.status = panel.label(w, "", 10, INK, wraplength=560, justify="left")
        self.status.pack(fill="x", pady=(0, 6))
        self.consent = tk.Checkbutton(w, text="I reviewed the names and the recovery file location.",
                                      variable=self.accept, command=self.controls, bg=BG, fg=INK,
                                      font=(FONT, 10), anchor="w")
        self.consent.pack(fill="x")
        bottom = tk.Frame(w, bg=BG)
        bottom.pack(fill="x", pady=(6, 0))
        self.back = button(bottom, "Close", self.close)
        self.back.pack(side="left")
        self.apply = button(bottom, "Apply rename", self.confirm, True)
        self.apply.pack(side="right")
        self.clear()
        w.grab_set()
        self.entry.focus_set()

    def controls(self):
        for item in (self.pick, self.entry, self.use_ai, self.preview_button, self.restore):
            item.configure(state="disabled" if self.busy else "normal")
        enabled = not self.busy and self.review is not None
        self.consent.configure(state="normal" if enabled else "disabled")
        self.apply.configure(state="normal" if enabled and self.accept.get() else "disabled")
        self.back.configure(text="Stop" if self.busy else "Close", command=self.cancel if self.busy else self.close)

    def clear(self, message="Preview reads photo contents locally to verify identity. Nothing is changed."):
        if self.timer is not None:
            self.win.after_cancel(self.timer)
            self.timer = None
        self.review = self.session.pending = None
        self.accept.set(False)
        self.listing.configure(state="normal")
        self.listing.delete("1.0", "end")
        self.listing.configure(state="disabled")
        self.record.configure(text="")
        self.status.configure(text=message)
        self.title.configure(text="Review names")
        self.apply.configure(text="Apply rename")
        self.controls()

    def choose(self):
        if self.busy:
            return
        self.clear()
        chosen = filedialog.askdirectory(parent=self.win, mustexist=True, title="Select one private photo folder")
        if chosen:
            self.folder = Path(chosen)
            self.path.configure(text=str(self.folder))

    def recover(self):
        if self.busy:
            return
        self.clear()
        if not self.folder:
            self.status.configure(text="Choose the original photo folder first.")
            return
        receipt = filedialog.askopenfilename(parent=self.win, initialdir=self.folder.parent,
                                             title="Choose the trusted recovery file beside this folder",
                                             filetypes=[("Open Computer Use recovery", ("Open-Computer-Use-undo-*.json", "SkyFall-undo-*.json"))])
        if receipt:
            self.preview(Path(receipt))

    def preview(self, receipt=None):
        if self.busy:
            return
        self.clear()
        if not self.folder:
            self.status.configure(text="Choose a folder before previewing names.")
            return
        task = self.text.get() if receipt is None else None
        use_ai = self.ai.get() and receipt is None
        def run():
            app = self.panel.session
            try:
                def check(num):
                    return app.model_call(lambda: app._infer(lambda router: check_count(router, num)), self.stop)
                return self.session.preview(self.folder, task, receipt=receipt, check=check if use_ai else None,
                                            guard=DispatchGuard(None, self.stop))
            finally:
                if not app.models.busy:  # A cancelled worker owns its own cleanup.
                    app.release_model()
        self.submit(run, None)

    def show(self, review):
        self.review = review
        self.title.configure(text="Restore original names" if review.undo else "Current name   →   New name")
        self.listing.configure(state="normal")
        for i, move in enumerate(review.moves):
            self.listing.insert("end", ("\n" if i else "") + move.source + "    →    ")
            self.listing.insert("end", move.dest, "new")
        self.listing.configure(state="disabled")
        self.apply.configure(text=f"{'Restore' if review.undo else 'Rename'} {len(review.moves)} photos")
        verb = "Use" if review.undo else "Create"
        self.record.configure(text=f"{verb} this private recovery file with names and hashes\n"
                                   f"{review.folder.parent / review.receipt}")
        self.status.configure(text="Valid for 60 seconds. Keep the mouse still after approval. Any input stops the batch.")
        self.timer = self.win.after(max(1, int((review.expires-time.monotonic())*1000)),
                                    lambda: self.clear(MESSAGES["photo_stale"]))
        self.controls()

    def confirm(self):
        review = self.review
        if self.busy or not review or not self.accept.get():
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
        except (ProbeError, tk.TclError, ValueError) as err:
            self.clear(MESSAGES.get(str(err), ERRORS["tabs_input_unavailable"]))
            return
        def apply():
            with guard:
                return self.session.confirm(review, guard, progress=lambda i, n: self.progress.put((i, n)))
        self.win.after_cancel(self.timer)
        self.timer = self.review = None
        self.submit(apply, review)

    def submit(self, fn, review):
        self.busy = True
        self.stop.clear()
        self.controls()
        self.status.configure(text="Checking files…" if review else "Preparing a private preview…")
        future = self.panel.executor.submit(fn)
        def poll():
            try:
                while True:
                    done, count = self.progress.get_nowait()
                    self.status.configure(text=f"Verified {done} of {count} names. Esc stops the remaining moves.")
            except Empty:
                pass
            if not future.done():
                self.win.after(20, poll)
                return
            self.busy = False
            self.controls()
            error = future.exception()
            status = ("interrupted" if self.stop.is_set() else str(error) if isinstance(error, ProbeError)
                      else "failed" if error else "verified" if review else "preview")
            self.panel.session.run.emit({"event": "photos", "status": status})
            if self.closing:
                self.close()
            elif error or self.stop.is_set():
                reason = "tabs_cancelled" if self.stop.is_set() else status
                message = MESSAGES.get(reason, ERRORS.get(reason, MESSAGES["photo_changed"]))
                if review:
                    message += " If any names changed, select Review undo with the saved recovery file."
                self.clear(message)
            elif review:
                self.clear(f"Verified {future.result()} names. Recovery record kept beside the folder.")
                self.record.configure(text=review.receipt)
            else:
                self.show(future.result())
        self.win.after(20, poll)

    def cancel(self):
        if self.busy:
            self.stop.set()
            self.status.configure(text="Stopping…")
        else:
            self.clear("Review discarded.")

    def close(self):
        if self.busy:
            self.closing = True
            self.cancel()
            return
        self.clear()
        self.win.destroy()
        self.panel.photos = None
        self.panel.busy = False
        if self.panel.closing:
            self.panel.close()
        else:
            self.panel.reset()
