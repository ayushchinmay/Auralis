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


def exercise_ribbon(name, home, task):
    check(branch().startswith("lab/") and task in ("tabs", "menus", "nested", "guards", "voice", "tools"),
          "office lab request")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank lab required")
    run = Run(home) if task == "tools" else Run()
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

    if task == "tools":
        routes = quick_selections(desk, name)
        for app, key in routes:
            check(observe(app, key) == key, "wrong submenu")
        result = dict(verified=routes, footer=True, escape=True, submenu_stop=True, item_clicks=0, fixture="WPF")
    else:
        result = observe()
    run.finish(False)
    return result
