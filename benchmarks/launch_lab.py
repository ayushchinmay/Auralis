"""Exercise a cold start with the actual Windows selector and disposable app profiles."""
from contextlib import ExitStack, closing, nullcontext
import json
import os
from pathlib import Path
import subprocess
import time
import tkinter as tk
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.edge_page_lab import owned
from benchmarks.editor_navigation_lab import check_code
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall import launch, named_window
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper


def exercise_start(name, home, job, task):
    check(branch().startswith("lab/") and task in ("chrome","msedge","code","app","stop","ai","pcbnew","eeschema"), "lab request")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank lab required")
    app = {"app": "chrome", "stop": "chrome", "ai": "code"}.get(task, task)
    kicad = app in ("pcbnew", "eeschema")
    if kicad:
        from benchmarks.kicad_lab import observe
        # Seed a local first-run profile before the cold launch. The product
        # itself never accepts a setup prompt or dismisses any dialogs.
        observe(name, home, False, schematic=app == "eeschema", exercise=lambda *_: True)
    run = Run()
    config = load_config(Path("config.yaml"))
    config["ollama"]["auto_pull"] = False
    desktop = named_window.Desktop()
    requested, children, images = [], [], []
    profile = home/"blank"
    (profile/"User").mkdir(parents=True)
    (home/"extensions").mkdir()
    (home/"tmp").mkdir(exist_ok=kicad)
    flags = ["--user-data-dir="+str(profile), "--disable-extensions", "--disable-gpu", "--new-window",
             "--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND",
             "--proxy-server=127.0.0.1:1"]
    if kicad:
        flags = []
    elif app == "code":
        settings = {"window.title": name, "window.titleBarStyle": "custom", "window.menuBarVisibility": "visible",
                    "window.newWindowDimensions": "maximized", "window.restoreWindows": "none",
                    "workbench.startupEditor": "none", "telemetry.telemetryLevel": "off",
                    "update.mode": "none", "extensions.autoUpdate": False, "extensions.autoCheckUpdates": False,
                    "workbench.enableExperiments": False, "chat.disableAIFeatures": True}
        (profile/"User/settings.json").write_text(json.dumps(settings))
        flags += ["--extensions-dir="+str(home/"extensions"), "--disable-telemetry", "--disable-updates",
                  "--disable-crash-reporter", "--skip-welcome", "--skip-release-notes"]
    else:
        flags += ["--no-first-run", "--no-default-browser-check", "--disable-sync", "--disable-background-mode",
                  "--disable-component-update", "--disable-default-apps", "--no-pings",
                  "--window-size=1440,900", "about:blank"]

    with ExitStack() as stack, closing(Session(config, run)) as session:
        root = tk.Tk()
        panel = Panel(root, session, start_in_ask=True)
        root.update()
        origin = root.winfo_id()

        def wait():
            until = time.monotonic()+45
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < until, "app timeout")
                root.update()
                time.sleep(.02)
            root.update()

        def activate(hwnd):
            lab.isolated(desk, name)
            check(len(children)==1 and any(h == hwnd and pid == children[0].pid
                  for h,pid,_ in owned(desk, job, images[0])), "wrong focus request")
            requested.append(hwnd)
            return True

        def private_launch(args, **options):
            lab.isolated(desk, name)
            check(not children and args == [options["executable"]] and not options["shell"], "duplicate or arguments")
            exe = Path(args[0])
            check(exe.stem.lower() == app and exe.is_file() and
                  (app != "code" or not (exe.parent/"data").exists()), "wrong executable")
            images.append(exe)
            # The only executable comes from the production signature gate.
            # Replace the normal profile and launch on the explicitly inactive desktop.
            env = {k: v for k,v in options["env"].items() if k.upper() in
                   ("SYSTEMROOT", "WINDIR", "COMSPEC", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS")}
            env.update(PATH=str(Path(env["SYSTEMROOT"])/"System32"), TEMP=str(home/"tmp"), TMP=str(home/"tmp"),
                       HOME=str(home), USERPROFILE=str(home), APPDATA=str(home/"roaming"), LOCALAPPDATA=str(home/"local"),
                       HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1")
            if kicad:
                for key in ("APPDATA","LOCALAPPDATA","TEMP","TMP","USERPROFILE","HOME",
                            "KICAD_CONFIG_HOME","KICAD_DOCUMENTS_HOME","KICAD_CACHE_HOME"):
                    check((home/key).is_dir(), "profile directory")
                    env[key] = str(home/key)
                env["PATH"] = str(exe.parent)+";"+env["PATH"]
                env["PYTHONNOUSERSITE"] = "1"
            with patch.dict(os.environ, env, clear=True):
                child = stack.enter_context(lab.launch(desk, name, [exe, *flags], home))
            children.append(child)
            if task == "stop":
                panel.stop.set()
            return child

        desktop.activate = activate
        stack.enter_context(patch.object(named_window, "Desktop", return_value=desktop))
        stack.enter_context(patch("skyfall.interruption.input_reader", return_value=lambda:
                                  (70, requested[-1] if requested else origin)))
        stack.enter_context(patch.object(launch, "subprocess", SimpleNamespace(
            DEVNULL=subprocess.DEVNULL, Popen=private_launch)))
        try:
            check(not panel.allow_start.get() and panel.launch_toggle.winfo_ismapped(), "initial permission")
            panel.shortcuts[0].invoke()
            root.update()
            choices = {button.cget("text"): button for button in panel.app_choices.winfo_children()
                       if button.winfo_class() == "Button"}
            check(len(choices)==12 and all(b.winfo_ismapped() for b in choices.values()), "app choices")
            size = (root.winfo_width(), root.winfo_height())
            choices["Chrome"].invoke()
            root.update()
            check(not children and panel.text.get() == "Open Chrome" and not panel.app_choices.winfo_ismapped()
                  and panel.note.winfo_ismapped()
                  and panel.navigation_action() == "Open app", "app menu should only prepare a request")
            panel.text.set("Start Chrome then run a terminal")
            check(not panel.navigation_action(), "unsupported tail")
            if task in ("chrome", "app"):
                words = "open chrome" if task == "app" else "where is the task manager in chrome"
                with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                    audio = synthesize(sample, words, "Zira")
                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                       Event(), ask=True, browser="named")
                    check(draft.text and panel.ask_mode.get(), "voice draft")
                panel.auto_toggle.invoke()
                panel.voice_draft(draft)
                wait()
                check(not children, "implicit launch permission")
                panel.launch_toggle.invoke()
                panel.voice_draft(draft)
            else:
                if task == "ai":
                    panel.checkbox.invoke()
                    wait()
                text = {"code": "Start VS Code then open Search then Problems",
                        "msedge": "Open Edge and open privacy settings",
                        "pcbnew": "Open board statistics in KiCad",
                        "eeschema": "Open the electrical rules checker in KiCad Schematic Editor",
                        "ai": "Where can I change the keys for commands in VS Code?",
                        "stop": "Open Chrome then open task manager"}[task]
                panel.text.set(text)
                panel.launch_toggle.invoke()
                panel.preview()
                check(not children and not panel.busy, "preview launched")
                panel.open_button.invoke()
            wait()
            actions = [e for e in run.events if e["event"] in ("application","browser_navigation","editor_navigation")]
            keys = [e.get("action", "app") for e in actions]
            check(len(children)==1, "launch "+panel.detail.cget("text"))
            check(not panel.work.pid and not panel.work.check, "stale connection")
            if task == "stop":
                check(not actions and not requested and panel.stop.is_set(), "action after stop")
                return dict(started=app, stopped=True)
            expected = {"app":["app"],"chrome":["tasks"],"msedge":["privacy"],
                        "pcbnew":["stats"],"eeschema":["erc"],
                        "code":["find","problems"],"ai":["bindings"]}[task]
            check(keys == expected and all(e["status"] in ("opened","present") for e in actions),
                  str([(e.get("action"), e["status"]) for e in actions])+panel.detail.cget("text"))
            check(len(requested)==1, "no confirmed focus")
            pid = children[0].pid
            titles = dict(lab.windows(desk, pid))
            if app == "code":
                check_code(requested[0],pid,keys[-1])
            elif kicad:
                title = "Board Statistics" if app == "pcbnew" else "Electrical Rules Checker"
                check(title in titles.values(), "dialog not verified")
            elif task == "chrome":
                check("Task Manager - Google Chrome" in titles.values(), "task window")
            elif task == "msedge":
                check(titles[requested[0]].startswith("Settings"), "settings window")
            elif task == "app":
                panel.open_button.invoke()
                wait()
                check(len(children)==1 and "Switched" in panel.detail.cget("text"), "duplicate startup")
            panel.practice()
            wait()
            check(not panel.allow_start.get() and not panel.auto_open.get(), "start permission survived")
            return dict(started=app, verified=keys, menu=size,
                        model=session.router.row["selected_model"] if session.router else None)
        finally:
            panel.close()
            lab.isolated(desk, name)
            for exe in images:
                for hwnd, _, _ in owned(desk, job, exe):
                    lab.user.PostMessageW(hwnd,0x10,0,0)
                until = time.monotonic()+4
                while owned(desk, job, exe) and time.monotonic()<until:
                    time.sleep(.05)
            for child in children:
                lab.kernel.WaitForSingleObject(child.process, 1500)
