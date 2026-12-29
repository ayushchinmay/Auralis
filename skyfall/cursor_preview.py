"""In-window cursor practice. No desktop input, target selection or overlay permissions."""
from math import ceil, sqrt
from time import monotonic
import tkinter as tk

from . import theme
from .config import MOTION


def ease(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


def blend(start, end, amount):
    if amount <= 0:
        return start
    if amount >= 1:
        return end
    channels = zip(bytes.fromhex(start[1:]), bytes.fromhex(end[1:]))
    return "#" + bytes(round(a + (b-a)*amount) for a, b in channels).hex()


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
        self.in_flight = shine > 0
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
        self.in_flight = False
        start = monotonic()

        def frame():
            self.timer = None
            elapsed = monotonic()-start
            t = min(1, elapsed/duration) if duration else 1
            self.canvas.delete("ink")
            paint(t)
            if t < 1 and self.canvas.winfo_ismapped():
                # Budget from the displayed sample, including time spent
                # drawing. Request the native glide cadence only in flight.
                rate = 120 if self.in_flight else 60
                now = monotonic()-start
                tick = max(int(elapsed*rate + .25), int(now*rate)) + 1
                due = min(duration, tick / rate)
                self.timer = self.canvas.after(max(1, ceil(due*1000 - now*1000)), frame)
        frame()

    def toolbar(self, motion, font):
        """A local sample of two glides and a longer return trip."""
        c, s = self.canvas, self.scale
        w, h = c.winfo_width(), c.winfo_height()
        c.delete("all")
        gap = min(114*s, w * .26)
        radius = min(24*s, gap * .35)
        middle, y = w / 2, h * .58
        centers = [middle-gap, middle, middle+gap]
        c.create_line(centers[0]-radius*.45, y, centers[2]+radius*.45, y,
                      fill=theme.SURFACE, width=radius*2.55, capstyle="round")
        lights, labels = [], []
        for x, label in zip(centers, ("Circle", "Arrow", "Text")):
            lights.append(c.create_oval(x-radius, y-radius, x+radius, y+radius,
                                        fill=theme.SURFACE, outline=""))
            labels.append(c.create_text(x, y-radius*2, text=label, fill=theme.MUTED, font=font))
        r = radius * .43
        x = centers[0]
        c.create_oval(x-r, y-r, x+r, y+r, outline=theme.TEXT, width=2*s)
        line = dict(fill=theme.TEXT, width=2*s, capstyle="round", joinstyle="round")
        c.create_line(middle-r, y+r, middle+r, y-r, **line)
        c.create_line(middle-r*.45, y-r, middle+r, y-r, middle+r, y+r*.45, **line)
        x = centers[2]
        c.create_line(x-r, y-r, x+r, y-r, **line)
        c.create_line(x, y-r, x, y+r, **line)
        c.create_line(x-.42*r, y+r, x+.42*r, y+r, **line)

        # Use the native distance curve in logical pixels. Leave the tip
        # parked long enough to see each press release before moving on.
        legs = []
        duration = .22
        for a, b in ((0, 1), (1, 2), (2, 0)):
            distance = abs(centers[b] - centers[a]) / s
            travel = min(.276, .092 + .00625 * sqrt(distance))
            legs.append((a, b, duration, travel))
            duration += travel + .40

        previous = [None] * 3

        def paint(t):
            elapsed = t * duration
            a, b, start, travel = next((leg for leg in reversed(legs) if elapsed >= leg[2]), legs[0])
            fraction = (elapsed - start) / travel
            u = glide(fraction)
            for index in range(3):
                strength = u if index == b else 1-u if index == a else 0
                if strength == previous[index]:
                    continue
                previous[index] = strength
                c.itemconfigure(lights[index], fill=blend(theme.SURFACE, theme.SELECTED, strength))
                c.itemconfigure(labels[index], fill=blend(theme.MUTED, theme.ACCENT, strength))
            dx = centers[b] - centers[a]
            bend = max(-6*s, min(6*s, .018*dx))
            shine = ease(fraction/.36) - ease((fraction-.46)/.54)
            self.draw(centers[a]+dx*u+r*.68, y+r*.65-bend*4*u*(1-u),
                      shine, (elapsed-start-travel)/.26)

        self.play(duration * MOTION[motion], paint)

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
