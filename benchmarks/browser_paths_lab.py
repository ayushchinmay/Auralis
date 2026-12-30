"""Inspect browser menu defaults only in lab-owned, private Windows profiles."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from benchmarks.browser_guide_lab import bounds, lab, trial
from benchmarks.linux_lab import check
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.session import Session


def inspect(desk, name, pid, hwnd, open_menu=False, expand="", states=False, shortcuts=False):
    lab.isolated(desk, name)
    check(expand in ("", "More tools", "Extensions", "Find and edit", "Bookmarks and lists"), "submenu")
    check(hwnd in dict(lab.windows(desk, pid)), "unexpected window")
    script = r"""
$ErrorActionPreference="Stop"
Add-Type -AssemblyName UIAutomationClient
$root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]WINDOW)
$q=New-Object System.Collections.Queue
$q.Enqueue($root)
$n=0
while($q.Count -and $n -lt 400){
    $p=$q.Dequeue()
    $nodes=$p.FindAll([System.Windows.Automation.TreeScope]::Children,
                      [System.Windows.Automation.Automation]::ControlViewCondition)
    foreach($node in $nodes) {
        $n++
        $m=$node.Current
        if($m.ProcessId -ne PROCESS_ID -or $m.IsPassword -or $m.IsOffscreen -or !$m.IsEnabled){continue}
        $type=$m.ControlType.ProgrammaticName.Split('.')[-1]
        if($type -in 'Pane','Group','ToolBar','Custom','Window','Menu','MenuBar'){$q.Enqueue($node)}
        if(SHOW_STATE -and $type -eq 'Pane' -and $m.ClassName -eq 'FindBarView'){"find bar"}
        if(SHOW_STATE -and $type -eq 'Document' -and $m.Name -eq 'Bookmarks'){
            $address=$node.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
            if($address -ceq 'chrome://bookmarks/'){"bookmarks page"}
        }
        if(OPEN_MENU -and $type -eq 'Button' -and $m.ClassName -eq 'BrowserAppMenuButton' -and
           $p.Current.ClassName -in 'ToolbarView','EdgeToolbarView'){
            $node.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Expand()
            "opened"
            exit
        }
        if(!OPEN_MENU -and $type -eq 'MenuItem' -and $m.ClassName -eq 'MenuItemView' -and $p.Current.ClassName -eq 'SubmenuView'){
            $label=($m.Name -split '\s+(Ctrl|Shift|Alt)\s*\+')[0].Trim() -replace '[.…]+$',''
            if($m.Name -match '^Open bookmarks manager\s+Ctrl\+Shift\+O$'){"Open bookmarks manager"}
            if('EXPAND_ITEM' -and $label -eq 'EXPAND_ITEM'){
                $node.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Expand()
                "expanded"
                exit
            }
            if($label -in 'More tools','Extensions','Favorites','Bookmarks and lists','Downloads','History','Find and edit','Settings','Print','Find on page','Browser task manager','Task manager','Manage extensions','Find','Bookmark manager','Show bookmarks bar'){
                if(SHOW_STATE -and $node.GetCurrentPropertyValue([System.Windows.Automation.AutomationElement]::IsExpandCollapsePatternAvailableProperty)) {
                    "$label " + $node.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Current.ExpandCollapseState
                    continue
                }
                if(SHOW_KEYS -and $label -in 'Downloads','Find','Find on page','Task manager','Browser task manager'){
                    foreach($key in 'Ctrl+J','Ctrl+F','Shift+Esc','Shift+Escape'){
                        if($m.Name.EndsWith(" " + $key) -or $m.Name.EndsWith([char]9 + $key)){"$label name $key"}
                        if($m.AcceleratorKey -eq $key){"$label accelerator $key"}
                    }
                }
                "$label"
            }
        }
    }
}
"""
    exe = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command",
                             script.replace("WINDOW", str(hwnd)).replace("PROCESS_ID", str(pid))
                             .replace("SHOW_STATE", "$true" if states else "$false")
                             .replace("SHOW_KEYS", "$true" if shortcuts else "$false")
                             .replace("OPEN_MENU", "$true" if open_menu else "$false").replace("EXPAND_ITEM", expand)],
                            capture_output=True, timeout=9, creationflags=subprocess.CREATE_NO_WINDOW)
    check(not result.returncode, "browser menu inspection failed")
    return result.stdout.decode("ascii").splitlines()


def exercise(desk, name, pid, hwnd, app, compact, toolbar, decoy, window):
    tasks = ["Where is the task manager?", "Underline manage extensions",
             "Where is Find on page in " + app + "?", "Circle browser settings", "Point to print page"]
    if app == "Edge":
        tasks.append("Where are my favorites?")
    rows = []
    run = Run()
    run.motion = "standard"
    with closing(Session(load_config(Path("config.yaml")), run)) as session, closing(Workspace(session)) as work:
        work.connect(pid, hwnd)
        for task in tasks:
            lab.isolated(desk, name)
            start = time.monotonic()
            review = work.preview(task, True)
            check(review.outcome == ("preview" if compact else "scheduled"), "unexpected " + review.outcome)
            check(not work.pending and not work.ticket and not session.router, "unexpected action or model")
            helper = session.backend.process.pid
            if not compact:
                while not session.backend.showing():
                    check(time.monotonic()-start < 4, "hint not visible")
                    time.sleep(.005)
            elapsed = round((time.monotonic()-start)*1000, 3)
            layers = bounds(desk, helper)
            check(len(layers) == int(not compact), "unexpected overlay")
            check(window() == [(hwnd, pid)] and len(lab.windows(desk, pid)) == 1, "unexpected input or menu")
            path = review.detail.removeprefix("Open the highlighted menu. ").splitlines()[0]
            check(path.startswith("Menu → ") and "No keys sent" in review.detail, "missing guide")
            rows.append([path, elapsed, layers])
            work.discard()
            end = time.monotonic()+1
            while bounds(desk, helper):
                check(time.monotonic() < end, "guide did not close")
                time.sleep(.005)
    run.finish(False)
    report = dict(app=app, compact=compact, rows=rows, toolbar=toolbar, decoy=decoy)
    if compact:
        return report
    # Only the independent lab observer expands menus after the app has closed.
    check(inspect(desk, name, pid, hwnd, True) == ["opened"], "menu did not open")
    time.sleep(.5)
    panels = [h for h, _ in lab.windows(desk, pid) if h != hwnd]
    menu, = panels
    labels = inspect(desk, name, pid, menu, shortcuts=True)
    children = {}
    for parent in (["More tools", "Extensions", "Find and edit", "Bookmarks and lists"]
                   if app == "Chrome" else ["More tools", "Extensions"]):
        check("expanded" in inspect(desk, name, pid, menu, expand=parent), "submenu unavailable")
        time.sleep(.35)
        children[parent] = [inspect(desk, name, pid, h, shortcuts=True)
                            for h, _ in lab.windows(desk, pid) if h not in (hwnd, menu)]
    if app == "Chrome":
        check(sum(labels.count("Open bookmarks manager") for labels in children["Bookmarks and lists"]) == 2,
              "expected the command and its synthetic bookmark lookalike")
    return dict(**report, labels=labels, children=children)


if __name__ == "__main__":
    from benchmarks.installed_menu_lab import install
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    check(sys.argv[1:] in ([], ["--installed"]), "invalid option")
    lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        package = install(Path(tmp)/"private", "0.84.1") if len(sys.argv) == 2 else None
        for app in ("Chrome", "Edge"):
            for compact in (False, True):
                result = trial(app, package, paths=True, compact=compact)
                print(json.dumps(dict(installer=package[1] if package else None, **result)), flush=True)
