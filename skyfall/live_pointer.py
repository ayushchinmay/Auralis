"""Passive native pointer window. Only the automation host dispatches input."""
import ctypes as c
from ctypes import wintypes as w
from time import monotonic
from math import ceil, hypot, sqrt
import tkinter as tk

from .cursor_preview import glide, ease
from .cursor_frames import FRAMES


def trajectory(start, end, elapsed):
    """A short arc with a longer braking phase. Nearby targets get shorter moves."""
    dx, dy = end[0]-start[0], end[1]-start[1]
    distance = hypot(dx, dy)
    duration = min(.57, .105 + .012 * sqrt(distance))
    t = glide(min(1., elapsed / duration))
    offset = 4*t*(1-t)*min(.095, 54 / max(1., distance))
    return (round(start[0]+dx*t-dy*offset), round(start[1]+dy*t+dx*offset)), elapsed-duration


def _key_sprite(root, data):
    """Recover alpha from two Tk composites, then paint only opaque RGB.

    Windows matches one exact color. Blending even a faint shadow onto the
    key would leave a near-black disk. Keep the source PNGs for other users.
    """
    src = tk.PhotoImage(master=root, data=data, format="png")
    width, height = src.width(), src.height()

    def composite(color):
        bg = tk.PhotoImage(master=root, width=width, height=height)
        bg.put(color, to=(0, 0, width, height))
        root.tk.call(str(bg), "copy", str(src))
        return root.tk.call(str(bg), "data", "-format", "ppm")[-3*width*height:]

    black, white = composite("black"), composite("white")
    ppm = bytearray(f"P6\n{width} {height}\n255\n".encode())
    for i in range(0, len(black), 3):
        alpha = 255 - (white[i] - black[i])
        if alpha < 128:
            ppm.extend((1, 2, 3))
        else:
            ppm.extend(min(255, v*255//alpha) for v in black[i:i+3])
    return tk.PhotoImage(master=root, data=bytes(ppm), format="ppm")


class LivePointer:
    def __init__(self, root, scale):
        self.root = root
        self.user = c.WinDLL("user32", use_last_error=True)
        self.user.GetAncestor.restype = w.HWND
        dpi = min(FRAMES, key=lambda v: abs(v - scale*96))
        self.frames = [_key_sprite(root, f) for f in FRAMES[dpi]]
        self.inset = ceil(14 * dpi / 96)
        self.popup = tk.Toplevel(root)
        self.popup.title("Open Computer Use pointer")
        self.popup.withdraw()
        self.popup.overrideredirect(True)
        self.popup.attributes("-transparentcolor", "#010203")
        self.widget = tk.Label(self.popup, bg="#010203", image=self.frames[0], bd=0, highlightthickness=0)
        self.widget.pack()
        self.popup.update_idletasks()
        self.hwnd = w.HWND(self.user.GetAncestor(w.HWND(self.popup.winfo_id()), 2))
        style = self.user.GetWindowLongW(self.hwnd, -20) | 0x080800A0
        self.user.SetWindowLongW(self.hwnd, -20, style)
        self.timer = self.position = None

    def _show(self, idx):
        self.widget.configure(image=self.frames[idx])
        self.user.SetWindowPos(self.hwnd, w.HWND(-1), self.position[0]-self.inset,
                               self.position[1]-self.inset, self.frames[0].width(),
                               self.frames[0].height(), 0x0050)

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

    def move(self, x, y, arrived=None, *, idle=False):
        if self.timer:
            self.root.after_cancel(self.timer)
        start = self.position or (x - 34, y + 28)
        begin = monotonic()

        def frame():
            self.timer = None
            self.position, dwell = trajectory(start, (x, y), monotonic() - begin)
            press = ease(dwell / .085) - ease((dwell - .085) / .18)
            idx = 0 if idle else 6 + round(8*press)
            self._show(idx)
            if arrived is not None and dwell >= .045:
                arrived.set()
            if dwell < (0 if idle else .27):
                self.timer = self.root.after(12, frame)
            elif not idle:
                # Rest smoothly at the last acted location so the next move is short and fluid.
                self._show(0)
        frame()
