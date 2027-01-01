"""The Windows command bar owns the only top-level window."""
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
from queue import SimpleQueue
from threading import Event, Thread
import tkinter as tk
from time import monotonic, strftime


def _bar_trace(event, text):
    path = os.environ.get("OCU_TRACE_LOG")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": strftime("%H:%M:%S"), "event": event, "characters": len(str(text))}, ensure_ascii=False) + "\n")
    except OSError:
        pass

from . import theme
from .voice import speech_loop
from .activation import Conversation
from .config import load_config
from .runner import Launcher, launch_name


def speech_pack():
    base = Path(__file__).resolve().parent.parent
    bundled = base / "runtime" / "speech"
    return bundled if bundled.is_dir() else base / "artifacts" / "runs" / "parakeet-cpu"


class DesktopBar:
    def __init__(self, root, *, pack=None, preview=False):
        self.root = root
        root.withdraw()
        self.preview = preview
        root.title("Auralis Preview" if preview else "Auralis")
        self.user = c.WinDLL("user32")
        self.user.GetAncestor.argtypes = (w.HWND, w.UINT)
        self.user.GetAncestor.restype = w.HWND
        self.scale = max(1, self.user.GetDpiForWindow(w.HWND(root.winfo_id())) / 96)
        self.width, self.height = self.px(368), self.px(48)
        self.key, self.fill = "#010203", "#20252e"
        self.pack = pack or speech_pack()
        self.events, self.requests = SimpleQueue(), SimpleQueue()
        if preview:
            from .preview import Preview
            self.launcher = Preview(self.events, general=True)
        else:
            self.launcher = Launcher(self.events)
        self.model_label = "Starting local AI…" if preview else ""
        self.step = ""
        self.pointer = None
        self.esc_down = False
        self.last_escape = 0.0
        self.submitted = ""
        self.spoken_launch = None
        self.lifetime, self.ticket = Event(), None
        self.thread = self.clear_note = self.leave_timer = None
        self.voice_status = ""
        self.until = 0
        self.mic_ready = False
        self.conversation = None
        if preview:
            config = load_config(Path(__file__).resolve().parent.parent / "config.yaml")
            self.conversation = Conversation(config["voice"]["wake_phrase"])
        self.text = tk.StringVar(root)
        root.configure(bg=self.key)
        root.overrideredirect(True)
        root.attributes("-transparentcolor", self.key)
        root.attributes("-topmost", True)
        root.resizable(False, False)

        self.surface = tk.Canvas(root, width=self.width, height=self.height,
                                 bd=0, highlightthickness=0, bg=self.key)
        self.surface.pack()
        self.rings = [self.ring(color) for color in ("#5b6877", "#68d9bc")]
        self.outline = self.surface.create_image(0, 0, image=self.rings[0], anchor="nw")
        self.gear = self.icon("\ue713", self.settings, 17)
        self.gear.place(x=self.px(25), rely=.5, anchor="center", width=self.px(30), height=self.px(30))
        self.surface.create_line(self.px(47), self.px(14), self.px(47), self.px(34), fill="#434e5f")
        self.entry = tk.Entry(self.surface, textvariable=self.text, bg=self.fill, fg="#fafafa",
                              relief="flat", bd=0, highlightthickness=0, insertwidth=1,
                              insertbackground="#f4f4f4", selectbackground="#32676e",
                              font=("Segoe UI", -self.px(15)))
        self.entry.place(x=self.px(58), rely=.5, anchor="w", width=self.width-self.px(139))
        self.placeholder = tk.Label(self.entry, fg="#c3cbd9", bd=0, padx=0, pady=0, bg=self.fill,
                                    font=("Segoe UI", -self.px(15)))
        self.placeholder.bind("<Button-1>", lambda e: self.entry.focus_set())
        self.mic = self.icon("\ue720", self.primary, 18)
        self.mic.place(x=self.width-self.px(46), rely=.5, anchor="center", width=self.px(30), height=self.px(30))
        self.exit = self.icon("\ue711", self.close, 11)
        self.note = tk.Label(root, anchor="w", justify="left", padx=self.px(13), pady=self.px(9),
                             bg=theme.SURFACE, fg=theme.TEXT, font=("Segoe UI", -self.px(13)),
                             wraplength=self.width-self.px(32))
        self.windows = tk.Listbox(root, bg=theme.SURFACE, fg=theme.TEXT,
                                  font=("Segoe UI", -self.px(13)), activestyle="none", takefocus=False,
                                  selectbackground=theme.SELECTED, selectforeground=theme.TEXT,
                                  bd=0, highlightthickness=0, exportselection=False)
        self.options = tk.Frame(root, bg=theme.SURFACE, padx=self.px(14), pady=self.px(12))
        self.build_options()
        self.text.trace_add("write", self.edited)
        self.surface.bind("<Button-1>", self.start_drag)
        self.surface.bind("<B1-Motion>", self.drag)
        root.bind("<Enter>", self.reveal)
        root.bind("<Leave>", self.hide_later)
        root.bind("<Control-comma>", self.settings)
        root.bind("<Escape>", self.escape)
        self.entry.bind("<Return>", self.submit)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()
        # Dock at bottom-center above the taskbar so the bar never covers browser tabs, address bars, or app toolbars.
        bar_y = max(0, root.winfo_screenheight() - self.height - self.px(136)) if self.preview else self.px(14)
        root.geometry(f"{self.width}x{self.height}+{max(0,(root.winfo_screenwidth()-self.width)//2)}+{bar_y}")
        root.update_idletasks()
        self.hwnd = self.user.GetAncestor(root.winfo_id(), 2)
        for attr, value in ((33, 1), (34, 0xfffffffe)):
            c.WinDLL("dwmapi").DwmSetWindowAttribute(w.HWND(self.hwnd), attr, c.byref(w.DWORD(value)), 4)
        self.shape()
        root.deiconify()
        self.entry.focus_set()
        root.after(40, self.poll)
        root.after(100, self.launcher.prepare)
        if self.preview:
            from .live_pointer import LivePointer
            self.pointer = LivePointer(root, self.scale)
            self.pointer.park()
            if (self.pack / "encoder.int8.onnx").is_file() and os.environ.get("OCU_NO_MIC") != "1":
                self.toggle_voice(idle=True)
        self._auto_queue = []
        self._auto_typing = False
        self._auto_file = os.environ.get("OCU_AUTO_INPUT_FILE")
        if self._auto_file:
            root.after(800, self._poll_auto_input)

    def _poll_auto_input(self):
        if self._auto_file and not self._auto_typing and not self.launcher.current:
            if self.preview and self.model_label == "Starting local AI…":
                self.root.after(500, self._poll_auto_input)
                return
            try:
                p = Path(self._auto_file)
                if p.is_file():
                    lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
                    if lines:
                        p.write_text("\n".join(lines[1:]) + ("\n" if len(lines) > 1 else ""), encoding="utf-8")
                        self._auto_type_and_submit(lines[0])
                        self.root.after(400, self._poll_auto_input)
                        return
            except OSError:
                pass
        self.root.after(2600 if self._auto_file else 700, self._poll_auto_input)

    def _auto_type_and_submit(self, phrase):
        self._auto_typing = True
        self.text.set("")
        def step(i=0):
            if i <= len(phrase):
                self.text.set(phrase[:i])
                self.entry.icursor("end")
                self.root.after(22, lambda: step(i + 1))
            else:
                self._auto_typing = False
                self.root.after(450, self.submit)
        step(1)

    def icon(self, glyph, action, size):
        b = tk.Button(self.surface, text=glyph, command=action, font=("Segoe MDL2 Assets", -self.px(size)),
                      cursor="hand2", relief="flat", border=0, highlightthickness=0,
                      takefocus=True, bg=self.fill, activebackground="#303b48",
                      activeforeground=theme.ACCENT, fg="#ced7e4")
        b.bind("<Return>", lambda e: b.invoke())
        return b

    def px(self, size):
        return round(self.scale * size)

    def ring(self, edge):
        # Only paint the rounded ends pixel by pixel. The middle is one solid strip per row.
        h, width = self.height, self.width
        photo = tk.PhotoImage(master=self.root, width=width, height=h)
        radius, thickness = h / 2, self.scale * 1.45
        a, b = bytes.fromhex(edge[1:]), bytes.fromhex(self.fill[1:])

        def color(distance):
            if distance < 0:
                return self.key
            if distance > thickness + .5:
                return self.fill
            mix = min(1, thickness + .5 - distance)
            return "#" + bytes(round(x * mix + y * (1 - mix)) for x, y in zip(a, b)).hex()

        rows = []
        for y in range(h):
            dy = y + .5 - radius
            cap = [color(radius - ((radius - x - .5) ** 2 + dy ** 2) ** .5) for x in range(h // 2)]
            rows.append("{" + " ".join(cap + [color(radius - abs(dy))] * (width - 2*len(cap)) + cap[::-1]) + "}")
        photo.put(" ".join(rows))
        return photo

    def shape(self, extra=None):
        # Clip the native wrapper as well as the Tk canvas to remove the rectangular DWM edge.
        gdi = c.WinDLL("gdi32")
        gdi.CreateRoundRectRgn.restype = w.HANDLE
        width, h = self.width, self.height
        pill = gdi.CreateRoundRectRgn(0, 0, width + 1, h + 1, h, h)
        if extra is not None:
            extra.pack(fill="x", pady=(self.px(5), 0))
            self.root.update_idletasks()
            top = h + self.px(5)
            h = top + extra.winfo_reqheight()
            r = self.px(20)
            panel = gdi.CreateRoundRectRgn(0, top, width + 1, h + 1, r, r)
            if panel:
                gdi.CombineRgn(w.HANDLE(pill), w.HANDLE(pill), w.HANDLE(panel), 2)
                gdi.DeleteObject(w.HANDLE(panel))
        # Keep long responses and the options panel above the bottom of the monitor.
        y = self.root.winfo_y()
        lower = self.root.winfo_screenheight() - self.px(52)
        if extra is None and getattr(self, "_panel_origin", None) is not None:
            self.root.geometry(f"{width}x{h}+{self.root.winfo_x()}+{self._panel_origin}")
            self._panel_origin = None
        elif extra is not None and y > 0 and y + h > lower:
            if getattr(self, "_panel_origin", None) is None:
                self._panel_origin = y
            self.root.geometry(f"{width}x{h}+{self.root.winfo_x()}+{max(0, lower-h)}")
        else:
            self.root.geometry(f"{width}x{h}")
        self.root.update_idletasks()
        if pill and not self.user.SetWindowRgn(w.HWND(self.hwnd), w.HANDLE(pill), True):
            gdi.DeleteObject(w.HANDLE(pill))

    def reveal(self, event=None):
        if self.leave_timer:
            self.root.after_cancel(self.leave_timer)
            self.leave_timer = None
        self.exit.place(x=self.width-self.px(20), rely=.42, anchor="center",
                        width=self.px(20), height=self.px(20))

    def hide_later(self, event):
        if not self.leave_timer:
            self.leave_timer = self.root.after(125, self.hide_exit)

    def hide_exit(self):
        self.leave_timer = None
        if not self.root.winfo_containing(*self.root.winfo_pointerxy()):
            self.exit.place_forget()

    def start_drag(self, event):
        self.offset = event.x, event.y
        self.entry.focus_set()

    def drag(self, event):
        self._panel_origin = None
        x, y = self.offset
        # Support multi-monitor layouts where secondary displays sit left of or above primary (0, 0).
        vx = self.user.GetSystemMetrics(76)
        vy = self.user.GetSystemMetrics(77)
        vw = self.user.GetSystemMetrics(78) or self.root.winfo_screenwidth()
        vh = self.user.GetSystemMetrics(79) or self.root.winfo_screenheight()
        nx = max(vx, min(vx + vw - self.width, event.x_root - x))
        ny = max(vy, min(vy + vh - self.height, event.y_root - y))
        self.root.geometry(f"+{nx}+{ny}")
        if self.pointer:
            self.pointer.park()

    def build_options(self):
        def row(text, color, size):
            tk.Label(self.options, text=text, bg=theme.SURFACE, fg=color, anchor="w",
                     font=("Segoe UI", -self.px(size))).pack(fill="x")
        if self.preview:
            self.model_info = tk.StringVar(self.root, value=self.model_label)
            tk.Label(self.options, textvariable=self.model_info, bg=theme.SURFACE, fg=theme.ACCENT,
                     font=("Segoe UI Semibold", -self.px(13)), anchor="w").pack(fill="x")
            row(f"Say “{self.conversation.phrase}” or tap the mic.", theme.MUTED, 12)
            row("Double Esc stops a running request.", theme.MUTED, 12)
            self.vision = tk.BooleanVar(self.root, value=False)
            tk.Checkbutton(self.options, text="Double-check named buttons visually", variable=self.vision,
                           fg=theme.TEXT, bg=theme.SURFACE, activeforeground=theme.ACCENT,
                           activebackground=theme.SURFACE, selectcolor=theme.SELECTED,
                           bd=0, highlightthickness=0, font=("Segoe UI", -self.px(13)),
                           anchor="w").pack(fill="x", pady=self.px(3))
            self.inspect_only = tk.BooleanVar(self.root, value=False)
            tk.Checkbutton(self.options, text="Explain only · no desktop actions", variable=self.inspect_only,
                           fg=theme.TEXT, bg=theme.SURFACE, activeforeground=theme.ACCENT,
                           activebackground=theme.SURFACE, selectcolor=theme.SELECTED,
                           bd=0, highlightthickness=0, font=("Segoe UI", -self.px(13)),
                           anchor="w").pack(fill="x", pady=self.px(3))
            row("Screen tasks use images on this PC.", theme.MUTED, 12)
        row("Voice input", theme.TEXT, 15)
        row("On this PC  ·  English  ·  Parakeet", theme.MUTED, 13)
        self.voice_button = tk.Button(self.options, bg=theme.SELECTED, fg=theme.ACCENT, relief="flat",
                                      activebackground=theme.HOVER, activeforeground=theme.TEXT,
                                      command=self.toggle_voice, cursor="hand2", pady=self.px(5),
                                      font=("Segoe UI Semibold", -self.px(13)))
        self.voice_button.pack(fill="x", pady=self.px(8))
        row("Esc stops listening     ·     Ctrl+, for settings", theme.MUTED, 12)

    def clear(self):
        if self.clear_note:
            self.root.after_cancel(self.clear_note)
            self.clear_note = None
        if self.options.winfo_manager() or self.note.winfo_manager() or self.windows.winfo_manager():
            self.windows.pack_forget()
            self.options.pack_forget()
            self.note.pack_forget()
            self.shape()

    def notify(self, message, delay=5500):
        _bar_trace("bar_notify", message)
        self.clear()
        self.note.configure(text=message)
        self.shape(self.note)
        self.clear_note = self.root.after(delay, self.clear)

    def show_windows(self, titles):
        self.clear()
        self.windows.delete(0, "end")
        for title in titles:
            label = " ".join(title.split())
            self.windows.insert("end", "   " + (label if len(label) <= 42 else label[:27] + "…" + label[-14:]))
        self.windows.configure(height=min(len(titles), 8))
        self.shape(self.windows)
        self.clear_note = self.root.after(14000, self.clear)

    def settings(self, event=None):
        was_open = self.options.winfo_manager()
        self.clear()
        if was_open:
            self.entry.focus_set()
        else:
            self.shape(self.options)
            self.voice_button.focus_set()
        return "break"

    def refresh(self):
        if self.preview:
            state = "Mic ready" if self.mic_ready else ("Mic starting" if self.ticket else "Mic off")
            self.root.title("Auralis Preview · " + self.model_label + " · " + state)
        typed, active = bool(self.text.get().strip()), self.ticket is not None
        running = bool(self.launcher.current)
        self.mic.configure(text="\ue71a" if running else "\ue74a" if typed else "\ue720",
                           fg=theme.ACCENT if typed or active else "#ced7e4")
        self.surface.itemconfigure(self.outline, image=self.rings[int(typed or active or running)])
        self.voice_button.configure(text="Stop listening" if active else "Start listening")
        if self.text.get():
            self.placeholder.place_forget()
        else:
            ready = "Control computer"
            if self.preview and self.model_label == "Starting local AI…":
                ready = self.model_label
            self.placeholder.configure(text=self.step if running else self.voice_status or ready)
            self.placeholder.place(x=3, rely=.5, anchor="w")

    def edited(self, *_):
        self.clear()
        if self.text.get():
            if not getattr(self, "_auto_typing", False):
                self.launcher.cancel()
        if self.text.get() and self.ticket:
            if self.conversation:
                self.conversation.idle()
            else:
                self.mute()
        self.refresh()

    def primary(self):
        if self.launcher.current:
            self.escape()
        elif self.text.get().strip():
            self.submit()
        elif self.ticket and self.conversation and not self.conversation.active:
            self.conversation.activate()
            self.voice_status = self.conversation.status
            self.refresh()
        else:
            self.toggle_voice()

    def toggle_voice(self, idle=False):
        self.clear()
        if self.ticket:
            self.mute()
            return
        if self.text.get().strip():
            self.notify("Finish your typed request first. Esc clears it.")
            return
        if not (self.pack / "encoder.int8.onnx").is_file():
            self.notify("Local speech files are missing. You can still type.")
            return
        self.entry.focus_set()
        self.ticket = Event()
        if self.conversation:
            if idle:
                self.conversation.idle()
            else:
                self.conversation.activate()
        self.voice_status = "Starting local speech…"
        self.until = monotonic() + 30
        self.refresh()
        self.start_decoder()
        self.requests.put((self.hwnd, self.ticket))

    def start_decoder(self):
        if not self.thread or not self.thread.is_alive():
            self.thread = Thread(target=speech_loop, args=(self.pack, self.lifetime, self.requests, self.events),
                                 daemon=True)
            self.thread.start()

    def mute(self):
        self.spoken_launch = None
        if self.preview:
            self.launcher.pending = None
        if self.ticket:
            self.ticket.set()
        self.ticket = None
        self.mic_ready = False
        if self.conversation:
            self.conversation.idle()
            self.launcher.agent.memory.clear()
            self.launcher.context.clear()
            self.launcher.agent.receipt = None
        self.voice_status = ""
        self.refresh()

    def poll(self):
        if self.preview and self.launcher.current:
            down = self.user.GetAsyncKeyState(27) < 0
            if down and not self.esc_down:
                now = monotonic()
                if now - self.last_escape < .48:
                    self.escape()
                self.last_escape = now
            self.esc_down = down
        while not self.events.empty():
            ticket, stage, value = self.events.get()
            if stage == "model":
                self.model_label = "Local AI  ·  " + value if value else "Local AI unavailable"
                self.model_info.set(self.model_label)
                self.refresh()
                continue
            if stage == "point":
                if ticket is self.launcher.current and not ticket.is_set():
                    if self.pointer is None:
                        from .live_pointer import LivePointer
                        self.pointer = LivePointer(self.root, self.scale)
                    self.pointer.move(*value)
                continue
            if stage == "progress":
                if ticket is self.launcher.current and not ticket.is_set():
                    self.step = value
                    if self.preview and self.note.winfo_manager():
                        self.note.configure(text=value)
                    self.refresh()
                continue
            if stage == "launch":
                if ticket is not self.launcher.current or ticket.is_set():
                    continue
                self.launcher.current = None
                ok, message = value
                if self.preview and ticket is self.spoken_launch:
                    self.spoken_launch = None
                    follow = self.launcher.take_followup(ticket, ok)
                    if follow and self.ticket and not self.ticket.is_set() and not self.text.get():
                        self.launcher.start(follow)
                        self.step = "Working…"
                        self.refresh()
                        continue
                draft, self.submitted = self.submitted, ""
                if not ok and draft and not self.text.get():
                    self.text.set(draft)
                    self.entry.icursor("end")
                self.until = monotonic() + 30
                if self.conversation and self.ticket and not draft and self.conversation.deadline:
                    self.conversation.activate()
                    self.voice_status = self.conversation.status
                if not self.options.winfo_manager():
                    if ok and isinstance(message, list):
                        self.show_windows(message)
                    else:
                        self.notify(message, min(24000, max(2400 if ok else 5500, 55 * len(message))))
                self.refresh()
                continue
            if stage == "failed":
                if self.ticket:
                    self.mute()
                    self.notify("Couldn’t start local speech. Click the mic to retry.")
                continue
            if ticket is not self.ticket or not ticket or ticket.is_set():
                continue
            if stage == "ready":
                self.mic_ready = True
            if (stage == "speech" and self.preview and self.launcher.current
                    and self.launcher.current is not self.spoken_launch and self.conversation.active):
                # Revoke ongoing input on speech onset, before recognition catches up.
                self.launcher.cancel()
                self.launcher.pending = None
                self.submitted = ""
                self.conversation.activate()
                self.notify("Interrupted by speech.", 1000)
            if stage in ("device", "end"):
                self.mute()
                self.notify("Microphone disconnected. Check Windows microphone access.")
            elif stage in ("overflow", "too_long"):
                self.notify("Missed that request. Please repeat it in a shorter sentence.")
                self.voice_status = "Listening…"
            elif stage == "text":
                if self.conversation:
                    value = self.conversation.accept(value or "", bool(self.launcher.current))
                    self.voice_status = self.conversation.status
                    if not value or (self.text.get() and value != "stop"):
                        self.refresh()
                        continue
                self.voice_status = "Listening…"
                if value:
                    _bar_trace("bar_voice", value)
                    self.submit(spoken=value)
                else:
                    self.notify("I didn’t catch that. I’m still listening.")
            else:
                if self.conversation and not self.conversation.active:
                    self.voice_status = self.conversation.status
                else:
                    self.voice_status = {"speech": "Hearing you…", "processing": "Transcribing locally…",
                                         "ready": "Listening…"}.get(stage, "Listening…")
            self.until = monotonic() + 30
            self.refresh()
        if self.conversation and self.ticket and not self.conversation.active and self.voice_status == "Listening…":
            self.voice_status = self.conversation.status
            self.refresh()
        if (not self.conversation and not self.launcher.current and self.ticket and self.voice_status in ("Listening…", "Starting local speech…")
                and monotonic() >= self.until):
            self.mute()
            self.notify("Microphone off", 1400)
        self.root.after(16 if self.launcher.current else 40, self.poll)

    def submit(self, event=None, *, spoken=None):
        request = (self.text.get() if spoken is None else spoken).strip()
        if not request:
            return "break"
        _bar_trace("bar_input", request)
        from .activation import emergency
        if emergency(request):
            self.spoken_launch = None
            if self.preview:
                self.launcher.pending = None
            self.escape()
            return "break"
        name = request if self.preview else launch_name(request)
        if not name:
            self.notify("Try Open followed by an app name or a full HTTPS address.")
            return "break"
        if self.launcher.current:
            if not (self.preview and spoken):
                self.notify("A request is already waiting. Ask again after it finishes.")
                return "break"
            if self.launcher.current is self.spoken_launch and self.launcher.defer(self.launcher.current, request):
                self.notify("Waiting for the app to open…")
                return "break"
            self.launcher.cancel()
        self.submitted = request if spoken is None else ""
        self.text.set("")
        self.clear()
        self.step = "Working…" if self.preview else "Opening app…"
        self.last_escape = 0.0
        if self.preview:
            self.launcher.visual_check = self.vision.get()
            self.launcher.inspect_only = self.inspect_only.get()
        self.launcher.start(name)
        self.spoken_launch = self.launcher.current if self.preview and spoken and launch_name(name) else None
        if self.preview:
            self.notify(request[:105], 12000)
        else:
            self.notify("Opening " + name[:75] + "…")
        self.refresh()
        return "break"

    def escape(self, event=None):
        if self.launcher.current:
            self.launcher.cancel()
            self.submitted = ""
            if self.preview and self.conversation and self.ticket and not self.ticket.is_set():
                # Keep wake-phrase listening alive so "Hey cursor" works right after "stop".
                self.conversation.idle()
                self.voice_status = self.conversation.status
                self.refresh()
            else:
                self.mute()
            self.notify("Stopped. Actions already sent to Windows may still finish.", 2400)
            return "break"
        if self.options.winfo_manager():
            self.clear()
            self.entry.focus_set()
        elif self.preview and self.conversation and self.ticket and not self.ticket.is_set():
            # Reset to wake-phrase standby instead of killing the microphone on "stop".
            self.clear()
            self.text.set("")
            self.conversation.idle()
            self.voice_status = self.conversation.status
            self.refresh()
            self.notify("Listening for “" + self.conversation.phrase + "”.", 1600)
        else:
            self.mute()
            self.clear()
            self.text.set("")
        return "break"

    def close(self):
        self.mute()
        self.launcher.close()
        self.lifetime.set()
        self.requests.put(None)
        if self.pointer:
            self.pointer.hide()
        self.root.destroy()


def launch(*, preview=False):
    c.WinDLL("user32").SetProcessDPIAware()
    root = tk.Tk()
    bar = DesktopBar(root, preview=True) if preview else DesktopBar(root)
    root.mainloop()
    if bar.launcher.thread:
        bar.launcher.thread.join(timeout=2)
    if bar.thread:
        bar.thread.join(timeout=2)
