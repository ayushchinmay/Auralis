"""Open Computer Use window colors. Leave system and other applications' themes alone."""
import os
import tkinter as tk
from tkinter import ttk


BASE = "#101419"
NAV = "#0c1015"
SURFACE = "#191f27"
FIELD = "#0f141a"
LINE = "#303b47"
TEXT = "#e4ebf2"
MUTED = "#a2b2c2"
DIM = "#8999aa"
ACCENT = "#76dbc1"
PRIMARY = "#48c7a5"
ON_PRIMARY = "#08261f"
SELECTED = "#193c38"
HOVER = "#29404b"
ERROR = "#ff9b9e"


def titlebar(window):
    """Ask DWM for a dark caption only on the supplied Tk window."""
    if os.name != "nt":
        return
    import ctypes as c
    from ctypes import wintypes as w
    try:
        user = c.WinDLL("user32", winmode=0x800)
        user.GetAncestor.argtypes = (w.HWND, w.UINT)
        user.GetAncestor.restype = w.HWND
        handle = user.GetAncestor(window.winfo_id(), 2)
        set_attribute = c.WinDLL("dwmapi", winmode=0x800).DwmSetWindowAttribute
        set_attribute.argtypes = (w.HWND, w.DWORD, c.c_void_p, w.DWORD)
        enabled = w.BOOL(True)
        if handle:
            set_attribute(handle, 20, c.byref(enabled), c.sizeof(enabled))
            # Windows 11 supports per-window caption and text colors (COLORREF).
            for attr, color in ((35, NAV), (36, TEXT)):
                value = w.DWORD(int.from_bytes(bytes.fromhex(color[1:]), "little"))
                set_attribute(handle, attr, c.byref(value), c.sizeof(value))
    except (AttributeError, OSError):
        pass  # The client area remains dark on systems without caption support.


def check_images(window):
    """Keep Tk checkbutton semantics while drawing the indicator in both states."""
    size = max(14, round(15 * window.winfo_fpixels("1i") / 96))
    icons = []
    for checked in (False, True):
        image = tk.PhotoImage(master=window, width=size+6, height=size)
        image.put(PRIMARY if checked else DIM, to=(1, 1, size-1, size-1))
        if checked:
            for x in range(3, size-3):
                y = round(size*.68 - abs(x-size*.42)*.95)
                image.put(ON_PRIMARY, to=(x, y-1, x+1, y+1))
        else:
            image.put(FIELD, to=(2, 2, size-2, size-2))
        icons.append(image)
    return dict(image=icons[0], selectimage=icons[1], indicatoron=False, compound="left",
                relief="flat", borderwidth=0, highlightthickness=1, highlightcolor=ACCENT,
                disabledforeground=DIM)


def settings_controls(window):
    # Native Windows ttk elements can ignore field colors in readonly and
    # disabled states. Use Tk's colorable elements for this modal dialog.
    style = ttk.Style(window)
    previous = style.theme_use()
    if "clam" in style.theme_names():
        style.theme_use("clam")

    def restore(event):
        if event.widget is window and style.theme_use() == "clam" and previous != "clam":
            style.theme_use(previous)

    window.bind("<Destroy>", restore, add="+")
    for name in ("OCU.TEntry", "OCU.TCombobox"):
        style.configure(name, fieldbackground=FIELD, background=SURFACE, foreground=TEXT,
                        insertcolor=TEXT, selectbackground=SELECTED, selectforeground=ACCENT,
                        bordercolor=LINE, lightcolor=FIELD, darkcolor=FIELD, arrowcolor=ACCENT,
                        padding=(8, 6), arrowsize=14)
        style.map(name, fieldbackground=[("disabled", SURFACE), ("readonly", FIELD), ("!disabled", FIELD)],
                  background=[("active", HOVER), ("!active", SURFACE)],
                  foreground=[("disabled", DIM), ("!disabled", TEXT)],
                  bordercolor=[("focus", PRIMARY), ("!focus", LINE)],
                  arrowcolor=[("disabled", DIM), ("!disabled", ACCENT)],
                  lightcolor=[("!focus", FIELD), ("focus", FIELD)],
                  darkcolor=[("!focus", FIELD), ("focus", FIELD)])
    style.configure("OCU.Vertical.TScrollbar", background=LINE, troughcolor=BASE,
                    arrowcolor=MUTED, bordercolor=BASE, darkcolor=BASE, lightcolor=BASE,
                    gripcount=0, arrowsize=12)
    style.map("OCU.Vertical.TScrollbar", background=[("pressed", SELECTED), ("active", HOVER)])
    style.configure("OCU.TFrame", background=LINE, borderwidth=0)


def dropdown(combo):
    """Color only this combobox's separate popup window."""
    try:
        popup = combo.tk.call("ttk::combobox::PopdownWindow", combo)
        combo.tk.call(f"{popup}.f", "configure", "-style", "OCU.TFrame")
        combo.tk.call(f"{popup}.f.l", "configure", "-background", FIELD, "-foreground", TEXT,
                      "-selectbackground", SELECTED, "-selectforeground", ACCENT,
                      "-highlightthickness", 0, "-borderwidth", 0)
        combo.tk.call(f"{popup}.f.sb", "configure", "-style", "OCU.Vertical.TScrollbar")
    except tk.TclError:
        # Some Tk builds use a platform popup instead of a listbox.
        pass
