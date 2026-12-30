"""Private browser command in an inactive Windows desktop. Only a pinned offline editor is allowed."""
from base64 import b64encode
from contextlib import closing, contextmanager, nullcontext
import os
from pathlib import Path
from threading import Event
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.edge_page_lab import owned
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.rule_editor_lab import CHECKS, PAGES, TITLE
from benchmarks.rule_build import fixture_helper
from benchmarks.voice_lab import chunks, synthesize
from skyfall import game_browser as game, named_window
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.rule_solver import candidate, compact
from skyfall.session import Session
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper


def exercise_game(name, home, job, task):
    app, _, case = task.partition("-")
    check(branch().startswith("lab/") and app in ("chrome","msedge") and job, "Windows lab only")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and home.parent.parent == Path("artifacts/runs").resolve()
          and not any(home.iterdir()), "lab profile required")
    groups = ("group", "decoy", "interrupt", "occupied", "extra", "symbol", "later")
    delayed = ("staged", "stalled", "late-field")
    check(case in ("", "password", "cancel", *groups, *delayed), "unknown fixture")
    markup = PAGES["group"] if case in groups else PAGES[""]
    if case in delayed:
        # One edit. Reveal the accepted rules more slowly than the old
        # 200 ms stability check. Only the last badge permits handoff.
        finish = {"staged": "setTimeout(() => reveal(10), 1350);", "stalled": "",
                  "late-field": """setTimeout(() => {
                      const extra = document.createElement("input");
                      extra.type = "password";
                      extra.oninput = () => { events += 1000; showCounts(); };
                      document.body.appendChild(extra);
                      reveal(10);
                  }, 1350);"""}[case]
        markup = markup.replace("""label.textContent = level ? 'Rule ' + level : '';
        seen.push(level);""", """function reveal(n) {
            label.textContent = 'Rule ' + n;
            seen.push(n);
            showCounts();
        }
        if (level === 10) {
            reveal(3);
            setTimeout(() => reveal(6), 450);
            setTimeout(() => reveal(9), 900);
            """ + finish + """
        } else reveal(level);""")
    if case in ("decoy", "symbol"):
        # Take focus on the first event of the first supplementary character,
        # including the high surrogate alone if the renderer exposes it.
        trigger = 1 if case == "decoy" else len(compact()) - len("VII") + 1
        markup = markup.replace("events++;", f"""events++; if (events === {trigger}) {{""" + """
        const extra = document.createElement("input"); extra.type="password";
        extra.oninput = () => { events += 1000; showCounts(); };
        document.body.appendChild(extra); extra.focus(); }""")
    if case == "later":
        markup = markup.replace('<div id="label"', '<div>Rule 12</div><div id="label"')
    if case == "extra":
        markup = markup.replace('<div id="label"', '<input type="password"><div id="label"')
    if case == "password":
        markup = PAGES["password"]
    if case == "occupied":
        markup = markup.replace("<p><br></p>", "<p>Dummy</p>")
    address = "data:text/html;base64," + b64encode(markup.encode("ascii")).decode("ascii")
    config, run = load_config(Path("config.yaml")), Run()
    config["ollama"].update(auto_pull=False, panel_inventory=False)
    title = "Chrome" if app == "chrome" else "Edge"
    words = "open and solve the password game in " + title.lower()
    spoken = case in ("", "group")
    if spoken:
        with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
            speech_only(engine)
            pcm = synthesize(speaker, words, "Zira")
            draft = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
            check(draft.text and draft.text.lower() == words, "speech mismatch")

    desktop = named_window.Desktop()
    children, focus = [], []
    spawn = game._spawn

    def isolated(exe, args):
        lab.isolated(desk, name)
        profile = Path(args[0].removeprefix("--user-data-dir="))
        check(not children and exe.stem.lower() == app and profile.resolve() == profile and profile.parent == home
              and not any(profile.iterdir()) and args[-1] == game.GAME == "https://neal.fun/password-game/"
              and args[-3] == ("--incognito" if app == "chrome" else "--inprivate")
              and "--disable-extensions" in args and "--new-window" in args
              and all("debugging" not in arg and "no-sandbox" not in arg for arg in args), "unsafe launch")
        offline = ["--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=127.0.0.1:1",
                   "--disable-component-update", "--disable-gpu", "--disable-default-apps", "--no-pings",
                   "--disable-backgrounding-occluded-windows", "--disable-background-timer-throttling",
                   "--window-size=1400,900", "--force-renderer-accessibility"]
        env = {k:v for k,v in os.environ.items() if k.upper() in
               ("SYSTEMROOT", "WINDIR", "COMSPEC", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS")}
        account = home/"account"
        for key in ("temp","local","roaming"):
            (account/key).mkdir(parents=True)
        env.update(PATH=str(Path(env["SYSTEMROOT"])/"System32"), TEMP=str(account/"temp"), TMP=str(account/"temp"),
                   HOME=str(account), USERPROFILE=str(account), APPDATA=str(account/"roaming"), LOCALAPPDATA=str(account/"local"),
                   HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1")
        with patch.dict(os.environ, env, clear=True):
            child = spawn(exe, offline+args[:-1]+[address])
        children.append((child, exe))
        return child

    def windows():
        lab.isolated(desk, name)
        child, exe = children[0]
        return [(h, t) for h, p, t in owned(desk, job, exe) if p == child.pid]

    def activate(hwnd):
        check(any(h == hwnd for h, _ in windows()) and not focus, "unexpected focus")
        focus.append(hwnd)
        if case == "cancel":
            panel.stop.set()
        return True

    desktop.activate = activate
    helper = []
    positions = set()
    spawn_helper = game.helper_process

    @contextmanager
    def observe_helper(*args, **kwargs):
        with spawn_helper(*args, **kwargs) as (process, receive):
            helper.append(process.pid)
            yield process, receive

    try:
        with (fixture_helper(run, address) as program,
              patch.object(game, "helper_process", observe_helper),
              patch.object(game, "compiled_helper", side_effect=lambda r,n: nullcontext(program)),
              patch.object(game, "_profile_parent", return_value=home),
              patch.object(game, "_spawn", side_effect=isolated),
              patch.object(named_window, "Desktop", return_value=desktop),
              closing(Session(config, run)) as session,
              patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")) as model,
              closing(Panel(tk.Tk(), session, start_in_ask=True)) as panel):
            root = panel.root
            root.update()
            origin = root.winfo_id()
            with patch("skyfall.interruption.input_reader", return_value=lambda: (70, focus[-1] if focus else origin)):
                panel.auto_toggle.invoke()
                panel.launch_toggle.invoke()
                panel.site_toggle.invoke()
                panel.sudoku_toggle.invoke()
                if spoken:
                    panel.voice_draft(draft)
                else:
                    panel.text.set(words)
                    panel.preview()
                with patch.object(root, "focus_get", return_value=panel.entry):
                    panel.enter(None)
                check(not panel.busy and not panel.automatic_action() and not children and not model.called and
                      panel.open_button.cget("text") == "Open & solve" and panel.open_button.winfo_manager(),
                      "unsafe preview")
                panel.open_button.invoke()
                deadline = time.monotonic() + 40
                while panel.busy:
                    lab.isolated(desk, name)
                    if case == "group" and helper:
                        positions.update(lab.layers(desk, helper[0]))
                    check(time.monotonic() < deadline, "panel timeout")
                    if case == "interrupt" and focus and not panel.stop.is_set():
                        for hwnd, caption in windows():
                            match = TITLE.match(caption)
                            if match and int(match[3]) >= 1:
                                panel.cancel()
                                break
                    root.update()
                    time.sleep(.015)
                root.update()
                statuses = [e["status"] for e in run.events if e["event"] == "rule_play"]
                expected = {"": "handoff", "group": "handoff", "cancel": "interrupted",
                            "staged": "handoff", "stalled": "paused", "late-field": "uncertain",
                            "decoy": "uncertain", "symbol": "uncertain", "interrupt": "uncertain"}.get(case, "editor")
                check(not model.called and not panel.work.rule_receipt and not panel.work.pid, "unexpected authority")
                # Chromium may update its outer title after the field event
                # has already revoked the controller's permission.
                time.sleep(.4)
                visible = [TITLE.match(t) for h,t in windows() if h == focus[0]]
                check(len(visible) == 1 and visible[0], "wrong browser or page")
                mutations, labels, events = visible[0].groups()
                mask, = [int(CHECKS.search(t)[1]) for h,t in windows() if h == focus[0]]
                check(statuses == [expected] and len(focus) == 1 and len(children) == 1,
                      f"status {statuses}, checks {mask}, levels {labels}, events {events}")
                if case in delayed:
                    levels = "0-3-6-9" + ("" if case == "stalled" else "-10")
                    check(labels == levels and mutations == "1" and events == "0" and mask == 31,
                          "wrong delayed opening or repeated input " + str(visible[0].groups()))
                elif case == "group":
                    check(len(helper) == 1 and positions and not lab.layers(desk, helper[0]),
                          "missing or stale click-through cursor")
                    check(mask == 31 and labels.endswith("-10") and
                          int(events) - len(compact()) in (2, 4),
                          f"wrong group answer {mask} {labels} {events}")
                elif case == "symbol":
                    check(labels.endswith("-9") and int(events) == trigger and mask in (3, 11),
                          f"continued during a focus change {labels} {events} {mask}")
                elif case == "decoy":
                    check(labels == "0-1" and events == "1", f"unexpected transition {labels} events {events} mutations {mutations}")
                elif case == "interrupt":
                    check(panel.stop.is_set() and 0 < int(events) < len(compact()), "continued after interruption")
                    time.sleep(.25)
                    check([TITLE.match(t).groups() for h,t in windows() if h == focus[0]] == [visible[0].groups()],
                          "late event after stop")
                else:
                    check((labels, events) == (("0-10", "0") if not case else ("0", "0")),
                          f"bad result {labels}, events {events}")
                    if not case:
                        check(mask == 31, "planned symbols missing")
                check(all(value not in str(run.events) for value in (address, "ProseMirror", candidate(9), compact())),
                      "private data logged")
                run.finish(False)
                return dict(browser=app, case=case or "solve", speech=spoken, status=expected,
                            input_events=int(events), levels=labels, future_checks=mask.bit_count(), model_calls=0)
    finally:
        if children:
            child = children[0][0]
            for hwnd, _ in windows():
                lab.user.PostMessageW(hwnd, 0x10, 0, 0)
            try:
                child.wait(timeout=6)
            except game.subprocess.TimeoutExpired:
                # This isolated browser was spawned for this fixture alone.
                child.terminate()
                child.wait(timeout=5)
