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
        press(tour, "Stop sample")
        press(tour, "Next")
        from skyfall.panel import Panel
        from skyfall.model_setup import Report
        panel.reset = Mock()
        panel.ai = tk.BooleanVar(root, False)
        panel.change_ai = Mock()
        panel.open_settings = lambda **kw: Panel.open_settings(panel, **kw)
        tag = config["roles"]["reflex_router"]["candidates"][0]
        ready = Report("ok", (dict(candidate=tag, status="ok", selected_model=tag, probe_ms=120.),))
        with patch("skyfall.model_setup_ui.check_role", return_value=ready) as check_role:
            press(tour, "Check local AI")
            pump(.25)
            check(check_role.call_count == 1 and check_role.call_args.args[1] == "reflex_router"
                  and check_role.call_args.kwargs["download"] is None, "unexpected first-run setup")
            check(not panel.ai.get(), "test enabled AI")
            press(root.grab_current(), "Enable local AI in Ask")
            check(panel.ai.get() and not root.grab_current() and not path.exists(), "session activation")
            panel.change_ai.assert_called_once_with()
            panel.quick.assert_not_called()
        settings = SettingsDialog(root, config, path)
        pump()
        settings.select("Models")
        pump()
        models = settings.pages["Models"]
        with patch("skyfall.ollama.Ollama") as ctor:
            service = ctor.return_value
            service.models.return_value = {"fixture:2b": {"size": 2**31}, "fixture:27b": {"size": 16*2**30}}
            press(models, "Find installed models")
            boxes = [w for w in children(models) if w.winfo_class() == "TCombobox"]
            until = time.monotonic()+4
            while not boxes[0].cget("values"):
                check(time.monotonic() < until, "inventory timeout")
                pump(.02)
            check("16.00 GiB" in boxes[0].cget("values")[0] and "Over" in boxes[0].cget("values")[0],
                  "size or memory warning missing")
            boxes[0].current(1)
            boxes[0].event_generate("<<ComboboxSelected>>")
            pump()
            check(settings.fields["reflex_router", "candidates"].get().startswith("fixture:2b, "), "tag selection")
            service.models.assert_called_once_with("tags")
            service.call.assert_not_called()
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
        home_x = cursor(canvas)
        for mode, scale in (("Slow", 1.5), ("Standard", 1), ("Fast", .5), ("Instant", 0)):
            press(page, mode)
            press(page, "Preview glide")
            pump(.50 * scale)
            check((cursor(canvas) == home_x) == (mode == "Instant"), "glide " + mode)
            if scale:
                pump(1.6 * scale)
                check(cursor(canvas) == home_x, "return " + mode)
        press(page, "Preview drawing")
        end = cursor(canvas)
        check(end > home_x, "drawing preview missing")
        for mode in ("Slow", "Standard", "Fast", "Instant"):
            press(page, mode)
            press(page, "Preview drawing")
            check((cursor(canvas) == end) == (mode == "Instant"), "bad starting frame " + mode)
            pump(.9)
            check(cursor(canvas) == end, "missed end " + mode)
        press(page, "Slow")
        press(page, "Preview glide")
        pump(.11)
        press(page, "Preview drawing")
        pump(.95)
        check(cursor(canvas) == end, "late frame from interrupted glide")
        settings.select("Limits & safety")
        pump()
        press(limits, "Check input")
        pump(.42)
        settings.win.destroy()
        pump(.5)
        check(not path.exists(), "preview wrote preferences")
        return dict(input_check=result, model_sizes=True, escape=True, replay=True, modes=4, tour_activation=True,
                    glide=True, drawing=True, external_actions=0)
    finally:
        root.destroy()
