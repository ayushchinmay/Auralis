"""Exercise a blank portable Audacity 3 on a non-input desktop. No projects or recording."""
from contextlib import ExitStack, closing, nullcontext
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import subprocess
import time
from threading import Event
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall import launch, named_window, win_trust
from skyfall.audit import Run, branch


def portable(home, desktop, stack):
    source = stack.enter_context(launch.executable("audacity", desktop))
    # https://manual.audacityteam.org/man/portable_audacity.html
    # Don't copy the user's settings, optional modules, plug-ins or project files.
    profile, temp = home/"Portable Settings", home/"Session"
    profile.mkdir()
    temp.mkdir()
    config = ("WantAssociateFiles=0\nNewPrefsInitialized=1\n[Version]\nMajor=3\nMinor=7\nMicro=6\n"
              "[GUI]\nShowSplashScreen=0\nLanguage=en\n[Effects]\nSkipEffectsScanAtStartup=1\n"
              "[Update]\nDefaultUpdatesChecking=0\nUpdateNoticeShown=1\n"
              "[Directories]\nTempDir=" + temp.as_posix() + "\n")
    (profile/"audacity.cfg").write_text(config, encoding="utf-8")
    program = home/"Audacity.exe"
    for original in (source, *source.parent.glob("*.dll")):
        dest = program if original == source else home/original.name
        with win_trust.locked_image(original), dest.open("xb") as f:
            check(original.stat().st_size <= 64*1024*1024, "oversize component")
            f.write(original.read_bytes())
        handle = stack.enter_context(win_trust.locked_image(dest))
        if dest == program:
            check(launch.verified("audacity", dest, handle), "untrusted lab copy")
    return program


def close_blank(desk, name, child):
    for _ in range(3):
        lab.isolated(desk, name)
        if lab.kernel.WaitForSingleObject(child.process, 0) == 0:
            return
        for h, _ in lab.windows(desk, child.pid):
            if lab.user.IsWindowEnabled(h):
                lab.user.PostMessageW(h, 0x10, 0, 0)
        if lab.kernel.WaitForSingleObject(child.process, 900) == 0:
            return
    # The containing job owns this disposable app and all its children.
    check(lab.kernel.TerminateProcess(child.process, 0) and
          lab.kernel.WaitForSingleObject(child.process, 4000) == 0, "blank instance did not exit")


def close_missing_reporter(desktop, hwnd, pid):
    """The disposable copy deliberately omits crash submission helpers."""
    import re
    buf = c.create_unicode_buffer(1024)
    cls = c.create_unicode_buffer(100)
    messages, buttons = [], []
    @lab.visit
    def collect(ch, data):
        desktop.window_class(ch,cls,len(cls))
        owner = w.DWORD()
        if (desktop.identity(ch,c.byref(owner)) and owner.value == pid and desktop.visible(ch)
                and cls.value in ("Static", "Button") and
                lab.user.SendMessageTimeoutW(ch,13,len(buf),c.byref(buf),2,250,None)):
            if cls.value == "Button":
                buttons.append((ch,buf.value))
            elif buf.value:
                messages.append(" ".join(buf.value.split()))
        return True
    lab.user.EnumChildWindows(hwnd,collect,0)
    if (len(messages) == len(buttons) == 1 and buttons[0][1] == "OK" and
            re.fullmatch(r"\d\d:\d\d:\d\d: Error: Crashpad init error: Cannot start crashpad handler",
                         messages[0],re.I)):
        return lab.user.PostMessageW(buttons[0][0],0xf5,0,0)


def exercise(name, home, job, task, audio):
    check(job and branch().startswith("lab/") and home.name == name and not any(home.iterdir())
          and home.resolve() == home and home.parent.parent == Path("artifacts/runs").resolve(), "lab only")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    desktop = named_window.Desktop()
    lab.user.EnumChildWindows.argtypes = [w.HWND, lab.visit, w.LPARAM]
    lab.user.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, c.c_void_p, w.UINT, w.UINT, c.c_void_p]
    lab.user.IsWindowEnabled.argtypes = [w.HWND]
    lab.kernel.TerminateProcess.argtypes = [w.HANDLE,w.UINT]
    with ExitStack() as stack:
        exe = portable(home, desktop, stack)
        env = {k: v for k,v in os.environ.items() if k.upper() in
               ("SYSTEMROOT", "WINDIR", "COMSPEC", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS")}
        sysdir = Path(env["SYSTEMROOT"])/"System32"
        (home/"Temp").mkdir()
        env.update(PATH=str(sysdir), TEMP=str(home/"Temp"), TMP=str(home/"Temp"), HOME=str(home), USERPROFILE=str(home),
                   APPDATA=str(home), LOCALAPPDATA=str(home), HTTP_PROXY="http://127.0.0.1:1",
                   HTTPS_PROXY="http://127.0.0.1:1", ALL_PROXY="http://127.0.0.1:1")
        existing = subprocess.run([sysdir/"tasklist.exe", "/FI", "IMAGENAME eq Audacity.exe", "/NH"],
                                  stdin=subprocess.DEVNULL, capture_output=True, check=True,
                                  timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
        check(b"audacity.exe" not in existing.stdout.lower(), "Audacity already open")
        with patch.dict(os.environ, env, clear=True):
            child = stack.enter_context(lab.launch(desk, name, [exe], home))
        stack.callback(close_blank, desk, name, child)
        deadline = time.monotonic()+12
        while True:
            lab.isolated(desk, name)
            check(lab.kernel.WaitForSingleObject(child.process, 0) == 258, "blank editor exited")
            windows = lab.windows(desk, child.pid)
            if len(windows) == 1 and windows[0][1] == "Audacity":
                h = windows[0][0]
                cls = c.create_unicode_buffer(100)
                desktop.window_class(h,cls,len(cls))
                if cls.value == "#32770":
                    time.sleep(.6)
                    if close_missing_reporter(desktop,h,child.pid):
                        time.sleep(.2)
                        continue
            if len(windows) == 1 and windows[0][1] == "Audacity" and desktop.ready(windows[0][0]):
                hwnd = windows[0][0]
                time.sleep(.4)
                cls = c.create_unicode_buffer(100)
                desktop.window_class(hwnd,cls,len(cls))
                if (windows == lab.windows(desk, child.pid) and desktop.ready(hwnd)
                        and cls.value == "wxWindowNR" and desktop.enabled(hwnd)):
                    break
            known = ("Audacity", "Welcome to Audacity!", "Audacity is starting up...", "Error",
                     "Audacity Startup Failure", "Select Language", "App Update", "Missing Plugins",
                     "Update Notification", "Audacity Preferences", "Audacity Error")
            if time.monotonic() >= deadline:
                ids = []
                for h, s in windows:
                    cls = c.create_unicode_buffer(100)
                    desktop.window_class(h,cls,len(cls))
                    ids.append((s if s in known else "other",cls.value,desktop.ready(h)))
                raise RuntimeError("waiting for blank project " + repr(ids))
            time.sleep(.1)
        return trial(task, desk, name, child.pid, hwnd, desktop, exe, stack, audio)


# From the independent read-only MSAA inspection of a fresh English Audacity 3.7.6.
# No product destinations or app internals are used to assert the page number.
PAGES = ("Audio Settings", "Playback", "Recording", "MIDI Devices", "Quality", "Interface",
         "Tracks", "Import / Export", "Directories", "Effects", "Shortcuts", "Modules", "Application")
REQUESTS = ("Open audio settings", "Open playback settings", "Open recording settings", "Open MIDI devices",
            "Open quality settings", "Open interface settings", "Open track settings", "Open import export settings",
            "Open directory settings", "Open effect settings", "Open keyboard shortcuts", "Open module settings",
            "Open application settings")


def selected(desk, name, desktop, pid, hwnd, page):
    lab.isolated(desk,name)
    popup = desktop.owner(hwnd,6)
    check(popup and (popup, "Preferences: " + PAGES[page]) in lab.windows(desk,pid)
          and not desktop.enabled(hwnd) and desktop.owner(popup,4) == hwnd, "wrong dialog "+str(page))
    trees = []
    @lab.visit
    def collect(child, data):
        cls, owner = c.create_unicode_buffer(64), w.DWORD()
        if (desktop.identity(child,c.byref(owner)) and owner.value == pid and desktop.visible(child)
                and desktop.window_class(child,cls,len(cls)) and cls.value == "SysTreeView32"):
            trees.append(child)
        return True
    lab.user.EnumChildWindows(popup,collect,0)
    check(len(trees) == 1, "missing or duplicate navigator")

    def relation(kind, node=None):
        value = c.c_size_t()
        check(lab.user.SendMessageTimeoutW(trees[0],0x110a,kind,node,2,400,c.byref(value)), "tree timeout")
        return value.value
    current, expected = relation(9), relation(0)
    for _ in range(page):
        check(expected, "tree too short")
        expected = relation(1,expected)
    check(current and expected == current, "selected index mismatch "+str(page))
    return popup


def trial(task, desk, name, pid, hwnd, desktop, exe, stack, audio):
    import tkinter as tk
    from benchmarks.installed_voice_lab import speech_only
    from benchmarks.voice_lab import chunks
    from skyfall.config import load_config
    from skyfall.panel import Panel
    from skyfall.session import Session
    from skyfall.voice import DEFAULTS, transcribe
    from skyfall.windows import compiled_helper

    check(task in ("audacity-pages","audacity-latency","intent","workspace","audio-read"), "unknown Audacity task")
    ai = task in ("intent", "workspace")
    run, config = Run(), load_config(Path("config.yaml"))
    config["ollama"].update(auto_pull=False, panel_inventory=False, prepare_on_enable=False, prepare_after_idle=False)
    session = stack.enter_context(closing(Session(config,run)))
    panel = stack.enter_context(closing(Panel(tk.Tk(),session,start_in_ask=True)))
    # Focus is simulated here. Keep the panel clear of the real editor's menu and tree.
    panel.root.geometry("+1100+20")
    panel.root.update()
    origin = panel.root.winfo_id()
    focus, pages, timings = [], [], []

    def target():
        pop = desktop.owner(hwnd,6)
        return pop if pop and desktop.visible(pop) and desktop.enabled(pop) else hwnd

    def activate(window):
        check(not focus and window == target(), "unexpected focus")
        focus.append(window)
        return True

    def wait():
        deadline = time.monotonic()+60
        while panel.busy:
            lab.isolated(desk,name)
            check(time.monotonic() < deadline, "panel timeout")
            panel.root.update()
            time.sleep(.012)
        panel.root.update()

    def request(text, page, *, draft=None, infer=False, status="opened"):
        focus.clear()
        previous = target()
        start = len(run.events)
        panel.text.set(text)
        panel.preview()
        expected = "Run plan" if task == "workspace" and text.startswith("Help me ") else "Open with AI" if infer else "Open"
        check(panel.navigation_action() == expected and not panel.busy and not focus, "preview "+text)
        began = time.monotonic()
        if draft:
            panel.voice_draft(draft)
        else:
            panel.open_button.invoke()
        wait()
        timings.append(round((time.monotonic()-began)*1000))
        states = [e["status"] for e in run.events[start:] if e["event"] == "editor_navigation"]
        check(states == [status], f"{text} expected {status}, got {states} after {pages}, modal={target()!=hwnd}")
        current = selected(desk,name,desktop,pid,hwnd,page)
        check(focus == [previous] and (previous == hwnd or previous == current), "lost modal")
        check(not panel.work.ticket and panel.work.app_replay and not panel.work.pid, "unexpected attachment")
        pages.append(page)

    desktop.activate = activate
    def paths(app, folder):
        check(app == "audacity", "unexpected program")
        return (os.path.normcase(exe),)

    # Only redirect the known installation path to the signed lab copy.
    # On an inactive desktop, simulate the input clock and focus transfer.
    with (patch.object(named_window,"_paths",side_effect=paths),
          patch.object(named_window,"Desktop",return_value=desktop),
          patch("skyfall.interruption.input_reader",return_value=lambda: (53,target() if focus else origin)),
          patch.object(session,"model_call",wraps=session.model_call) as calls):
        if not ai:
            calls.side_effect = AssertionError("unexpected inference")
        check(not panel.auto_open.get() and not panel.allow_start.get() and not panel.work.pid, "unexpected permission")
        if task == "audio-read":
            with compiled_helper(run,"SpeechBridge") as engine:
                speech_only(engine)
                draft = transcribe(engine,lambda: nullcontext(chunks(audio,False)),False,DEFAULTS,
                                   Event(),ask=True,browser="named")
            check(draft.text == "What is my buffer length in Audacity?" and not draft.review_only, "timing speech")
            panel.voice_draft(draft)
            check(not focus and not panel.busy and target() == hwnd, "voice draft acted")
            panel.preview()
            check(not focus and target() == hwnd and "read project rate" in panel.detail.cget("text"), "timing preview")
            panel.auto_toggle.invoke()
            request(draft.text, 0, draft=draft)
            check("Buffer 100 ms. Project 44,100 Hz. Default 44,100 Hz." in panel.detail.cget("text"), "wrong readings")
            request("Now open Playback settings",1)
            request("Now open Audio timing",0)
            request(panel.work.app_replay,0,status="present")
            check("Buffer 100 ms" in panel.detail.cget("text"), "repeat")
            request("Open playback settings in Audacity",1)
            request("Open audio timing in Audacity",0)
            check("Buffer 100 ms" in panel.detail.cget("text") and "44100" not in str(run.events)
                  and "44,100" not in str(run.events), "wrong result or numeric leak")
        elif task == "workspace":
            prompt = "Help me check playback devices for my headphones in Audacity"
            panel.text.set(prompt)
            panel.preview()
            check(panel.navigation_action() == "Run plan" and not panel.automatic_action()
                  and "Audio settings / Playback settings" in panel.detail.cget("text"), "preview choices")
            panel.checkbox.invoke()
            wait()
            panel.auto_toggle.invoke()
            check(not panel.automatic_action() and not calls.call_count and not focus, "implicit inference")
            request(prompt, 0, infer=True)
            replay = panel.work.app_replay
            check(replay == "Open Audio settings in Audacity", "unexpected plan")
            panel.checkbox.invoke()
            wait()
            check(calls.call_count == 1 and session.router is None, "model not released")
            request("Open playback settings in Audacity", 1)
            request(replay, 0)
        elif ai:
            with patch.dict(config["safety"],max_batch=2):
                request("Open preferences in Audacity",0)
            request("Open playback settings in Audacity",1)
            panel.checkbox.invoke()
            wait()
            request("In Audacity, show me where to route the sound to my headphones", 0, infer=True)
            replay = panel.work.app_replay
            panel.checkbox.invoke()
            wait()
            check(calls.call_count == 1 and session.router is None, "model release")
            request("Open playback settings in Audacity",1)
            request(replay,0)
        else:
            words = ("where can i reduce latency for audio recordings in audacity" if task == "audacity-latency"
                     else "where can i reduce audio latency in audacity")
            with compiled_helper(run,"SpeechBridge") as engine:
                speech_only(engine)
                draft = transcribe(engine,lambda: nullcontext(chunks(audio,False)),False,DEFAULTS,
                                   Event(),ask=True,browser="named")
            check(draft.text and draft.text.lower() == words, "voice mismatch")
            panel.voice_draft(draft)
            check(not focus and not panel.busy and target() == hwnd, "preview acted")
            with patch.dict(config["safety"],max_batch=2):
                panel.open_button.invoke()
                wait()
                check(not focus and target() == hwnd and not panel.work.app_replay, "over budget")
            panel.auto_toggle.invoke()
            request(draft.text,0,draft=draft)
            request(panel.work.app_replay,0,status="present")
            if task == "audacity-latency":
                request("Open playback settings in Audacity",1)
                request("Help me find recording latency settings in Audacity",0)
                request("Where can I reduce playback latency in Audacity?",0,status="present")
            else:
                for page in range(1,len(PAGES)):
                    request(REQUESTS[page]+" in Audacity",page)
                request("Open preferences in Audacity",12,status="present")
                request("Where can I change the sample rate in Audacity?",0)
                request("In Audacity, show me where to pick my headphones",0,status="present")
        check(calls.call_count == int(ai) and session.router is None and not session.models.failed.is_set(), "unexpected model")
        panel.text.set("")
        run.finish(False)
        return dict(pages=pages, ms=timings, speech=not ai, model_calls=calls.call_count,
                    probes=[{k:row.get(k) for k in ("selected_model","probe_ms","load_ms","vram_spill")}
                            for row in run.events if row.get("selected_model") and "probe_ms" in row])
