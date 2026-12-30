"""Review a chart or table conversion. No model, network or app launch."""
import os
from pathlib import Path
import time
import tkinter as tk
from tkinter import filedialog

from .charts import Charts
from .interruption import ApprovalStop, DispatchGuard, input_boundary
from .ollama import ProbeError
from .panel import FONT
from . import theme


class ChartDialog:
    def __init__(self, panel, table=False, filename=None):
        from .tables import Tables
        self.table, self.filename = table, filename
        self.panel, self.store = panel, Tables() if table else Charts()
        self.prompt = ("Select " + (filename or "a trusted PDF")) if table else "Select a trusted presentation"
        self.busy = self.closing = False
        self.stop = ApprovalStop()
        self.timer = self.review = None
        self.win = w = tk.Toplevel(panel.root, bg=theme.BASE, padx=22, pady=18)
        theme.titlebar(w)
        w.title("Open Computer Use  /  " + ("Spreadsheet" if table else "PowerPoint"))
        w.transient(panel.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Escape>", self.cancel)
        self.accept = tk.BooleanVar(w)
        panel.label(w, "PDF table to Excel" if table else "Pie to horizontal bars", 17, theme.TEXT, True).pack(fill="x")
        hint = "One page of aligned text  ·  Local PDF up to 8 MiB" if table else (
            "One 2D pie chart with a legend  ·  Local PPTX up to 8 MiB")
        panel.label(w, hint, 10, theme.MUTED).pack(fill="x")
        card = tk.Frame(w, bg=theme.SURFACE, padx=14, pady=12)
        card.pack(fill="both", expand=True, pady=14)
        self.title = panel.label(card, self.prompt, 11, theme.TEXT, True, wraplength=510)
        self.title.pack(fill="x")
        body = tk.Frame(card, bg=theme.SURFACE)
        body.pack(fill="x", pady=8)
        self.preview = tk.Canvas(body, width=510, height=192, bg=theme.SURFACE, highlightthickness=0)
        scroll = tk.Scrollbar(body, command=self.preview.yview)
        self.preview.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.preview.pack(side="left", fill="x", expand=True)
        if table:
            across = tk.Scrollbar(card, orient="horizontal", command=self.preview.xview)
            self.preview.configure(xscrollcommand=across.set)
            across.pack(fill="x")
        self.note = panel.label(card, "The original stays in place. Close it before choosing a file.", 10, theme.MUTED,
                                wraplength=510, justify="left")
        self.note.pack(fill="x")
        self.consent = tk.Checkbutton(w, variable=self.accept, command=self.controls, anchor="w",
                                      text="I reviewed the data and approve creating this new copy.",
                                      bg=theme.BASE, fg=theme.TEXT, font=(FONT, 10), selectcolor=theme.BASE,
                                      activebackground=theme.BASE, activeforeground=theme.TEXT,
                                      **panel.indicators)
        self.consent.pack(fill="x")
        self.status = panel.label(w, "Choose a trusted file in a private folder. Processing stays on this device.",
                                  10, theme.ACCENT, wraplength=520, justify="left")
        self.status.pack(fill="x", pady=10)
        row = tk.Frame(w, bg=theme.BASE)
        row.pack(fill="x")

        def button(label, fn, bg, fg):
            return tk.Button(row, text=label, command=fn, font=(FONT, 10, "bold"), cursor="hand2",
                             bg=bg, fg=fg, padx=14, pady=9, relief="flat", bd=0,
                             activebackground=theme.HOVER, activeforeground=theme.TEXT,
                             disabledforeground=theme.ON_PRIMARY if bg == theme.PRIMARY else theme.DIM)
        self.pick = button("Choose PDF" if table else "Choose PPTX", self.choose, theme.SELECTED, theme.ACCENT)
        self.pick.pack(side="left")
        button("Close", self.close, theme.BASE, theme.MUTED).pack(side="left", padx=6)
        self.save = button("Create XLSX" if table else "Create copy", self.confirm, theme.PRIMARY, theme.ON_PRIMARY)
        self.save.pack(side="right")
        self.controls()
        w.grab_set()

    def controls(self):
        ready = not self.busy and self.review is not None
        self.consent.configure(state="normal" if ready else "disabled")
        self.pick.configure(state="disabled" if self.busy else "normal")
        self.save.configure(state="normal" if ready and self.accept.get() else "disabled")

    def clear(self):
        if self.timer:
            self.win.after_cancel(self.timer)
        self.timer = self.review = self.store.pending = None
        self.accept.set(False)
        self.preview.delete("all")
        self.title.configure(text=self.prompt)
        self.note.configure(text="Choose a trusted local file with a short, simple name.")
        self.controls()

    def choose(self):
        if self.busy:
            return
        self.clear()
        kind = ("PDF", "*.pdf") if self.table else ("PowerPoint", "*.pptx")
        path = filedialog.askopenfilename(parent=self.win, filetypes=[kind])
        if path and self.filename and os.path.normcase(Path(path).name) != os.path.normcase(self.filename):
            self.status.configure(text="Choose the file named in the request.")
            return
        if path:
            self.submit(lambda: self.store.preview(path), False)

    def load_goal(self, goal):
        from .explorer import conversion_source

        def prepare():
            with conversion_source(goal, self.stop) as path:
                return self.store.preview(path)

        self.title.configure(text="Finding the requested file in " + goal.location)
        self.note.configure(text="Preparing a local preview. No copy has been created.")
        self.submit(prepare, False)

    def render(self, review):
        self.review = review
        if self.table:
            self.render_table(review)
        else:
            self.render_chart(review)
        self.preview.yview_moveto(0)
        self.timer = self.win.after(max(1, int((review.expires-time.monotonic())*1000)), self.cancel)
        self.status.configure(text="Review expires in 60 seconds. Keep the pointer still after approval.")
        self.controls()

    def render_table(self, review):
        from tkinter.font import Font
        rows = review.rows
        self.title.configure(text=f"{review.path.name}   ·   {len(rows)} rows including headings   ·   {len(rows[0])} columns")
        self.note.configure(text=f"New workbook   {review.path.with_name(review.target)}\n"
                            "Compare every cell with the PDF. Hidden text may appear and images may be missing.")
        font = Font(self.win, family=FONT, size=10, weight="bold")
        widths = [max(120, max(map(font.measure, col))+32) for col in zip(*rows)]
        height = font.metrics("linespace")+14
        for i, row in enumerate(rows):
            x, y = 0, height*i
            self.preview.create_rectangle(0, y, sum(widths), y+height, outline="",
                                          fill=theme.SELECTED if not i else theme.FIELD if i%2 else theme.SURFACE)
            for width, value in zip(widths, row):
                self.preview.create_text(x+9, y+7, text=value, anchor="nw", fill=theme.TEXT if i else theme.ACCENT,
                                         font=(FONT, 10, "normal" if i else "bold"))
                x += width
        self.preview.configure(scrollregion=(0, 0, sum(widths), height*len(rows)))
        self.preview.xview_moveto(0)

    def render_chart(self, review):
        self.title.configure(text=f"{review.path.name}   ·   Slide {review.slide}   ·   Bar chart   ·   Legend hidden")
        self.note.configure(text=f"New copy   {review.path.with_name(review.target)}\n"
                            "Preview uses cached values. Pie labels and slice offsets will be removed.")
        values = [float(v) for _, v in review.rows]
        maximum = max(map(abs, values)) or 1
        y = 4
        for i, (label, value) in enumerate(review.rows):
            title = self.preview.create_text(2, y, text=label, anchor="nw", width=180, fill=theme.TEXT, font=(FONT, 10))
            amount = self.preview.create_text(502, y, text=value, anchor="ne", width=100, fill=theme.TEXT, font=(FONT, 10, "bold"))
            self.preview.create_rectangle(190, y+3, 190+values[i]/maximum*200, y+16, fill=theme.PRIMARY, outline="")
            y = max(self.preview.bbox(title)[3], self.preview.bbox(amount)[3], y+19) + 12
        self.preview.configure(scrollregion=(0, 0, 510, y))

    def confirm(self):
        r = self.review
        if self.busy or not r or not self.accept.get():
            return
        self.win.after_cancel(self.timer)
        self.timer = self.review = None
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
            self.clear()
            self.status.configure(text="Cannot verify focus and input. Review again on a supported desktop.")
            return

        def create():
            with guard:
                return self.store.confirm(r, guard)
        self.submit(create, True)

    def submit(self, job, saving):
        self.busy = True
        self.stop.clear()
        self.controls()
        self.status.configure(text="Creating a verified copy…" if saving else "Reading data…")
        future = self.panel.executor.submit(job)

        def poll():
            if not future.done():
                self.win.after(15, poll)
                return
            self.busy = False
            error = future.exception()
            if saving or error or self.stop.is_set():
                self.clear()
            if self.closing:
                self.close()
            elif error or self.stop.is_set() and not saving:
                reason = str(error) if isinstance(error, ProbeError) else ""
                message = "Use a private folder and a simple filename. Check permissions."
                if saving and self.store.created:
                    message = "The copy could not be verified. Inspect the folder. The original is unchanged."
                elif self.stop.is_set() or reason in ("document_stale", "tabs_cancelled", "cancelled", "changed"):
                    message = "Stopped or changed. Choose the file again for a fresh review."
                elif reason == "ambiguous":
                    message = "Several files match. Choose the exact file to preview."
                elif reason in ("missing", "too_many"):
                    message = "No single file found within the search limit. Choose the file manually."
                elif reason == "chart_source":
                    message = "Use a trusted local file with a simple name. Windows download warnings are preserved."
                elif reason == "document_exists":
                    message = "The copy already exists. No file was replaced."
                elif reason == "table_format":
                    message = "Could not read one aligned text table with headings. Scans are unsupported."
                elif reason == "chart_format":
                    message = "Unsupported deck. Use one 2D pie with a legend and no linked or active content."
                self.status.configure(text=message)
            elif saving:
                self.title.configure(text="Copy verified")
                self.note.configure(text=str(future.result()))
                self.status.configure(text="The original file is unchanged.")
            else:
                self.render(future.result())
        self.win.after(15, poll)

    def cancel(self, event=None):
        if self.busy:
            self.stop.set()
        else:
            self.clear()
            self.status.configure(text="Review discarded. Choose a file to start again.")

    def close(self):
        if self.busy:
            self.closing = True
            self.cancel()
            return
        self.clear()
        self.win.destroy()
        # Drop the Tcl variable on the UI thread, even if a worker later
        # collects a completed poll callback that still references this dialog.
        self.accept = None
        self.panel.charts = None
        self.panel.busy = False
        if self.panel.closing:
            self.panel.root.after_idle(self.panel.close)
        else:
            self.panel.reset()
            self.panel.controls()
