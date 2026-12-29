"""Test native browser tabs on a non-input desktop with synthetic offline pages only."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from benchmarks.browser_guide_lab import APPS, PAGE, lab, trial
from benchmarks.linux_lab import check
from skyfall.audit import branch


DECOY = """<div role=tablist aria-label="Tabs"><div role=tab>Decoy tab</div>
           <div role=tab>GitHub</div></div>"""


def pages(home):
    for index, title in enumerate(("Project Atlas - GitHub", "Project Alpine", "Workshop Notes - Meeting Notes", "Studio 2026")):
        path = home/("page%d.html" % index)
        with path.open("x", encoding="utf-8") as f:
            passage = ('<p>Earlier action items</p><div style="height:1900px"></div><p>Travel budget and lodging costs</p><p>Action items</p>'
                       '<div style="height:1900px"></div><h2>Conference schedule</h2>'
                       if title.startswith("Workshop Notes") else "")
            f.write(PAGE.replace("OCU test ready", title).replace("<script>", DECOY+passage+"<script>"))
        yield path.as_uri()


def across_windows(desk, name, app, first, second):
    from contextlib import closing
    from threading import Event
    import time
    import tkinter as tk
    from unittest.mock import patch
    from benchmarks.named_window_lab import foreground
    from skyfall.ask import Workspace
    from skyfall.audit import Run
    from skyfall.config import load_config
    from skyfall.session import Session

    time.sleep(.8)
    run = Run()
    with closing(Session(load_config(Path("config.yaml")), run)) as session, closing(Workspace(session)) as work:
        root = tk.Tk()
        root.update()
        panel = root.winfo_id()
        target, pid = second
        def act(text, expected):
            lab.isolated(desk, name)
            result = work.switch_tab(text, boundary=(100, panel), stop=Event())
            check(result.outcome == expected, "expected "+expected+" got "+result.outcome)
            check(dict(lab.windows(desk, first[1]))[first[0]].startswith("OCU test ready"), "wrong window")
        try:
            with patch("skyfall.interruption.input_reader", return_value=lambda: (100, panel)):
                for term, state in (("OCU test ready", "ambiguous"), ("Decoy", "missing"), ("Project", "ambiguous")):
                    act(f"Find the {term} tab across {app} windows", state)
            with foreground(desk, name, target, panel):
                act(f"Switch to GitHub tab across {app} windows", "opened")
            check(dict(lab.windows(desk, pid))[target].startswith("Project Atlas") and work.title_receipt.grouped,
                  "incorrect multi-window selection")
            with foreground(desk, name, target, panel):
                act(f"Undo tab switch in {app}", "undone")
            check(dict(lab.windows(desk, pid))[target].startswith("OCU test ready"), "undo failed")
            check(not session.router and not any(t in str(run.events).lower() for t in ("project", "github", "decoy")),
                  "private data")
        finally:
            root.destroy()
    run.finish(False)
    return [app, "two profiles", "ambiguous", "missing", "ambiguous", "opened", "undone"]


def exercise(desk, name, pid, hwnd, app, compact):
    lab.isolated(desk, name)
    from contextlib import closing, nullcontext
    from threading import Event
    import time
    import tkinter as tk
    from unittest.mock import patch
    from benchmarks.named_window_lab import foreground
    from benchmarks.voice_lab import chunks, synthesize
    from skyfall.audit import Run
    from skyfall.config import load_config
    from skyfall.interruption import StopSignal
    from skyfall.panel import Panel
    from skyfall.session import Session
    from skyfall.voice import DEFAULTS, transcribe
    from skyfall.windows import bundled_helpers, compiled_helper, helper_process

    run = Run()
    steps = []

    def active(title):
        lab.isolated(desk, name)
        visible = dict(lab.windows(desk, pid))
        check(visible.get(hwnd, "").startswith(title), "wrong tab")
        check("Unexpected action" not in str(visible), "page received input")

    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        root = tk.Tk()
        panel = Panel(root, session, start_in_ask=True)
        def wait():
            until = time.monotonic()+18
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < until, "switch timeout")
                root.update()
                time.sleep(.015)
            root.update()

        def expect(status, title):
            wait()
            check(panel.summary.cget("text") == status, f"{app} step {len(steps)+1} " + panel.summary.cget("text")+" "+panel.detail.cget("text"))
            active(title)
            steps.append(status)

        try:
            wait()
            active("OCU test ready")
            with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                audio = synthesize(sample, "switch to git hub tab in "+app.lower(), "Zira")
                draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                                   ask=True, browser="named")
                check(draft.text == "Switch to GitHub tab in "+app, "tab voice mismatch")
                audio = synthesize(sample, "switch to git hub tab", "Zira")
                picked_voice = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                                          ask=True, browser="msedge.exe" if app == "Edge" else "chrome.exe")
                check(picked_voice.text == "Switch to GitHub tab", "picked voice grammar")
                from skyfall import voice
                passage = None
                followups = []
                if hasattr(voice, "passage_commands"):
                    # Older installed builds only recognize the first-match phrase.
                    prefix = ("the last occurrence of " if any("last occurrence" in words
                              for words, _ in voice.passage_commands("named")) else "")
                    audio = synthesize(sample, "find " + prefix + "action items in the meeting notes tab in "+app.lower(), "Zira")
                    passage = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                                         ask=True, browser="named")
                    check(passage.text == 'Find ' + prefix + '"action items" in the meeting notes tab in '+app
                          and not passage.review_only, "passage voice mismatch")
                    if hasattr(panel.work, "passage"):
                        for word in ("previous", "next"):
                            audio = synthesize(sample, "find the " + word + " one", "Zira")
                            followup = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                                  Event(), ask=True, browser="named")
                            check(followup.text == "Find the " + word + " one" and not followup.review_only,
                                  "follow-up speech")
                            followups.append(followup)
            panel.voice_draft(draft)
            check(not panel.busy and not panel.auto_open.get(), "voice triggered without permission")
            panel.preview()
            check(panel.summary.cget("text") == "Switch by title" and not panel.work.title_receipt, "preview")
            active("OCU test ready")
            panel.auto_toggle.invoke()
            with foreground(desk, name, hwnd, root.winfo_id()):
                panel.voice_draft(draft)
                expect("Tab selected", "Project Atlas")
            check(not panel.work.pid and panel.work.title_receipt and panel.undo.cget("state") == "normal",
                  "named receipt")
            panel.undo.invoke()
            check(panel.navigation_action() == "Restore tab" and not panel.automatic_action(), "automatic undo")
            with foreground(desk, name, hwnd, root.winfo_id()):
                panel.open_button.invoke()
                expect("Tab restored", "OCU test ready")
            if passage:
                with foreground(desk, name, hwnd, root.winfo_id()):
                    panel.voice_draft(passage)
                    expect("Text found", "Workshop Notes")
                    for number, followup in enumerate(followups, 1):
                        panel.voice_draft(followup)
                        expect("Text found", "Workshop Notes")
                        check(panel.work.passage.task.ordinal == number, "wrong passage")
                    panel.undo.invoke()
                    panel.open_button.invoke()
                    expect("Tab restored", "OCU test ready")
            panel.attach(pid, hwnd)
            wait()
            check(not panel.auto_open.get() and panel.work.title_receipt is None, "picked state")
            with patch("skyfall.interruption.input_reader", return_value=lambda: (100, hwnd)):
                panel.voice_draft(picked_voice)
                check(not panel.busy and not panel.work.title_receipt, "voice permission survived reconnect")
                from skyfall import tab_titles, page_text
                if hasattr(page_text, "tab_request"):
                    for query, status, title in (
                        ('Find "lodging costs" in the Project tab', "Several tabs match", "OCU test ready"),
                        ('Find "lodging costs" in the Decoy tab', "No matching tab", "OCU test ready"),
                        ('Find "lodging costs" after "Travel budget" in the Workshop Notes tab',
                         "Text found", "Workshop Notes"),
                        ('Find "lodging costs" in the Workshop Notes tab', "Text found", "Workshop Notes"),
                        ('Go to the Conference schedule section in the Workshop Notes tab',
                         "Section found", "Workshop Notes"),
                    ):
                        panel.text.set(query)
                        check(panel.navigation_action() == "Find in tab", "missing combined action")
                        panel.open_button.invoke()
                        expect(status, title)
                    check(panel.work.title_receipt and panel.undo.cget("state") == "normal", "missing undo")
                    panel.undo.invoke()
                    panel.open_button.invoke()
                    expect("Tab restored", "OCU test ready")
                    panel.text.set("Go to the conference schedule section in the Workshop Notes tab")
                    panel.open_button.invoke()
                    expect("Section in view", "Workshop Notes")
                    check(panel.work.title_receipt and not panel.work.passage, "wrong section receipt")
                    panel.undo.invoke()
                    panel.open_button.invoke()
                    expect("Tab restored", "OCU test ready")
                # The 0.144.0 installer predates ordered matching.
                ordered = () if bundled_helpers() and not hasattr(tab_titles, "OrderedTitle") else (
                    ("Switch to the third Project tab", "No matching tab", "OCU test ready"),
                    ("Switch to the second Project tab", "Tab selected", "Project Alpine"),
                    ("Switch to the last Project tab", "Already selected", "Project Alpine"),
                    ("Switch to the next Project tab", "Tab selected", "Project Atlas"),
                    ("Switch to the previous Project tab", "Tab selected", "Project Alpine"),
                    ("Undo tab switch", "Tab restored", "Project Atlas"),
                    ("Switch to the first Project tab", "Already selected", "Project Atlas"),
                    ("Switch to the OCU test ready tab", "Tab selected", "OCU test ready"),
                )
                for text, status, title in (
                    ("Switch to my project tab", "Several tabs match", "OCU test ready"),
                    *ordered,
                    ("Find the tab called Decoy", "No matching tab", "OCU test ready"),
                    ("Find the tab titled Workshop Notes", "Tab selected", "Workshop Notes"),
                    ("Switch to Workshop Notes tab", "Already selected", "Workshop Notes"),
                    ("Undo tab switch", "Tab restored", "OCU test ready"),
                    ("Go to the Studio 2026 tab", "Tab selected", "Studio 2026"),
                ):
                    panel.text.set(text)
                    check(panel.navigation_action() in ("Switch tab", "Restore tab"), "switch unavailable")
                    panel.open_button.invoke()
                    expect(status, title)
                # Supply a real kernel stop signal after matching but before selecting.
                owner = "chrome" if app == "Chrome" else "msedge"
                with closing(StopSignal()) as cancel, compiled_helper(run, "BrowserNav") as helper, helper_process(
                        helper, str(pid), str(hwnd), owner, "tabtitle", cancel.key, run=run) as (child, receive):
                    child.stdin.write(b"match R2l0SHVi\n")
                    child.stdin.flush()
                    check(receive() == "ready", "cancel preparation")
                    cancel.set()
                    child.stdin.write(b"select\n")
                    child.stdin.flush()
                    check(receive() == "unavailable", "cancel ignored")
                active("Studio 2026")
                panel.text.set("Open extensions")
                panel.open_button.invoke()
                wait()
                active("Extensions")
                panel.text.set("Undo tab switch")
                panel.open_button.invoke()
                expect("Tabs changed", "Extensions")
                check(panel.work.title_receipt is None, "stale return")
            check(not session.router and not any(x in str(run.events).lower() for x in
                  ("github", "workshop", "project atlas", "studio 2026", "lodging", "travel budget",
                   "conference schedule")), "private metadata")
        finally:
            panel.close()
    run.finish(False)
    return app, steps, "voice and cancellation verified"


if __name__ == "__main__":
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        from benchmarks.installed_menu_lab import install
        package = install(Path(tmp)/"private", "0.217.0") if "--installed" in sys.argv else None
        for app in APPS:
            if "--edge" in sys.argv and app != "Edge":
                continue
            print(json.dumps(trial(app, package, paths=9 if "--across" in sys.argv else 7)), flush=True)
