"""Short-lived Windows voice prompt. The controller owns focus checks and audio."""

import ctypes as c
from ctypes import wintypes as w
import tkinter as tk
from tkinter import font

from . import theme


_STAGES = {
    "release": ("Release the shortcut", "Let go of Ctrl + Alt + Space to start."),
    "preparing": ("Getting ready", "Wait for the microphone to light up."),
    "listening": ("Listening", "Try “Open Task Manager in Chrome”"),
    "processing": ("Checking speech", "Processing your request locally."),
    "working": ("Opening your request", "Move the mouse or press Esc to stop."),
    "cancelling": ("Stopping…", "Cancelling this voice request."),
}
_HERE = {
    "chrome": ("Chrome", "Open downloads here"),
    "msedge": ("Edge", "Open downloads here"),
    "code": ("VS Code", "Open Source Control here"),
    "winword": ("Word", "Open margins here"),
    "excel": ("Excel", "Open freeze panes here"),
    "powerpnt": ("PowerPoint", "Open animations here"),
    "pcbnew": ("KiCad PCB", "Open board setup here"),
    "eeschema": ("KiCad Schematic", "Open schematic setup here"),
}
_PUZZLE = {
    "solve": ("Solve Sudoku", "Fill"),
    "step": ("Next Sudoku move", "Fill"),
    "hint": ("Sudoku hint", "Hint"),
    "check": ("Check Sudoku", "Check"),
}
_EDIT_WARNING = " · The site may see edits"
_BROWSER = {
    "switch": ("Switch tabs", "Switch"),
    "find": ("Find on page", "Find"),
    "find_tab": ("Switch and find", "Find"),
    "topic": ("Find with local AI", "Find"),
    "topic_tab": ("Switch and find with local AI", "Find"),
    "next": ("Find on page", "Find"),
    "previous": ("Find on page", "Find"),
}


class _MonitorInfo(c.Structure):
    _fields_ = [("size", w.DWORD), ("monitor", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]


def _work_area(user):
    # Sample before creating the popup, while the user's app is foreground.
    user.GetForegroundWindow.restype = w.HWND
    user.MonitorFromWindow.argtypes = (w.HWND, w.DWORD)
    user.MonitorFromWindow.restype = w.HANDLE
    user.GetMonitorInfoW.argtypes = (w.HANDLE, c.POINTER(_MonitorInfo))
    foreground = user.GetForegroundWindow()
    monitor = user.MonitorFromWindow(foreground, 2 if foreground else 1)
    info = _MonitorInfo(size=c.sizeof(_MonitorInfo))
    if not monitor or not user.GetMonitorInfoW(monitor, c.byref(info)):
        raise OSError("Unknown monitor work area")
    r = info.work
    return r.left, r.top, r.right, r.bottom


def _position(area, width, height, scale):
    left, top, right, bottom = area
    if width > right - left or height > bottom - top:
        raise ValueError("Voice prompt does not fit the work area")
    return left + (right - left - width) // 2, top + min(round(24 * scale), bottom - top - height)


class VoicePopup:
    def __init__(self, root, cancel):
        self._root, self._cancel = root, cancel
        self._stage = "release"
        self._closed = False
        self.here_app = self._open = None
        self.win = None

    def show(self):
        if self._closed:
            raise RuntimeError("Voice prompt already closed")
        if self.win is not None:
            return
        self._user = user = c.WinDLL("user32", winmode=0x800)
        area = _work_area(user)
        try:
            # A transient window inherits its owner's minimized state. This
            # child has its own Windows wrapper and never restores the panel.
            self.win = win = tk.Toplevel(self._root, bg=theme.LINE)
            win.withdraw()
            win.title("Open Computer Use · Voice")
            win.overrideredirect(True)
            win.attributes("-toolwindow", True, "-topmost", True, "-alpha", 0.0)
            win.bind("<Escape>", self._stop)
            win.protocol("WM_DELETE_WINDOW", self._stop)
            scale = min(3, max(1, win.winfo_fpixels("1i") / 96))
            self._build(scale)
            self.stage(self._stage)
            win.update_idletasks()
            width, height = win.winfo_reqwidth(), win.winfo_reqheight()
            x, y = _position(area, width, height, scale)
            win.geometry(f"{width}x{height}")
            win.deiconify()
            win.update_idletasks()
            hwnd = self.hwnd()
            # Native coordinates support monitors to the left of or above
            # the primary screen. Keep activation in the controller's hands.
            user.SetWindowPos.argtypes = (w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT)
            if not user.SetWindowPos(hwnd, None, x, y, width, height, 0x0004 | 0x0010 | 0x0200):
                raise OSError("Could not position voice prompt")
            win.attributes("-alpha", 1.0)
        except Exception:
            self.close()
            raise

    def _build(self, scale):
        def px(n):
            return round(n * scale)

        surface = theme.SURFACE
        body = tk.Frame(self.win, bg=surface, padx=px(18), pady=px(14))
        body.pack(fill="both", expand=True, padx=1, pady=1)
        icon = self._icon = tk.Canvas(body, width=px(48), height=px(48), bg=surface,
                                      highlightthickness=0, bd=0)
        icon.pack(side="left", padx=(0, px(14)))
        icon.create_oval(px(2), px(3), px(46), px(47), width=0, tags="disc")
        # A single glyph retains its position and changes color only while live.
        icon.create_line(px(24), px(17), px(24), px(24), capstyle="round", width=px(9), tags="mic")
        icon.create_arc(px(16), px(15), px(32), px(32), style="arc", start=180, extent=180,
                        width=px(2), tags="stem")
        icon.create_line(px(24), px(32), px(24), px(36), width=px(2), tags="mic")
        icon.create_line(px(20), px(36), px(28), px(36), width=px(2), capstyle="round", tags="mic")
        for x, y, radius in ((41, 8, 6), (33, 4, 3)):
            points = [(px(x + dx * radius), px(y + dy * radius)) for dx, dy in (
                (0, -1), (.25, -.25), (1, 0), (.25, .25), (0, 1), (-.25, .25), (-1, 0), (-.25, -.25))]
            icon.create_polygon(points, fill=theme.ACCENT)

        self._button = tk.Button(body, command=self._stop, text="Cancel   Esc", takefocus=True,
                                 font=("Segoe UI", -px(13)), bg=theme.LINE, fg=theme.TEXT,
                                 activebackground=theme.HOVER, activeforeground=theme.TEXT,
                                 disabledforeground=theme.DIM, relief="flat", bd=0, highlightthickness=1,
                                 highlightcolor=theme.ACCENT, highlightbackground=theme.LINE,
                                 padx=px(12), pady=px(7), cursor="hand2")
        self._button.pack(side="right", padx=(px(16), 0))
        title = font.Font(root=self.win, family="Segoe UI", size=-px(18), weight="bold")
        detail = font.Font(root=self.win, family="Segoe UI", size=-px(13))
        # Size once for every stage so the Cancel target never shifts.
        width = max(max(title.measure(t), detail.measure(d)) for t, d in _STAGES.values()) + px(4)
        if self.here_app in _HERE:
            # Leave room for a deliberate click without moving Cancel under
            # the mouse. Only display fixed app names and tool labels.
            self._open = tk.Button(body, text="Open", width=6, takefocus=True, font=("Segoe UI", -px(13), "bold"),
                                   bg=theme.PRIMARY, fg=theme.ON_PRIMARY, relief="flat", bd=0,
                                   padx=px(13), pady=px(7), cursor="hand2")
            width = max(width, detail.measure("Extensions → Browser Task Manager") + px(10))
            app, example = _HERE[self.here_app]
            width = max(width, title.measure(f"Listening · {app}") + px(8),
                        title.measure(f"Open in {app}?") + px(8), detail.measure(f"Try “{example}”") + px(8))
            if self.here_app in ("chrome", "msedge"):
                width = max(width, title.measure("Next Sudoku move in Chrome?") + px(8),
                            title.measure("Switch and find with local AI in Chrome?") + px(8),
                            detail.measure("Task Manager · Highest tab CPU and memory") + px(12),
                            detail.measure('Last "action items" in meeting notes tab') + px(12),
                            detail.measure("Fill one empty cell" + _EDIT_WARNING) + px(12))
            self._readable = width
            width += self._open.winfo_reqwidth() + px(8)
        text = self._copy = tk.Frame(body, bg=surface, width=width,
                        height=title.metrics("linespace") + detail.metrics("linespace") + px(6))
        text.pack(side="left")
        text.pack_propagate(False)
        self._fonts = title, detail
        self._title = tk.Label(text, font=title, bg=surface, fg=theme.TEXT, anchor="w", bd=0, padx=0, pady=0)
        self._detail = tk.Label(text, font=detail, bg=surface, fg=theme.MUTED, anchor="w", bd=0, padx=0, pady=0)
        self._title.pack(fill="x")
        self._detail.pack(fill="x", pady=(px(3), 0))

    def stage(self, name):
        if self._closed or self._stage == "cancelling" and name != "cancelling":
            return
        title, detail = _STAGES[name]
        if name == "listening" and self.here_app in _HERE:
            app, example = _HERE[self.here_app]
            title, detail = f"Listening · {app}", f"Try “{example}”"
        self._stage = name
        if self.win is None:
            return
        if self._open is not None:
            self._open.pack_forget()
        live = name == "listening"
        tint = "#ffa88a" if live else theme.MUTED
        self._icon.itemconfigure("disc", fill="#482f2d" if live else theme.FIELD)
        self._icon.itemconfigure("mic", fill=tint)
        self._icon.itemconfigure("stem", outline=tint)
        self._title.configure(text=title, fg=tint if live else theme.TEXT)
        self._detail.configure(text=detail)
        if name == "cancelling":
            self._button.configure(state="disabled")

    def review(self, detail, confirm, *, puzzle=None, browser=None):
        """Present one bounded destination after the microphone has closed."""
        if (self._closed or self._stage != "working" or self._open is None
                or self.here_app not in _HERE or not callable(confirm)
                or type(detail) is not str or not detail.strip() or not detail.isprintable()):
            raise ValueError("Voice review unavailable")
        title, button = "Open", "Open"
        if browser is not None:
            if (puzzle is not None or self.here_app not in ("chrome", "msedge")
                    or type(browser) is not str or browser not in _BROWSER):
                raise ValueError("Voice review unavailable")
            title, button = _BROWSER[browser]
        if puzzle is not None:
            if self.here_app not in ("chrome", "msedge") or type(puzzle) is not str or puzzle not in _PUZZLE:
                raise ValueError("Voice review unavailable")
            title, button = _PUZZLE[puzzle]
            if puzzle in ("solve", "step"):
                detail += _EDIT_WARNING
        title += " in " + _HERE[self.here_app][0] + "?"
        if self._fonts[0].measure(title) > self._readable or self._fonts[1].measure(detail) > self._readable:
            raise ValueError("Voice review unavailable")

        used = False

        def approve():
            nonlocal used
            if used or self._stage != "review" or not self.visible() or not self._open.winfo_viewable():
                return
            used = True
            self._open.configure(state="disabled")
            confirm()

        self._stage = "review"
        self._title.configure(text=title)
        self._detail.configure(text=detail)
        self._open.configure(text=button, command=approve)
        self._open.pack(side="right", before=self._copy)

    def _stop(self, event=None):
        if not self._closed and self._stage != "cancelling":
            self.stage("cancelling")
            self._cancel()
        return "break"

    def hwnd(self):
        if self.win is None or self._closed:
            raise RuntimeError("Voice prompt not available")
        self._user.GetAncestor.argtypes = (w.HWND, w.UINT)
        self._user.GetAncestor.restype = w.HWND
        handle = self._user.GetAncestor(self.win.winfo_id(), 2)  # GA_ROOT
        if not handle:
            raise OSError("Missing voice prompt handle")
        return handle

    def visible(self):
        try:
            return bool(self.win is not None and not self._closed and self.win.winfo_viewable())
        except tk.TclError:
            return False

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None
