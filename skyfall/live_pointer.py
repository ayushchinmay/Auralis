"""Passive native pointer window. Only the automation host dispatches input."""
import ctypes as c
from ctypes import wintypes as w
from time import monotonic
from math import ceil
import tkinter as tk

from .cursor_preview import glide, ease
from .cursor_frames import FRAMES


class LivePointer:
    def __init__(self, root, scale):
        self.root = root
        self.user = c.WinDLL("user32", use_last_error=True)
        self.user.GetAncestor.restype = w.HWND
        dpi = min(FRAMES, key=lambda v: abs(v - scale*96))
        self.frames = [tk.PhotoImage(master=root, data=f, format="png") for f in FRAMES[dpi]]
        self.inset = ceil(14 * dpi / 96)
        self.popup = tk.Toplevel(root)
        self.popup.withdraw()
        self.popup.overrideredirect(True)
        self.popup.attributes("-transparentcolor", "#010203")
        self.widget = tk.Label(self.popup, bg="#010203", image=self.frames[0], bd=0, highlightthickness=0)
        self.widget.pack()
        self.popup.update_idletasks()
        self.hwnd = w.HWND(self.user.GetAncestor(w.HWND(self.popup.winfo_id()), 2))
        # WS_EX_NOACTIVATE | LAYERED | TOOLWINDOW | TRANSPARENT
        style = self.user.GetWindowLongW(self.hwnd, -20) | 0x080800A0
        self.user.SetWindowLongW(self.hwnd, -20, style)
        self.timer = self.position = None

    def hide(self):
        if self.timer:
            self.root.after_cancel(self.timer)
        self.timer = self.position = None
        self.user.ShowWindow(self.hwnd, 0)

    def park(self):
        self.root.update_idletasks()
        x = self.root.winfo_rootx() + self.root.winfo_width() + self.inset
        if x + self.frames[0].width() > self.root.winfo_screenwidth():
            x = self.root.winfo_rootx() - self.frames[0].width()
        self.move(x, self.root.winfo_rooty() + self.inset, idle=True)

    def move(self, x, y, idle=False):
        if self.timer:
            self.root.after_cancel(self.timer)
        start = self.position or (x - 34, y + 28)
        begin = monotonic()

        def frame():
            self.timer = None
            age = monotonic() - begin
            if age > .88 and not idle:
                self.park()
                return
            t = glide(min(1, age / .095))
            u = (age - .095) / .21
            press = ease(u / .32) - ease((u - .32) / .68)
            idx = 6 + round(8 * press) if u >= 0 else round(6 * t)
            self.widget.configure(image=self.frames[0 if idle and age >= .095 else idx])
            self.position = (round(start[0]+(x-start[0])*t), round(start[1]+(y-start[1])*t))
            self.user.SetWindowPos(self.hwnd, w.HWND(-1), self.position[0]-self.inset,
                                   self.position[1]-self.inset, self.frames[0].width(),
                                   self.frames[0].height(), 0x0050)
            if not idle or age < .095:
                self.timer = self.root.after(12 if age < .32 else 80, frame)
        frame()
