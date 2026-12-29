"""In-window cursor practice. No desktop input, target selection or overlay permissions."""
from math import ceil
from time import monotonic
import tkinter as tk

from . import theme
from .config import MOTION


def ease(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


def glide(t):
    """Same braking curve as NavigationPointer.Move.Position."""
    t = max(0, min(1, t))
    if .30 <= t <= .50:
        return (t - .15) / .60
    ramp = .30 if t < .30 else .50
    u = (t if t < .30 else 1-t) / ramp
    travel = ramp * u**3 * (1 - .5*u) / .60
    return travel if t < .30 else 1 - travel


class Preview:
    item = None

    def __init__(self, canvas, scale):
        from .cursor_frames import FRAMES
        self.canvas = canvas
        dpi = min(FRAMES, key=lambda value: abs(value - 96 * scale))
        self.scale = dpi / 96
        self.inset = ceil(14 * self.scale)
        self.images = [tk.PhotoImage(master=canvas, data=data, format="png") for data in FRAMES[dpi]]
        self.timer = None
        canvas.bind("<Destroy>", self.stop, add="+")
        canvas.bind("<Unmap>", self.stop, add="+")

    def stop(self, event=None):
        if self.timer is not None:
            self.canvas.after_cancel(self.timer)
            self.timer = None

    def draw(self, x, y, shine, pulse=1):
        press = ease(pulse / .32) - ease((pulse - .32) / .68)
        step = round(press * 8)
        index = 6 + step if step else round(6 * max(0, min(1, shine)))
        pos = round(x)-self.inset, round(y)-self.inset
        if self.item is None:
            self.item = self.canvas.create_image(*pos, anchor="nw", image=self.images[index], tags="assistant")
        else:
            self.canvas.coords(self.item, *pos)
            if index != self.index:
                self.canvas.itemconfigure(self.item, image=self.images[index])
            self.canvas.tag_raise(self.item)
        self.index = index

    def play(self, duration, paint):
        self.stop()
        self.canvas.delete("assistant")
        self.item = None
        start = monotonic()

        def frame():
            self.timer = None
            elapsed = monotonic()-start
            t = min(1, elapsed/duration) if duration else 1
            self.canvas.delete("ink")
            paint(t)
            if t < 1 and self.canvas.winfo_ismapped():
                # Match the native clock. After a late wake, skip the missed
                # frame instead of drawing twice a millisecond apart.
                now = monotonic()-start
                due = min(duration, (int(now*60 + .5) + 1) / 60)
                self.timer = self.canvas.after(max(1, ceil(1000*(due-now))), frame)
        frame()

    def practice(self, motion):
        """Demonstrate a single menu hop, then wait indefinitely for the user to stop."""
        c, s = self.canvas, self.scale
        w, h = c.winfo_width(), c.winfo_height()
        c.delete("all")
        y = h / 2
        for offset in (-5, 0, 5):
            x = w * .15
            top = y + offset*s
            c.create_oval(x-1.5*s, top-1.5*s, x+1.5*s, top+1.5*s, fill=theme.TEXT, outline="")
        c.create_line(w*.27, y, w*.50, y, fill=theme.MUTED, width=s, arrow="last")
        c.create_rectangle(w*.56, 6*s, w-10*s, h-6*s, fill=theme.SELECTED, outline="")
        c.create_text(w*.75, y, text="More tools", fill=theme.TEXT, font=("Segoe UI", 10))

        def paint(t):
            fraction = (t-.18)/.56
            u = glide(fraction)
            shine = ease(fraction/.36) - ease((fraction-.46)/.54)
            self.draw(w*(.15+.43*u), y-5*s-min(.018*w*.43, 6*s)*4*u*(1-u), shine, (t-.74)/.26)

        # Stretch the one hop for practice. The lesson never advances by itself.
        self.play(1.0 * MOTION[motion], paint)
