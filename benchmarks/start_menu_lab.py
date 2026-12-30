"""Exercise the Setup UI with synthetic binaries and a private Programs directory."""
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import tkinter as tk
from unittest.mock import patch
import zlib

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall import maintenance
from skyfall.audit import branch


def inspect_link(link, target):
    # Read the fixture with the Windows shortcut object. Never invoke the target.
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = """
$ErrorActionPreference = 'Stop'
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($env:OCU_TEST_LINK)
if ($shortcut.TargetPath -ne $env:OCU_TEST_EXE) { throw 'wrong target' }
if ($shortcut.WorkingDirectory -ne (Split-Path -Parent $env:OCU_TEST_EXE)) { throw 'wrong directory' }
if ($shortcut.Arguments -or $shortcut.Hotkey) { throw 'unexpected options' }
"""
    check(link.is_file() and target.is_file(), "missing shortcut or launcher")
    subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", script], timeout=12,
                   env=dict(os.environ, OCU_TEST_LINK=str(link), OCU_TEST_EXE=str(target)),
                   cwd=link.parent, check=True, creationflags=subprocess.CREATE_NO_WINDOW)


def exercise_menu(name, home, task):
    check(task == "shortcut" and branch().startswith("lab/"), "lab shortcut only")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir()) and
          home.parent.parent == Path("artifacts/runs").resolve(), "empty private directory required")
    root = home / "Open Computer Use"
    programs = home / "Test Programs"
    programs.mkdir()
    link = programs / "Open Computer Use.lnk"
    target = root / "app/Open Computer Use.exe"
    runtime = home / "runtime"
    (runtime / "DLLs").mkdir(parents=True)
    for file in ("python.exe", "pythonw.exe", "LICENSE.txt", "DLLs/_tkinter.pyd"):
        (runtime / file).write_bytes(b"fixture")
    (home / target.name).write_bytes(b"fixture")
    release = dict(files={k+".py": "# fixture" for k in ("__init__", "maintenance", "cli", "panel")},
                   config="{}", runtime=maintenance.runtime_hashes(runtime),
                   windows_launcher=sha256(b"fixture").hexdigest())

    def drive(win):
        def wait():
            deadline = time.monotonic() + 12
            while win.working:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "setup timeout")
                win.update()
                time.sleep(.01)
            win.update()

        def press(text):
            button, = [w for row in win.winfo_children() if isinstance(row, tk.Frame)
                       for w in row.winfo_children() if isinstance(w, tk.Button) and w.cget("text") == text]
            check(button.winfo_ismapped(), "action hidden")
            button.invoke()
            wait()

        try:
            wait()
            toggle, = [w for w in win.winfo_children() if isinstance(w, tk.Checkbutton)]
            check(toggle.winfo_ismapped() and win.getboolean(win.getvar(toggle.cget("variable"))), "option")
            if not target.exists():
                toggle.invoke()
                press("Install")
                check(target.exists() and not link.exists() and not toggle.winfo_ismapped(), "opt out")
            else:
                press("Update")
                inspect_link(link, target)
                check(not toggle.winfo_ismapped(), "unexpected option")
                with patch("tkinter.messagebox.askyesno", return_value=False):
                    press("Uninstall")
                check(link.exists() and target.exists(), "cancelled uninstall")
                with patch("tkinter.messagebox.askyesno", return_value=True):
                    press("Uninstall")
                check(not link.exists() and not target.exists() and len(list(root.glob("shortcut-*.lnk"))) == 1,
                      "shortcut recovery")
        finally:
            win.destroy()

    with (patch.object(maintenance, "__file__", str(home / "Setup.pyw")),
          patch.object(maintenance, "profile", return_value=root),
          patch.object(maintenance, "programs_folder", return_value=programs) as menu,
          patch.object(sys, "argv", ["Setup.pyw"]), patch.object(tk.Tk, "mainloop", drive),
          patch("tkinter.messagebox.showerror", side_effect=AssertionError("unexpected setup error"))):
        for version in ("0.1.0", "0.2.0"):
            payload = zlib.compress(json.dumps(dict(release, version=version)).encode())
            maintenance.setup(base64.b64encode(payload), sha256(payload).hexdigest())
        check(menu.call_count == 2, "unexpected shell access")
    return dict(opt_out=True, shell_target_verified=True, arguments=False, recovered=True)
