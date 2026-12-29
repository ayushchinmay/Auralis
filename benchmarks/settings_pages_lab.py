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
from skyfall import launch, powertoys, settings_navigation, settings_pages
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.ollama import ProbeError
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper


TYPED = "Where can I change which speakers Windows uses?"
SPOKEN = {
    "installed": "open installed apps",
    "storagesense": "open storage sense",
    "advancednetwork": "open advanced network settings",
    "ethernet": "open windows ethernet settings",
    "gamebar": "open windows game bar settings",
    "captures": "open windows capture settings",
    "autoplay": "open windows auto play settings",
    "usb": "open windows u s b settings",
    "about": "where can i check how much ram i have",
    "troubleshoot": "where can i find the windows troubleshooters",
    "advanceddisplay": "where can i change my refresh rate",
    "sound": "where can i choose my speakers in windows",
    "bluetooth": "open bluetooth settings in windows",
    "mixer": "where can i make one app quieter in windows",
    "nightlight": "where can i reduce blue light on my screen",
    "pointer": "where can i make my mouse pointer bigger",
}
EXTRA = {
    "installed": "ms-settings:appsfeatures", "storagesense": "ms-settings:storagepolicies",
    "advancednetwork": "ms-settings:network-advancedsettings", "ethernet": "ms-settings:network-ethernet",
    "gamebar": "ms-settings:gaming-gamebar", "captures": "ms-settings:gaming-gamedvr",
    "autoplay": "ms-settings:autoplay", "usb": "ms-settings:usb",
    "about": "ms-settings:about", "troubleshoot": "ms-settings:troubleshoot",
}
URIS = {**EXTRA, "storage": "ms-settings:storagesense", "advanceddisplay": "ms-settings:display-advanced", "sound": "ms-settings:sound",
        "bluetooth": "ms-settings:bluetooth", "colors": "ms-settings:personalization-colors",
        "mixer": "ms-settings:apps-volume", "pointer": "ms-settings:easeofaccess-mousepointer",
        "nightlight": "ms-settings:nightlight"}
TITLES = {
    "verified": "Page confirmed", "accepted": "Check Windows Settings", "unavailable": "Settings unavailable",
    "cancelled": "Stopped", "failed": "Could not open Settings", "uncertain": "Check Windows Settings",
}


def recognize(run):
    """Exercise the packaged offline speech stream without an audio device."""
    from skyfall.system_status import SPOKEN as questions
    drafts = {}
    status = []
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for key, words in SPOKEN.items():
            audio = synthesize(sample, words, "Zira")
            draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
            check(draft.text and not draft.review_only and draft.text.lower().rstrip("?.") == words
                  and settings_pages.request(draft.text) == settings_pages.PAGES[key],
                  "speech mismatch "+key)
            drafts[key] = draft
        for words in questions:
            audio = synthesize(sample, words, "Zira")
            draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
            check(draft.text == words and not draft.review_only, "status speech mismatch "+words)
            status.append(draft)
    return drafts, status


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
                              ("ms-settings:sound?extra", b"unavailable"),
                              *((value, b"available") for value in EXTRA.values())):
            result = subprocess.run([helper, "probe", uri], timeout=8, **options)
            check(not result.returncode and result.stdout.strip() == expected, "registration or catalog mismatch")
        # This pipe cannot carry approval. No application may be activated.
        denied = subprocess.run([helper, "open", "ms-settings:sound", "Sound"], timeout=8, **options)
        check(not denied.returncode and denied.stdout.splitlines() == [b"ready", b"cancelled"], "expected refusal")
        for page in settings_pages.CHILD_PAGES:
            denied = subprocess.run([helper, "route", page.uri, page.heading], timeout=8, **options)
            check(denied.stdout.splitlines() == [b"ready", b"cancelled"], "route without approval")
        for uri, label in (("ms-settings:sound", "Sound"), ("ms-settings:apps-volume", "Graphics")):
            denied = subprocess.run([helper, "route", uri, label], timeout=8, **options)
            check(denied.stdout.strip() == b"unavailable", "unapproved route")
        with (home/"SettingsPage.exe").open("xb") as out:
            out.write(Path(helper).read_bytes())
    # Use the same fixed-argument handoff as PowerToys. Our test executable
    # rejects other requests and independently checks its inherited desktop.
    lab.isolated(desk, name)
    with powertoys._send(program, "FancyZones") as child:
        check(child.wait(timeout=8) == 2 and not (home/"heading.txt").exists(), "wrong module accepted")
    with powertoys._send(program, "KBM") as child:
        check(child.wait(timeout=16) == 0, "heading fixture failed")
    report = (home/"heading.txt").read_text(encoding="utf-8-sig")
    check(report == "ok", report[:128])
    return dict(registered=True, denied_at_eof=True, uia="fixture heading, decoys, interruption and navigation",
                module_handoff="KBM fixture", actual_launch=False)


def intent(run, config, desk, name, *, tools=False):
    examples = (
        ("Where can I keep one window above the others in PowerToys?", "AlwaysOnTop"),
        ("How can I arrange windows in a grid in PowerToys?", "FancyZones"),
        ("Where can I make one key act like another in PowerToys?", "KBM"),
        ("Where can I see keyboard shortcut hints in PowerToys?", "ShortcutGuide"),
        ("Where can I measure the width of a screen region in PowerToys?", "MeasureTool"),
        ("Where can I see the color value of a pixel in PowerToys?", "ColorPicker"),
        ("Where can I extract text from a picture in PowerToys?", "PowerOcr"),
        ("Where can I change many file names at once in PowerToys?", "PowerRename"),
        ("How can I make photos smaller in PowerToys?", "ImageResizer"),
        ("Where can I preview a file in PowerToys?", "Peek"),
    ) if tools else (
        ("Where can I check how much free space is left in Windows?", "storage"),
        ("Where can I manage how often automatic storage cleanup is used in Windows?", "storagesense"),
        ("Where can I see a list of installed programs in Windows?", "installed"),
        ("Where can I see my computer hardware specifications in Windows?", "about"),
        ("Where can I see all my network adapters in Windows?", "advancednetwork"),
        ("Where can I see wired connection properties in Windows?", "ethernet"),
        ("Where can I make the music quieter for a single application in Windows?", "mixer"),
        ("How do I make my screen warmer at night in Windows?", "nightlight"),
        ("Where can I make my mouse pointer easier to see in Windows?", "pointer"),
    )
    config["ollama"].update(prepare_after_idle=False, prepare_on_enable=False)
    pages = powertoys.MODULES if tools else settings_pages.PAGES
    with (patch.object(settings_navigation, "_launch", return_value="verified") as windows,
          patch.object(powertoys, "navigate", return_value="verified") as power,
          patch.object(launch, "_spawn", side_effect=AssertionError("unexpected app launch")),
          closing(Session(config, run)) as session,
          patch.object(session, "model_call", wraps=session.model_call) as model,
          closing(Panel(tk.Tk(), session, start_in_ask=True)) as panel):
        launch_page, other = (power, windows) if tools else (windows, power)
        root = panel.root
        root.update()
        approval = (70, root.winfo_id())

        def wait():
            deadline = time.monotonic() + 90
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "panel timeout")
                root.update()
                time.sleep(.015)
            root.update()

        with patch("skyfall.interruption.input_reader", return_value=lambda: approval):
            wait()
            panel.text.set(examples[0][0])
            panel.auto_toggle.invoke()
            panel.launch_toggle.invoke()
            panel.preview()
            check(not panel.automatic_action() and panel.open_button.cget("state") == "disabled"
                  and not launch_page.called and not model.called, "AI off")
            panel.checkbox.invoke()
            wait()
            for index, (words, key) in enumerate(examples):
                panel.text.set(words)
                panel.preview()
                check(panel.automatic_action() and not panel.busy and model.call_count == index
                      and launch_page.call_count == index and pages[key].heading
                      in panel.detail.cget("text"), "preview "+key)
                with patch.object(root, "focus_get", return_value=panel.entry):
                    panel.enter(None)
                wait()
                check(launch_page.call_count == index+1 and launch_page.call_args.args[1] == (key if tools else pages[key]),
                      "wrong route for "+key+" "+panel.summary.cget("text"))
            selected = session.router.row["selected_model"]
            session.release_model()
            panel.open_button.invoke()
            wait()
            check(launch_page.call_count == len(examples)+1 and model.call_count == len(examples) and session.router is None
                  and launch_page.call_args.args[1] == (key if tools else pages[key]), "repeat inference")
            panel.checkbox.invoke()
            wait()
            check(not panel.work.windows_meanings and not panel.automatic_action(), "stale hint")
            if tools:
                for index, (module, entry) in enumerate(pages.items(), len(examples)+2):
                    panel.text.set(entry.command)
                    panel.preview()
                    check(panel.summary.cget("text") == "PowerToys · Preview" and panel.automatic_action()
                          and entry.heading in panel.detail.cget("text"), "PowerToys preview")
                    panel.open_button.invoke()
                    wait()
                    check(launch_page.call_count == index and launch_page.call_args.args[1] == module and
                          model.call_count == len(examples), "explicit module did not use the direct route")
            other.assert_not_called()
            check(not any(words.lower() in str(run.events).lower() for words, _ in examples), "question logged")
    run.finish(False)
    return dict(model=selected, native_launch_mocked=True, choices=[k for _, k in examples],
                repeated_without_model=True, probes=[{k: r.get(k) for k in ("probe_ms", "load_ms", "vram_spill")}
                                                      for r in run.events if "probe_ms" in r])


def exercise_settings(name, home, job, task):
    check(os.name == "nt" and branch().startswith("lab/") and job
          and task in ("navigation", "heading", "intent", "powertoys"), "Windows Settings lab only")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank lab directory required")
    run, config = Run(), load_config(Path("config.yaml"))
    if task == "heading":
        return headings(run, desk, name, home)
    config["ollama"].update(auto_pull=False, panel_inventory=False)
    if task in ("intent", "powertoys"):
        return intent(run, config, desk, name, tools=task == "powertoys")
    drafts, readings = recognize(run)
    entered = Event()
    calls = []
    pending = None

    def intercept(run, page, stop, boundary, *, follow=False):
        # This is the final handoff. No Windows URI handler or system process runs.
        lab.isolated(desk, name)
        check(pending is not None and run is session.run and boundary == approval, "unapproved launch")
        key, status = pending
        check(page is settings_pages.PAGES[key] and page.uri == URIS[key], "wrong page "+key)
        check(stop is panel.stop and not stop.is_set(), "missing cancellation guard")
        check(follow == (page in settings_pages.CHILD_PAGES), "wrong redirect scope")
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
                check(time.monotonic() < deadline,
                      f"Settings panel timeout at {pending}, {len(calls)} handoffs, voice={panel.voice_open}")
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
            from skyfall import system_status
            with patch.object(session.task_badge, "capacity") as badge:
                count = 0
                gpu = system_status.read("vram")
                for draft in readings:
                    panel.voice_draft(draft, origin=approval)
                    wait()
                    kind = system_status.request(draft.text)
                    if kind == "vram" and gpu is None:
                        check(panel.summary.cget("text") == "Reading unavailable" and badge.call_count == count,
                              "unsupported GPU")
                        continue
                    count += 1
                    check(badge.call_count == count and badge.call_args.args[0] == approval, "missing status badge")
                    sample = badge.call_args.args[1]
                    check(sample.kind == kind and sample.describe(session.config) ==
                          (panel.summary.cget("text"), panel.detail.cget("text")), "wrong reading")
                    check(not handoff.called and not model.called and not spawn.called, "unexpected launch")
                panel.preview()
                wait()
                check(badge.call_count == count and panel.summary.cget("text") == "Windows drive",
                      "status preview")
                panel.text.set("How much RAM do I have?")
                enter()
                wait()
                check(panel.summary.cget("text") == "System RAM" and badge.call_count == count+1,
                      "typed status")
                check("GiB" not in str(run.events), "capacity logged")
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

            for key, label in (("about", "Device identifiers"), ("installed", "Installed app names"),
                               ("ethernet", "Network details"), ("advancednetwork", "Network details")):
                panel.text.set(SPOKEN[key])
                panel.preview()
                preview(key)
                check(label in panel.detail.cget("text"), "missing disclosure")
            panel.text.set(TYPED)
            panel.preview()
            preview("sound")
            submit("sound", "verified", panel.open_button.invoke)
            panel.auto_toggle.invoke()
            panel.launch_toggle.invoke()
            check(panel.automatic_action(), "missing combined permission")
            panel.preview()
            preview("sound")
            # Feed synthesized audio through the real listening and dispatch pipeline.
            # Change only the input timestamp midway, keeping panel focus unchanged.
            with compiled_helper(run, "SpeechSample") as sample:
                audio = synthesize(sample, SPOKEN["sound"], "Zira")
            baseline = handoff.call_count
            started = Event()

            def microphone(program, hwnd, stop, update, badge):
                check(hwnd == approval[1] and not stop.is_set(), "voice activation")
                update("listening")
                started.set()
                return nullcontext(chunks(audio, False))

            with (patch("skyfall.voice.microphone", side_effect=microphone) as mic,
                  patch("skyfall.voice.await_wake", return_value=True) as wake):
                def activate(button, key):
                    panel.voice_button.invoke()
                    button.focus_force()
                    root.update()
                    button.event_generate(f"<KeyRelease-{key}>")
                    button.event_generate(f"<KeyPress-{key}>")
                    check(panel.voice_focus is None, "started without a complete key stroke")
                    button.event_generate(f"<KeyRelease-{key}>")
                    check(panel.voice_focus == approval[1], "voice button did not activate")

                activate(panel.voice_wake, "Return")
                check(started.wait(8), "no speech input")
                with patch("skyfall.interruption.input_reader", return_value=lambda: (71, approval[1])):
                    wait()
                check(panel.summary.cget("text") == "Voice action paused" and panel.text.get() == drafts["sound"].text
                      and handoff.call_count == baseline and not panel.voice_open, "stale voice action")
                submit("sound", "verified", lambda: activate(panel.voice_start, "space"))
                check(wake.call_count == 1 and mic.call_count == 2, "voice activation count")
            # The label-matched decoy must never promote an accepted result to verified.
            for key in drafts:
                status = "accepted" if key == "advanceddisplay" else "verified"
                submit(key, status, lambda: panel.voice_draft(drafts[key]))
            disk = "If free disk space is below 10 GB, open Windows Storage settings"
            panel.text.set(disk)
            with patch.object(system_status, "read", side_effect=[
                    system_status.Capacity("disk", 100000000000, 10000000000),
                    system_status.Capacity("disk", 100000000000, 9999999999)]) as read:
                panel.preview()
                check(not read.called and panel.navigation_action() == "Run check" and
                      panel.automatic_action(), "conditional settings preview")
                enter()
                wait()
                check(read.call_count == 1 and panel.summary.cget("text") == "Condition not met",
                      "Windows Storage opened at equality")
                submit("storage", "verified", enter)
                check(read.call_count == 2 and panel.work.app_replay == disk, "storage condition lost")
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
    return dict(native_launch_mocked=True, status_readings=len(readings), speech=len(drafts), preview=True, permissions=True, model_calls=0,
                results=calls, cancelled=True, decoy_rejected=True, interrupted_voice_reviewed=True)
