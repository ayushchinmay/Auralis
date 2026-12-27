"""Local settings. Never mutate a live session or replace the distributed defaults."""
from copy import deepcopy
import json
from math import cos, sin, tau
import os
from time import monotonic
import tkinter as tk
from tkinter import ttk
from uuid import uuid4

from .config import MOTION, ROLES, guide_seconds, load_config, local_tag, validate_config
from .maintenance import put, safe


def installed_tags(settings):
    from .ollama import Ollama
    rows = Ollama(dict(settings, timeout_s=2)).models("tags")
    return sorted(tag for tag, row in rows.items() if local_tag(tag) and
                  not row.get("remote_host") and not row.get("remote_model"))


def prefer_tag(value, tag):
    if not local_tag(tag):
        raise ValueError("Invalid local model")
    return ", ".join(dict.fromkeys([tag, *(s.strip() for s in value.split(",") if s.strip())]))


def snapshot(path):
    if os.path.lexists(path):
        if path.name != "config.local.yaml" or safe(path).stat().st_size > 65536:
            raise ValueError("Invalid local settings")
        return path.read_bytes()


def save(path, original, settings):
    if path.name != "config.local.yaml" or path.is_symlink() or snapshot(path) != original:
        raise ValueError("Settings changed on disk. Reopen Settings.")
    payload = (json.dumps(settings, indent=2, allow_nan=False) + "\n").encode()
    if len(payload) > 65536:
        raise ValueError("Settings too large")
    temp = path.with_name("new-" + uuid4().hex + ".local.yaml")
    put(temp, payload)
    try:
        load_config(temp)
        if snapshot(path) != original:
            raise ValueError("Settings changed on disk. Reopen Settings.")
        if original is not None:
            put(path.with_name("previous-" + uuid4().hex + ".local.yaml"), original)
        os.replace(temp, path)
    finally:
        if temp.exists() and safe(temp).read_bytes() == payload:
            temp.unlink()


FONT = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
NAV = "#142537"
ACCENT = "#087463"
MINT = "#86e5c6"
PAPER = "#f4f7fa"
INK = "#182e40"
MUTED = "#526679"
BORDER = "#d6e0e8"
WHITE = "#ffffff"
RED = "#ab3341"


def label(frame, text, size=10, color=INK, bold=False, **options):
    return tk.Label(frame, text=text, bg=frame["bg"], fg=color, anchor="w", justify="left",
                    font=(FONT, size, "bold" if bold else "normal"), padx=0, pady=0, **options)


def card(parent):
    outer = tk.Frame(parent, bg=WHITE, highlightbackground=BORDER, highlightthickness=1,
                     padx=18, pady=15)
    outer.pack(fill="x", pady=(0, 12))
    return outer


def switch_image(win, on):
    # Render at the current desktop scale without relying on platform icon fonts.
    scale = win.winfo_fpixels("1i") / 96
    radius = max(9, round(11 * scale))
    image = tk.PhotoImage(master=win, width=4*radius, height=2*radius)
    for y in range(2*radius):
        for x in range(4*radius):
            cx = max(radius, min(x+.5, 3*radius))
            dist = (x+.5-cx)**2 + (y+.5-radius)**2
            if dist > radius**2:
                continue
            knob = (x+.5-radius*(3 if on else 1))**2 + (y+.5-radius)**2
            image.put(WHITE if knob < (.74*radius)**2 else ACCENT if on else "#778999", (x, y))
    return image


class SettingsDialog:
    def __init__(self, parent, config, path):
        self.path, self.config = path, config
        self.original = None
        warning = ""
        try:
            if path is not None:
                self.original = snapshot(path)
                if self.original is not None:
                    self.config = load_config(path)
            else:
                warning = "Read only. Reopen without --config to save."
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            self.path = None
            warning = "Cannot safely edit this settings file."
        self.fields, self.entries, self.nav, self.pages = {}, {}, {}, {}
        win = self.win = tk.Toplevel(parent)
        win.withdraw()
        win.title("Open Computer Use settings")
        win.transient(parent)
        win.configure(bg=PAPER)
        win.bind("<Escape>", lambda _: win.destroy())
        win.bind("<Control-s>", lambda _: self.apply())
        self.images = [switch_image(win, mode) for mode in (False, True)]
        self.scale = scale = min(1.6, max(1, win.winfo_fpixels("1i") / 96))
        style = ttk.Style(win)
        style.layout("OCU.TEntry", [("Entry.padding", {"sticky": "nswe", "children": [
            ("Entry.textarea", {"sticky": "nswe"})]})])
        style.configure("OCU.TEntry", fieldbackground=WHITE, foreground=INK, padding=(8, 6))
        sidebar = tk.Frame(win, bg=NAV, padx=14, pady=22, width=int(198*scale))
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        brand = tk.Frame(sidebar, bg=NAV)
        brand.pack(fill="x", padx=9, pady=(0, 32))
        logo = tk.Canvas(brand, width=32, height=32, bg=NAV, highlightthickness=0)
        logo.pack(side="left", padx=(0, 9))
        logo.create_polygon(0, 4, 31, 4, 16, 31, fill="#33ad9b")
        logo.create_polygon(0, 4, 31, 4, 11, 21, fill=MINT)
        logo.create_polygon(11, 21, 31, 4, 15, 17, fill=NAV)
        label(brand, "Open\nComputer Use", 11, WHITE, True).pack(side="left")
        label(sidebar, "SETTINGS", 8, "#9bb3c6", True).pack(anchor="w", padx=12, pady=(0, 10))
        label(sidebar, "Version 0.85.0", 9, "#a8bdcc").pack(side="bottom", anchor="w", padx=12)
        label(sidebar, "Desktop agent", 10, WHITE, True).pack(side="bottom", anchor="w", padx=12, pady=4)
        main = tk.Frame(win, bg=PAPER)
        main.pack(fill="both", expand=True)
        foot = tk.Frame(main, bg=WHITE, padx=24, pady=14)
        foot.pack(side="bottom", fill="x")
        tk.Frame(main, bg=BORDER, height=1).pack(side="bottom", fill="x")

        def action(title, command, bg, fg):
            btn = tk.Button(foot, text=title, command=command, font=(FONT, 10, "bold"),
                            relief="flat", bd=0, bg=bg, fg=fg, activebackground="#105e55",
                            activeforeground=WHITE, cursor="hand2", padx=15, pady=8,
                            highlightthickness=1, highlightbackground=bg, highlightcolor="#25af9a")
            btn.pack(side="right", padx=(8, 0))
            return btn

        self.save_button = action("Save settings", self.apply, ACCENT, WHITE)
        self.close_button = action("Close", win.destroy, PAPER, INK)
        self.status = label(foot, warning or "Changes apply after restart.", 9, RED if warning else MUTED,
                            wraplength=int(265*scale))
        self.status.pack(side="left", fill="x", expand=True)
        if self.path is None:
            self.save_button.configure(state="disabled")

        self.canvas = canvas = tk.Canvas(main, bg=PAPER, highlightthickness=0)
        self.scroll = ttk.Scrollbar(main, command=canvas.yview)
        canvas.configure(yscrollcommand=self.scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(canvas, bg=PAPER, padx=26, pady=22)
        self.slot = canvas.create_window((0, 0), anchor="nw", window=self.body)
        canvas.bind("<Configure>", self.layout)
        win.bind("<MouseWheel>", lambda e: self.move(-1 if e.delta > 0 else 1))
        win.bind("<Button-4>", lambda _: self.move(-1))
        win.bind("<Button-5>", lambda _: self.move(1))
        for title, subtitle, builder in (
                ("Connection", "Choose how to connect to Ollama on this computer.", self.connection),
                ("Models", "Put your preferred local model first in each list.", self.models),
                ("Cursor & overlays", "Choose how quickly the guide draws a hint.", self.overlays),
                ("Voice", "Choose a wake phrase and how long to pause after speaking on Windows.", self.voice),
                ("Limits & safety", "Adjust response time, memory use and interruption controls.", self.limits),
                ("Installation", "Set up local AI and manage this copy of Open Computer Use.", self.installation)):
            page = self.pages[title] = tk.Frame(self.body, bg=PAPER)
            button = tk.Button(sidebar, text=title, command=lambda k=title: self.select(k), cursor="hand2",
                               relief="flat", anchor="w", bd=0, font=(FONT, 10, "bold"), padx=13, pady=10,
                               activebackground="#254355", activeforeground=MINT, highlightthickness=1,
                               highlightbackground=NAV, highlightcolor=MINT)
            self.nav[title] = button
            button.pack(fill="x", pady=3)
            row = tk.Frame(page, bg=PAPER)
            row.pack(fill="x")
            label(row, title, 19, INK, True).pack(side="left")
            if title == "Connection":
                tk.Label(row, text="LOCAL ONLY", font=(FONT, 8, "bold"), fg=ACCENT,
                         bg="#d7f2e9", padx=10, pady=5).pack(side="right")
            label(page, subtitle, 10, MUTED, wraplength=int(485*scale)).pack(anchor="w", pady=(5, 20))
            builder(page)
        self.select("Connection")
        width = min(int(810*scale), win.winfo_screenwidth()-32)
        height = min(int(585*scale), win.winfo_screenheight()-84)
        win.geometry(f"{width}x{height}")
        win.minsize(min(width, 710), min(height, 430))
        win.deiconify()
        win.grab_set()

    def move(self, direction):
        if self.scroll.winfo_ismapped():
            self.canvas.yview_scroll(direction, "units")

    def layout(self, _event=None):
        self.canvas.itemconfigure(self.slot, width=self.canvas.winfo_width())
        self.body.update_idletasks()
        h = self.body.winfo_reqheight()
        self.canvas.configure(scrollregion=(0, 0, self.canvas.winfo_width(), h))
        if h > self.canvas.winfo_height():
            self.scroll.pack(side="right", fill="y")
        else:
            self.scroll.pack_forget()

    def select(self, title):
        for key, page in self.pages.items():
            page.pack_forget()
            active = key == title
            self.nav[key].configure(bg="#23475a" if active else NAV, fg=MINT if active else "#c6d4df")
        self.pages[title].pack(fill="x")
        self.canvas.yview_moveto(0)
        self.win.after_idle(self.layout)

    def variable(self, section, key):
        group = self.config["roles"][section] if section in ROLES else self.config[section]
        item = group.get(key, False)
        if isinstance(item, list):
            item = ", ".join(item)
        variable = (tk.BooleanVar if type(item) is bool else tk.StringVar)(master=self.win, value=item)
        self.fields[section, key] = variable
        return variable

    def entry(self, parent, section, key, title, hint):
        row = tk.Frame(parent, bg=WHITE)
        row.pack(fill="x")
        label(row, title, 10, INK, True).pack(side="left")
        label(row, hint, 9, MUTED).pack(side="right")
        box = tk.Frame(parent, bg=BORDER, padx=1, pady=1)
        box.pack(fill="x", pady=(8, 0))
        entry = ttk.Entry(box, style="OCU.TEntry", width=16, font=(FONT, 10),
                          textvariable=self.variable(section, key))
        entry.pack(fill="x")
        self.entries[section, key] = entry, title, hint
        entry.bind("<FocusIn>", lambda _: box.configure(bg=ACCENT))
        entry.bind("<FocusOut>", lambda _: box.configure(bg=BORDER))
        if self.path is None:
            entry.state(["readonly"])

    def toggle(self, parent, key, title, description, section="ollama"):
        row = tk.Frame(parent, bg=WHITE)
        row.pack(fill="x")
        check = tk.Checkbutton(row, text=title, variable=self.variable(section, key), image=self.images[0],
                               selectimage=self.images[1], indicatoron=False, relief="flat", borderwidth=0,
                               bg=WHITE, selectcolor=WHITE, activebackground=WHITE, cursor="hand2",
                               highlightbackground=WHITE, highlightcolor=ACCENT, highlightthickness=1,
                               state="normal" if self.path else "disabled")
        check.pack(side="right", padx=(10, 0))
        for text, bold in ((title, True), (description, False)):
            item = label(row, text, 10 if bold else 9, INK if bold else MUTED, bold, wraplength=int(390*self.scale))
            item.pack(anchor="w", pady=(0, 3))
            item.bind("<Button-1>", lambda _: check.invoke())

    def connection(self, page):
        box = card(page)
        self.entry(box, "ollama", "url", "Ollama address", "Loopback only")
        label(box, "Practice works even when Ollama is offline.", 9, MUTED).pack(anchor="w", pady=(9, 0))
        box = card(page)
        self.toggle(box, "panel_inventory", "Check models at startup",
                    "Check installed models in the background without loading them.")
        tk.Frame(box, bg=BORDER, height=1).pack(fill="x", pady=14)
        self.toggle(box, "prepare_on_enable", "Prepare AI while I type",
                    "Load a model when I enable local AI in the panel. Uses memory until release.")
        tk.Frame(box, bg=BORDER, height=1).pack(fill="x", pady=14)
        self.toggle(box, "prepare_after_idle", "Prepare AI again after idle",
                    "If local AI is on, reload on the next edit after idle release. Uses GPU memory.")
        if os.name == "nt":
            tk.Frame(box, bg=BORDER, height=1).pack(fill="x", pady=14)
            self.toggle(box, "windows_private_diagnostics", "Start Ollama for diagnostics",
                        "If the default port is offline, start a private server for the check.")
        label(page, "Saving settings never downloads models or starts inference.", 9,
              MUTED, wraplength=450).pack(anchor="w", padx=2, pady=(4, 0))

    def models(self, page):
        from queue import Empty, SimpleQueue
        from threading import Thread
        from .ollama import ProbeError
        row = tk.Frame(page, bg=PAPER)
        row.pack(fill="x", pady=(0, 10))
        note = label(row, "Automatic fallback stays on.", 9, MUTED, wraplength=int(270*self.scale))
        note.pack(side="left")
        choices = {}

        def refresh():
            results = SimpleQueue()
            settings = self.config["ollama"].copy()
            scan.configure(state="disabled")
            note.configure(text="Checking local Ollama…")

            def fetch():
                try:
                    results.put(installed_tags(settings))
                except (ProbeError, OSError, ValueError):
                    results.put(None)

            def finish():
                try:
                    tags = results.get_nowait()
                except Empty:
                    self.win.after(60, finish)
                    return
                scan.configure(state="normal")
                for combo in choices.values():
                    combo.configure(values=tags or (), state="readonly" if tags else "disabled")
                    combo.set("Choose installed model")
                note.configure(text="Start local Ollama and retry." if tags is None else
                               "No compatible local tags found." if not tags else
                               "Select a model to try first. Fit and capability checks still apply.")
                self.layout()

            Thread(target=fetch, daemon=True, name="model-inventory").start()
            self.win.after(60, finish)

        scan = tk.Button(row, text="Find installed models", command=refresh, bg=ACCENT, fg=WHITE,
                         state="normal" if self.path else "disabled", relief="flat", padx=10, pady=6,
                         font=(FONT, 9, "bold"), cursor="hand2")
        scan.pack(side="right")

        def choose(role):
            combo = choices[role]
            field = self.fields[role, "candidates"]
            field.set(prefer_tag(field.get(), combo.get()))
            combo.set("Choose installed model")
            self.entries[role, "candidates"][0].xview_moveto(0)
            note.configure(text="Priority updated. Save and restart to use it.")

        for role, title, hint in zip(ROLES, ("Routing", "Cropped vision", "Planning"),
                                     ("Quick decisions", "Approved images only", "Outside the live loop"), strict=True):
            box = card(page)
            self.entry(box, role, "candidates", title, hint)
            combo = choices[role] = ttk.Combobox(box, state="disabled", font=(FONT, 10))
            combo.set("Choose installed model")
            combo.pack(fill="x", pady=(8, 0))
            combo.bind("<<ComboboxSelected>>", lambda _, key=role: choose(key))
        self.toggle(card(page), "small_grid_first", "Prefer smaller vision models",
                    "Try smaller installed candidates first for grids of up to six buttons.", "roi_grounder")
        label(page, "Separate tags with commas. Other requests follow the order above.", 9,
              MUTED, wraplength=470).pack(anchor="w")

    def overlays(self, page):
        box = card(page)
        motion = self.variable("overlay", "motion")
        row = tk.Frame(box, bg=WHITE)
        row.pack(fill="x")
        canvas = tk.Canvas(box, bg=PAPER, highlightthickness=0, height=int(154*self.scale), width=1)
        canvas.pack(fill="x", pady=(18, 12))
        timer = None

        def preview(animate=True):
            nonlocal timer
            if timer is not None:
                canvas.after_cancel(timer)
                timer = None
            start = monotonic()
            duration = guide_seconds("ring") * MOTION[motion.get()] if animate else 0
            w, h = canvas.winfo_width(), canvas.winfo_height()
            cx, cy, scale = w / 2, h * .59, self.scale
            canvas.delete("all")
            canvas.create_rectangle(cx-44*scale, cy-17*scale, cx+44*scale, cy+17*scale,
                                    fill=WHITE, outline=BORDER)
            canvas.create_text(cx, cy, text="Print", fill=INK, font=(FONT, 10, "bold"))

            def frame():
                nonlocal timer
                timer = None
                t = min(1, (monotonic()-start)/duration) if duration else 1
                glide = 1 - max(0, 1-t/.28)**3
                trace = 1 - max(0, 1-max(0, t-.28)/.62)**2
                canvas.delete("ink")
                pts = [(cx+64*scale*cos(tau*i/96), cy+32*scale*sin(tau*i/96))
                       for i in range(1+int(96*trace))]
                if len(pts) > 1:
                    canvas.create_line(*pts, fill="#1e70fc", width=3*scale, capstyle="round", tags="ink")
                x, y = pts[-1]
                x += (1-glide)*78*scale
                y += (1-glide)*32*scale
                if t > .92:
                    canvas.create_text(cx, cy-52*scale, text="Button", font=(FONT, 9, "bold"),
                                       fill=ACCENT, tags="ink")
                canvas.create_polygon([(x+a*scale, y+b*scale) for a,b in
                                       ((0,0), (26,7), (26,12), (15,15), (11,26), (7,26))],
                                      fill=NAV, outline=WHITE, width=2*scale, joinstyle="round", tags="ink")
                if t < 1 and canvas.winfo_ismapped():
                    timer = canvas.after(16, frame)
            frame()

        for key in MOTION:
            tk.Radiobutton(row, text=key.title(), value=key, variable=motion, indicatoron=False,
                           command=preview, selectcolor="#d7f2e9", fg=INK, bg=PAPER, activebackground=MINT,
                           font=(FONT, 10, "bold"), relief="flat", bd=0, pady=8, cursor="hand2",
                           state="normal" if self.path else "disabled").pack(side="left", fill="x", expand=True, padx=2)
        canvas.bind("<Configure>", lambda _: preview(False))
        tk.Button(box, text="Preview", command=preview, bg=NAV, fg=WHITE, font=(FONT, 10, "bold"),
                  relief="flat", bd=0, padx=14, pady=6, cursor="hand2").pack(anchor="e")
        label(page, "Instant shows the complete hint without animation. The guide never moves your mouse.",
              9, MUTED, wraplength=int(450*self.scale)).pack(anchor="w")

    def voice(self, page):
        box = card(page)
        self.entry(box, "voice", "wake_phrase", "Wake phrase", "2–4 English words")
        label(box, "Use letters and single spaces. For example, Hey cursor or Hello studio.",
              9, MUTED, wraplength=int(420*self.scale)).pack(anchor="w", pady=(10, 0))
        box = card(page)
        self.entry(box, "voice", "silence_ms", "Pause after speech", "320–1200 ms in steps of 20")
        label(box, "Start with 520 ms. Shorter pauses give faster replies but can cut off words. "
              "Increase this if you pause mid-sentence.", 9, MUTED,
              wraplength=int(435*self.scale)).pack(anchor="w", pady=(9, 0))
        for heading, text in (("Microphone off by default",
                               "Choose Voice, then Arm wake phrase. Stay in the panel and say the phrase. "
                               "Wait for Listening, then say one command. Press Esc to cancel."),
                              ("Local recognition",
                               "Windows listens on the CPU for up to two minutes. A command creates an editable "
                               "draft. In Ask you can allow browser tools to open on voice. No audio is saved.")):
            box = card(page)
            label(box, heading, 10, ACCENT, True).pack(anchor="w")
            label(box, text, 9, MUTED, wraplength=int(435*self.scale)).pack(anchor="w", pady=(7, 0))

    def limits(self, page):
        for pair in ((("reflex_router", "num_ctx", "Context", "512–4096 tokens"),
                      ("reflex_router", "keep_alive", "Keep loaded", "1s–60s")),
                     (("safety", "double_esc_ms", "Double Esc", "100–1000 ms"),
                      ("safety", "max_batch", "Batch size", "1–16 steps"))):
            box = card(page)
            for i, field in enumerate(pair):
                box.columnconfigure(i, weight=1, uniform="field")
                col = tk.Frame(box, bg=WHITE)
                col.grid(row=0, column=i, sticky="ew", padx=(0, 9) if i == 0 else (9, 0))
                self.entry(col, *field)
        box = card(page)
        label(box, "Always protected", 10, ACCENT, True).pack(anchor="w")
        label(box, "Dry run by default   ·   Password fields excluded   ·   One model at a time",
              9, MUTED, wraplength=450).pack(anchor="w", pady=(6, 0))

    def installation(self, page):
        for title, text in (("First run", "Try Practice without a model. For AI, install Ollama and a compatible "
                             "model, then choose Prepare AI in the main panel."),
                            ("Update or uninstall", "On Windows, close the app and reopen Setup. Use a newer file to update. "
                             "Uninstall moves the app to recovery. For a Linux .deb, use your software manager. "
                             "Settings are retained."),
                            ("Settings file", str(self.path) if self.path else "External configuration · Read only")):
            box = card(page)
            label(box, title, 10, INK, True).pack(anchor="w")
            label(box, text, 9, MUTED, wraplength=int(455*self.scale)).pack(anchor="w", pady=(6, 0))

    def apply(self):
        if self.path is None:
            return
        updated = deepcopy(self.config)
        current = None
        try:
            for (section, key), field in self.fields.items():
                current = section, key
                group = updated["roles"][section] if section in ROLES else updated[section]
                value = field.get()
                if key == "candidates":
                    value = [s.strip() for s in value.split(",")]
                elif type(group.get(key)) is int:
                    value = int(value)
                group[key] = value
                validate_config(updated)
            current = None
            if self.original is not None and self.config == updated:
                self.status.configure(text="No changes to save.", fg=MUTED)
                return
            save(self.path, self.original, updated)
            self.original = snapshot(self.path)
            self.config = updated
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
            if current in self.entries:
                entry, title, hint = self.entries[current]
                self.select({"url": "Connection", "candidates": "Models",
                             "wake_phrase": "Voice", "silence_ms": "Voice"}.get(key, "Limits & safety"))
                entry.focus_set()
                entry.selection_range(0, "end")
                entry.master.configure(bg=RED)
                if key == "wake_phrase":
                    note = "Use 2–4 words of 2–16 letters, up to 36 characters."
                elif key == "url":
                    note = "Use http://127.0.0.1 and a port from 1 to 65535."
                elif key == "candidates":
                    note = title + " needs unique local tags such as qwen3.5:4b."
                else:
                    note = title + " must be in the range " + hint + "."
            else:
                note = "Check the values and file permissions."
            self.status.configure(text=note, fg=RED)
            return
        self.status.configure(text="Saved. Restart to apply changes.", fg=ACCENT)
