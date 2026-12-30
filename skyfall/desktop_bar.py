"""Visible Windows command bar with local, hands-free conversation."""
from collections import deque
import ctypes
from ctypes import wintypes as w
from pathlib import Path
from time import monotonic
from queue import Full, Queue, SimpleQueue
import re
from threading import Event, Thread
import tkinter as tk

from . import launch, theme, websites, parakeet_cpu, desktop_agent, store_apps
from .ollama import ProbeError
from .config import valid_phrase
from .windows import compiled_helper


def normalize(text):
    words = " ".join(text.split()).rstrip(".!?")
    lower = words.lower()
    if lower in ("open settings", "show settings", "launch settings"):
        return "Open Windows Settings"
    if lower in ("show my ram", "show me my ram", "how much ram do i have", "show my pc specs"):
        return "Open device specifications in Windows Settings"
    if re.fullmatch(r"(?:open|launch|start) (?:ms |microsoft )?paint", lower):
        return "Open Paint"
    if lower in ("open note pad", "launch note pad", "start note pad"):
        return "Open Notepad"
    match = re.fullmatch(r"(?:open (chrome|edge) (?:and |then ))?(?:open|visit|go to) (.+)", lower)
    if match and match[2] in websites.ALIASES and not launch.request(words):
        return "Open " + websites.ALIASES[match[2]] + " in " + (match[1] or "chrome").title()
    return words


IDLE_SECONDS = 90


def listen(device, focus, stop, emit, decode):
    pending = Queue(maxsize=3)

    def capture():
        try:
            for pcm in parakeet_cpu.hear(device, focus, stop, emit):
                if stop.is_set():
                    break
                try:
                    pending.put_nowait(pcm)
                except Full:
                    emit("overflow")
        except Exception:
            if not stop.is_set():
                emit("device")
        finally:
            while not stop.is_set():
                try:
                    pending.put(None, timeout=.1)
                    break
                except Full:
                    continue
            if stop.is_set() and pending.empty():
                pending.put_nowait(None)

    reader = Thread(target=capture, daemon=True)
    reader.start()
    try:
        while not stop.is_set():
            pcm = pending.get()
            if pcm is None or stop.is_set():
                break
            emit("processing")
            words = decode(pcm)
            if not stop.is_set():
                emit("text", words)
    except Exception:
        stop.set()
        raise
    finally:
        reader.join(timeout=1)


def speech_loop(run, lifetime, requests, events):
    installed = Path(__file__).resolve().parent.parent / "runtime" / "speech"
    pack = installed if installed.is_dir() else run.root / "runs" / "parakeet-cpu"
    try:
        with parakeet_cpu.recognizer(pack, lifetime) as decode, compiled_helper(run, "VoiceInput") as device:
            while not lifetime.is_set():
                ticket = requests.get()
                if ticket is None:
                    return
                focus, stop = ticket
                def emit(stage, value=None):
                    events.put((stop, stage, value))
                if not stop.is_set():
                    listen(device, focus, stop, emit, decode)
                emit("end")
    except Exception:
        if not lifetime.is_set():
            events.put((None, "failed", None))


class DesktopBar:
    def __init__(self, panel, *, mic=True):
        self.panel = panel
        self.agent = desktop_agent.Agent(panel.session)
        self.root = root = panel.root
        self.user = ctypes.WinDLL("user32")
        self.user.GetForegroundWindow.restype = w.HWND
        self.user.GetAncestor.argtypes = (w.HWND, w.UINT)
        self.user.GetAncestor.restype = w.HWND
        self.user.GetWindowLongW.argtypes = (w.HWND, ctypes.c_int)
        self.user.SetWindowLongW.argtypes = (w.HWND, ctypes.c_int, ctypes.c_long)
        self.events, self.requests = SimpleQueue(), SimpleQueue()
        self.lifetime, self.ticket = Event(), None
        self.thread = None
        self.muted, self.listening, self.advanced = not mic, False, False
        self.working = self.direct = self.failed = False
        self.direct_until = 0
        self.followups = deque()
        self.spoken = False
        self.feedback = ""
        self.feedback_until = 0
        self.phrase = panel.session.config["voice"]["wake_phrase"]
        self.text = tk.StringVar()
        panel.body.pack_forget()
        self.scale = max(1, self.user.GetDpiForWindow(w.HWND(root.winfo_id())) / 96)
        self.width, self.height = self.px(328), self.px(46)
        self.key = "#010203"
        self.fill = "#242830"
        self.frame = tk.Frame(root, bg=self.key)
        self.surface = tk.Canvas(self.frame, width=self.width, height=self.height,
                                 bd=0, highlightthickness=0, bg=self.key)
        self.surface.pack()
        self.rings = [self.ring(c) for c in ("#697281", "#68cbb7", "#a4ffdf")]
        self.outline = self.surface.create_image(0, 0, image=self.rings[0], anchor="nw")
        self.gear = tk.Button(self.surface, text="\ue713", command=self.settings,
                              font=("Segoe MDL2 Assets", -self.px(17)), cursor="hand2",
                              bd=0, highlightthickness=0, relief="flat", takefocus=True,
                              bg=self.fill, activebackground=self.fill, fg="#c7d1da",
                              activeforeground="#a4ffdf")
        self.gear.place(x=self.px(24), rely=.5, anchor="center", width=self.px(28), height=self.px(28))
        self.surface.create_line(self.px(45), self.px(13), self.px(45), self.height-self.px(13),
                                 fill="#515965", width=self.px(1))
        for event in ("<Enter>", "<Leave>", "<FocusIn>", "<FocusOut>"):
            self.gear.bind(event, self.style_gear)
        self.gear.bind("<KeyRelease-Return>", lambda e: self.gear.invoke() or "break")
        self.surface.bind("<Button-1>", self.start_drag)
        self.surface.bind("<B1-Motion>", self.drag)
        font = ("Segoe UI", -self.px(15), "bold")
        self.entry = tk.Entry(self.surface, textvariable=self.text, bg=self.fill, fg="#fafafa",
                              relief="flat", bd=0, highlightthickness=0, insertwidth=1,
                              insertbackground="#f4f4f4", selectbackground="#32676e", font=font)
        self.entry.place(x=self.px(56), rely=.5, anchor="w", width=self.width-self.px(102))
        self.placeholder = tk.Label(self.entry, text="Control computer", fg="#d3d2d4", bd=0, padx=0, pady=0,
                                    bg=self.fill, font=("Segoe UI Semibold", -self.px(15)))
        self.placeholder.place(x=2, rely=.5, anchor="w")
        self.placeholder.bind("<Button-1>", lambda e: self.entry.focus_set())
        self.text.trace_add("write", self.edited)
        self.mic = tk.Button(self.surface, command=self.primary, font=("Segoe MDL2 Assets", -self.px(17)),
                             cursor="hand2", bd=0, bg=self.fill, activebackground=self.fill, fg="#dedde0",
                             activeforeground="white", relief="flat", highlightthickness=0, takefocus=True)
        self.mic.place(x=self.width-self.px(24), rely=.5, anchor="center", width=self.px(28), height=self.px(28))
        self.note = tk.Label(self.frame, anchor="w", justify="left", padx=12, pady=8, bg=theme.SURFACE,
                             fg=theme.TEXT, font=("Segoe UI", -self.px(13)), wraplength=self.width-28)
        self.clear_note = None
        self.options = tk.Frame(self.frame, bg=theme.SURFACE, padx=12, pady=11)
        self.options.bind("<Map>", self.style_gear)
        self.options.bind("<Unmap>", self.style_gear)
        self.wake = tk.StringVar(value=self.phrase)
        line = tk.Frame(self.options, bg=theme.SURFACE)
        line.pack(fill="x")
        tk.Label(line, text="Wake phrase", bg=theme.SURFACE, fg=theme.TEXT,
                 font=("Segoe UI", -self.px(13))).pack(side="left")
        tk.Entry(line, textvariable=self.wake, width=12, bg=theme.FIELD, fg=theme.TEXT,
                 insertbackground=theme.TEXT, relief="flat", font=font).pack(side="left", padx=6, ipady=4)
        self.button(line, "Save", self.save, True)
        self.voice_button = self.button(self.options, "Mute microphone", self.toggle_mic)
        for label, callback in (("Local AI models", lambda: panel.open_settings(check_ai=True)),
                                ("Advanced controls", self.expand), ("Exit Open Computer Use", self.close)):
            self.button(self.options, label, callback)
        root.bind("<Button-3>", lambda event: self.settings() if not self.advanced else None)
        root.bind("<Control-comma>", lambda event: self.settings() if not self.advanced else None)
        self.refresh_icon()
        self.back = tk.Button(root, text="↑   Back to command bar", command=self.compact, relief="flat",
                              fg=theme.ACCENT, bg=theme.SURFACE, font=("Segoe UI", 10, "bold"))
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", self.escape)
        root.bind("<KeyRelease-Return>", self.enter)
        self.frame.bind("<Configure>", self.shape)
        self.compact()
        root.after(60, self.poll)
        if mic:
            root.after(300, self.warm)

    def warm(self):
        # Share the panel's single worker, admission lock, probe and idle eviction.
        if not (self.panel.busy or self.panel.closing or self.advanced or self.muted):
            self.panel.executor.submit(self.agent.infer, lambda router: None, self.lifetime)

    def button(self, parent, text, callback, primary=False):
        b = tk.Button(parent, text=text, command=callback, bd=0, relief="flat", cursor="hand2",
                      font=("Segoe UI", 10, "bold"), padx=10, pady=6, activebackground=theme.HOVER,
                      activeforeground=theme.TEXT, fg=theme.ON_PRIMARY if primary else theme.TEXT,
                      bg=theme.PRIMARY if primary else theme.SURFACE)
        if parent is self.options:
            b.configure(anchor="w", padx=0)
            b.pack(fill="x", pady=(4, 0))
        else:
            b.pack(side="right")
        return b

    def px(self, size):
        return round(self.scale * size)

    def ring(self, color):
        # Two antialiased semicircles joined by straight edges, at monitor DPI.
        width, height = self.width, self.height
        radius = height / 2
        photo = tk.PhotoImage(width=width, height=height)
        edge = bytes.fromhex(color[1:])
        fill = bytes.fromhex(self.fill[1:])
        def pixel(x, y):
            dx = max(0, radius - x - .5, x + .5 - width + radius)
            inside = radius - (dx**2 + (y + .5 - radius)**2)**.5
            if inside < 0:
                return self.key
            alpha = min(1, inside + .25, max(0, self.px(2) + .5 - inside))
            return "#" + bytes(round(a*alpha + b*(1-alpha)) for a, b in zip(edge, fill)).hex()
        photo.put(" ".join("{" + " ".join(pixel(x,y) for x in range(width)) + "}"
                           for y in range(height)))
        return photo

    def primary(self):
        self.feedback_until = 0
        if self.working or self.text.get().strip():
            self.submit()
        else:
            if self.direct:
                self.toggle_mic()
                self.notify("Microphone muted", 1400)
            else:
                self.options.pack_forget()
                self.muted = self.failed = False
                self.converse()
                self.entry.focus_set()
                self.refresh_icon()

    def refresh_icon(self):
        icon = ("\ue71a" if self.working else "\ue74a" if self.text.get().strip() else
                "\uec54" if self.muted else "\ue720")
        color = "#91f5cf" if self.direct else "#dedde0" if self.listening or self.text.get() else "#aaa9ad"
        self.mic.configure(text=icon, fg=color)
        index = 2 if isinstance(self.listening, str) else 1 if self.listening or self.text.get() else 0
        self.surface.itemconfigure(self.outline, image=self.rings[index])

    def notify(self, text, delay=5500):
        if self.clear_note:
            self.root.after_cancel(self.clear_note)
        self.note.configure(text=text)
        self.note.pack(after=self.surface, fill="x", pady=(5, 0))
        self.clear_note = self.root.after(delay, self.note.pack_forget)

    def start_drag(self, event):
        self.offset = event.x, event.y
        self.entry.focus_set()

    def drag(self, event):
        x, y = self.offset
        self.root.geometry(f"+{max(0,event.x_root-x)}+{max(0,event.y_root-y)}")

    def shape(self, event=None):
        # Clip the native wrapper too. Tk's transparent pixels alone leave
        # a rectangular DWM border on Windows 11.
        if self.advanced or not getattr(self, "hwnd", None):
            return
        gdi = ctypes.WinDLL("gdi32")
        gdi.CreateRoundRectRgn.restype = w.HANDLE
        h = self.height
        pill = gdi.CreateRoundRectRgn(0, 0, self.width + 1, h + 1, h, h)
        if not pill:
            return
        if self.frame.winfo_height() > h:
            extra = gdi.CreateRoundRectRgn(0, h, self.frame.winfo_width()+1,
                                           self.frame.winfo_height()+1, self.px(16), self.px(16))
            if extra:
                gdi.CombineRgn(w.HANDLE(pill), w.HANDLE(pill), w.HANDLE(extra), 2)
                gdi.DeleteObject(w.HANDLE(extra))
        if not self.user.SetWindowRgn(w.HWND(self.hwnd), w.HANDLE(pill), True):
            gdi.DeleteObject(w.HANDLE(pill))

    def compact(self):
        p, root = self.panel, self.root
        if p.busy or p.closing:
            return
        if p.work.pid or p.voice_open or p.voice_shortcut is not None or p.drawing:
            return p.message("Return to Ask", "Disconnect the picked window and close voice or drawing first.")
        self.advanced = False
        p.body.pack_forget()
        self.back.pack_forget()
        self.frame.pack(fill="both", expand=True)
        root.configure(bg=self.key)
        root.attributes("-transparentcolor", self.key)
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.update_idletasks()
        self.hwnd = self.user.GetAncestor(root.winfo_id(), 2)
        style = self.user.GetWindowLongW(self.hwnd, -20)
        self.user.SetWindowLongW(self.hwnd, -20, (style & ~0x80) | 0x40000)
        for attribute, value in ((33, 1), (34, 0xfffffffe)):
            ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(w.HWND(self.hwnd), attribute,
                                                         ctypes.byref(w.DWORD(value)), 4)
        self.shape()
        root.geometry(f"+{max(0,(root.winfo_screenwidth()-self.width)//2)}+16")
        self.entry.focus_set()
        root.after(150, lambda: self.entry.focus_force() if not self.advanced and not self.panel.closing else None)

    def expand(self):
        if self.panel.busy:
            return
        self.pause()
        self.advanced = True
        self.user.SetWindowRgn(w.HWND(self.hwnd), None, True)
        self.options.pack_forget()
        self.frame.pack_forget()
        self.root.attributes("-transparentcolor", "")
        self.root.configure(bg=theme.BASE)
        self.root.overrideredirect(False)
        self.root.attributes("-topmost", False)
        self.back.pack(fill="x")
        self.panel.body.pack(fill="both")
        self.root.geometry("+60+45")
        self.panel.entry.focus_set()

    def style_gear(self, event):
        active = self.options.winfo_ismapped() or self.gear.focus_get() is self.gear
        hover = self.gear.winfo_containing(*self.gear.winfo_pointerxy()) is self.gear
        self.gear.configure(fg="#97f5d9" if active or hover else "#c7d1da")

    def settings(self):
        if self.panel.busy:
            return
        self.pause()
        if self.options.winfo_manager():
            self.options.pack_forget()
            self.entry.focus_set()
        else:
            self.note.pack_forget()
            self.voice_button.configure(text="Enable microphone" if self.muted else "Mute microphone")
            self.options.pack(fill="x", pady=(6,0))

    def save(self):
        from .preferences import save, snapshot
        from .config import load_config
        value = " ".join(self.wake.get().split())
        if not valid_phrase(value):
            return self.notify("Choose two to four short words, such as Hey Cursor.")
        path = self.panel.session.run.preferences
        config = self.panel.session.config
        voice = dict(config["voice"], wake_phrase=value)
        try:
            if path is None:
                raise ValueError()
            original = snapshot(path)
            saved = load_config(path) if original else config
            save(path, original, dict(saved, voice=dict(saved["voice"], wake_phrase=value)))
        except (ValueError, OSError):
            return self.notify("Could not save. Check advanced settings.")
        config["voice"], self.phrase = voice, value
        self.settings()
        self.notify(f"Try “{value}, open Paint”")

    def edited(self, *_):
        self.feedback_until = 0
        if self.text.get() and not self.spoken and not self.panel.busy:
            self.pause()
        self.note.pack_forget()
        self.refresh_icon()
        if self.text.get():
            self.placeholder.place_forget()
        else:
            self.placeholder.place(x=2, rely=.5, anchor="w")

    def pause(self):
        self.direct = False
        self.followups.clear()
        if self.ticket:
            self.ticket.set()
            self.ticket = None
        self.listening = False

    def converse(self):
        self.feedback_until = 0
        self.direct = True
        self.direct_until = monotonic() + IDLE_SECONDS

    def toggle_mic(self):
        self.pause()
        self.muted = not self.muted
        self.options.pack_forget()
        self.failed = False
        self.entry.focus_set()

    def voice_command(self, value):
        words = parakeet_cpu.command(value, self.phrase, direct=self.direct)
        if words is None:
            return
        if words.casefold() in ("mute", "mute microphone", "stop listening", "go to sleep"):
            self.pause()
            self.muted = True
            self.notify("Microphone muted", 1400)
            return
        if words.casefold() in ("stop", "cancel", "stop that", "cancel that"):
            self.pause()
            if self.panel.busy:
                self.panel.cancel()
            self.notify("Stopped", 1200)
            return
        if not words:
            self.converse()
        elif self.panel.busy or self.working or self.followups:
            if len(self.followups) < 3:
                self.followups.append(words)
                self.notify("Next   " + words[:65], 2000)
            else:
                self.notify("Three requests waiting. Please repeat that last one later.")
        else:
            self.submit(words)

    def available(self):
        return (not self.options.winfo_manager() and self.root.winfo_viewable()
                and (self.working or not self.text.get()) and store_apps._input_desktop())

    def poll(self):
        if self.panel.closing or self.lifetime.is_set():
            return
        self.root.after(60, self.poll)
        if self.advanced:
            return
        if self.working and not self.panel.busy:
            self.working = False
            self.entry.configure(state="normal")
            self.text.set("")
            summary = self.panel.summary.cget("text")
            detail = self.panel.detail.cget("text").split("\n")[0]
            if self.panel.stop.is_set() or self.panel.discard_result or summary == "Operation stopped":
                self.followups.clear()
            elif self.direct:
                self.converse()
            if not self.followups:
                if not detail or summary.endswith(" is open"):
                    self.feedback, self.feedback_until = summary, monotonic() + 1.65
                else:
                    self.notify((summary + "   " + detail)[:170], 3200)
            if self.panel.tool_offer or self.panel.file_choice:
                self.expand()
                return
        active = self.available()
        if not active or self.muted:
            self.pause()
        if self.direct and not self.working and monotonic() > self.direct_until:
            self.direct = False
            self.agent.previous = self.agent.last_window = None
        while not self.events.empty():
            ticket, stage, value = self.events.get()
            if stage == "failed":
                self.pause()
                self.failed = self.muted = True
                self.notify("Parakeet could not load. Type a command or click the mic to retry.")
            elif ticket is self.ticket and ticket is not None and not ticket.is_set():
                if stage == "ready":
                    self.listening = True
                elif stage == "speech":
                    self.listening = "Hearing you…"
                elif stage == "processing":
                    self.listening = "Transcribing locally…"
                elif stage == "overflow":
                    self.notify("Still catching up. Please repeat your last request.")
                elif stage == "device":
                    self.pause()
                    self.muted = True
                    self.notify("Check Windows microphone access and default input, then click the mic.")
                elif stage == "end":
                    self.ticket = None
                    self.listening = False
                elif stage == "text":
                    self.listening = True
                    self.voice_command(value)
        if self.followups and not self.panel.busy and not self.working:
            self.submit(self.followups.popleft())
        ready = active and not self.advanced and not self.muted
        if ready and self.ticket is None:
            if not self.thread or not self.thread.is_alive():
                self.thread = Thread(target=speech_loop, args=(self.panel.session.run, self.lifetime,
                                     self.requests, self.events), daemon=True)
                self.thread.start()
            self.ticket = Event()
            self.requests.put((self.hwnd, self.ticket))
        if not ready:
            self.pause()
        phase = self.panel.session.model_phase
        label = (phase[0] if self.panel.busy and phase else
                 "Working…   Esc to stop" if self.panel.busy else "Microphone off" if self.muted else
                 "Voice paused" if not active else "Starting Parakeet…" if not self.listening else
                 self.listening if isinstance(self.listening, str) else
                 "Listening for a command" if self.direct else f"Listening for “{self.phrase}”   ·   On device")
        hint = (self.listening if isinstance(self.listening, str) else
                self.feedback if monotonic() < self.feedback_until else
                "Listening…" if self.direct and self.listening else "Starting mic…" if ready and not self.listening
                else "Control computer")
        if self.working and monotonic() - self.started > .85:
            hint = ("Loading local AI…" if phase and self.panel.session.router is None
                    else self.agent.progress or "Working…")
            self.placeholder.place(x=0, rely=.5, anchor="w", relwidth=1)
            self.placeholder.configure(anchor="w")
        self.placeholder.configure(text=hint)
        self.refresh_icon()
        if self.root.title() != "Open Computer Use · " + label:
            self.root.title("Open Computer Use · " + label)

    def submit(self, spoken=None):
        p = self.panel
        if p.busy:
            return self.escape()
        foreground = self.user.GetForegroundWindow()
        if not foreground or (spoken is None and foreground != self.hwnd):
            return
        raw = spoken if spoken is not None else self.text.get().strip()
        if not raw:
            return
        text = normalize(raw)
        p.text.set(text)
        if spoken is not None:
            if not self.direct:
                self.converse()
            self.spoken = True
            try:
                self.text.set(raw)
            finally:
                self.spoken = False
        p.stop.clear()
        origin = self.hwnd
        action = p.navigation_action()
        def run():
            try:
                return self.agent.run(raw, origin, p.stop)
            except ProbeError as error:
                reason = str(error)
                if reason == "tabs_cancelled":
                    return "Stopped", "The window changed or you took control."
                if reason in ("canvas_missing", "canvas_occupied", "canvas_unverified"):
                    return "Check Paint", {
                        "canvas_missing": "Make the canvas and Pencil tool visible.",
                        "canvas_occupied": "I need a clear white canvas. I left the existing picture alone.",
                        "canvas_unverified": "I couldn't verify every stroke. Check the drawing."
                    }[reason]
                if reason in ("named_focus", "named_hidden", "launch_timeout"):
                    return "Window unavailable", "Check for a dialog or a different Windows desktop."
                if reason in ("no_router", "unavailable", "daemon_busy", "probe_busy", "router_unavailable"):
                    if action:
                        return None
                    return "Local AI unavailable", "Check Local AI models under the gear."
                if reason == "invalid_decision":
                    return "I couldn't plan that", "Please rephrase the request."
                raise
        def done(result):
            if result is not None:
                return p.message(*result)
            if action in ("Open Settings", "Read status", "Open site", "Open app", "Run tools",
                          "Open apps", "Switch app", "Run choice", "Open", "Open folder", "Show file"):
                if self.user.GetForegroundWindow() != self.hwnd:
                    self.entry.focus_force()
                return p.open_destination()
            if action:
                self.working = False
                self.entry.configure(state="normal")
                self.expand()
                return p.preview()
            p.message("No matching action", "I heard “" + raw[:90] + "”. Try naming the app and task.")
        self.working = True
        self.started = monotonic()
        self.agent.progress = ""
        self.refresh_icon()
        self.entry.selection_clear()
        self.entry.configure(state="readonly", readonlybackground=self.fill)
        p.dispatch(run, done, cancellable=True)

    def enter(self, event):
        if self.advanced:
            self.panel.enter(event)
        elif self.root.focus_get() == self.entry:
            self.submit()

    def escape(self, event=None):
        if self.advanced:
            return self.panel.cancel()
        self.pause()
        self.direct = False
        if self.panel.busy:
            self.panel.cancel()
        elif self.options.winfo_manager():
            self.settings()
        else:
            self.muted = True
            self.text.set("")
            self.notify("Paused. Click the mic to resume or type a command.")

    def close(self):
        self.lifetime.set()
        self.pause()
        self.requests.put(None)
        if self.thread:
            self.thread.join(timeout=1)
        self.panel.close()
