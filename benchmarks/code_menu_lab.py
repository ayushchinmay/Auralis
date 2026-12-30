"""Inspect a blank VS Code window. Nested and audit modes expand lab menu parents only."""
from contextlib import closing, ExitStack
import ctypes as c
import json
import os
import subprocess
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch
from uuid import uuid4

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.session import Session


def structure(hwnd, pid):
    """Independent check of fixed menu labels and bounds in the blank test profile."""
    script = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
$root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]HWND_VALUE)
$todo = New-Object System.Collections.Queue
$todo.Enqueue($root)
$count = 0
while ($todo.Count -and $count -lt 400) {
    $node = $todo.Dequeue()
    $meta = $node.Current
    if ($meta.ProcessId -ne PID_VALUE -or $meta.IsPassword -or $meta.IsOffscreen) {continue}
    $kind = $meta.ControlType.ProgrammaticName.Split('.')[-1]
    $count++
    if ($kind -eq 'MenuBar') {
        $all = $node.FindAll([System.Windows.Automation.TreeScope]::Children,
            [System.Windows.Automation.Condition]::TrueCondition)
        foreach ($item in $all) {
            $child = $item.Current
            if ($child.IsPassword -or $child.IsOffscreen -or $child.ProcessId -ne PID_VALUE -or
                $child.ControlType.ProgrammaticName -notin 'ControlType.MenuItem','ControlType.Button') {continue}
            $target=$child.Name
            if ($target -in 'File','View','Terminal') {
                $r=$child.BoundingRectangle
                "$target $([int]($r.Left+$r.Width/2)) $([int]($r.Top+$r.Height/2))"
            }
        }
        continue
    }
    if ($kind -in 'Edit','Text','Button','Hyperlink','List','Tree','DataGrid','TabItem') {continue}
    $children = $node.FindAll([System.Windows.Automation.TreeScope]::Children,
        [System.Windows.Automation.Automation]::ControlViewCondition)
    foreach ($child in $children) {$todo.Enqueue($child)}
}
"""
    exe = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command",
                             script.replace("HWND_VALUE", str(hwnd)).replace("PID_VALUE", str(pid))],
                            capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
    check(not result.returncode, "role inspection failed")
    targets = {}
    for line in result.stdout.decode("ascii").splitlines():
        label, x, y = line.split()
        check(label in ("File", "View", "Terminal") and label not in targets, "unexpected menu")
        targets[label] = (int(x), int(y))
    return targets


AUDITS = {"audit-view": "View", "audit-file": "File", "audit-go": "Go", "audit-terminal": "Terminal",
          "audit-options": "View", "audit-unchecked": "View"}


def expand_fixture(hwnd, pid, name, style):
    """Expand only fixed menu parents in the marked, empty test profile."""
    script = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient
$root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]HWND_VALUE)
function Match-Child($parent,$kind,$label,$class) {
    $found=@($parent.FindAll([System.Windows.Automation.TreeScope]::Children,
        [System.Windows.Automation.Automation]::ControlViewCondition) | Where-Object {
            $m=$_.Current
            $m.ProcessId -eq PID_VALUE -and !$m.IsPassword -and $m.IsEnabled -and
            $m.ControlType.ProgrammaticName -eq "ControlType.$kind" -and
            (!$class -or $m.ClassName.Split(' ') -contains $class) -and
            (!$label -or $m.Name -ceq $label -or
             ($label -eq 'Minimap' -and $m.Name -cmatch '^. Minimap$'))
        })
    if($found.Count -ne 1){throw "Expected a single $kind"}
    return $found[0]
}
function Expand-Fixture($item) {
    if($root.Current.ProcessId -ne PID_VALUE -or $root.Current.IsPassword -or
       $root.Current.Name -cne 'TITLE_VALUE' -or $root.Current.ClassName -ne 'Chrome_WidgetWin_1' -or
       $item.Current.ProcessId -ne PID_VALUE -or $item.Current.IsPassword -or
       $item.Current.Name -cnotin 'View','Appearance','File','Preferences','Go','Terminal'){throw 'Target changed'}
    $item.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Expand()
    Start-Sleep -Milliseconds 650
}
$queue=New-Object System.Collections.Queue
$queue.Enqueue($root)
$doc=$null
$budget=100
while($queue.Count){
    $node=$queue.Dequeue()
    foreach($child in $node.FindAll([System.Windows.Automation.TreeScope]::Children,
            [System.Windows.Automation.Automation]::ControlViewCondition)){
        if(--$budget -lt 0){throw 'Unexpected shell size'}
        $meta=$child.Current
        if($meta.ProcessId -ne PID_VALUE -or $meta.IsPassword -or $meta.IsOffscreen){continue}
        if($meta.ControlType.ProgrammaticName -eq 'ControlType.Pane'){$queue.Enqueue($child)}
        if($meta.ControlType.ProgrammaticName -eq 'ControlType.Document'){
            if($doc){throw 'Multiple documents'}
            $doc=$child
        }
    }
}
$group=Match-Child $doc Group '' ''
$work=Match-Child $group Pane '' 'monaco-workbench'
if('MODE_VALUE' -eq 'layout'){
    $classes=$work.Current.ClassName.Split(' ')
    "sidebar=$($classes -notcontains 'nosidebar') panel=$($classes -notcontains 'nopanel')"
    foreach($t in $work.FindAll([System.Windows.Automation.TreeScope]::Children,
            [System.Windows.Automation.Automation]::ControlViewCondition)){
        if($t.Current.ControlType.ProgrammaticName -ne 'ControlType.ToolBar'){continue}
        foreach($b in $t.FindAll([System.Windows.Automation.TreeScope]::Children,
            [System.Windows.Automation.Automation]::ControlViewCondition)){
            if($b.Current.ClassName -match 'codicon-panel-'){ $b.Current.ClassName }
        }
    }
    exit 0
}
$bar=Match-Child $work MenuBar '' 'menubar'
$top=Match-Child $bar MenuItem 'ROOT_VALUE' 'menubar-menu-button'
if($top.Current.IsOffscreen){throw 'Menu hidden'}
Expand-Fixture $top
$menu=Match-Child $top Menu '' 'actions-container'
if('ROOT_VALUE' -in 'View','File'){
    $sub=if('ROOT_VALUE' -eq 'View'){'Appearance'}else{'Preferences'}
    $appearance=Match-Child $menu MenuItem $sub 'monaco-submenu-item'
    Expand-Fixture $appearance
    $nested=Match-Child $menu Menu '' 'actions-container'
}
if('MODE_VALUE' -eq 'options'){
    function Get-PatternStatus($node) {
        $val=$null
        $text=$null
        $flag=if($node.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$val)){
            if($val.Current.IsReadOnly){'readonly'}else{'writable'}
        }else{'none'}
        $textFlag=$node.TryGetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern,[ref]$text)
        "$flag text=$textFlag"
    }
    "View $(Get-PatternStatus $top)"
    "Appearance $(Get-PatternStatus $appearance)"
    foreach($entry in $nested.FindAll([System.Windows.Automation.TreeScope]::Children,
            [System.Windows.Automation.Automation]::ControlViewCondition)){
        $x=$entry.Current
        if($x.ProcessId -ne PID_VALUE -or $x.IsPassword -or
           $x.ControlType.ProgrammaticName -notin 'ControlType.MenuItem','ControlType.CheckBox'){continue}
        $name=$x.Name -replace '^[^\x00-\x7f] ',''
        if($name -cnotmatch '^(Minimap|Breadcrumbs|Sticky Scroll|Primary Side Bar|Panel|Status Bar)( Ctrl\+[BJ])?$'){continue}
        $glyph=if($x.Name -ceq $name){0}else{[int]$x.Name[0]}
        $role=$x.ControlType.ProgrammaticName.Split('.')[-1]
        $pat=$null
        $value=if($entry.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern,[ref]$pat)){
            $pat.Current.ToggleState.ToString()
        }else{'none'}
        $classes=$x.ClassName.Split(' ')
        "$name $role $glyph $value $($classes -contains 'checked') $($classes -contains 'action-menu-item') $(Get-PatternStatus $entry)"
    }
    exit 0
}
if('MODE_VALUE' -eq 'audit'){
    foreach($level in 0,1){
        $parent=if($level){$nested}else{$menu}
        if(!$parent){continue}
        foreach($entry in $parent.FindAll([System.Windows.Automation.TreeScope]::Children,
                [System.Windows.Automation.Automation]::ControlViewCondition)){
            $x=$entry.Current
            if($x.ProcessId -ne PID_VALUE -or $x.IsPassword -or
               $x.ControlType.ProgrammaticName -notin 'ControlType.MenuItem','ControlType.CheckBox'){continue}
            $label=$x.Name
            if($x.ControlType.ProgrammaticName -eq 'ControlType.CheckBox' -and
               $x.ClassName.Split(' ') -contains 'checked'){$label=$label -replace '^[^\x00-\x7f] ',''}
            if($label -cmatch '^[A-Za-z ]{2,42}(\.\.\.)?( [A-Za-z0-9+,=\x60-]+){0,2}$'){
                "$level $label"
            }
        }
    }
    exit 0
}
$leaf=Match-Child $nested CheckBox Minimap 'checked'
if($leaf.Current.Name -cnotmatch '(^| )Minimap$'){throw 'Unexpected item'}
"$($appearance.Current.IsOffscreen) $($leaf.Current.IsOffscreen)"
"""
    exe = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command",
                             script.replace("HWND_VALUE", str(hwnd)).replace("PID_VALUE", str(pid))
                             .replace("TITLE_VALUE", name).replace("ROOT_VALUE", AUDITS.get(style, "View"))
                             .replace("MODE_VALUE", "layout" if style == "layout" else
                                      "options" if style in ("audit-options", "audit-unchecked") else
                                      "audit" if style in AUDITS else "nested")],
                            capture_output=True, timeout=15,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    check(not result.returncode, "lab expansion failed " + result.stderr[:70].decode("ascii", "replace"))
    if style == "layout":
        return result.stdout.decode("ascii").splitlines()
    if style in AUDITS:
        from skyfall.app_guide import CODE_MENUS
        rows = result.stdout.decode("ascii").splitlines()
        if style in ("audit-options", "audit-unchecked"):
            check(len(rows) == 8, f"expected exact appearance settings, found {len(rows)}")
            return dict(options=rows)
        verified, missing = [], []
        for title, path, key, _ in CODE_MENUS:
            root, *parents, label = path.split(" → ")
            if root != AUDITS[style]:
                continue
            check(parents in ([], ["Appearance" if root == "View" else "Preferences"]), "unknown submenu")
            options = [f"{len(parents)} {label}{dots}" + (" "+key if key else "") for dots in ("", "...")]
            (verified if sum(rows.count(option) for option in options) == 1 else missing).append(title)
        check(verified or missing, "empty guide section")
        return dict(root=AUDITS[style], verified=verified, missing=missing)
    check(result.stdout.strip() == b"True True", "recheck submenu visibility on this VS Code build")


def measure(name, home, style, *, exercise=None, layout=None):
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    lab.user.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    check(home.resolve() == home and home.name == name and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "lab folder")
    exe = Path(os.environ["LOCALAPPDATA"])/"Programs/Microsoft VS Code/Code.exe"
    nested = style == "nested" or style in AUDITS
    check(exe.is_file() and not (exe.parent/"data").exists() and (nested or style in ("custom", "native")), "installation")
    profile = home/"profile"
    (profile/"User").mkdir(parents=True)
    (home/"extensions").mkdir()
    (home/"tmp").mkdir()
    settings = {"window.title": name, "window.titleBarStyle": style, "window.menuBarVisibility": "visible",
                "window.restoreWindows": "none", "workbench.startupEditor": "none",
                "telemetry.telemetryLevel": "off", "update.mode": "none", "extensions.autoUpdate": False,
                "extensions.autoCheckUpdates": False, "workbench.enableExperiments": False,
                "chat.disableAIFeatures": True, "http.proxy": "http://127.0.0.1:1"}
    if nested:
        settings.update({"window.titleBarStyle": "custom", "window.newWindowDimensions": "maximized",
                         "editor.accessibilitySupport": "on"})
    if style in ("audit-options", "audit-unchecked"):
        for key in ("editor.minimap.enabled", "breadcrumbs.enabled", "editor.stickyScroll.enabled"):
            settings[key] = style == "audit-options"
    if exercise is not None:
        settings.pop("editor.accessibilitySupport", None)
    if layout in ("options", "options-baseline", "options-toolbar", "options-remap"):
        from benchmarks.code_appearance_lab import SEED
        check(style == "nested" and exercise is not None, "appearance trial requires a blank custom window")
        settings.update(SEED)
        if layout == "options-toolbar":
            settings["window.menuBarVisibility"] = "hidden"
            settings["workbench.sideBar.location"] = "right"
        if layout == "options-remap":
            settings["workbench.layoutControl.enabled"] = False
            shortcuts = [{"key": "ctrl+alt+f9", "command": "workbench.action.toggleSidebarVisibility"},
                         {"key": "ctrl+alt+f10", "command": "workbench.action.togglePanel"}]
            (profile/"User/keybindings.json").write_text(json.dumps(shortcuts), encoding="ascii")
        if layout != "options-baseline":
            settings["extensions.autoUpdate"] = "off"
    elif layout:
        check(nested and layout in ("hidden", "top", "bottom", "remap", "minimal", "compact", "narrow", "tabs", "single", "none"), "unknown layout")
        if layout in ("tabs", "single", "none"):
            if layout != "tabs":
                settings["workbench.editor.showTabs"] = layout
            settings["workbench.editor.useModal"] = "off"
        elif layout == "compact":
            settings["window.menuBarVisibility"] = "compact"
        elif layout == "narrow":
            settings["window.newWindowDimensions"] = "default"
            settings["workbench.activityBar.location"] = "hidden"
        elif layout == "remap":
            shortcuts = [{"key": "ctrl+alt+f9", "command": "workbench.actions.view.problems"},
                         {"key": "ctrl+alt+f10", "command": "workbench.action.openGlobalKeybindings"}]
            (profile/"User/keybindings.json").write_text(json.dumps(shortcuts), encoding="ascii")
        else:
            settings["workbench.activityBar.location"] = "hidden" if layout == "minimal" else layout
            if layout == "minimal":
                settings["window.menuBarVisibility"] = "hidden"
    (profile/"User/settings.json").write_text(json.dumps(settings), encoding="utf8")
    args = [exe, "--user-data-dir="+str(profile), "--extensions-dir="+str(home/"extensions"),
            "--disable-extensions", "--disable-updates", "--disable-telemetry", "--disable-crash-reporter",
            "--disable-background-networking", "--disable-gpu", "--force-renderer-accessibility",
            "--skip-welcome", "--skip-release-notes", "--new-window",
            "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=127.0.0.1:1"]
    if exercise is not None:
        args.remove("--force-renderer-accessibility")
    if layout in ("tabs", "single", "none"):
        # A selected document with the same name must not count as the built-in editor.
        decoy = home / "Settings"
        with decoy.open("xb") as output:
            output.write(b"Ordinary test document.")
        args.append(str(decoy))
    if layout in ("options", "options-baseline", "options-toolbar", "options-remap"):
        args.extend(["--sync", "off", "--locale", "en-US"])
        # An editor-specific action such as Sticky Scroll needs an active document.
        # This plain text sample belongs exclusively to the isolated test profile.
        if layout != "options-baseline":
            from benchmarks.code_appearance_lab import SAMPLE
            fixture = home / "view-test.txt"
            with fixture.open("xb") as output:
                output.write(SAMPLE)
            args.append(str(fixture))
    env = {k: v for k, v in os.environ.items() if k.upper() in
           ("SYSTEMROOT", "WINDIR", "COMSPEC", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS")}
    env.update(PATH=str(Path(env["SYSTEMROOT"])/"System32"), HOME=str(home), USERPROFILE=str(home),
               TEMP=str(home/"tmp"), TMP=str(home/"tmp"), APPDATA=str(home/"roaming"),
               LOCALAPPDATA=str(home/"local"), HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1")
    with ExitStack() as stack:
        with patch.dict(os.environ, env, clear=True):
            code = stack.enter_context(lab.launch(desk, name, args, home))
        try:
            def target():
                lab.isolated(desk, name)
                check(lab.kernel.WaitForSingleObject(code.process, 0) == 258, "editor exited")
                return [h for h, title in lab.windows(desk, code.pid) if title == name]
            limit = monotonic()+25
            while len(target()) != 1:
                check(monotonic() < limit, "no marked editor")
                sleep(.1)
            hwnd, = target()
            sleep(1)
            if layout == "narrow":
                check(target() == [hwnd], "window changed")
                lab.user.MoveWindow.argtypes = [c.c_void_p, *([c.c_int]*5)]
                check(lab.user.MoveWindow(hwnd, 10, 10, 560, 650, True), "narrow window")
                sleep(.45)
            lab.user.GetMenu.argtypes = [c.c_void_p]
            lab.user.GetMenu.restype = c.c_void_p
            if exercise is not None:
                check(target() == [hwnd], "editor changed")
                return exercise(desk, name, code.pid, hwnd)
            if style in AUDITS:
                check(target() == [hwnd], "target changed")
                report = expand_fixture(hwnd, code.pid, name, style)
                check(target() == [hwnd], "target changed")
                return report
            run = Run()
            run.motion = "instant"
            targets = structure(hwnd, code.pid)
            check({"View", "File"} <= targets.keys(), "test menu unavailable")
            rows = []
            with closing(Session(load_config(Path("config.yaml")), run)) as session:
                session.attach(code.pid, find=True, handle=hwnd)
                helper = session.backend.process.pid
                if nested:
                    check(target() == [hwnd], "target changed")
                    expand_fixture(hwnd, code.pid, name, style)
                for label, scope in (("Minimap", "View > Appearance"), ("Settings", "File > Preferences"),
                                     ("New Terminal", "Terminal"), ("Minimap", "Nonexistent")):
                    check(target() == [hwnd], "target changed")
                    start = monotonic()
                    result = session.preview(f"Where is the {label} menu item under {scope}?", False)
                    anchor = scope.split(" > ")[0]
                    if anchor in targets:
                        check(result["result"] == "scheduled" and result["menu_path"] == (anchor,),
                              "wrong menu anchor")
                        end = monotonic()+2
                        while not lab.layers(desk, helper) or not session.backend.showing():
                            check(monotonic() < end, "no visible hint")
                            sleep(.005)
                        x, y = targets[anchor]
                        caption = "1 / " + str(len(result["requested_path"])) + "   ·   " + anchor.upper()
                        caption += "\nGuide   " + " → ".join(result["requested_path"][1:]).upper()
                        pad = int(max(165, min(560, 70+len(caption)*15))*1.12)
                        right = min(x+pad, lab.user.GetSystemMetrics(0))
                        bounds = []
                        for h, _ in lab.windows(desk, helper):
                            rect = lab.w.RECT()
                            if lab.user.GetWindowRect(h, c.byref(rect)):
                                bounds.append((rect.right, rect.top, rect.bottom))
                        check(any(abs(r-right) <= 2 and t <= y <= b for r, t, b in bounds),
                              "unexpected pointer bounds " + str((bounds, right, y)))
                    else:
                        check(result["result"] == "missing" and not lab.layers(desk, helper), "false hint")
                    rows.append([anchor, result["result"], round(1000*(monotonic()-start), 3)])
                    check(not session.pending and not session.router, "unexpected authority")
                    session.discard()
                    end = monotonic()+1
                    while lab.layers(desk, helper):
                        check(monotonic() < end, "stale hint")
                        sleep(.005)
                    if nested:
                        break
                check(target() == [hwnd], "unexpected window")
            run.finish(False)
            return dict(style=style, hmenu=bool(lab.user.GetMenu(hwnd)), rows=rows, visible=sorted(targets))
        finally:
            lab.isolated(desk, name)
            if lab.kernel.WaitForSingleObject(code.process, 0) == 258:
                for hwnd, _ in lab.windows(desk, code.pid):
                    lab.user.PostMessageW(hwnd, 0x10, 0, 0)
                check(lab.kernel.WaitForSingleObject(code.process, 15000) == 0, "lab editor still active")


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    if len(sys.argv) == 4:
        _, style, name, path = sys.argv
        home = Path(path)
        lab.isolated(lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId()), name)
        check(home.resolve() == home and home.name == name and
              home.parent.parent == Path("artifacts/runs").resolve(), "private lab profile required")
        try:
            row = measure(name, home, style)
        except Exception as exc:
            row = dict(error=type(exc).__name__, reason=str(exc)[:90] if type(exc) is RuntimeError else "")
        with (home/"result.json").open("x") as f:
            json.dump(row, f)
        return
    check(len(sys.argv) == 2 and sys.argv[1] in ("custom", "native", "nested", *AUDITS), "unknown lab mode")
    name = "OCU-"+uuid4().hex
    desk = lab.user.CreateDesktopW(name, None, None, 0, 0x00c7, None)
    check(desk, "inactive desktop unavailable")
    try:
        with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
            home = Path(tmp)/name
            home.mkdir()
            args = [sys.executable, "-B", "-m", "benchmarks.code_menu_lab", sys.argv[1], name, home]
            with lab.launch(desk, name, args, Path.cwd()) as reader:
                check(lab.kernel.WaitForSingleObject(reader.process, 70000) == 0, "timeout")
                row = json.loads((home/"result.json").read_bytes())
                check("error" not in row, str(row))
                print(json.dumps(row))
                check(not row.get("missing"), "VS Code defaults changed")
    finally:
        lab.user.CloseDesktop(desk)


if __name__ == "__main__":
    main()
