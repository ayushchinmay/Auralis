"""Run the Windows Sudoku loop on private desktops with disposable browser profiles."""
from base64 import b64decode, b64encode
from contextlib import closing, nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks.browser_guide_lab import lab, trial
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.interruption import ApprovalStop
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.sudoku import PRACTICE, sheet
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper

SOLUTION = "534678912672195348198342567859761423426853791713924856961537284287419635345286179"


def address(compact):
    if compact:
        prefix, data = sheet().split(",")
        tampered = b64decode(data).replace(b"<input id=f20", b"<input type=password id=f20")
        return prefix + "," + b64encode(tampered).decode()
    return sheet()


def observe(hwnd):
    # Independent observer only for this lab's known synthetic, script-free sheet.
    script = r"""
$ErrorActionPreference="Stop"
Add-Type -AssemblyName UIAutomationClient
$root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]WINDOW)
$doc=$root.FindFirst([System.Windows.Automation.TreeScope]::Descendants,(New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Document)))
$addr=$doc.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
if(-not $addr.StartsWith('data:text/html;base64,')){throw "origin"}
$all=$doc.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Automation]::ControlViewCondition)
$digits=''
foreach($node in $all) {
    $c=$node.Current
    if($c.ControlType -ne [System.Windows.Automation.ControlType]::Edit){continue}
    if($c.IsPassword -or $c.AutomationId -notmatch '^f[0-8][0-8]$'){throw 'unexpected field'}
    $v=$node.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
    if(!$v){$digits+='0'}elseif($v -match '^[1-9]$'){$digits+=$v}else{throw 'unexpected value'}
}
$digits
"""
    path = Path(os.environ["WINDIR"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.check_output([path, "-NoProfile", "-NonInteractive", "-Command",
                                    script.replace("WINDOW", str(hwnd))], timeout=15,
                                   creationflags=subprocess.CREATE_NO_WINDOW).decode("ascii").strip()


def exercise(desk, name, pid, hwnd, app, compact):
    run = Run()
    boundary = (100, hwnd)
    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        root = tk.Tk()
        panel = Panel(root, session)

        def wait():
            deadline = time.monotonic()+25
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "panel timeout")
                root.update()
                time.sleep(.01)
            root.update()

        try:
            panel.ask_button.invoke()
            wait()
            panel.text.set("Open Sudoku")
            check(panel.browser_request() == "Open board", "practice command")
            panel.attach(pid, hwnd)
            wait()
            panel.text.set("Solve this Sudoku")
            check(panel.browser_request() == "Solve" and panel.run_browser.winfo_manager(), "missing action")
            # The hidden desktop cannot be foreground. Keep all native verification live.
            with patch("skyfall.interruption.input_reader", return_value=lambda: boundary):
                panel.preview()
                wait()
                if compact:
                    check(run.events[-1]["status"] == "page", "accepted modified markup")
                    panel.run_browser.invoke()
                    wait()
                    check(run.events[-1]["status"] == "page" and not panel.work.sudoku_receipt, "unsafe write")
                    return dict(app=app, altered_sheet="rejected")
                check(run.events[-1]["status"] == "unique", "preview")
                with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                    speech_only(engine)
                    audio = synthesize(sample, "solve this sudoku", "Zira")
                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                                       ask=True, browser=panel.browser_image)
                    check(draft.text in ("Solve Sudoku", "Solve this Sudoku"), "speech recognition")
                panel.auto_toggle.invoke()
                panel.voice_draft(draft)
                check(not panel.busy and not panel.auto_sudoku.get() and observe(hwnd) == PRACTICE, "dry run")
                panel.sudoku_toggle.invoke()
                start = time.monotonic()
                panel.voice_draft(draft)
                wait()
                elapsed = round((time.monotonic()-start)*1000)
                check(run.events[-1]["status"] == "solved", "solve " + run.events[-1]["status"])
                check(observe(hwnd) == SOLUTION, "wrong digits")
                panel.text.set("Undo Sudoku")
                check(not panel.automatic_browser_action(), "undo must be explicit")
                panel.run_browser.invoke()
                wait()
                check(run.events[-1]["status"] == "undone" and observe(hwnd) == PRACTICE, "undo")

                stop = ApprovalStop()
                result = panel.work.sudoku("Solve Sudoku", boundary=boundary, stop=stop,
                                           progress=lambda count, total: stop.set())
                check(result.outcome == "interrupted", "late cancellation")
                count = session.config["safety"]["max_batch"]
                places = [i for i, c in enumerate(PRACTICE) if c == "0"][:count]
                expected = "".join(SOLUTION[i] if i in places else c for i, c in enumerate(PRACTICE))
                check(observe(hwnd) == expected, "incorrect interrupted state")
                panel.run_browser.invoke()
                wait()
                check(observe(hwnd) == PRACTICE and panel.work.sudoku_receipt is None, "interrupted undo")
                check(not session.router and not panel.work.ticket, "unexpected inference")
                panel.attach(None)
                wait()
                check(not panel.auto_sudoku.get() and not panel.auto_open.get(), "stale grant")
        finally:
            panel.close()
    check(PRACTICE not in json.dumps(run.events) and SOLUTION not in json.dumps(run.events), "logged grid")
    run.finish(False)
    return dict(app=app, cells=51, solve_ms=elapsed, speech=True, undo=True, stopped_at=count, restored=True)


if __name__ == "__main__":
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        from benchmarks.installed_menu_lab import install
        package = install(Path(tmp)/"private", "0.87.0") if "--installed" in sys.argv else None
        for app in ("Chrome", "Edge"):
            for tampered in (False, True):
                print(json.dumps(trial(app, package, tampered, paths=4)), flush=True)
