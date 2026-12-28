"""Exercise Windows Settings speech and panel flow without opening a system Settings window."""

from contextlib import closing, nullcontext
from dataclasses import replace
import os
from pathlib import Path
import subprocess
from threading import Event
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall import launch, settings_navigation, settings_pages
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.ollama import ProbeError
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper


TYPED = "Where can I change which speakers Windows uses?"
SPOKEN = {
    "advanceddisplay": "where can i change my refresh rate",
    "sound": "where can i choose my speakers in windows",
    "bluetooth": "open bluetooth settings in windows",
}
URIS = {"advanceddisplay": "ms-settings:display-advanced", "sound": "ms-settings:sound",
        "bluetooth": "ms-settings:bluetooth", "colors": "ms-settings:personalization-colors"}
TITLES = {
    "verified": "Page confirmed", "accepted": "Check Windows Settings", "unavailable": "Settings unavailable",
    "cancelled": "Stopped", "failed": "Could not open Settings", "uncertain": "Check Windows Settings",
}


def recognize(run):
    """Exercise the packaged offline speech stream without an audio device."""
    drafts = {}
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for key, words in SPOKEN.items():
            audio = synthesize(sample, words, "Zira")
            draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
            check(draft.text and draft.text.lower().rstrip("?.") == words
                  and settings_pages.request(draft.text) == settings_pages.PAGES[key],
                  "speech mismatch "+key)
            drafts[key] = draft
    return drafts


def headings(run, desk, name, home):
    """Probe the OS registration without a launch and use only a private WPF window for UIA."""
    framework = Path(os.environ["SystemRoot"])/"Microsoft.NET/Framework64/v4.0.30319"
    libraries = ("WindowsBase", "PresentationCore", "PresentationFramework", "UIAutomationClient", "UIAutomationTypes")
    program = home/"SettingsFixture.exe"
    source = Path(__file__).resolve().with_name("SettingsFixture.cs")
    args = [framework/"csc.exe", "/nologo", "/target:winexe", "/out:"+str(program), "/r:System.Xaml.dll",
            *("/r:"+str(framework/"WPF"/(ref+".dll")) for ref in libraries), source]
    options = dict(stdin=subprocess.DEVNULL, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    build = subprocess.run(args, timeout=25, cwd=home, **options)
    check(not build.returncode, "fixture compiler "+build.stdout.decode("ascii", "replace")[-116:])
    with compiled_helper(run, "SettingsPage") as helper:
        for uri, expected in (("ms-settings:sound", b"available"), ("ms-settings:other", b"unavailable"),
                              ("ms-settings:sound?extra", b"unavailable")):
            result = subprocess.run([helper, "probe", uri], timeout=8, **options)
            check(not result.returncode and result.stdout.strip() == expected, "registration or catalog mismatch")
        # This pipe cannot carry approval. No application may be activated.
        denied = subprocess.run([helper, "open", "ms-settings:sound", "Sound"], timeout=8, **options)
        check(not denied.returncode and denied.stdout.splitlines() == [b"ready", b"cancelled"], "expected refusal")
        with (home/"SettingsPage.exe").open("xb") as out:
            out.write(Path(helper).read_bytes())
    with lab.launch(desk, name, [program, name], home) as child:
        check(lab.kernel.WaitForSingleObject(child.process, 16000) == 0, "heading fixture timeout")
    report = (home/"heading.txt").read_text(encoding="utf-8-sig")
    check(report == "ok", report[:128])
    return dict(registered=True, denied_at_eof=True, uia="fixture heading and decoys", actual_launch=False)


def exercise_settings(name, home, job, task):
    check(os.name == "nt" and branch().startswith("lab/") and job and task in ("navigation", "heading"), "Windows Settings lab only")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank lab directory required")
    run, config = Run(), load_config(Path("config.yaml"))
    if task == "heading":
        return headings(run, desk, name, home)
    config["ollama"].update(auto_pull=False, panel_inventory=False)
    drafts = recognize(run)
    entered = Event()
    calls = []
    pending = None

    def intercept(run, page, stop, boundary):
        # This is the final handoff. No Windows URI handler or system process runs.
        lab.isolated(desk, name)
        check(pending is not None and run is session.run and boundary == approval, "unapproved launch")
        key, status = pending
        check(page is settings_pages.PAGES[key] and page.uri == URIS[key], "wrong page "+key)
        check(stop is panel.stop and not stop.is_set(), "missing cancellation guard")
        calls.append((key, status))
        if status == "cancelled":
            entered.set()
            check(stop.wait(5), "panel did not forward cancellation")
        return status

    with (patch.object(settings_navigation, "_launch", side_effect=intercept) as handoff,
          patch.object(launch, "_spawn", side_effect=AssertionError("unexpected app launch")) as spawn,
          closing(Session(config, run)) as session,
          patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")) as model,
          closing(Panel(tk.Tk(), session, start_in_ask=True)) as panel):
        root = panel.root
        root.update()
        approval = (70, root.winfo_id())

        def wait(*, cancel=False):
            deadline = time.monotonic() + 12
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "Settings panel timeout")
                if cancel and entered.is_set() and not panel.stop.is_set():
                    panel.cancel()
                root.update()
                time.sleep(.01)
            root.update()

        def enter():
            with patch.object(root, "focus_get", return_value=panel.entry):
                panel.enter(None)

        def preview(key):
            check(not panel.busy and handoff.call_count == len(calls) and panel.navigation_action() == "Open Settings"
                  and panel.open_button.winfo_manager() and panel.open_button.cget("text") == "Open Settings"
                  and panel.summary.cget("text") == "Windows Settings · Preview"
                  and settings_pages.PAGES[key].path in panel.detail.cget("text"), "preview "+key)

        def submit(key, status, trigger):
            nonlocal pending
            check(pending is None and key in URIS and status in TITLES, "unexpected case")
            before, start = len(calls), len(run.events)
            pending = key, status
            trigger()
            wait(cancel=status == "cancelled")
            pending = None
            events = [e["status"] for e in run.events[start:] if e["event"] == "windows_settings"]
            check(calls[before:] == [(key, status)] and events == [status]
                  and panel.summary.cget("text") == TITLES[status],
                  f"expected {key} {status}, got {events} ({panel.summary.cget('text')})")
            check(not panel.work.pid and not panel.work.check and not panel.work.ticket, "retained permission")

        with patch("skyfall.interruption.input_reader", return_value=lambda: approval):
            wait()
            check(not panel.auto_open.get() and not panel.allow_start.get() and not panel.ai.get(),
                  "unexpected startup permission")
            for label, key in (("Windows Settings", "home"), ("Sound settings", "sound"),
                               ("Display settings", "display")):
                panel.shortcuts[0].invoke()
                root.update()
                button, = (b for b in panel.app_choices.winfo_children()
                           if b.winfo_class() == "Button" and b.cget("text") == label)
                check(button.winfo_ismapped(), "missing Windows page button")
                button.invoke()
                root.update()
                preview(key)
            from skyfall.appearance import AppearanceDialog
            appearance = AppearanceDialog(root, "dark", on_colors=panel.open_colors)
            root.update()
            check(not handoff.called, "unexpected appearance launch")
            submit("colors", "accepted", appearance.action.invoke)
            check(not appearance.win.winfo_exists(), "appearance dialog still active")
            # A copied page with a valid-looking heading and a changed URI must never reach the handoff.
            decoy_page = replace(settings_pages.PAGES["sound"], uri="ms-settings:sound?extra")
            try:
                settings_navigation.navigate(run, decoy_page, Event(), approval)
            except ProbeError as error:
                check(str(error) == "tabs_window", "unexpected catalog refusal")
            else:
                raise RuntimeError("substituted Settings page accepted")
            stopped = Event()
            stopped.set()
            refusal = panel.work.open_windows_settings(TYPED, boundary=approval, stop=stopped)
            check(refusal.outcome == "cancelled" and handoff.call_count == 1, "pre-cancelled launch")
            for text in ("ms-settings:sound", "Open ms-settings:bluetooth", "Change my password in Windows",
                         "Open Bluetooth settings in Windows then run a terminal", "Turn off Bluetooth in Windows"):
                panel.text.set(text)
                check(panel.navigation_action() != "Open Settings" and not panel.automatic_action(), "unsafe intent")

            # A matching title, page label and PID entry cannot establish a valid named Ask context.
            decoy = tk.Toplevel(root)
            decoy.title("Settings")
            for key in ("sound", "advanceddisplay"):
                tk.Label(decoy, text=settings_pages.PAGES[key].heading).pack()
            root.update()
            panel.pid_text.set(str(os.getpid()))
            panel.text.set(TYPED)
            check(panel.navigation_action() != "Open Settings" and not panel.automatic_action(), "PID draft accepted")
            panel.pid_text.set("")
            panel.preview()
            preview("sound")
            enter()
            preview("sound")
            panel.voice_draft(drafts["advanceddisplay"])
            preview("advanceddisplay")
            for toggle in (panel.auto_toggle, panel.launch_toggle):
                toggle.invoke()
                panel.voice_draft(drafts["sound"])
                preview("sound")
                check(not panel.automatic_action(), "one permission enabled automatic startup")
                toggle.invoke()

            panel.text.set(TYPED)
            panel.preview()
            preview("sound")
            submit("sound", "verified", panel.open_button.invoke)
            panel.auto_toggle.invoke()
            panel.launch_toggle.invoke()
            check(panel.automatic_action(), "missing combined permission")
            panel.preview()
            preview("sound")
            # The label-matched decoy must never promote an accepted result to verified.
            for key in drafts:
                status = "accepted" if key == "advanceddisplay" else "verified"
                submit(key, status, lambda: panel.voice_draft(drafts[key]))
            panel.text.set(TYPED)
            submit("sound", "unavailable", enter)
            submit("sound", "failed", enter)
            submit("sound", "uncertain", enter)
            submit("sound", "cancelled", enter)
            decoy.destroy()
            check(panel.stop.is_set() and handoff.call_count == len(calls), "retry or missed cancellation")
            check(not spawn.called and not model.called and session.router is None, "unexpected fallback")
            check(not any(word in str(run.events).lower() for word in (
                "ms-settings:", TYPED.lower(), *SPOKEN.values())), "request text or URI in audit")
    run.finish(False)
    return dict(native_launch_mocked=True, speech=len(drafts), preview=True, permissions=True, model_calls=0,
                results=calls, cancelled=True, decoy_rejected=True)
