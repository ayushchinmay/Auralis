"""Measure installed Panel.cancel through native overlay removal on a private desktop."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from benchmarks import chrome_lab as lab
from benchmarks.chrome_stop import PAGE, exercise as tour
from benchmarks.linux_lab import check
from skyfall.audit import branch


def exercise(session, phase, layers, *, motion):
    import tkinter as tk
    from skyfall.panel import Panel

    session.config["ollama"]["panel_inventory"] = False
    root = tk.Tk()
    root.withdraw()
    try:
        panel = Panel(root, session)
        panel.busy = True
        try:
            return tour(session, phase, layers, motion=motion, panel=panel)
        finally:
            panel.executor.shutdown(wait=True)
    finally:
        root.destroy()


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    check(sys.argv[1:] in ([], ["--previous"]), "unexpected arguments")
    from benchmarks.installed_menu_lab import install

    version = "0.82.5" if len(sys.argv) == 2 else "0.82.6"
    lab.api()
    name = "OCU-" + uuid4().hex
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        app, digest = install(Path(tmp)/"private", version)
        home = Path(tmp)/name
        home.mkdir()
        command = ("import sys,runpy,pathlib;sys.path.insert(0,str(pathlib.Path.cwd()));"
                   "sys.path.insert(0,sys.argv.pop(1));import skyfall;"
                   "assert pathlib.Path(skyfall.__file__).resolve().parent==pathlib.Path(sys.path[0])/'skyfall';"
                   "runpy.run_module('benchmarks.chrome_lab',run_name='__main__')")
        args = [app/"runtime/python.exe", "-I", "-B", "-S", "-c", command, app, name, home, "--button-stop"]
        desk = lab.user.CreateDesktopW(name, None, None, 0, 0x00c7, None)
        check(desk, "desktop unavailable")
        try:
            with lab.launch(desk, name, args, Path.cwd()) as child:
                check(lab.kernel.WaitForSingleObject(child.process, 100000) == 0, "observer timeout")
                if (home/"error").exists():
                    raise RuntimeError((home/"error").read_text())
                data = json.loads((home/"results.json").read_bytes())
                print(json.dumps(dict(version=version, installer_sha256=digest, **data)))
        finally:
            lab.user.CloseDesktop(desk)


if __name__ == "__main__":
    main()
