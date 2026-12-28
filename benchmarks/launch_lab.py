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


def profile_flags(app, home, name, *, hidden_bar=False):
    kicad = app in ("pcbnew", "eeschema")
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
        if hidden_bar:
            settings["workbench.activityBar.location"] = "hidden"
        (profile/"User/settings.json").write_text(json.dumps(settings))
        flags += ["--extensions-dir="+str(home/"extensions"), "--disable-telemetry", "--disable-updates",
                  "--disable-crash-reporter", "--skip-welcome", "--skip-release-notes"]
    else:
        flags += ["--no-first-run", "--no-default-browser-check", "--disable-sync", "--disable-background-mode",
                  "--disable-component-update", "--disable-default-apps", "--no-pings",
                  "--window-size=1440,900", "about:blank"]
    return flags


SEQUENCES = ("sequence", "sequence-stop", "sequence-voice", "sequence-ai", "sequence-goals", "sequence-recover")


def purposes(panel, children, requested, run, desk, wait, *, recover):
    """Recognize familiar goals without model access, including a missing Activity Bar."""
    def actions():
        rows = [e for e in run.events if e["event"] in ("browser_navigation", "editor_navigation")]
        check(all(e["status"] in ("present", "opened") for e in rows),
              "unverified navigation "+panel.detail.cget("text"))
        return [e["action"] for e in rows]

    target, view, title = (("local changes", "scm", "Source Control") if recover
                           else ("compiler warnings", "problems", "Problems"))
    phrase = "show me where downloads go in chrome then show me "+target+" in vs code"
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        audio = synthesize(sample, phrase, "Zira")
        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                           Event(), ask=True, browser="named")
    check(draft.text and draft.text.lower() == phrase, "purpose recognition")
    check(not panel.ai.get() and not panel.auto_open.get() and not panel.allow_start.get(), "initial permissions")
    with patch.object(panel.session, "model_call", side_effect=RuntimeError("unexpected inference")) as inference:
        # Startup permission alone must still show the resolved destinations for review.
        for startup in (False, True):
            if startup:
                panel.launch_toggle.invoke()
            panel.voice_draft(draft)
            detail = panel.detail.cget("text")
            check(panel.navigation_action() == "Run tools" and panel.allow_start.get() == startup
                  and not panel.automatic_action() and not panel.busy and not children and not requested
                  and panel.summary.cget("text") == "2 apps · Preview"
                  and "Download settings" in detail and title in detail and "Local AI" not in detail,
                  "purpose preview "+detail)
        panel.launch_toggle.invoke()
        panel.auto_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        check(panel.automatic_action() and not panel.allow_start.get() and not children
              and not requested and not actions() and not panel.work.app_replay, "implicit startup")

        panel.launch_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        expected = ["downloadprefs", view]
        check(actions() == expected and len(children) == len(requested) == 2
              and panel.summary.cget("text") == "Verified 2 apps",
              "voice plan "+str(actions())+" "+panel.detail.cget("text"))
        chrome, code = requested
        check(dict(lab.windows(desk, children[0].pid))[chrome].startswith("Settings"), "settings window")
        check_code(code, children[1].pid, view, hidden=recover)
        requested.clear()
        panel.replay.invoke()
        check(panel.text.get() == "Open Download settings in Chrome then Open "+title+" in VS Code"
              and not panel.busy and not requested and actions() == expected, "purpose replay preview")
        panel.open_button.invoke()
        wait()
        expected *= 2
        check(requested == [chrome, code] and actions() == expected and panel.summary.cget("text") == "Verified 2 apps",
              "replay "+str(actions())+" "+panel.detail.cget("text"))
        if recover:
            route = [(e.get("via"),e["status"]) for e in run.events if e["event"] == "editor_navigation"]
            check(route == [("view","opened"), (None,"present")], "unexpected menu dispatch "+str(route))
            check_code(code, children[1].pid, view, hidden=True)
        else:
            for command, sidebar in (
                    ("In VS Code, show me files with unstaged changes then show me compiler warnings", "scm"),
                    ("In VS Code, help me find project files then show me the build errors", "explorer")):
                requested.clear()
                panel.text.set(command)
                panel.open_button.invoke()
                wait()
                expected.extend((sidebar, "problems"))
                check(requested == [code] and actions() == expected, "editor goals "+panel.detail.cget("text"))
                check_code(code, children[1].pid, sidebar)
                check_code(code, children[1].pid, "problems")
            requested.clear()
            panel.text.set("Show me which tabs are using the most memory in Chrome")
            panel.open_button.invoke()
            wait()
            check(requested == [chrome] and actions() == expected + ["tasks"],
                  "tab usage "+str(actions())+" "+panel.detail.cget("text"))
            check("Task Manager - Google Chrome" in dict(lab.windows(desk, children[0].pid)).values(), "no Task Manager")
        check(len(children) == 2 and not panel.work.pid and not panel.work.check, "unexpected startup or connection")
        check(not panel.ai.get() and not inference.called and panel.session.router is None
              and not any(e["event"] == "probe" for e in run.events), "unexpected model access")
        return dict(model=None, voice=True, calls=inference.call_count, preview=True, startup_opt_in=True,
                    replay_without_model=True, verified=actions(),
                    via_view=sum(e.get("via") == "view" for e in run.events if e["event"] == "editor_navigation"))


def sequence(panel, task, children, requested, run, desk, wait):
    """Cold start two different apps, then reuse them in reverse order."""
    wait()
    command = "Open Chrome then open Downloads then start VS Code then open Search then Problems"
    panel.text.set(command + " then run a terminal")
    check(not panel.navigation_action(), "partial command")
    panel.text.set(command)
    panel.preview()
    check(not children and not requested and "VS Code" in panel.detail.cget("text"), "preview activated apps")
    if task in ("sequence-goals", "sequence-recover"):
        return purposes(panel, children, requested, run, desk, wait, recover=task == "sequence-recover")
    if task == "sequence-voice":
        with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
            audio = synthesize(sample, "open chrome and visual studio code", "Zira")
            draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
        check(draft.text == "Open Chrome and VS Code", "pair recognition")
        panel.auto_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        check(not children and not panel.busy and not panel.automatic_action(), "implicit startup permission")
        panel.launch_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        check(len(children) == len(requested) == 2 and panel.summary.cget("text") == "Verified 2 apps",
              "pair startup " + panel.detail.cget("text"))
        return dict(spoken=True, verified=2, dry_run=True)
    if task == "sequence-ai":
        panel.checkbox.invoke()
        wait()
        panel.launch_toggle.invoke()
        panel.text.set("Open downloads in Chrome then where can I change the keys for commands in VS Code?")
        check(panel.navigation_action() == "Run tools", "unrecognized AI route")
    original = run.emit

    def emit(row):
        original(row)
        if task == "sequence-stop" and row["event"] == "browser_navigation":
            panel.stop.set()

    with patch.object(run, "emit", side_effect=emit):
        panel.open_button.invoke()
        wait()
    check(not panel.work.pid and not panel.work.check, "leaked connection")
    keys = [e["action"] for e in run.events if e["event"] in ("browser_navigation", "editor_navigation")
            and e["status"] in ("present", "opened")]
    check(keys and keys[0] == "downloads", "missing first step " + panel.detail.cget("text"))
    check(dict(lab.windows(desk, children[0].pid))[requested[0]].startswith("Download history"), "wrong page")
    if task == "sequence-stop":
        check(keys == ["downloads"] and len(children) == len(requested) == 1 and panel.stop.is_set(),
              "second application started after stop")
        check(panel.summary.cget("text") == "Stopped after 1 of 2 apps", "interruption summary")
        return dict(stopped_after=keys, second_started=False)
    expected = ["downloads", "bindings"] if task == "sequence-ai" else ["downloads", "find", "problems"]
    check(keys == expected and len(children) == len(requested) == 2, "actions "+str(keys)+" "+panel.detail.cget("text"))
    check(panel.summary.cget("text") == "Verified 2 apps", "result")
    check_code(requested[1], children[1].pid, expected[-1])
    if task == "sequence-ai":
        model = panel.session.router.row["selected_model"]
        requested.clear()
        panel.replay.invoke()
        check(panel.text.get() == "Open Downloads in Chrome then Open Keyboard Shortcuts in VS Code"
              and not panel.busy and not requested, "unsafe replay draft")
        with patch.object(panel.session, "model_call", side_effect=RuntimeError("repeated inference")):
            panel.open_button.invoke()
            wait()
        check(panel.summary.cget("text") == "Verified 2 apps" and len(children) == len(requested) == 2,
              "replay failed " + panel.detail.cget("text"))
        check_code(requested[1], children[1].pid, "bindings")
        return dict(verified=keys, model=model, replay_without_model=True)
    # Return the simulated foreground to the panel for a fresh request.
    handles = requested.copy()
    requested.clear()
    panel.text.set("Open Explorer in VS Code then open Task Manager in Chrome")
    panel.open_button.invoke()
    wait()
    check(requested == handles[::-1] and len(children) == 2, "reuse " + panel.detail.cget("text"))
    check(panel.summary.cget("text") == "Verified 2 apps", "second result")
    check_code(handles[1], children[1].pid, "explorer")
    check("Task Manager - Google Chrome" in dict(lab.windows(desk, children[0].pid)).values(), "missing task window")
    return dict(verified=keys, reused=["explorer", "tasks"], starts=len(children))


def exercise_start(name, home, job, task):
    check(branch().startswith("lab/") and task in ("chrome","msedge","code","app","stop","ai","pcbnew","eeschema",
                                                "puzzle-chrome", "puzzle-msedge", *SEQUENCES), "lab request")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank lab required")
    puzzle = task.startswith("puzzle-")
    app = {"app": "chrome", "stop": "chrome", "ai": "code"}.get(task, task.removeprefix("puzzle-"))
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
    apps = ("chrome", "code") if task in SEQUENCES else (app,)
    profiles = {key: home/key if task in SEQUENCES else home for key in apps}
    flags = {key: profile_flags(key, path, name, hidden_bar=task == "sequence-recover") for key, path in profiles.items()}

    with ExitStack() as stack, closing(Session(config, run)) as session:
        root = tk.Tk()
        panel = Panel(root, session, start_in_ask=True)
        root.update()
        origin = root.winfo_id()

        def wait():
            until = time.monotonic()+65
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < until, "app timeout")
                root.update()
                time.sleep(.02)
            root.update()

        def activate(hwnd):
            lab.isolated(desk, name)
            check(any(h == hwnd and pid == child.pid for child, image in zip(children, images, strict=True)
                      for h,pid,_ in owned(desk, job, image)), "wrong focus request")
            requested.append(hwnd)
            return True

        def private_launch(args, **options):
            lab.isolated(desk, name)
            check(args[0] == options["executable"] and not options["shell"], "unsafe handoff")
            exe = Path(args[0])
            if puzzle:
                from skyfall.sudoku import sheet
                from benchmarks.sudoku_lab import SECOND
                private = "--incognito" if app == "chrome" else "--inprivate"
                check(len(children) < 3 and args[1:] == [private, "--new-window",
                      sheet(SECOND) if len(children) == 1 else sheet()], "wrong practice arguments")
                key = app
                # On the last launch, substitute a different legitimate offline
                # board. A matching browser and page template cannot authorize it.
                page = sheet(SECOND) if len(children) == 2 else args[-1]
                command = [exe, *flags[key][:-1], private, page]
            else:
                check(len(children) < len(apps) and len(args) == 1, "duplicate or arguments")
                key = apps[len(children)]
                command = [exe, *flags[key]]
            check(exe.stem.lower() == key and exe.is_file() and
                  (key != "code" or not (exe.parent/"data").exists()), "wrong executable")
            home = profiles[key]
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
                child = stack.enter_context(lab.launch(desk, name, command, home))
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
            if puzzle:
                from skyfall import puzzle_window
                from benchmarks.sudoku_lab import named_puzzle
                stack.enter_context(patch.object(puzzle_window, "subprocess", SimpleNamespace(
                    DEVNULL=subprocess.DEVNULL, Popen=private_launch, CREATE_NO_WINDOW=subprocess.CREATE_NO_WINDOW)))
                return named_puzzle(panel, app, children, requested, run, wait,
                                    lambda: owned(desk, job, images[0]))
            if task in SEQUENCES:
                return sequence(panel, task, children, requested, run, desk, wait)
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
            for exe in set(images):
                for hwnd, _, _ in owned(desk, job, exe):
                    lab.user.PostMessageW(hwnd,0x10,0,0)
                until = time.monotonic()+4
                while owned(desk, job, exe) and time.monotonic()<until:
                    time.sleep(.05)
            for child in children:
                lab.kernel.WaitForSingleObject(child.process, 15000 if puzzle else 1500)
