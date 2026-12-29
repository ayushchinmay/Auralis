"""Run with python -B -m benchmarks.editor_navigation_lab setup/cursor on a private desktop."""
from pathlib import Path
import time
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import Mock, patch

from benchmarks.linux_lab import check
from skyfall.config import load_config
from skyfall.preferences import SettingsDialog
from skyfall import welcome


def children(widget):
    for child in widget.winfo_children():
        yield child
        yield from children(child)


def exercise(home):
    root = tk.Tk()
    root.geometry("720x590")
    errors = []
    root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)
    root.update()
    config = load_config(Path("config.yaml"))
    path = home / "config.local.yaml"
    panel = SimpleNamespace(root=root, session=SimpleNamespace(config=config, run=SimpleNamespace(preferences=path)),
                            busy=False, closing=False, applying=False, drawing=False, voice_open=False, countdown=None,
                            text=tk.StringVar(root), pid_text=tk.StringVar(root), ask_mode=tk.BooleanVar(root, True),
                            work=SimpleNamespace(pid=None), quick=Mock())

    def pump(seconds=0):
        deadline = time.monotonic() + seconds
        root.update()
        while time.monotonic() < deadline:
            time.sleep(.006)
            root.update()
        check(not errors, "Tk errors " + str(errors))

    def press(parent, text):
        button, = [w for w in children(parent) if isinstance(w, (tk.Button, tk.Radiobutton))
                   and w.cget("text") == text and w.winfo_ismapped()]
        button.invoke()
        pump()

    def cursor(canvas):
        item, = canvas.find_withtag("assistant")
        check(canvas.type(item) == "image", "missing native frame")
        return canvas.coords(item)[0]

    try:
        config["overlay"]["motion"] = "standard"
        welcome.show(panel, first=True)
        pump()
        tour = root.grab_current()
        press(tour, "Preview example")
        press(tour, "Start sample")
        sample, = [w for w in children(tour) if isinstance(w, tk.Canvas)]
        check(sample.winfo_ismapped(), "hidden sample")
        start = cursor(sample)
        pump(.44)
        check(start < cursor(sample) < sample.winfo_width()*.58, "no glide")
        tour.focus_force()
        pump()
        tour.event_generate("<Escape>")
        pump()
        check(not sample.winfo_ismapped(), "Esc did not stop practice")
        frozen = cursor(sample)
        pump(.52)
        check(cursor(sample) == frozen, "late frame after stop")
        press(tour, "Back")
        pump(.95)
        check(cursor(sample) > start + sample.winfo_width()*.4, "no landing")
        press(tour, "Stop sample")
        press(tour, "Skip tour")
        panel.quick.assert_not_called()
        config["overlay"]["motion"] = "instant"
        welcome.show(panel)
        pump()
        tour = root.grab_current()
        press(tour, "Preview example")
        press(tour, "Start sample")
        sample, = [w for w in children(tour) if isinstance(w, tk.Canvas)]
        check(cursor(sample) > sample.winfo_width()*.4, "instant still moving")
        press(tour, "Skip tour")
        settings = SettingsDialog(root, config, path)
        pump()
        settings.select("Limits & safety")
        pump()
        limits = settings.pages["Limits & safety"]
        press(limits, "Check input")
        pump(2.85)
        messages = [w.cget("text") for w in children(limits) if isinstance(w, tk.Label)]
        result, = [msg.split(".")[0] for msg in messages if msg.startswith(("Windows reported", "No input changes"))]
        with patch("skyfall.interruption.session_tick_reader") as read:
            press(limits, "Check input")
            settings.select("Cursor & overlays")
            pump(.45)
            read.assert_not_called()
        page = settings.pages["Cursor & overlays"]
        canvas, = [w for w in children(page) if isinstance(w, tk.Canvas)]
        end = cursor(canvas)
        for mode in ("Slow", "Standard", "Fast", "Instant"):
            press(page, mode)
            press(page, "Preview")
            check((cursor(canvas) == end) == (mode == "Instant"), "bad starting frame " + mode)
            pump(.9)
            check(cursor(canvas) == end, "missed end " + mode)
        press(page, "Slow")
        settings.select("Limits & safety")
        pump()
        press(limits, "Check input")
        pump(.42)
        settings.win.destroy()
        pump(.5)
        check(not path.exists(), "preview wrote preferences")
        return dict(input_check=result, escape=True, replay=True, modes=4, external_actions=0)
    finally:
        root.destroy()
