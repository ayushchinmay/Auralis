"""Keyboard-friendly Windows first run. No desktop automation in the lesson."""
import os
import tkinter as tk

from . import theme
from .maintenance import put, safe
from .preferences import FONT

EXAMPLE = "Where is the Task Manager in Chrome?"
MARKER = ".welcome-v1"
STEPS = (
    ("Ask for a task", "Type what you want in Ask. Try a request that opens a tool in Chrome. "
     "This lesson stays inside the app.", EXAMPLE, "Preview example"),
    ("Check the destination", "Preview shows which app and tool will open. The action button runs "
     "the request. Try it here with a simulated browser.", "Chrome    ›    More tools    ›    Task manager", "Start sample"),
    ("Take back control", "During navigation, move your mouse or press a key to interrupt. "
     "Try pressing Esc now to stop the sample.", "Sample running    ·    Waiting at More tools", "Stop sample"),
    ("Choose when to automate", "In Ask, enable opening tools on Enter or voice for supported requests. "
     "Starting apps and visiting sites have separate switches. Leave them off to review first.",
     "Sample stopped    ·    No browser opened", "Next"),
    ("Make it yours", "Choose Check local AI to test installed models for unfamiliar requests. Downloads are optional. "
     "Adjust speed in Cursor & overlays or choose Voice → Arm wake phrase.",
     "Try the example in Ask. Review it before running.", "Finish"),
)


def pending(preferences):
    return preferences is not None and not os.path.lexists(preferences.with_name(MARKER))


def remember(preferences):
    if preferences is None:
        return
    try:
        put(safe(preferences.parent, True) / MARKER, b"1\n")
    except (OSError, ValueError):
        pass  # A read-only profile must still be able to leave the tour.


def show(panel, *, first=False):
    root = panel.root
    prefs = getattr(panel.session.run, "preferences", None)
    if (first and not pending(prefs)) or root.grab_current() or panel.closing or panel.busy or panel.applying or (
            panel.drawing or panel.voice_open or panel.countdown is not None):
        return
    win = tk.Toplevel(root, bg=theme.BASE)
    win.withdraw()
    win.transient(root)
    win.title("Open Computer Use · Quick tour")
    win.resizable(False, False)
    width = min(round(440 * win.winfo_fpixels("1i") / 96), win.winfo_screenwidth() - 90)
    body = tk.Frame(win, bg=theme.BASE, padx=24, pady=20)
    body.pack(fill="both")

    def line(size, color, bold=False, **opts):
        widget = tk.Label(body, bg=theme.BASE, fg=color, anchor="w", justify="left",
                          font=(FONT, size, "bold" if bold else "normal"), wraplength=width, **opts)
        widget.pack(fill="x", pady=4)
        return widget

    step = line(9, theme.ACCENT, True)
    track = tk.Frame(body, bg=theme.LINE, height=4)
    track.pack(fill="x", pady=(6, 12))
    progress = tk.Frame(track, bg=theme.PRIMARY)
    title = line(17, theme.TEXT, True)
    description = line(11, theme.TEXT, height=4)
    sample = line(10, theme.ACCENT, True, height=2, padx=10, pady=8)
    sample.configure(bg=theme.SELECTED, wraplength=width-20)
    practice = tk.Canvas(body, bg=theme.SURFACE, highlightthickness=0)
    pointer = None
    row = tk.Frame(body, bg=theme.BASE)
    row.pack(fill="x", pady=(16, 0))
    index = 0

    def close(preview=False):
        remember(prefs)
        win.destroy()
        if preview:
            panel.quick(EXAMPLE)

    def can_preview():
        return (panel.ask_mode.get() and not panel.pid_text.get() and not panel.work.pid
                and not panel.text.get() and not panel.busy and not panel.closing)

    def setup():
        close()
        panel.open_settings(check_ai=True)

    def move(delta):
        nonlocal index, pointer
        if pointer is not None:
            pointer.stop()
            practice.place_forget()
        if index + delta >= len(STEPS):
            close(can_preview())
            return
        index = max(0, index + delta)
        heading, copy, example, action = STEPS[index]
        final = index == len(STEPS)-1
        if final and os.name == "nt":
            models.pack(side="left", padx=(8, 0))
        else:
            models.pack_forget()
        step.configure(text=f"QUICK TOUR     {index+1} of {len(STEPS)}")
        progress.place(relwidth=(index+1)/len(STEPS), relheight=1)
        title.configure(text=heading)
        description.configure(text=copy)
        sample.configure(text="Your current task will stay in place." if final and not can_preview() else example)
        if index == 2:
            from .cursor_preview import Preview
            practice.place(in_=sample, relwidth=1, relheight=1)
            tk.Misc.tkraise(practice)
            practice.update_idletasks()
            if pointer is None:
                pointer = Preview(practice, win.winfo_fpixels("1i") / 96)
            pointer.practice(panel.session.config["overlay"]["motion"])
        back.configure(state="normal" if index else "disabled")
        skip.configure(text="Close" if final else "Skip tour")
        forward.configure(text="Preview in Ask" if final and can_preview() else action)
        forward.focus_set()

    def button(text, command, primary=False):
        return tk.Button(row, text=text, command=command, font=(FONT, 10, "bold"), relief="flat",
                         bg=theme.PRIMARY if primary else theme.SURFACE,
                         fg=theme.ON_PRIMARY if primary else theme.TEXT, cursor="hand2",
                         activebackground=theme.HOVER, activeforeground=theme.TEXT, disabledforeground=theme.DIM,
                         highlightcolor=theme.ACCENT, highlightbackground=theme.BASE, highlightthickness=2,
                         bd=0, padx=12, pady=8)

    skip = button("Skip tour", close)
    skip.pack(side="left")
    models = button("Check local AI", setup)
    forward = button("", lambda: move(1), True)
    forward.pack(side="right")
    back = button("Back", lambda: move(-1))
    back.pack(side="right", padx=8)
    win.protocol("WM_DELETE_WINDOW", close)
    win.bind("<Escape>", lambda _: move(1) if index == 2 else close())
    for widget in (back, skip, forward, models):
        widget.bind("<Return>", lambda _: "break")
    win.bind("<KeyRelease-Return>", lambda e: e.widget.invoke() if isinstance(e.widget, tk.Button) else None)
    win.bind("<Left>", lambda _: move(-1))
    move(0)
    win.update_idletasks()
    x = root.winfo_rootx() + (root.winfo_width() - win.winfo_reqwidth()) // 2
    y = root.winfo_rooty() + max(0, (root.winfo_height() - win.winfo_reqheight()) // 2)
    win.geometry(f"+{x}+{y}")
    theme.titlebar(win)
    win.deiconify()
    win.grab_set()
    forward.focus_set()
