"""Paused video inspection with no playback or output file."""
from threading import Event
import tkinter as tk
from tkinter import filedialog

from .panel import BG, FONT, GRAY, GREEN, INK, MINT
from .ollama import ProbeError
from .video import decode, snapshot


class VideoDialog:
    def __init__(self, panel, color):
        self.panel = panel
        self.stop = Event()
        self.busy = self.closing = False
        self.raw = self.frame = self.match = self.image = None
        self.win = w = tk.Toplevel(panel.root, bg=BG, padx=22, pady=18)
        w.title("Open Computer Use  /  Video")
        w.transient(panel.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Escape>", self.cancel)
        panel.label(w, "Find a video frame", 17, INK, True).pack(fill="x")
        panel.label(w, "Local preview  ·  MP4/H.264 up to 8 MiB  ·  No audio", 10, GRAY).pack(fill="x")
        top = tk.Frame(w, bg=BG)
        top.pack(fill="x", pady=12)

        def button(row, text, command, primary=False):
            item = tk.Button(row, text=text, command=command, relief="flat", padx=12, pady=6,
                             bg=GREEN if primary else MINT, fg="white" if primary else INK,
                             font=(FONT, 10, "bold"))
            item.pack(side="left", padx=3)
            return item

        self.pick = button(top, "Choose MP4…", self.choose, True)
        self.color = tk.StringVar(w, color)
        self.options = tk.OptionMenu(top, self.color, "red", "green", "blue", command=self.changed)
        self.options.configure(bg="white", relief="flat", width=7, highlightthickness=0)
        self.options.pack(side="left", padx=6)
        self.find = button(top, "Find first match", self.search)
        self.canvas = tk.Canvas(w, width=480, height=270, highlightthickness=0, bg="#15202b")
        self.canvas.pack()
        self.status = panel.label(w, "", 11, INK, True, wraplength=480)
        self.status.pack(fill="x", pady=(10, 2))
        panel.label(w, "Search limit  ·  60 seconds or 1,800 frames", 10, GRAY).pack(fill="x")
        row = tk.Frame(w, bg=BG)
        row.pack(fill="x", pady=(12, 0))
        self.prev = button(row, "Previous", lambda: self.step(-1))
        self.next = button(row, "Next", lambda: self.step(1))
        self.first = button(row, "First match", lambda: self.render(self.match))
        button(row, "Close", self.close)
        w.bind("<Left>", lambda e: self.prev.invoke())
        w.bind("<Right>", lambda e: self.next.invoke())
        self.clear("Choose a trusted local video.")
        w.grab_set()

    def controls(self):
        for item, enabled in ((self.pick, True), (self.options, True), (self.find, self.raw is not None),
                              (self.prev, self.frame and self.frame.number > 0),
                              (self.next, self.frame and self.frame.number < 1799),
                              (self.first, self.match is not None)):
            item.configure(state="normal" if enabled and not self.busy else "disabled")

    def clear(self, message):
        self.canvas.delete("all")
        self.frame = self.match = self.image = None
        self.status.configure(text=message)
        self.controls()

    def changed(self, color):
        if self.raw is not None:
            self.clear(f"Ready to search for {color}.")

    def choose(self):
        path = filedialog.askopenfilename(parent=self.win, filetypes=[("MP4", "*.mp4")])
        if path:
            self.raw = None
            self.search(path)

    def search(self, path=None):
        self.clear("Searching…")
        self.submit(self.color.get(), path)

    def step(self, delta):
        self.submit(self.frame.number+delta)

    def render(self, frame):
        self.image = tk.PhotoImage(master=self.win, data=frame.ppm, format="PPM")
        self.canvas.delete("all")
        self.canvas.create_image(240, 135, image=self.image)
        self.frame = frame
        self.status.configure(text=f"Paused  ·  {frame.timecode}  ·  Frame {frame.number+1}")
        self.controls()

    def submit(self, query, path=None):
        self.busy = True
        self.controls()
        self.stop.clear()
        raw, stop = self.raw, self.stop
        self.status.configure(text="Reading video…  Esc to cancel")

        def read():
            data = snapshot(path) if path else raw
            try:
                return data, decode(data, query, stop)
            except ProbeError as error:
                if str(error) == "video_missing":
                    return data, None
                raise

        future = self.panel.executor.submit(read)

        def poll():
            if not future.done():
                self.win.after(15, poll)
                return
            self.busy = False
            if self.closing:
                self.close()
                return
            if stop.is_set():
                self.cancel()
                return
            if error := future.exception():
                message = "Cannot read this video. Check its format, location and size."
                if str(error) == "video_timeout":
                    message = "Search timed out. Try a shorter clip."
                self.status.configure(text=message)
                self.controls()
                return
            self.raw, frame = future.result()
            if frame is None:
                message = "End of preview." if type(query) is int else f"No dominant {query} frame found."
                self.status.configure(text=message)
                self.controls()
                return
            if type(query) is str:
                self.match = frame
            self.render(frame)

        self.win.after(15, poll)

    def cancel(self, event=None):
        self.stop.set()
        self.raw = None
        self.clear("Preview discarded.")

    def close(self):
        self.closing = True
        self.cancel()
        if self.busy:
            return
        self.win.destroy()
        self.color = None
        self.panel.video = None
        self.panel.busy = False
        if self.panel.closing:
            self.panel.root.after_idle(self.panel.close)
        else:
            self.panel.reset()
            self.panel.controls()
