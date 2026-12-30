"""Load the actual editor helper in a disposable Windows ribbon host."""
from contextlib import nullcontext
import os
from pathlib import Path
import subprocess
from threading import Event

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall.audit import Run, branch
from skyfall.windows import compiled_helper


def quick_selections(desk, name):
    """Submit only the catalog output of the real Quick bar to the owned fixture."""
    import tkinter as tk
    from tkinter import font
    from unittest.mock import patch
    from skyfall import tool_choices, voice_popup
    from skyfall.tool_popup import ToolPopup

    lab.isolated(desk, name)
    root = tk.Tk()
    root.withdraw()
    errors, routes = [], []
    root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)

    def pump():
        lab.isolated(desk, name)
        root.update()
        check(not errors, "Tk callback " + str(errors))

    try:
        with patch.object(voice_popup, "_work_area", return_value=(0, 0, 1920, 1040)):
            for app, label, key, path in (
                ("winword", "Page Number Top of Page", "menutopofpage",
                 "Insert → Header & Footer → Page Number → Top of Page"),
                ("excel", "Highlight Cells Rules", "menuhighlightcellsrules",
                 "Home → Styles → Conditional Formatting → Highlight Cells Rules"),
                ("powerpnt", "Align", "menualign", "Home → Drawing → Arrange → Align"),
            ):
                for cancel in (True, False):
                    selected, stopped = [], []
                    popup = ToolPopup(root, lambda: stopped.append(True), app, selected.append)
                    try:
                        popup.show()
                        popup.win.focus_force()
                        popup.activate()
                        pump()
                        check(root.focus_get() == popup.entry, "bar focus")
                        popup.entry.insert(0, label.lower())
                        pump()
                        row = popup.rows[0]
                        check(row.winfo_ismapped() and row.cget("text") == label+" menu", "wrong ribbon label")
                        hint = popup._hint
                        text = hint.cget("text")
                        check(hint.winfo_ismapped() and text.endswith(path), "wrong ribbon path "+app)
                        check(font.Font(root=root, font=hint.cget("font")).measure(text)
                              <= hint.winfo_width() - 2*hint.winfo_pixels(hint.cget("padx")), "clipped footer "+app)
                        popup.entry.event_generate("<KeyPress-Return>")
                        pump()
                        check(not selected, "acted on key down")
                        if cancel:
                            popup.entry.event_generate("<KeyPress-Escape>")
                        popup.entry.event_generate("<KeyRelease-Return>")
                        pump()
                        if cancel:
                            check(stopped == [True] and not selected, "Escape failed")
                            continue
                        check(not stopped and len(selected) == 1, "expected one approved selection")
                        steps = tool_choices.routes(app, selected[0])
                        check(steps == ((app, key),), "unexpected ribbon route")
                        routes.extend(steps)
                    finally:
                        popup.close()
    finally:
        root.destroy()
    return routes


def spoken_menus():
    """Pin recognized drafts independently of the routes in the fixture host."""
    from skyfall import here_commands, voice
    for app, label, key in (("winword", "Margins", "menumargins"),
                            ("excel", "Freeze Panes", "menufreezepanes"),
                            ("powerpnt", "Slide Size", "menuslidesize")):
        words = voice.vocabulary(False, ask=True, browser="named", here_app=app)
        draft = voice.Draft(words["open " + label.lower() + " here"], "draft", 700, 10, True)
        check(draft.text == "Open " + label + " menu here", "wrong recognized menu")
        check(here_commands.for_window(app, draft.text) == ((app, key),), "wrong editor route")
        yield app, label, draft


def spoken_selections(desk, name):
    """Exercise the real prompt. Never treat the synthetic WPF host as signed Office."""
    import tkinter as tk
    from unittest.mock import patch
    from skyfall import here_commands, voice_popup

    lab.isolated(desk, name)
    root = tk.Tk()
    root.withdraw()
    errors, routes = [], []
    root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)

    def pump():
        lab.isolated(desk, name)
        root.update()
        check(not errors, "Tk callback " + str(errors))

    try:
        with patch.object(voice_popup, "_work_area", return_value=(0, 0, 1920, 1040)):
            for app, label, draft in spoken_menus():
                for cancel in (True, False):
                    selected, stopped = [], []
                    popup = voice_popup.VoicePopup(root, lambda: stopped.append(True))
                    popup.here_app = app
                    try:
                        popup.show()
                        popup.win.focus_force()
                        popup.stage("listening")
                        pump()
                        popup.stage("working")
                        popup.review(label + " menu", lambda: selected.append(draft.text))
                        pump()
                        check(popup.visible() and popup._open.winfo_viewable() and not selected
                              and popup._detail.cget("text") == label + " menu", "wrong menu review")
                        if cancel:
                            popup.win.event_generate("<KeyPress-Escape>")
                            pump()
                        popup._open.invoke()
                        popup._open.invoke()
                        pump()
                        if cancel:
                            check(stopped == [True] and not selected, "approval survived Escape")
                        else:
                            check(not stopped and selected == [draft.text], "expected one approval")
                            routes.extend(here_commands.for_window(app, selected[0]))
                    finally:
                        popup.close()
    finally:
        root.destroy()
    check(len(routes) == 3, "incomplete menu approval")
    return routes


def editor_audio(run):
    """Exercise the five examples displayed during Listening, with no microphone or dispatch."""
    from benchmarks.installed_voice_lab import speech_only
    from benchmarks.voice_lab import chunks, synthesize
    from skyfall import here_commands, voice, voice_popup
    results = {}
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for app, expected in (("winword", "menumargins"), ("excel", "menufreezepanes"),
                              ("powerpnt", "tabanimations"), ("pcbnew", "board"),
                              ("eeschema", "schematicsetup"), ("excel", None)):
            phrase = voice_popup._HERE[app][1].lower()
            if expected is None:
                phrase = phrase.removesuffix(" here")
            audio = synthesize(sample, phrase, "Zira")
            draft = voice.transcribe(engine, lambda: nullcontext(chunks(audio, False)), False,
                                     voice.DEFAULTS, Event(), ask=True, browser="named", here_app=app)
            if expected is None:
                check(draft.text is None, "unscoped audio produced a command")
            else:
                check(here_commands.for_window(app, draft.text) == ((app, expected),),
                      "unexpected spoken destination in " + app)
                results[app] = expected
    run.finish(False)
    return dict(recognized=results, unscoped_rejected=True, microphone=False, dispatches=0)


def exercise_ribbon(name, home, task):
    check(branch().startswith("lab/") and task in ("tabs", "menus", "nested", "guards", "voice", "tools",
                                                  "voice-here", "voice-examples"),
          "office lab request")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank lab required")
    if task == "voice-examples":
        return editor_audio(Run(home))
    run = Run(home) if task in ("tools", "voice-here") else Run()
    if task == "voice":
        from benchmarks.voice_lab import chunks, synthesize
        from skyfall.navigation import named_app, plan
        from skyfall.voice import DEFAULTS, transcribe
        with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
            for words, app, key in (
                ("where are the margins in word", "winword", "menumargins"),
                ("open conditional formatting in excel", "excel", "menuconditionalformatting"),
                ("open data bars in excel", "excel", "menudatabars"),
                ("open slide size in power point", "powerpnt", "menuslidesize"),
            ):
                audio = synthesize(sample, words, "Zira")
                result = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                    Event(), ask=True, browser="named")
                check(named_app(result.text) == app and plan(result.text, app+".exe") == ((app, key),),
                      "voice mismatch " + app)
        run.finish(False)
        return "four spoken routes verified"
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    references = [framework/"WPF"/(key+".dll") for key in ("PresentationCore", "PresentationFramework",
                  "WindowsBase", "UIAutomationClient", "UIAutomationProvider", "UIAutomationTypes", "System.Windows.Controls.Ribbon")]
    with compiled_helper(run, "EditorNav") as program:
        image = home/"EditorNav.exe"
        with image.open("xb") as out:
            out.write(Path(program).read_bytes())
    host = home/"RibbonHost.exe"
    cmd = [framework/"csc.exe", "/nologo", "/target:exe", "/out:"+str(host), "/r:System.Xaml.dll",
           "/r:"+str(image), *("/r:"+str(p) for p in references), Path("benchmarks/OfficeFixture.cs").resolve()]
    build = subprocess.run(cmd, capture_output=True, timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
    check(not build.returncode, "fixture " + build.stdout.decode("ascii", "ignore")[:115])
    def observe(*route):
        path = home/(route[0]+".txt" if route else "result.txt")
        with lab.launch(desk, name, [host, name, task, *route], home) as child:
            check(lab.kernel.WaitForSingleObject(child.process, 45000) == 0, "fixture timeout")
            if not path.exists():
                import ctypes
                status = ctypes.c_ulong()
                lab.kernel.GetExitCodeProcess(child.process, ctypes.byref(status))
                raise RuntimeError("ribbon host exit " + hex(status.value))
        report = path.read_text(encoding="utf-8-sig")
        check(report.startswith("ok "), str(route) + " " + report[:130])
        return report[3:]

    if task == "voice-here":
        routes = spoken_selections(desk, name)
        for app, key in routes:
            check(observe(app, key) == key, "wrong spoken menu")
        result = dict(verified=routes, synthetic_draft=True, microphone=False, escape=True,
                      explicit_approval=True, item_clicks=0, fixture="WPF")
    elif task == "tools":
        routes = quick_selections(desk, name)
        for app, key in routes:
            check(observe(app, key) == key, "wrong submenu")
        result = dict(verified=routes, footer=True, escape=True, submenu_stop=True, item_clicks=0, fixture="WPF")
    else:
        result = observe()
    run.finish(False)
    return result
