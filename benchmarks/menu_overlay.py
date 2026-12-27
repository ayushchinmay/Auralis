"""Measure actual native menu hints on a non-input Windows desktop."""
from contextlib import closing
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch
from uuid import uuid4

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.session import Session
from skyfall.windows import compiled_helper, helper_process


def observe(name, home, remap):
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir()), "lab home")
    run = Run()
    run.motion = "instant"
    with (compiled_helper(run, "ControlFixture") as program,
          helper_process(program, "menus") as (app, reply),
          closing(Session(load_config(Path("config.yaml")), run)) as session,
          closing(Workspace(session)) as work):
        check(reply() == "ready", "fixture startup")
        hwnd, = [h for h, t in lab.windows(desk, app.pid) if t == "Synthetic control lab"]
        lab.user.SetWindowPos.argtypes = [lab.w.HWND, lab.w.HWND, *([lab.c.c_int]*4), lab.w.UINT]
        check(lab.user.SetWindowPos(hwnd, None, 30, 40, 0, 0, 0x0015), "fixture position")
        work.connect(app.pid, hwnd)

        def send(command):
            app.stdin.write((command+"\n").encode("ascii"))
            app.stdin.flush()
            return reply()

        def cleared():
            start = time.monotonic()
            while lab.layers(desk, session.backend.process.pid):
                check(time.monotonic()-start < 1, "stale hint")
                time.sleep(.002)
            return round(1000*(time.monotonic()-start), 3)

        def find(text, key):
            lab.isolated(desk, name)
            start = time.monotonic()
            review = work.preview(text, True)
            check(review.title == "Menu path" and review.outcome == "scheduled"
                  and "View → Mixer" in review.detail and key in review.detail,
                  "unexpected menu result "+review.outcome)
            while not session.backend.showing():
                check(time.monotonic()-start < 4, "drawing timeout")
                time.sleep(.005)
            check(len(lab.layers(desk, session.backend.process.pid)) == 1, "native layer")
            check(not work.pending and not session.router and not session.fallback_request, "unexpected plan")
            return round(1000*(time.monotonic()-start), 3)

        with patch.object(work.check, "image_name", return_value="FL64.exe"):
            samples = []
            for _ in range(11):
                samples.append(find("Where is the mixer?", "F9"))
                work.discard()
                cleared()
            report = dict(draw_ms=samples)
            if remap:
                report["named_ms"] = find("In FL Studio, where can I find the mixer?", "F9")
                check(send("remap-mixer") == "ok", "remap")
                report["dismiss_ms"] = cleared()
                report["updated_ms"] = find("Where is the mixer in FL Studio?", "F8")
                work.discard()
                cleared()
            check(send("count") == "0" and send("opened") == "0", "action or menu popup")
            report.update(activations=0, popups=0)
    run.finish(False)
    return report


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    if len(sys.argv) == 4:
        _, name, folder, version = sys.argv
        home = Path(folder)
        try:
            result = observe(name, home, version != "0.57.0")
            with (home/"result").open("x") as file:
                json.dump(result, file)
        except Exception as error:
            if home.name == name and lab.uuid_valid(name[4:]) and name.startswith("OCU-"):
                with (home/"error").open("x") as file:
                    file.write(type(error).__name__ + (" "+str(error)[:100] if type(error) is RuntimeError else ""))
            raise
        return
    from benchmarks.edge_page_lab import wheel
    versions = ("source",) if sys.argv[1:] == ["--source"] else ("0.57.0", "0.58.0")
    for version in versions:
        name = "OCU-"+uuid4().hex
        desk = lab.user.CreateDesktopW(name, None, None, 0, 0x00c7, None)
        check(desk, "desktop unavailable")
        try:
            with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as directory:
                home = Path(directory)/name
                home.mkdir()
                root = Path.cwd() if version == "source" else Path(directory)/"package"
                digest = None if version == "source" else wheel(root, version)
                command = ("import sys,runpy,pathlib;sys.path.insert(0,sys.argv.pop(1));import skyfall;"
                           "assert pathlib.Path(skyfall.__file__).resolve().parent==pathlib.Path(sys.path[0])/'skyfall';"
                           "runpy.run_module('benchmarks.menu_overlay',run_name='__main__')")
                args = [sys.executable, "-B", "-c", command, root, name, home, version]
                with lab.launch(desk, name, args, Path.cwd()) as child:
                    check(lab.kernel.WaitForSingleObject(child.process, 60000) == 0, "timeout")
                    if (home/"error").exists():
                        raise RuntimeError((home/"error").read_text())
                    result = json.loads((home/"result").read_bytes())
                    print(json.dumps(dict(version=version, wheel_sha256=digest, **result)), flush=True)
        finally:
            lab.user.CloseDesktop(desk)


if __name__ == "__main__":
    main()
