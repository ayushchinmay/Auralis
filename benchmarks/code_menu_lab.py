"""Read only a blank VS Code window on an inactive Windows lab desktop."""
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


def measure(name, home, style):
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    lab.user.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    check(home.resolve() == home and home.name == name and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "lab folder")
    exe = Path(os.environ["LOCALAPPDATA"])/"Programs/Microsoft VS Code/Code.exe"
    check(exe.is_file() and not (exe.parent/"data").exists() and style in ("custom", "native"), "installation")
    profile = home/"profile"
    (profile/"User").mkdir(parents=True)
    (home/"extensions").mkdir()
    (home/"tmp").mkdir()
    settings = {"window.title": name, "window.titleBarStyle": style, "window.menuBarVisibility": "visible",
                "window.restoreWindows": "none", "workbench.startupEditor": "none",
                "telemetry.telemetryLevel": "off", "update.mode": "none", "extensions.autoUpdate": False,
                "extensions.autoCheckUpdates": False, "workbench.enableExperiments": False,
                "chat.disableAIFeatures": True, "http.proxy": "http://127.0.0.1:1"}
    (profile/"User/settings.json").write_text(json.dumps(settings), encoding="utf8")
    args = [exe, "--user-data-dir="+str(profile), "--extensions-dir="+str(home/"extensions"),
            "--disable-extensions", "--disable-updates", "--disable-telemetry", "--disable-crash-reporter",
            "--disable-background-networking", "--disable-gpu", "--force-renderer-accessibility",
            "--skip-welcome", "--skip-release-notes", "--new-window",
            "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=127.0.0.1:1"]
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
            lab.user.GetMenu.argtypes = [c.c_void_p]
            lab.user.GetMenu.restype = c.c_void_p
            run = Run()
            run.motion = "instant"
            targets = structure(hwnd, code.pid)
            check({"View", "File"} <= targets.keys(), "test menu unavailable")
            rows = []
            with closing(Session(load_config(Path("config.yaml")), run)) as session:
                session.attach(code.pid, find=True, handle=hwnd)
                helper = session.backend.process.pid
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
    check(sys.argv[1:] in (["custom"], ["native"]), "specify custom or native")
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
    finally:
        lab.user.CloseDesktop(desk)


if __name__ == "__main__":
    main()
