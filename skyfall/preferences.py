"""Local settings. Never mutate a live session or replace the distributed defaults."""
from copy import deepcopy
import json
from math import cos, sin, pi, dist
import os
import sys
import tkinter as tk
from tkinter import ttk
from uuid import uuid4

from . import theme
from .config import MOTION, ROLES, guide_seconds, load_config, local_tag, validate_config
from .maintenance import put, safe


def installed_tags(settings, *, sizes=None):
    from .ollama import Ollama
    rows = Ollama(dict(settings, timeout_s=2)).models("tags")
    tags = sorted(tag for tag, row in rows.items() if local_tag(tag) and
                  not row.get("remote_host") and not row.get("remote_model"))
    if sizes is not None:
        for tag in tags:
            size = rows[tag].get("size")
            if type(size) is int and 0 < size < 2**63:
                sizes[tag] = size
    return tags


def model_estimates(settings, hardware):
    """Use only the local inventory and capacity readings. Never load a model."""
    from .probe import available_budget
    from .system_status import read
    sizes = {}
    tags = installed_tags(settings, sizes=sizes)
    options = {}
    for kind in ("vram", "ram"):
        memory = read(kind) if tags else None
        limit = available_budget(hardware, kind, memory.available if memory else None)
        rows = []
        for tag in tags:
            size = sizes.get(tag)
            if size is None:
                rows.append(f"{tag}   ·   Size unknown")
                continue
            if size > limit:
                state = f"Over {kind.upper()} budget" if memory else "Over configured limit"
            else:
                state = "Needs probe" if memory else "Free memory unknown"
            rows.append(f"{tag}   ·   {size / 2**30:.2f} GiB   ·   {state}")
        options[kind] = rows
    return tags, options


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


def card(parent, bg=WHITE, border=BORDER):
    outer = tk.Frame(parent, bg=bg, highlightbackground=border, highlightthickness=1,
                     padx=18, pady=15)
    outer.pack(fill="x", pady=(0, 12))
    return outer


def switch_image(win, on):
    # Render at the current desktop scale without relying on platform icon fonts.
    scale = win.winfo_fpixels("1i") / 96
    radius = max(9, round(11 * scale))
    image = tk.PhotoImage(master=win, width=4*radius, height=2*radius)
    thumb = theme.ON_PRIMARY if on else theme.TEXT
    track = theme.PRIMARY if on else "#526273"
    for y in range(2*radius):
        for x in range(4*radius):
            cx = max(radius, min(x+.5, 3*radius))
            dist = (x+.5-cx)**2 + (y+.5-radius)**2
            if dist > radius**2:
                continue
            knob = (x+.5-radius*(3 if on else 1))**2 + (y+.5-radius)**2
            image.put(thumb if knob < (.74*radius)**2 else track, (x, y))
    return image


def input_check(box, scale):
    """Run only while this card is open. Never resume a pending action."""
    from .ollama import ProbeError

    prompt = "Actions stopping early? Run the check, then leave the mouse and keyboard alone for two seconds."
    label(box, "Windows input", 10, theme.TEXT, True).pack(anchor="w")
    status = label(box, prompt, 9, theme.MUTED, wraplength=int(420 * scale))
    status.pack(anchor="w", pady=(6, 10))
    timer = None

    def finish(message, color):
        nonlocal timer
        if timer is not None:
            box.after_cancel(timer)
            timer = None
        status.configure(text=message, fg=color)
        button.configure(state="normal")

    def start():
        nonlocal timer
        if timer is not None:
            return
        button.configure(state="disabled")
        status.configure(text="Checking for input changes… Keep the mouse and keyboard still.", fg=theme.ACCENT)
        previous = None
        changed = samples = 0
        read = None

        def sample():
            nonlocal timer, previous, changed, samples, read
            timer = None
            try:
                if read is None:
                    from .interruption import session_tick_reader
                    read = session_tick_reader()
                tick = read()
            except (OSError, ProbeError):
                finish("Windows input status is unavailable. Navigation will stop if input cannot be checked.", theme.ERROR)
                return
            if previous is not None:
                samples += 1
                changed += tick != previous
            previous = tick
            if samples < 40:
                timer = box.after(50, sample)
            elif changed == 0:
                finish("No input changes detected. Review the target before trying again.", theme.ACCENT)
            elif changed >= 32:
                finish("Windows reported nearly continuous input. Check for mouse drift, a controller or remote "
                       "control software. Run the check again before retrying.", theme.ERROR)
            else:
                finish("Windows reported some input. Even one change can stop navigation. Try the check again.", theme.TEXT)

        # Allow the click or keyboard activation to settle before taking a baseline.
        timer = box.after(300, sample)

    button = tk.Button(box, text="Check input", command=start, bg=theme.LINE, fg=theme.TEXT,
                       activebackground=theme.SELECTED, activeforeground=theme.ACCENT, cursor="hand2",
                       disabledforeground=theme.DIM, font=(FONT, 10, "bold"), relief="flat", bd=0, padx=13, pady=7)
    button.pack(anchor="w")
    box.bind("<Unmap>", lambda _: finish(prompt, theme.MUTED), add="+")


class SettingsDialog:
    def __init__(self, parent, config, path, *, artifact_root=None):
        self.path, self.config = path, config
        self.model_setup = None
        self.artifact_root = artifact_root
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
        win = self.win = tk.Toplevel(parent, bg=theme.BASE)
        win.withdraw()
        win.title("Open Computer Use settings")
        win.transient(parent)
        win.bind("<Escape>", lambda _: self.dismiss())
        win.protocol("WM_DELETE_WINDOW", self.dismiss)
        win.bind("<Control-s>", lambda _: self.apply())
        self.images = [switch_image(win, mode) for mode in (False, True)]
        self.scale = scale = min(1.6, max(1, win.winfo_fpixels("1i") / 96))
        theme.settings_controls(win)
        sidebar = tk.Frame(win, bg=theme.NAV, padx=14, pady=22, width=int(198*scale))
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        brand = tk.Frame(sidebar, bg=theme.NAV)
        brand.pack(fill="x", padx=9, pady=(0, 32))
        logo = tk.Canvas(brand, width=32, height=32, bg=theme.NAV, highlightthickness=0)
        logo.pack(side="left", padx=(0, 9))
        logo.create_polygon(0, 4, 31, 4, 16, 31, fill="#33ad9b")
        logo.create_polygon(0, 4, 31, 4, 11, 21, fill=theme.ACCENT)
        logo.create_polygon(11, 21, 31, 4, 15, 17, fill=theme.NAV)
        label(brand, "Open\nComputer Use", 11, theme.TEXT, True).pack(side="left")
        label(sidebar, "SETTINGS", 8, "#9bb3c6", True).pack(anchor="w", padx=12, pady=(0, 10))
        label(sidebar, "Version 0.241.0", 9, "#a8bdcc").pack(side="bottom", anchor="w", padx=12)
        label(sidebar, "Desktop agent", 10, theme.TEXT, True).pack(side="bottom", anchor="w", padx=12, pady=4)
        main = tk.Frame(win, bg=theme.BASE)
        main.pack(fill="both", expand=True)
        foot = tk.Frame(main, bg=theme.SURFACE, padx=24, pady=14)
        foot.pack(side="bottom", fill="x")
        tk.Frame(main, bg=theme.LINE, height=1).pack(side="bottom", fill="x")

        def action(title, command, bg, fg):
            btn = tk.Button(foot, text=title, command=command, font=(FONT, 10, "bold"),
                            relief="flat", bd=0, bg=bg, fg=fg, activebackground="#105e55",
                            activeforeground=theme.TEXT, cursor="hand2", padx=15, pady=8,
                            highlightthickness=1, highlightbackground=bg, highlightcolor="#25af9a")
            btn.pack(side="right", padx=(8, 0))
            return btn

        self.save_button = action("Save settings", self.apply, theme.PRIMARY, theme.ON_PRIMARY)
        self.close_button = action("Close", self.dismiss, theme.LINE, theme.TEXT)
        self.status = label(foot, warning or "Changes apply after restart.", 9, theme.ERROR if warning else theme.MUTED,
                            wraplength=int(265*scale))
        self.status.pack(side="left", fill="x", expand=True)
        if self.path is None:
            self.save_button.configure(state="disabled")

        self.canvas = canvas = tk.Canvas(main, bg=theme.BASE, highlightthickness=0)
        self.scroll = ttk.Scrollbar(main, command=canvas.yview, style="OCU.Vertical.TScrollbar")
        canvas.configure(yscrollcommand=self.scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(canvas, bg=theme.BASE, padx=26, pady=22)
        self.slot = canvas.create_window((0, 0), anchor="nw", window=self.body)
        canvas.bind("<Configure>", self.layout)
        self.body.bind("<Configure>", self.layout)
        win.bind("<MouseWheel>", lambda e: self.move(-1 if e.delta > 0 else 1))
        win.bind("<Button-4>", lambda _: self.move(-1))
        win.bind("<Button-5>", lambda _: self.move(1))
        for title, subtitle, builder in (
                ("Connection", "Choose how to connect to Ollama on this computer.", self.connection),
                ("Models", "Put your preferred local model first in each list.", self.models),
                ("Cursor & overlays", "Choose how fast the pointer glides and draws hints.", self.overlays),
                ("Voice", "Choose a local recognizer, wake phrase and pause length.", self.voice),
                ("Limits & safety", "Adjust response time, memory use and interruption controls.", self.limits),
                ("Installation", "Set up local AI and manage this copy of Open Computer Use.", self.installation)):
            page = self.pages[title] = tk.Frame(self.body, bg=theme.BASE)
            button = tk.Button(sidebar, text=title, command=lambda k=title: self.select(k), cursor="hand2",
                               relief="flat", anchor="w", bd=0, font=(FONT, 10, "bold"), padx=13, pady=10,
                               activebackground="#254355", activeforeground=theme.ACCENT, highlightthickness=1,
                               highlightbackground=theme.NAV, highlightcolor=theme.ACCENT)
            self.nav[title] = button
            button.pack(fill="x", pady=3)
            row = tk.Frame(page, bg=theme.BASE)
            row.pack(fill="x")
            label(row, title, 19, theme.TEXT, True).pack(side="left")
            if title == "Connection":
                tk.Label(row, text="LOCAL ONLY", font=(FONT, 8, "bold"), fg=theme.ACCENT,
                         bg=theme.SELECTED, padx=10, pady=5).pack(side="right")
            label(page, subtitle, 10, theme.MUTED, wraplength=int(485*scale)).pack(anchor="w", pady=(5, 20))
            builder(page)
        if self.model_setup:
            self.model_setup.bind_fields()
        self.select("Connection")
        width = min(int(810*scale), win.winfo_screenwidth()-32)
        height = min(int(754*scale), win.winfo_screenheight()-84)
        win.geometry(f"{width}x{height}")
        win.minsize(min(width, 710), min(height, 430))
        theme.titlebar(win)
        win.deiconify()
        theme.titlebar(win)
        win.grab_set()

    def dismiss(self):
        if self.model_setup and self.model_setup.busy:
            self.select("Models")
            self.model_setup.cancel()
        else:
            self.win.destroy()

    def move(self, direction):
        if self.scroll.winfo_ismapped():
            self.canvas.yview_scroll(direction, "units")

    def layout(self, _event=None):
        # Let Tk finish geometry changes without entering a nested event loop
        # when a page switch adds or removes the scrollbar.
        width = self.canvas.winfo_width()
        if width <= 1:
            return
        if self.body.winfo_width() != width:
            self.canvas.itemconfigure(self.slot, width=width)
        h = self.body.winfo_reqheight()
        self.canvas.configure(scrollregion=(0, 0, width, h))
        overflow = h > self.canvas.winfo_height()
        if overflow and not self.scroll.winfo_manager():
            self.scroll.pack(side="right", fill="y")
        elif not overflow and self.scroll.winfo_manager():
            self.scroll.pack_forget()

    def select(self, title):
        for key, page in self.pages.items():
            page.pack_forget()
            active = key == title
            self.nav[key].configure(bg=theme.SELECTED if active else theme.NAV, fg=theme.ACCENT if active else "#c6d4df")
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
        row = tk.Frame(parent, bg=theme.SURFACE)
        row.pack(fill="x")
        label(row, title, 10, theme.TEXT, True).pack(side="left")
        label(row, hint, 9, theme.MUTED).pack(side="right")
        box = tk.Frame(parent, bg=theme.LINE, padx=1, pady=1)
        box.pack(fill="x", pady=(8, 0))
        entry = ttk.Entry(box, style="OCU.TEntry", width=16, font=(FONT, 10),
                          textvariable=self.variable(section, key))
        entry.pack(fill="x")
        self.entries[section, key] = entry, title, hint
        entry.bind("<FocusIn>", lambda _: box.configure(bg=theme.ACCENT))
        entry.bind("<FocusOut>", lambda _: box.configure(bg=theme.LINE))
        if self.path is None:
            entry.state(["readonly"])

    def toggle(self, parent, key, title, description, section="ollama"):
        row = tk.Frame(parent, bg=theme.SURFACE)
        row.pack(fill="x")
        check = tk.Checkbutton(row, text=title, variable=self.variable(section, key), image=self.images[0],
                               selectimage=self.images[1], indicatoron=False, relief="flat", borderwidth=0,
                               bg=theme.SURFACE, selectcolor=theme.SURFACE, activebackground=theme.SURFACE, cursor="hand2",
                               highlightbackground=theme.SURFACE, highlightcolor=theme.ACCENT, highlightthickness=1,
                               state="normal" if self.path else "disabled")
        check.pack(side="right", padx=(10, 0))
        for text, bold in ((title, True), (description, False)):
            item = label(row, text, 10 if bold else 9, theme.TEXT if bold else theme.MUTED, bold, wraplength=int(390*self.scale))
            item.pack(anchor="w", pady=(0, 3))
            item.bind("<Button-1>", lambda _: check.invoke())
        return check

    def connection(self, page):
        box = card(page, theme.SURFACE, theme.LINE)
        self.entry(box, "ollama", "url", "Ollama address", "Loopback only")
        label(box, "Practice works even when Ollama is offline.", 9, theme.MUTED).pack(anchor="w", pady=(9, 0))
        box = card(page, theme.SURFACE, theme.LINE)
        self.toggle(box, "panel_inventory", "Check models at startup",
                    "Check installed models in the background without loading them.")
        tk.Frame(box, bg=theme.LINE, height=1).pack(fill="x", pady=14)
        self.toggle(box, "prepare_on_enable", "Prepare AI while I type",
                    "Load a model when I enable local AI in the panel. Uses memory until release.")
        tk.Frame(box, bg=theme.LINE, height=1).pack(fill="x", pady=14)
        self.toggle(box, "prepare_after_idle", "Prepare AI again after idle",
                    "Reload while typing in Ask or describing unfamiliar tools in Quick bar. Uses GPU memory.")
        if os.name == "nt":
            tk.Frame(box, bg=theme.LINE, height=1).pack(fill="x", pady=14)
            self.toggle(box, "prepare_on_voice", "Prepare AI while I speak",
                        "With local AI on, load the model when Listening starts, even for direct commands. Uses GPU memory.")
            tk.Frame(box, bg=theme.LINE, height=1).pack(fill="x", pady=14)
            self.toggle(box, "prepare_on_quick_bar", "Prepare AI when Quick bar opens",
                        "With local AI on, start loading before you type. Even direct commands can use GPU memory.")
            tk.Frame(box, bg=theme.LINE, height=1).pack(fill="x", pady=14)
            self.toggle(box, "windows_private_diagnostics", "Start Ollama for diagnostics",
                        "If the default port is offline, start a private server for the check.")
        label(page, "Saving settings never downloads models or starts inference.", 9,
              theme.MUTED, wraplength=450).pack(anchor="w", padx=2, pady=(4, 0))

    def models(self, page):
        from queue import Empty, SimpleQueue
        from threading import Thread
        from .ollama import ProbeError
        if os.name == "nt":
            from .model_setup_ui import SetupCard
            self.model_setup = SetupCard(self, page)
        row = tk.Frame(page, bg=theme.BASE)
        row.pack(fill="x", pady=(0, 10))
        note = label(row, "Automatic fallback stays on.", 9, theme.MUTED, wraplength=int(270*self.scale))
        note.pack(side="left")
        choices = {}
        inventory = []

        def refresh():
            results = SimpleQueue()
            settings = self.config["ollama"].copy()
            hardware = self.config["hardware"].copy()
            scan.configure(state="disabled")
            for combo in choices.values():
                combo.configure(state="disabled")
            inventory.clear()
            note.configure(text="Checking local models and memory…")

            def fetch():
                try:
                    results.put(model_estimates(settings, hardware))
                except (ProbeError, OSError, ValueError):
                    results.put((None, {}))

            def finish():
                try:
                    tags, options = results.get_nowait()
                except Empty:
                    self.win.after(60, finish)
                    return
                scan.configure(state="normal")
                inventory.extend(tags or ())
                for role, combo in choices.items():
                    kind = "ram" if role == "planner_critic" else "vram"
                    combo.configure(values=options.get(kind, ()), state="readonly" if tags else "disabled")
                    combo.set("Choose installed model")
                note.configure(text="Start local Ollama and retry." if tags is None else
                               "No compatible local tags found." if not tags else
                               "Sizes are on disk. Actual memory use and capabilities require a probe.")
                self.layout()

            Thread(target=fetch, daemon=True, name="model-inventory").start()
            self.win.after(60, finish)

        scan = tk.Button(row, text="Find installed models", command=refresh, bg=theme.PRIMARY, fg=theme.ON_PRIMARY,
                         disabledforeground=theme.ON_PRIMARY, activebackground=theme.ACCENT, activeforeground=theme.ON_PRIMARY,
                         state="normal" if self.path else "disabled", relief="flat", padx=10, pady=6,
                         font=(FONT, 9, "bold"), cursor="hand2")
        scan.pack(side="right")

        def choose(role):
            combo = choices[role]
            index = combo.current()
            if not 0 <= index < len(inventory):
                return
            field = self.fields[role, "candidates"]
            field.set(prefer_tag(field.get(), inventory[index]))
            combo.set("Choose installed model")
            self.entries[role, "candidates"][0].xview_moveto(0)
            note.configure(text="Priority updated. Save and restart to use it. Memory checks still apply.")

        for role, title, hint in zip(ROLES, ("Routing", "Cropped vision", "Planning"),
                                     ("GPU · Quick decisions", "GPU · Approved images only", "CPU · Outside the live loop"), strict=True):
            box = card(page, theme.SURFACE, theme.LINE)
            self.entry(box, role, "candidates", title, hint)
            combo = choices[role] = ttk.Combobox(box, state="disabled", font=(FONT, 10), style="OCU.TCombobox")
            theme.dropdown(combo)
            combo.set("Choose installed model")
            combo.pack(fill="x", pady=(8, 0))
            combo.bind("<<ComboboxSelected>>", lambda _, key=role: choose(key))
        self.toggle(card(page, theme.SURFACE, theme.LINE), "small_grid_first", "Prefer smaller vision models",
                    "Try smaller installed candidates first for grids of up to six buttons.", "roi_grounder")
        label(page, "Separate tags with commas. Other requests follow the order above.", 9,
              theme.MUTED, wraplength=470).pack(anchor="w")

    def overlays(self, page):
        box = card(page, theme.SURFACE, theme.LINE)
        motion = self.variable("overlay", "motion")
        row = tk.Frame(box, bg=theme.SURFACE)
        row.pack(fill="x")
        canvas = tk.Canvas(box, bg=theme.BASE, highlightthickness=0, height=int(154*self.scale), width=1)
        canvas.pack(fill="x", pady=(18, 12))
        from .cursor_preview import Preview, blend, ease, glide
        pointer = None
        toolbar = True

        def preview(animate=True, travel_sample=None):
            nonlocal pointer, toolbar
            if pointer is None:
                pointer = Preview(canvas, self.scale)
            if travel_sample is not None:
                toolbar = travel_sample
            if toolbar:
                pointer.toolbar(motion.get() if animate else "instant", (FONT, 10, "bold"))
                return
            trace = guide_seconds("ring")
            duration = (trace + .26) * MOTION[motion.get()] if animate else 0
            w, h = canvas.winfo_width(), canvas.winfo_height()
            cx, cy, scale = w / 2, h * .57, self.scale
            canvas.delete("all")
            canvas.create_rectangle(cx-44*scale, cy-17*scale, cx+44*scale, cy+17*scale,
                                    fill=theme.SURFACE, outline=theme.LINE)
            canvas.create_text(cx, cy, text="Print", fill=theme.TEXT, font=(FONT, 10, "bold"))
            # Follow the same slightly irregular ring and arc-length reveal as Ink.Paint.
            path = []
            lengths = [0.]
            for i in range(97):
                a = .47 + 6.67*i/96
                x = 64*cos(a) + 1.7*sin(3*a)
                y = 32*sin(a) + 1.2*cos(4*a) - .045*x + (i/96-.5)*3
                point = cx+x*scale, cy+y*scale
                if path:
                    lengths.append(lengths[-1]+dist(path[-1], point))
                path.append(point)

            def frame(t):
                elapsed = t * (trace + .26)
                pulse = (elapsed - trace) / .26
                t = min(1, elapsed / trace)
                travel = 1 - glide(t/.28)
                length = lengths[-1]*ease((t-.28)/.62)
                i = next(n for n in range(1, len(path)) if lengths[n] >= length)
                f = (length-lengths[i-1])/(lengths[i]-lengths[i-1])
                x, y = (a+(b-a)*f for a, b in zip(path[i-1], path[i]))
                if length:
                    for color, width in (("#ffffff", 5.6), ("#1e70fc", 3.6)):
                        canvas.create_line(*path[:i], (x, y), fill=color, width=width*scale,
                                           capstyle="round", joinstyle="round", tags="ink")
                if t > .82:
                    reveal = ease((t-.82)/.18)
                    top = cy + (-54 + 4*(1-reveal))*scale
                    canvas.create_line(cx-32*scale, top, cx+32*scale, top, width=29*scale,
                                       capstyle="round", fill=blend(theme.BASE, "#1a1b1e", reveal), tags="ink")
                    canvas.create_oval(cx-34*scale, top-3*scale, cx-28*scale, top+3*scale,
                                       fill=blend(theme.BASE, "#69eeca", reveal), outline="", tags="ink")
                    canvas.create_text(cx+6*scale, top, text="Button", font=(FONT, 9),
                                       fill=blend(theme.BASE, theme.TEXT, reveal), tags="ink")
                shine = ease(t/.18) * (1-ease((t-.76)/.16))
                pointer.draw(x+travel*min(78*scale, max(0, w-x-31*scale)),
                             y+scale*(18*travel-9*sin(pi*travel)), shine, pulse)

            pointer.play(duration, frame)

        for key in MOTION:
            tk.Radiobutton(row, text=key.title(), value=key, variable=motion, indicatoron=False,
                           command=preview, selectcolor=theme.SELECTED, fg=theme.TEXT, bg=theme.BASE,
                           activebackground=theme.HOVER, activeforeground=theme.ACCENT, disabledforeground=theme.DIM,
                           font=(FONT, 10, "bold"), relief="flat", bd=0, pady=8, cursor="hand2",
                           state="normal" if self.path else "disabled").pack(side="left", fill="x", expand=True, padx=2)
        canvas.bind("<Configure>", lambda _: preview(False))
        actions = tk.Frame(box, bg=theme.SURFACE)
        actions.pack(anchor="e")
        for name, sample in (("Preview glide", True), ("Preview drawing", False)):
            tk.Button(actions, text=name, command=lambda value=sample: preview(travel_sample=value),
                      bg=theme.LINE, fg=theme.TEXT, activebackground=theme.HOVER, activeforeground=theme.TEXT,
                      font=(FONT, 10, "bold"), relief="flat", bd=0, padx=14, pady=6,
                      cursor="hand2").pack(side="left", padx=(8, 0))
        label(page, "Instant skips glides and draws hints immediately. The guide never moves your mouse.",
              9, theme.MUTED, wraplength=int(450*self.scale)).pack(anchor="w")

        if os.name == "nt":
            self.toggle(card(page, theme.SURFACE, theme.LINE), "task_badge", "Show task progress by the cursor",
                        "See voice prompts, AI activity, steps and results. Move the mouse or press a key to dismiss.", "overlay")

    def voice(self, page):
        if os.name == "nt" and sys.maxsize > 2**32:
            self.speech_options(card(page, theme.SURFACE, theme.LINE))
            self.toggle(card(page, theme.SURFACE, theme.LINE), "cursor_badge", "Show microphone status by the cursor",
                        "Show Mic armed or Listening while the microphone is on. Instant motion turns off the live meter.",
                        "voice")
        box = card(page, theme.SURFACE, theme.LINE)
        self.entry(box, "voice", "wake_phrase", "Wake phrase", "2–4 English words")
        label(box, "Use letters and single spaces. For example, Hey cursor or Hello studio.",
              9, theme.MUTED, wraplength=int(420*self.scale)).pack(anchor="w", pady=(10, 0))
        box = card(page, theme.SURFACE, theme.LINE)
        self.entry(box, "voice", "silence_ms", "Pause after speech", "320–1200 ms in steps of 20")
        label(box, "Start with 520 ms. Shorter pauses give faster replies but can cut off words. "
              "Increase this if you pause mid-sentence.", 9, theme.MUTED,
              wraplength=int(435*self.scale)).pack(anchor="w", pady=(9, 0))
        for heading, text in (("Microphone off by default",
                               "In Ask, choose Voice to listen once or arm the wake phrase. With no window picked, "
                               "you can also enable Ctrl+Alt+Space for this session. Wait for Listening, say one "
                               "command and pause. Esc cancels."),
                              ("Local recognition",
                               "Windows listens for the wake phrase for up to two minutes. Both command engines "
                               "use the CPU. Only known commands can run automatically. No audio is saved.")):
            box = card(page, theme.SURFACE, theme.LINE)
            label(box, heading, 10, theme.ACCENT, True).pack(anchor="w")
            label(box, text, 9, theme.MUTED, wraplength=int(435*self.scale)).pack(anchor="w", pady=(7, 0))

    def speech_options(self, box):
        from queue import SimpleQueue
        from threading import Event, Thread
        from . import speech_pack

        toggle = self.toggle(box, "vosk", "Use Vosk for English commands",
                             "Off uses Windows speech. Vosk also accepts short navigation questions "
                             "in Ask for you to review.", "voice")
        if not self.path:
            return
        base = self.path.parent
        try:
            installed = os.path.lexists(speech_pack.location(base))
        except (OSError, ValueError):
            label(box, "Voice pack folder unavailable.", 9, theme.ERROR).pack(anchor="w")
            return
        choice = self.fields["voice", "vosk"]
        if not installed and not choice.get():
            toggle.configure(state="disabled")
        row = tk.Frame(box, bg=theme.SURFACE)
        row.pack(fill="x", pady=(10, 0))
        button = tk.Button(row, text="Verify files" if installed else "Download English · 55 MB",
                           font=(FONT, 9, "bold"), relief="flat", padx=10, pady=6, cursor="hand2",
                           bg=theme.PRIMARY, fg=theme.ON_PRIMARY, activebackground=theme.ACCENT,
                           activeforeground=theme.ON_PRIMARY, disabledforeground=theme.ON_PRIMARY)
        button.pack(side="left", padx=(0, 12))
        note = label(row, "English pack found" if installed else "From PyPI and Alpha Cephei. Works offline after setup.",
                     9, theme.MUTED, wraplength=int(210*self.scale))
        note.pack(side="left", fill="x", expand=True)
        cancel = Event()
        self.win.bind("<Destroy>", lambda e: cancel.set() if e.widget == self.win else None, add="+")

        def start():
            if self.model_setup and self.model_setup.busy:
                note.configure(text="Wait for model setup to finish.", fg=theme.MUTED)
                return
            download = not installed
            updates = SimpleQueue()
            cancel.clear()
            self.save_button.configure(state="disabled")
            toggle.configure(state="disabled")
            button.configure(text="Cancel", command=cancel.set)
            note.configure(text="Connecting…" if download else "Verifying files…", fg=theme.MUTED)

            def fetch():
                try:
                    if download:
                        speech_pack.install(base, cancel, updates.put)
                    else:
                        with speech_pack.verified(speech_pack.location(base)):
                            pass
                except Exception:
                    updates.put("error")
                else:
                    updates.put("ok")

            received = 0

            def poll():
                nonlocal received, installed
                while not updates.empty():
                    item = updates.get_nowait()
                    if isinstance(item, int):
                        received += item
                        note.configure(text=f"{received/1e6:.1f} MB received")
                        continue
                    ready = item == "ok"
                    self.save_button.configure(state="normal")
                    if ready or not download or choice.get():
                        toggle.configure(state="normal")
                    button.configure(text="Verify files" if ready or not download else "Download English · 55 MB",
                                     command=start)
                    if ready:
                        installed = True
                        if download:
                            choice.set(True)
                        note.configure(text="Ready. Save settings and restart." if download else "Files verified.",
                                       fg=theme.ACCENT)
                    elif cancel.is_set():
                        note.configure(text="Cancelled.")
                    else:
                        note.configure(text="Download failed. Check your connection." if download else
                                       "Verification failed. Use Windows speech.", fg=theme.ERROR)
                    return
                if cancel.is_set():
                    note.configure(text="Cancelling…")
                self.win.after(100, poll)

            Thread(target=fetch, name="voice-pack", daemon=True).start()
            self.win.after(100, poll)

        button.configure(command=start)

    def limits(self, page):
        for pair in ((("reflex_router", "num_ctx", "Context", "512–4096 tokens"),
                      ("reflex_router", "keep_alive", "Keep loaded", "1s–300s")),
                     (("safety", "double_esc_ms", "Double Esc", "100–1000 ms"),
                      ("safety", "max_batch", "Batch size", "1–16 steps"))):
            box = card(page, theme.SURFACE, theme.LINE)
            for i, field in enumerate(pair):
                box.columnconfigure(i, weight=1, uniform="field")
                col = tk.Frame(box, bg=theme.SURFACE)
                col.grid(row=0, column=i, sticky="ew", padx=(0, 9) if i == 0 else (9, 0))
                self.entry(col, *field)
            if pair[0][0] == "reflex_router":
                ttl = self.fields["reflex_router", "keep_alive"]
                presets = tk.Frame(box, bg=theme.SURFACE)
                presets.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(14, 6))
                for title, value in (("10s · Save VRAM", "10s"), ("30s · Default", "30s"),
                                     ("3m · Faster follow-ups", "180s")):
                    tk.Button(presets, text=title, command=lambda v=value: ttl.set(v),
                              font=(FONT, 9, "bold"), cursor="hand2", bg=theme.SELECTED,
                              fg=theme.ACCENT, activebackground=theme.HOVER, activeforeground=theme.TEXT,
                              relief="flat", bd=0, padx=8, pady=6).pack(side="left", padx=(0, 6))
                label(box, "Longer intervals avoid reloading the routing model but keep GPU memory in use. "
                      "Choose Release in Ask to free it sooner.", 9, theme.MUTED,
                      wraplength=int(420*self.scale)).grid(row=2, column=0, columnspan=2, sticky="w")
        if os.name == "nt":
            input_check(card(page, theme.SURFACE, theme.LINE), self.scale)
        box = card(page, theme.SURFACE, theme.LINE)
        label(box, "Always protected", 10, theme.ACCENT, True).pack(anchor="w")
        label(box, "Dry run by default   ·   Password fields excluded   ·   One model at a time",
              9, theme.MUTED, wraplength=450).pack(anchor="w", pady=(6, 0))

    def open_releases(self):
        try:
            # GitHub's latest shortcut skips Windows previews.
            os.startfile("https://github.com/ayushchinmay/Open-Computer-Use/releases")
        except OSError:
            self.status.configure(text="Open GitHub Releases for ayushchinmay/Open-Computer-Use.", fg=theme.ERROR)
        else:
            self.status.configure(text="Choose the newest Windows x64 Setup EXE, including previews.", fg=theme.ACCENT)

    def installation(self, page):
        intro = ("Try Practice without a model. For local AI, install Ollama, then open Models and test Routing. "
                 "If you need a model, review the download size there." if os.name == "nt" else
                 "Try Practice without a model. For AI, install Ollama and a compatible model, then choose Prepare AI.")
        for title, text in (("First run", intro),
                            ("Update or uninstall", "On Windows, close the app and reopen Setup. Use a newer file to update. "
                             "Uninstall moves the app to recovery. For a Linux .deb, use your software manager. "
                             "Settings are retained."),
                            ("Settings file", str(self.path) if self.path else "External configuration · Read only")):
            box = card(page, theme.SURFACE, theme.LINE)
            label(box, title, 10, theme.TEXT, True).pack(anchor="w")
            label(box, text, 9, theme.MUTED, wraplength=int(455*self.scale)).pack(anchor="w", pady=(6, 0))
            if title == "First run" and self.model_setup:
                self.model_setup.links(box)
            if title == "Update or uninstall" and os.name == "nt":
                tk.Button(box, text="Open GitHub Releases ↗", command=self.open_releases, font=(FONT, 10, "bold"),
                          cursor="hand2", bg=theme.SELECTED, fg=theme.ACCENT, activebackground=theme.HOVER,
                          activeforeground=theme.TEXT, relief="flat", bd=0, padx=12, pady=8).pack(anchor="w", pady=(8, 0))

    def apply(self):
        if self.path is None or str(self.save_button["state"]) == "disabled":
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
                self.status.configure(text="No changes to save.", fg=theme.MUTED)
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
                entry.master.configure(bg=theme.ERROR)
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
            self.status.configure(text=note, fg=theme.ERROR)
            return
        self.status.configure(text="Saved. Restart to apply changes.", fg=theme.ACCENT)
