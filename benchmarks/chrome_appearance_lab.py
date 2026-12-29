"""Check appearance changes in an offline, disposable Chrome profile."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks.browser_guide_lab import lab, trial
from benchmarks.linux_lab import check
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import Draft


def observe(pid, hwnd):
    script = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
$root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]WINDOW)
$docs = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants,
    (New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::Document)))
foreach ($doc in $docs) {
    if ($doc.Current.ProcessId -ne PROCESS_ID -or $doc.Current.IsOffscreen -or
        $doc.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value -cne 'chrome://settings/appearance'){continue}
    foreach ($node in $doc.FindAll([System.Windows.Automation.TreeScope]::Descendants,
                                    [System.Windows.Automation.Automation]::ControlViewCondition)) {
        $m = $node.Current
        if($m.IsPassword -or $m.ProcessId -ne PROCESS_ID){continue}
        if ($m.Name -ceq 'Bookmarks bar' -and $m.ControlType -eq [System.Windows.Automation.ControlType]::ComboBox) {
            'bar='+$node.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
        }
        if ($m.ControlType -eq [System.Windows.Automation.ControlType]::Button) {
            $key=@{'Show home button'='home'; 'Show tab groups in bookmarks bar'='groups';
                   'Switch between two most recently used tabs with Ctrl+Tab'='recent'}[$m.Name]
            if ($key) { $key+'='+$node.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Current.ToggleState }
        }
    }
}
"""
    exe = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command",
                             script.replace("WINDOW", str(hwnd)).replace("PROCESS_ID", str(pid))],
                            capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
    check(not result.returncode, "observer failed")
    return dict(line.split("=", 1) for line in result.stdout.decode("ascii").splitlines())


def exercise(desk, name, pid, hwnd, app, compact):
    lab.isolated(desk, name)
    run = Run()
    config = load_config(Path("config.yaml"))
    config["ollama"]["auto_pull"] = False
    boundary = (100, hwnd)
    # The hidden desktop cannot be foreground. Simulate only the input clock.
    with (closing(Session(config, run)) as session,
          patch("skyfall.interruption.input_reader", return_value=lambda: boundary),
          patch("skyfall.panel.input_boundary", return_value=boundary)):
        root = tk.Tk()
        panel = Panel(root, session, start_in_ask=True)

        def wait():
            deadline = time.monotonic() + 20
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "panel timed out")
                root.update()
                time.sleep(.015)
            root.update()

        def change(text, expected="changed"):
            from skyfall.chrome_appearance import helper_process
            phases = []
            start = time.monotonic()

            @contextmanager
            def traced(*args, **kwargs):
                with helper_process(*args, **kwargs) as (child, receive):
                    def read(**kw):
                        line = receive(**kw)
                        phases.append((line or "exit").split(" ")[0] + str(round(1000*(time.monotonic()-start))))
                        return line
                    yield child, read

            lab.isolated(desk, name)
            panel.text.set(text)
            check(panel.navigation_action() == "Change Chrome" and not panel.automatic_action(), "approval")
            panel.preview()
            check(not panel.busy and panel.open_button.winfo_manager(), "preview started a job")
            index = len(run.events)
            with patch("skyfall.chrome_appearance.helper_process", traced):
                panel.open_button.invoke()
                wait()
            rows = [e["status"] for e in run.events[index:] if e["event"] == "chrome_appearance"]
            check(rows == [expected], f"{expected}/{rows} {phases} {text}")
            check("Unexpected action" not in str(lab.windows(desk, pid)) and not session.router, "unexpected action")

        try:
            wait()
            initial = dict(lab.windows(desk, pid))[hwnd]
            first = "Show the bookmarks bar in Chrome"
            panel.text.set(first)
            panel.preview()
            check(not panel.navigation_action() and not panel.busy, "unpicked window")
            panel.attach(pid, hwnd)
            wait()
            check(panel.text.get() == first, "lost draft")
            panel.auto_toggle.invoke()
            panel.sudoku_toggle.invoke()
            if os.environ.get("OCU_DISPLAY_TRIAL") == "1":
                from benchmarks.code_appearance_lab import display_speech
                checks = [("Is the Home button on", "home", "Turn it on", "On"),
                          ("Check tab groups in the bookmarks bar", "groups", "Hide it", "Off"),
                          ("Check the bookmarks bar", "bar", "Hide it", "Always hide")]
                if compact:
                    checks = [("Check recent tab switching", "recent", "Turn it on", "On")]
                speech = display_speech(run, "chrome.exe", (text for q, _, f, _ in checks for text in (q, f)))
                for question, key, follow, result in checks:
                    panel.voice_draft(speech[question])
                    wait()
                    row = panel.work.display_reading
                    check(row and row.key == key, f"read {key} failed {panel.summary.cget('text')} {panel.detail.cget('text')}")
                    before = observe(pid, hwnd)
                    check(before[key] != result, "unexpected initial state")
                    panel.voice_draft(speech[follow])
                    check(not panel.busy and panel.reviewed_display and not panel.automatic_action()
                          and panel.open_button.cget("text") == "Apply change"
                          and "sync" in panel.detail.cget("text") and observe(pid, hwnd) == before, "voice granted write")
                    panel.open_button.invoke()
                    wait()
                    check(panel.work.chrome_receipt and observe(pid, hwnd) == dict(before, **{key: result})
                          and not panel.work.display_reading, f"follow {key} {panel.summary.cget('text')}")
                    panel.undo.invoke()
                    check(panel.text.get() == "Undo Chrome change", "wrong undo")
                    change("Undo Chrome change", "undone")
                    check(observe(pid, hwnd) == before and not panel.work.chrome_receipt and not session.router,
                          "follow-up restoration")
                    check(row.identity not in str(run.events), "identity in audit")
                return dict(verified=[c[1] for c in checks], restored=True, voice_preview=True, speech=len(speech), model_calls=0)
            panel.voice_draft(Draft("Show bookmarks bar", "draft", 800, 20, True))
            check(panel.open_button.cget("text") == "Always show" and "sync" in panel.detail.cget("text"),
                  "missing action or warning")
            check(not panel.busy and dict(lab.windows(desk, pid))[hwnd] == initial, "voice changed state")
            check(not observe(pid, hwnd), "decoy was trusted")
            undo = "Undo Chrome change"
            opening = first if compact else "Show the bookmarks bar and the Home button in Chrome"
            change(opening)
            opened = observe(pid, hwnd)
            check(opened["bar"] == "Always show" and (compact or opened["home"] == "On"),
                  "requested controls not changed after navigation")
            change(first, "present")
            panel.undo.invoke()
            check(panel.text.get() == undo and panel.open_button.cget("text") == "Undo Chrome"
                  and not panel.busy, "missing undo review")
            change(undo, "undone")
            original = observe(pid, hwnd)
            check(original["bar"] == "Only show on New Tab page", "lost third state")
            check(compact or original["home"] == "Off", "no-op displaced batch undo")
            second = "turn on recent tab switching" if compact else "show home button"
            key = "recent" if compact else "home"
            pair = "Show bookmarks bar and " + second
            panel.voice_draft(Draft(pair, "draft", 800, 20, True))
            check(not panel.busy and panel.open_button.cget("text") == "Apply 2 settings"
                  and "sync" in panel.detail.cget("text") and observe(pid, hwnd) == original, "voice bypassed review")
            change(pair)
            paired = dict(original, bar="Always show")
            paired[key] = "On"
            check(observe(pid, hwnd) == paired and len(panel.work.chrome_receipt) == 2, "batch result")
            change(pair, "present")
            check([row.key for row in panel.work.chrome_receipt] == [key, "bar"], "lost reverse undo")
            change(undo, "undone")
            check(observe(pid, hwnd) == original, "batch undo did not restore both controls")
            if compact:
                change("Hide bookmarks bar")
                stale = panel.work.chrome_receipt
                change("Show bookmarks bar on new tabs only")
                # Simulate an external edit between a verified action and its undo.
                panel.work.chrome_receipt = stale
                change(undo, "stale")
                check(panel.work.chrome_receipt is None, "stale receipt")
                change("Turn on recent tab switching")
                check(observe(pid, hwnd)["recent"] == "On", "Ctrl+Tab not changed")
                change(undo, "undone")
            else:
                from skyfall.chrome_appearance import helper_process

                @contextmanager
                def stopped_helper(*args, **kwargs):
                    with helper_process(*args, **kwargs) as (child, receive):
                        def interrupted(**kw):
                            reply = receive(**kw)
                            if reply == "verified 0":
                                kw["cancelled"].set()
                            return reply
                        yield child, interrupted

                with patch("skyfall.chrome_appearance.helper_process", stopped_helper):
                    change(pair, "partial")
                check(observe(pid, hwnd) == dict(original, bar="Always show")
                      and [row.key for row in panel.work.chrome_receipt] == ["bar"], "changed after stop")
                change(undo, "undone")
                check(observe(pid, hwnd) == original, "partial recovery")
                change("Show bookmarks bar on new tabs only and show home button")
                check([row.key for row in panel.work.chrome_receipt] == ["home"], "undo included unchanged bar")
                change(undo, "undone")
                change("Show home button")
                check(observe(pid, hwnd)["home"] == "On", "home not shown")
                change(undo, "undone")
                change("Hide tab groups in the bookmarks bar then turn on recent tab switching then show Home button")
                check(observe(pid, hwnd) == dict(original, groups="Off", recent="On", home="On"), "three toggles")
                change(undo, "undone")
            check(observe(pid, hwnd) == original, "original appearance not restored")
            panel.attach(None)
            wait()
            check(not panel.work.chrome_receipt and not panel.auto_open.get(), "stale connection")
        finally:
            panel.close()
            run.finish(False)
    return dict(app=app, compact=compact, decoy_ignored=True, voice_preview=True, restored=True, batch=True,
                interrupted=not compact,
                changes=sum(e["event"] == "chrome_appearance" and e["status"] == "changed" for e in run.events))


if __name__ == "__main__":
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    check(set(sys.argv[1:]) <= {"--installed", "--follow"}, "unexpected arguments")
    if "--follow" in sys.argv:
        os.environ["OCU_DISPLAY_TRIAL"] = "1"
    lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        from benchmarks.installed_menu_lab import install
        package = install(Path(tmp)/"private", "0.220.0") if "--installed" in sys.argv else None
        for compact in (True, False):
            print(json.dumps(trial("Chrome", package, compact, paths=6)), flush=True)
