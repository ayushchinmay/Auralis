"""Test guarded editing in a blank, offline contenteditable on an inactive Windows desktop."""

from base64 import b64encode
from contextlib import closing, contextmanager, ExitStack
from dataclasses import replace
import os
from pathlib import Path
import re
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.edge_page_lab import owned
from benchmarks.launch_lab import profile_flags
from benchmarks.linux_lab import check
from benchmarks.rule_build import fixture_helper
from skyfall import launch, named_window, rule_play
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.interruption import ApprovalStop
from skyfall.panel import Panel
from skyfall.rule_solver import candidate, compact
from skyfall.session import Session
from skyfall.voice import Draft


# Independent acceptance predicate for the synthetic editor. A mutation
# alone is not evidence of progress. Only counts leave the browser.
HTML = """<!doctype html><meta charset=utf-8>
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<title>OCU draft 0 0 0 checks 0</title>
<style>body{margin:48px;font:18px sans-serif}.ProseMirror{padding:16px;min-height:48px;border:1px solid}</style>
<div id="draft" role="textbox" class="ProseMirror"
 contenteditable="true" spellcheck="false" autocorrect="off"><p><br></p></div>
<div id="label" role="status"></div>
<script>
const editor = document.getElementById('draft'), label = document.getElementById('label');
const seen = [0];
let events = 0, mutations = 0, last = '';
function firstFailure(s) {
    if (!s) return 0;
    if (s.length < 5) return 1;
    const digits = s.match(/[0-9]/g);
    if (!digits) return 2;
    if (!/[A-Z]/.test(s)) return 3;
    if (!/[^a-zA-Z0-9]/.test(s)) return 4;
    if (digits.reduce((n,d)=>n+Number(d),0) !== 25) return 5;
    if (!/january|february|march|april|may|june|july|august|september|october|november|december/i.test(s)) return 6;
    const runs = s.match(/[IVXLCDM]+/g);
    if (!runs) return 7;
    if (!/pepsi|shell|starbucks/i.test(s)) return 8;
    const factors = {I:1, V:5, VII:7, XXXV:35};
    return runs.reduce((n,r)=>n*(factors[r] || 0),1) === 35 ? 10 : 9;
}
function showCounts() {
    const text = editor.textContent;
    const weights = {V:23, I:53, Ar:18, Zn:30, P:15, Si:14, K:19, S:16};
    const elements = text.match(/Ar|Zn|Si|V|I|P|K|S/g) || [];
    const year = Number((text.match(/[0-9]{4}/) || [0])[0]);
    const moon = Array.from(text).filter(c => c.codePointAt(0) >= 0x1f311 && c.codePointAt(0) <= 0x1f318);
    const mask = Number(elements.some(e => e.length === 2)) +
        2 * Number(year > 0 && year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0)) +
        4 * Number(elements.reduce((s,e)=>s+weights[e],0) === 200) +
        8 * Number(moon.length === 1) + 16 * Number(text.includes(String.fromCodePoint(0x1f95a)));
    document.title = 'OCU draft ' + mutations + ' ' + seen.join('-') + ' ' + events + ' checks ' + mask;
}
editor.addEventListener('input', () => { events++; showCounts(); });
new MutationObserver(() => {
    mutations++;
    const value = editor.textContent;
    if (value !== last) {
        last = value;
        const level = firstFailure(value);
        label.textContent = level ? 'Rule ' + level : '';
        seen.push(level);
    }
    showCounts();
}).observe(editor, {childList: true, subtree: true, characterData: true});
</script>"""
PAGES = {
    "": HTML,
    "staged": HTML.replace("label.textContent = level ? 'Rule ' + level : '';",
        """if (level === 3) {
            label.textContent = 'Rule 1';
            setTimeout(() => { if (last === value) label.textContent = 'Rule 2'; }, 450);
            setTimeout(() => { if (last === value) label.textContent = 'Rule 3'; }, 950);
        } else label.textContent = level ? 'Rule ' + level : '';"""),
    "group": HTML.replace(' role="textbox"', ''),
    "quick": HTML.replace(' role="textbox"', ''),
    "password": re.sub(r'<div id="draft".*?</div>', '<input id="draft" type="password" class="ProseMirror">',
                       HTML, count=1, flags=re.S),
    "multiple": HTML.replace('<div id="label"', '<input><div id="label"'),
}
TITLE = re.compile(r"^OCU draft ([0-9]+) ([0-9-]+) ([0-9]+)(?: |$)")
CHECKS = re.compile(r" checks ([0-9]{1,2})(?: |$)")
PLAY = "Play the Password Game"
RESUME = "Continue puzzle opening"
FINISH = "Finish puzzle opening"
UNDO = "Undo puzzle opening"


@contextmanager
def browser(desk, name, home, job, app, desktop, address):
    """Keep the executable, process and window bound to the lab job and private profile."""
    lab.isolated(desk, name)
    check(not any(home.iterdir()) and home.resolve() == home, "blank browser profile required")
    flags = profile_flags(app, home, name)
    check(flags[-1] == "about:blank", "unexpected startup page")
    # The inactive desktop still needs a live document and timer-driven rule updates.
    flags[-1:] = ["--disable-backgrounding-occluded-windows", "--disable-background-timer-throttling", address]
    env = {k: v for k, v in os.environ.items() if k.upper() in (
        "SYSTEMROOT", "WINDIR", "COMSPEC", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS")}
    env.update(PATH=str(Path(env["SYSTEMROOT"])/"System32"), TEMP=str(home/"tmp"), TMP=str(home/"tmp"),
               HOME=str(home), USERPROFILE=str(home), APPDATA=str(home/"roaming"), LOCALAPPDATA=str(home/"local"),
               HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1")
    with launch.executable(app, desktop) as exe, ExitStack() as stack:
        with patch.dict(os.environ, env, clear=True):
            child = stack.enter_context(lab.launch(desk, name, [exe, *flags], home))

        def windows():
            lab.isolated(desk, name)
            return owned(desk, job, exe)

        try:
            until = time.monotonic() + 20
            while True:
                ready = [(h, p) for h, p, title in windows() if title.startswith("OCU draft 0 0")]
                if ready:
                    break
                check(time.monotonic() < until, "offline editor not ready")
                time.sleep(.08)
            check(len(ready) == 1, "ambiguous fixture")
            hwnd, pid = ready[0]
            time.sleep(.5)

            def observe(history):
                deadline = time.monotonic() + 3
                while True:
                    titles = [t for h, p, t in windows() if (h, p) == (hwnd, pid)]
                    check(len(titles) == 1, "browser window changed")
                    match = TITLE.match(titles[0])
                    check(match, "unexpected fixture title")
                    if history is None:
                        return match.groups()
                    edits = int(match[1])
                    levels = [int(n) for n in match[2].split("-")]
                    observe.input_events = int(match[3])
                    observe.checks = int(CHECKS.search(titles[0])[1])
                    if levels == history and edits >= len(levels)-1:
                        return edits
                    check(time.monotonic() < deadline, f"observed mutation count {edits}, labels {levels}")
                    time.sleep(.04)

            yield pid, hwnd, observe
        finally:
            for handle, _, _ in windows():
                lab.user.PostMessageW(handle, 0x10, 0, 0)
            lab.kernel.WaitForSingleObject(child.process, 4000)


def exercise_rules(name, home, job, app):
    app, _, case = app.partition("-")
    check(os.name == "nt" and branch().startswith("lab/") and app in ("chrome", "msedge"), "Windows lab only")
    check(case in PAGES, "unknown rule editor fixture")
    address = "data:text/html;base64," + b64encode(PAGES[case].encode("ascii")).decode("ascii")
    check(home.name == name and home.parent.parent == Path("artifacts/runs").resolve(), "lab folder")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    desktop = named_window.Desktop()
    config, run = load_config(Path("config.yaml")), Run()
    config["ollama"]["auto_pull"] = False
    history, focus, statuses = [0], [], []
    with (fixture_helper(run, address) as program,
          browser(desk, name, home, job, app, desktop, address) as (pid, hwnd, observe),
          closing(Session(config, run)) as session,
          closing(Panel(tk.Tk(), session, start_in_ask=True)) as panel):
        root = panel.root
        root.update()
        origin = root.winfo_id()
        work = panel.work

        def activate(target):
            lab.isolated(desk, name)
            check(not focus and target == hwnd, "unexpected focus transfer")
            observe(history)
            focus.append(hwnd)
            return True

        def wait():
            deadline = time.monotonic() + 30
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "panel timeout")
                root.update()
                time.sleep(.015)
            root.update()

        def confirm(text, status, *levels):
            focus.clear()
            before = observe(history)
            action = {PLAY: "Play opening", "Solve the Password Game": "Solve opening",
                      RESUME: "Continue opening", FINISH: "Finish opening", UNDO: "Undo opening"}[text]
            if text == UNDO:
                panel.undo.invoke()
            else:
                panel.text.set(text)
                panel.preview()
            check(not panel.busy and not focus and panel.text.get() == text and not panel.automatic_action()
                  and panel.navigation_action() == action and panel.open_button.cget("text") == action
                  and panel.open_button.winfo_manager() and observe(history) == before, "unsafe preview " + action)
            start = len(run.events)
            panel.open_button.invoke()
            wait()
            rows = [e["status"] for e in run.events[start:] if e["event"] == "rule_play"]
            check(rows == [status] and focus == [hwnd],
                  f"expected {status}, received {rows}, focus {len(focus)}, form {observe(None)}")
            statuses.append(status)
            if case == "group" and status == "handoff":
                mutations, badges, events = observe(None)
                sequence = list(map(int, badges.split("-")))
                check(sequence[0] == 0 and sequence[-1] == 10 and sequence == sorted(sequence)
                      and sequence.count(10) == 1 and int(events) - len(compact()) in (2, 4),
                      "wrong streamed opening")
                levels = sequence[1:]
            history.extend(levels)
            edits = observe(history)
            check(edits > before if levels else edits == before, "unexpected browser mutation")
            receipt = work.rule_receipt
            if status in ("limit", "handoff") and case != "group":
                check(receipt and receipt.valid(work) and receipt.rule == levels[-1], "missing verified edit")
            else:
                check(receipt is None, "retained edit permission")

        @contextmanager
        def pinned(owner, helper):
            check(owner is run and helper == "BrowserNav", "unexpected helper")
            lab.isolated(desk, name)
            yield program

        def forward(handle):
            nonlocal origin
            lab.isolated(desk, name)
            check(panel.shortcut_popup.hwnd() == handle, "wrong prompt")
            panel.shortcut_popup.win.focus_force()
            origin = handle
            return True

        desktop.activate = activate
        with (patch.object(named_window, "Desktop", return_value=desktop),
              patch("skyfall.interruption.input_reader", return_value=lambda: (70, focus[-1] if focus else origin)),
              patch.object(session, "model_call", side_effect=AssertionError("unexpected model call")) as calls):
            if case == "quick":
                from benchmarks.voice_shortcut_lab import Shortcut
                from skyfall import quick_voice, voice_popup
                with (patch.object(rule_play, "compiled_helper", pinned),
                      patch.object(quick_voice, "VoiceShortcut", return_value=Shortcut()),
                      patch.object(quick_voice, "bring_forward", side_effect=forward),
                      patch.object(quick_voice, "ready_for_voice", return_value=True),
                      patch.object(voice_popup, "_work_area", return_value=(0, 0, 1920, 1040))):
                    panel.text.set("Open Output in VS Code")
                    panel.auto_toggle.invoke()
                    panel.sudoku_toggle.invoke()
                    panel.tool_toggle.invoke()
                    root.iconify()
                    root.update()
                    origin = hwnd
                    panel.shortcut_pressed(hwnd)
                    root.update()
                    popup = panel.shortcut_popup
                    check(popup and popup.visible() and panel.shortcut_target.handle == hwnd, "no Quick bar")
                    popup.entry.insert(0, "Solve the Password Game")
                    root.update()
                    check(popup._action and popup._action.task == "opening" and popup._action.click_only,
                          "missing game action")
                    popup.entry.event_generate("<KeyPress-Return>")
                    popup.entry.event_generate("<KeyRelease-Return>")
                    root.update()
                    check(not focus and observe(history) == 0, "early game edit")
                    popup.rows[0].event_generate("<ButtonPress-1>", x=10, y=10)
                    root.update()
                    check(not focus and observe(history) == 0, "early click")
                    popup.rows[0].event_generate("<ButtonRelease-1>", x=10, y=10)
                    wait()
                    states = [e["status"] for e in run.events if e["event"] == "rule_play"]
                    check(states == ["handoff"] and focus == [hwnd], "unexpected result " + str(states))
                    levels = list(map(int, observe(None)[1].split("-")))
                    observe(levels)
                    check(levels[-1] == 10 and levels.count(10) == 1 and observe.checks == 31 and
                          not work.rule_receipt and not panel.shortcut_target and not calls.called and
                          panel.text.get() == "Open Output in VS Code", "invalid game handoff")
                    run.finish(False)
                    return dict(app=app, quick=True, click_only=True, statuses=states, checks=observe.checks,
                                model_calls=0, input_events=observe.input_events)
            panel.attach(pid, hwnd)
            wait()
            check(panel.target_image == app + ".exe" and observe(history) == 0, "unexpected editor")
            panel.auto_toggle.invoke()
            panel.sudoku_toggle.invoke()
            panel.voice_draft(Draft(PLAY, "draft", 800, 20, True))
            with patch.object(root, "focus_get", return_value=panel.entry):
                panel.enter(None)
            check(not panel.busy and not focus and not panel.automatic_action() and observe(history) == 0,
                  "unexpected automatic edit")
            # Use the normal, unmodified production helper first. Only the lab
            # build can accept this exact data URI, and it cannot accept live sites.
            confirm(PLAY, "page")
            if case == "group":
                confirm("Solve the Password Game", "page")

            with patch.object(rule_play, "compiled_helper", pinned):
                if case and case != "staged":
                    confirm(PLAY, "editor")
                    check(observe(history) == 0 and observe.input_events == 0 and not calls.called, "unexpected input")
                    if case == "group":
                        confirm("Solve the Password Game", "handoff")
                        check(observe.checks == 31 and not calls.called, "wrong planned entry")
                        run.finish(False)
                        return dict(app=app, picked_group=True, statuses=statuses, model_calls=0,
                                    checks=observe.checks, input_events=observe.input_events)
                    confirm("Solve the Password Game", "editor")
                    check(observe(history) == 0 and observe.input_events == 0, "unexpected solve input")
                    run.finish(False)
                    return dict(app=app, refused=case, model_calls=0, mutations=0, input_events=0, statuses=statuses)
                with patch.dict(config["safety"], max_batch=1):
                    confirm(PLAY, "limit", 3)
                confirm(RESUME, "handoff", 4, 5, 6, 7, 8, 9, 10)
                check(observe.checks == 31, "missing planned symbols, element or leap year in incremental play")
                confirm(UNDO, "undone", 0)
                confirm("Solve the Password Game", "handoff", 10)
                check(observe.checks == 31, "missing planned symbols in one edit")
                confirm(UNDO, "undone", 0)

                focus.clear()
                stop, seen = ApprovalStop(), []

                def interrupt(number):
                    seen.append(number)
                    stop.set()

                result = work.play_rules(PLAY, boundary=(70, origin), stop=stop, progress=interrupt)
                check(result.outcome == "interrupted" and seen == [3] and focus == [hwnd]
                      and work.rule_receipt and work.rule_receipt.rule == 3, "continued after stop")
                statuses.append(result.outcome)
                history.append(3)
                # A valid synthetic prefix alone cannot authorize a replacement.
                saved = work.rule_receipt
                for mismatch in (replace(saved, rule=4), replace(saved, answer=candidate(3)),
                                 replace(saved, identity="0" * 64)):
                    work.rule_receipt = mismatch
                    confirm(FINISH, "stale")
                work.rule_receipt = saved
                before_finish = observe(history)
                confirm(FINISH, "handoff", 10)
                check(observe(history) == before_finish + 1 and observe.checks == 31,
                      "expected one complete replacement after interruption")
                confirm(UNDO, "undone", 0)

                confirm(PLAY, "handoff", 3, 4, 5, 6, 7, 8, 9, 10)
                check(observe.checks == 31, "missing planned symbols in uninterrupted play")
                receipt = work.rule_receipt
                work.rule_receipt = replace(receipt, identity="0" * 64)
                confirm(UNDO, "stale")
                # A valid binding alone cannot authorize clearing changed text.
                work.rule_receipt = replace(receipt, answer=candidate(0))
                panel.text.set(PLAY)
                confirm(UNDO, "stale")
                confirm(PLAY, "editor")
            total = observe(history)
            check(not calls.called and session.router is None and not work.ticket, "unexpected authority")
            check(not any(term in str(run.events) for term in (
                "data:text/html", "OCU draft", "ProseMirror", receipt.answer, receipt.identity)), "fixture data logged")
            panel.attach(None)
            wait()
            check(work.rule_receipt is None and not panel.auto_open.get(), "retained permission")
    run.finish(False)
    return dict(app=app, production_refused=True, model_calls=0, mutations=total,
                input_events=observe.input_events, labels=history, statuses=statuses)
