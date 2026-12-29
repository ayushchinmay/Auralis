"""Real Ask and popup on a private desktop. No key registration, microphone or app dispatch."""
from contextlib import closing
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest.mock import Mock, patch
from uuid import uuid4

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall.audit import Run, branch


class Shortcut:
    active = False
    posted = None

    def start(self):
        self.active = True
        return True

    def take(self):
        posted, self.posted = self.posted, None
        return posted

    def stop(self):
        self.active = False
        self.posted = None


def exercise(desk, name, home):
    import tkinter as tk
    from skyfall import panel as ui, quick_voice as quick, voice, voice_popup
    from skyfall.config import load_config
    from skyfall.session import Session

    lab.isolated(desk, name)
    lab.user.GetAncestor.argtypes = [w.HWND, w.UINT]
    lab.user.GetAncestor.restype = w.HWND
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)
    config = load_config(Path("config.yaml"))
    config["ollama"]["panel_inventory"] = False
    config["overlay"]["task_badge"] = False
    run = Run(home)
    key = Shortcut()
    tick = 100
    focused = None
    started, release = Event(), Event()
    phrase = "Open downloads in Chrome"
    mode = "release"

    def pump(until=lambda: True):
        deadline = monotonic() + 4
        while True:
            lab.isolated(desk, name)
            root.update()
            check(not errors, "Tk callback " + str(errors))
            if until():
                return
            check(monotonic() < deadline, f"prompt timeout ({mode})")
            sleep(.008)

    def handle(widget):
        return lab.user.GetAncestor(widget.winfo_id(), 2)  # GA_ROOT

    def focus(hwnd):
        # An inactive desktop cannot take system foreground. Transfer real Tk
        # focus between the fixture windows and simulate only the OS sample.
        nonlocal focused
        lab.isolated(desk, name)
        windows = [root] + [child for child in root.winfo_children() if isinstance(child, tk.Toplevel)]
        target, = [window for window in windows if handle(window) == hwnd]
        target.focus_force()
        focused = hwnd
        return True

    def sample():
        return tick, focused

    def listen(*args, **opts):
        opts["update"]("listening")
        started.set()
        check(release.wait(5), "synthetic speech stalled")
        # Deliberately return a valid draft even after cancellation. A late
        # recognizer result must never revive a stopped action.
        return voice.Draft(phrase, "draft", 800, 20, True, review_only=mode == "review")

    with (closing(Session(config, run)) as session,
          patch.object(quick, "VoiceShortcut", return_value=key),
          patch.object(voice_popup, "_work_area", return_value=(0, 0, 1920, 1040)),
          patch.object(quick, "ready_for_voice", return_value=False) as keys_up,
          patch.object(quick, "bring_forward", side_effect=focus),
          patch.object(quick, "input_boundary", side_effect=sample),
          patch.object(ui, "input_boundary", side_effect=sample),
          patch.object(voice, "listen", side_effect=listen) as microphone,
          patch.object(ui, "listen", microphone),
          patch.object(ui.Panel, "open_destination") as dispatch):
        panel = ui.Panel(root, session, start_in_ask=True)
        other = tk.Toplevel(root)
        other.title("Unrelated lab window")
        tk.Label(other, text="Fixture").pack()
        pump()
        source = handle(other)
        try:
            check(not key.active and not panel.work.pid, "shortcut must start disabled")
            panel.offer_voice()
            panel.toggle_voice_shortcut()
            pump()
            check(key.active and not panel.busy and not panel.voice_open, "shortcut did not return to Ask")
            panel.auto_open.set(True)
            root.iconify()
            focus(source)
            pump()
            # The originating HWND can go stale before the polling tick.
            key.posted = handle(root)
            pump(lambda: key.posted is None)
            check(panel.shortcut_popup is None and not panel.busy, "accepted stale window")
            key.posted = source
            pump(lambda: panel.shortcut_release is not None)
            check(root.state() == "iconic" and panel.shortcut_popup.visible(), "panel restored too early")
            panel.shortcut_popup._button.invoke()
            keys_up.return_value = True
            pump()
            check(panel.shortcut_popup is None and panel.shortcut_release is None and not panel.busy,
                  "prompt survived release cancellation")
            microphone.assert_not_called()
            dispatch.assert_not_called()
            with patch.object(panel, "voice_draft", wraps=panel.voice_draft) as drafts:
                for mode in ("escape", "focus", "motion", "review", "accept"):
                    release.clear()
                    started.clear()
                    dispatch.reset_mock()
                    drafts.reset_mock()
                    microphone.reset_mock()
                    panel.text.set("")
                    tick += 1
                    root.iconify()
                    focus(source)
                    pump()
                    key.posted = source
                    pump(lambda: started.is_set() and panel.shortcut_popup._stage == "listening")
                    prompt = panel.shortcut_popup
                    popup = prompt.hwnd()
                    check(popup != source and sample() == (tick, popup) and popup in dict(lab.windows(desk, os.getpid())),
                          "wrong popup focus")
                    origin = sample()
                    key.posted = popup
                    pump(lambda: key.posted is None)
                    opts = microphone.call_args.kwargs
                    check(opts["origin"] == origin and opts["focus"] == popup and opts["approved"] and
                          opts["ask"] and not opts.get("wake") and opts["browser"] == "named"
                          and opts.get("here_app") is None, "wrong speech scope")
                    if mode == "escape":
                        target = root.focus_get()
                        check(target is not None and handle(target) == popup, "popup did not own Tk focus")
                        target.event_generate("<Escape>")
                    elif mode == "focus":
                        focus(source)
                    elif mode == "motion":
                        tick += 1
                    if mode in ("escape", "focus"):
                        pump(opts["stop"].is_set)
                    release.set()
                    pump(lambda: not panel.busy)
                    microphone.assert_called_once()
                    if mode == "accept":
                        check(drafts.call_args.kwargs["origin"] == origin, "changed speech grant")
                        dispatch.assert_called_once_with(automatic=True, origin=origin)
                    elif mode in ("motion", "review"):
                        check(panel.text.get() == phrase and root.state() == "normal", "draft unavailable for review")
                        dispatch.assert_not_called()
                    else:
                        drafts.assert_not_called()
                        dispatch.assert_not_called()
                        check(root.state() == "iconic", "cancellation restored the panel")
                    check(not prompt.visible() and panel.shortcut_popup is None, "popup survived the turn")
                    check(not panel.work.pid and not session.router, "unexpected window or model")
            # Only these turns pretend that the lab window is verified Chrome.
            # Keep the real Tk callbacks and the normal worker handoff.
            panel.auto_open.set(False)
            phrase = "Open Downloads here"
            dispatch.reset_mock()
            stale = None
            with (patch.object(quick.voice_target, "capture") as capture,
                  patch.object(panel.work, "navigate_here", return_value=Mock(title="Done", detail="Lab")) as navigate):
                for mode in ("cancel", "blur", "expiry", "open"):
                    capture.reset_mock()
                    capture.return_value = target = Mock(spec=quick.voice_target.Target, app="chrome", handle=source)
                    microphone.reset_mock()
                    started.clear()
                    release.clear()
                    panel.text.set("")
                    tick += 1
                    root.iconify()
                    focus(source)
                    pump()
                    key.posted = source
                    pump(lambda: started.is_set() and panel.shortcut_popup._stage == "listening")
                    prompt = panel.shortcut_popup
                    capture.assert_called_once_with(source)
                    check(microphone.call_args.kwargs.get("here_app") == "chrome", "missing source grammar")
                    release.set()
                    pump(lambda: prompt._stage == "review")
                    check(panel.busy and panel.voice_open and panel.voice_focus is None and
                          panel.shortcut_target is target and panel.here_review_current() and
                          root.state() == "iconic" and prompt._title.cget("text") == "Open in Chrome?" and
                          prompt._detail.cget("text") == "Downloads", "wrong confirmation")
                    for widget in (prompt._title, prompt._detail, prompt._open, prompt._button):
                        check(widget.winfo_ismapped() and widget.winfo_width() >= widget.winfo_reqwidth() and
                              widget.winfo_height() >= widget.winfo_reqheight(), "clipped review control")
                    # Repeated presses must be consumed without approving or
                    # creating another microphone grant during the review.
                    key.posted = prompt.hwnd()
                    pump(lambda: key.posted is None)
                    microphone.assert_called_once()
                    target.close.assert_not_called()
                    navigate.assert_not_called()
                    if mode == "cancel":
                        stale = prompt
                        prompt._button.invoke()
                    elif mode == "blur":
                        focus(source)
                    elif mode == "expiry":
                        panel.shortcut_deadline = monotonic() - 1
                    else:
                        panel.confirm_here(stale, phrase)
                        check(panel.here_review_current(), "stale approval affected new turn")
                        navigate.assert_not_called()
                        tick += 1
                        click = sample()
                        prompt._open.invoke()
                        focus(source)
                    pump(lambda: not panel.busy)
                    if mode == "open":
                        navigate.assert_called_once_with(phrase, target, boundary=click, stop=panel.stop, typed=False)
                    else:
                        navigate.assert_not_called()
                    dispatch.assert_not_called()
                    target.close.assert_called_once_with()
                    check(not prompt.visible() and panel.shortcut_popup is None and panel.shortcut_target is None and
                          panel.shortcut_deadline is None and not panel.voice_open, "review survived the turn")
            panel.offer_voice()
            panel.toggle_voice_shortcut()
            check(not key.active and panel.shortcut_timer is None, "disable did not release shortcut")
            panel.offer_voice()
            panel.toggle_voice_shortcut()
            check(key.active, "could not re-enable shortcut")
        finally:
            release.set()
            panel.close()
        check(not key.active, "shortcut survived panel close")
    run.finish(False)
    return dict(stale_rejected=True, release_cancel=True, escape=True, focus_loss=True,
                motion=True, review=True, origin=True, here_cancel=True, here_blur=True, here_expiry=True,
                here_click=True, stale_approval_rejected=True, microphone=False, app_actions=0)


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    if len(sys.argv) == 3 and sys.argv[1].startswith("OCU-"):
        name, home = sys.argv[1], Path(sys.argv[2])
        desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
        lab.isolated(desk, name)
        check(home.name == name and home.resolve() == home and home.parent.parent == Path("artifacts/runs").resolve()
              and not any(home.iterdir()), "blank lab required")
        from benchmarks.edge_page_lab import contain
        job = contain()
        try:
            result = exercise(desk, name, home)
        except Exception as exc:
            result = dict(error=type(exc).__name__, detail=str(exc)[:150])
        with (home / "report.json").open("x") as output:
            json.dump(result, output)
        return
    check(sys.argv[1:] in ([], ["--installed"]), "unexpected arguments")
    name = "OCU-" + uuid4().hex
    desk = lab.user.CreateDesktopW(name, None, None, 0, 0x00c7, None)
    check(desk, "private desktop unavailable")
    try:
        with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
            home = Path(tmp) / name
            home.mkdir()
            package, python = Path.cwd(), sys.executable
            if "--installed" in sys.argv:
                import tomllib
                from benchmarks.installed_menu_lab import install
                version = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf8"))["project"]["version"]
                package, _ = install(Path(tmp) / "private", version)
                python = package / "runtime/python.exe"
            command = ("import pathlib,runpy,sys;sys.path.insert(0,str(pathlib.Path.cwd()));"
                       "sys.path.insert(0,sys.argv.pop(1));import skyfall;"
                       "assert pathlib.Path(skyfall.__file__).resolve().parent==pathlib.Path(sys.path[0])/'skyfall';"
                       "runpy.run_module('benchmarks.voice_shortcut_lab',run_name='__main__')")
            with lab.launch(desk, name, [python, "-I", "-B", "-S", "-c", command, package, name, home],
                            Path.cwd()) as child:
                check(lab.kernel.WaitForSingleObject(child.process, 45000) == 0, "observer timeout")
                result = json.loads((home / "report.json").read_bytes())
                check("error" not in result, str(result))
                print(json.dumps(result))
    finally:
        lab.user.CloseDesktop(desk)


if __name__ == "__main__":
    main()
