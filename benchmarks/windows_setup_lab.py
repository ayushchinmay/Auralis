"""Smoke-test the actual Windows installer and launcher without an installed Python on PATH."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from benchmarks.linux_lab import check
from benchmarks.setup_lab import DRIVER
from skyfall.audit import branch
from skyfall.maintenance import inspect_app, locked
from skyfall.windows import compiled_helper, helper_process
from types import SimpleNamespace

OLD = "9199bfa323608877349c9e27538ec1087f19fdf72679c8eb939500c37576beff"

LOOKUP = """
import sys
from pathlib import Path
from contextlib import closing
sys.path.insert(0, sys.argv[1])
from skyfall.session import Session
from skyfall.audit import Run
from skyfall.config import load_config
from skyfall.charts import Charts
from skyfall.interruption import DispatchGuard
root = Path(sys.argv[1]).parent
deck = Charts()
source = root.parent/"Chart"/"Synthetic.pptx"
review = deck.preview(source)
assert review.slide == 1 and review.rows[0] == ("East", "13")
assert deck.confirm(review, DispatchGuard(None)).read_bytes() == review.payload
from skyfall.tables import Tables
table = Tables()
pdf = source.with_suffix(".pdf")
review = table.preview(pdf)
assert review.rows == (("Product", "Units", "Sales"), ("Blue pen", "12", "42.75"),
                       ("Paper", "6", "33"), ("Folder", "19", "57"))
assert table.confirm(review, DispatchGuard(None)).read_bytes() == review.payload
clip = source.with_suffix(".mp4")
if clip.exists():
    from threading import Event
    from skyfall.video import decode, snapshot
    frame = decode(snapshot(clip), "red", Event())
    assert (frame.number, frame.ms) == (360, 12000)
run = Run(root/'data/artifacts')
from skyfall.windows import bundled_helpers, compiled_helper, BUNDLE_NAMES
from skyfall.ollama import ProbeError
assert bundled_helpers()
folder = root/"app/runtime/bridges"
for name in BUNDLE_NAMES:
    with compiled_helper(run, name) as path:
        assert Path(path) == folder/(name+".exe")
        try:
            with open(path, "ab"):
                raise AssertionError("file not locked")
        except PermissionError:
            pass
# Exercise the exact packaged renderer, including the cross-state pixel checks.
import subprocess
with compiled_helper(run, "Annotations") as overlay:
    result = subprocess.run([overlay, "test"], cwd=run.directory, stdin=subprocess.DEVNULL,
                            timeout=25, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    assert result.returncode == 0 and result.stdout.strip() == b"pass", result.returncode
bridge = folder/"ControlBridge.exe"
original = bridge.read_bytes()
try:
    bridge.write_bytes(original+b"x")
    try:
        with compiled_helper(run, "ControlBridge"):
            raise AssertionError("bad helper accepted")
    except ProbeError as error:
        assert str(error) == "native_blocked"
finally:
    bridge.write_bytes(original)
with closing(Session(load_config(root/'data/config.local.yaml'), run)) as session:
    session.attach(int(sys.argv[2]), find=True)
    hint = session.preview("Circle the command for sending this to my printer", False)
    assert hint['result'] == 'hidden' and hint['suggestion'] == 'print'
    menu = session.preview("Where is the Zoom In menu item?", False)
    assert menu["menu_path"] == ("View", "Zoom", "Zoom In") and menu["shortcut"] == "Ctrl+I"
    assert session.preview("Reset menu item", False)["result"] == "ambiguous"
    for parent in ("Tools", "View"):
        result = session.preview("Where is the Reset menu item under " + parent + "?", True)
        assert result["menu_path"] == (parent, "Reset")
    assert session.preview("Zoom In menu item under Tools", True)["result"] == "missing"
    assert session.fallback_request is None and session.router is None
    miss = session.preview("Where is the Print button in the Other group?", True)
    assert miss == {"result": "missing", "scoped": True} and session.fallback_request is None
    assert not session.pending and session.router is None
    session.ink.open()
    session.ink.dismiss()
    from skyfall.ask import Workspace
    with closing(Workspace(session)) as work:
        work.connect(int(sys.argv[2]))
        work.check.image_name = lambda: "fl64.exe"
        review = work.preview("Where is the mixer?", True)
        assert review.title == "Menu path" and "F9" in review.detail and "View" in review.detail
        assert not work.pending and not session.router and not session.fallback_request
        # The fixture has View but no Appearance submenu. A partial match
        # must never be presented as a verified Minimap command.
        work.check.image_name = lambda: "Code.exe"
        review = work.preview("Where is the minimap in Visual Studio Code?", True)
        assert "View \u2192 Appearance \u2192 Minimap" in review.detail
        assert "No live match" in review.detail
        assert not work.pending and not work.ticket and not session.router and not session.fallback_request
run.finish(False)
"""


STALL = """
import json, sys
from pathlib import Path
app, repo, fixture = map(Path, sys.argv[1:4])
name = sys.argv[4]
sys.path.insert(0, str(app))
import skyfall
assert Path(skyfall.__file__).resolve().parent == app/"skyfall"
sys.path.append(str(repo))
from benchmarks import chrome_lab as lab
from benchmarks.menu_follow_lab import stalled
lab.api()
try:
    result = stalled(name, installed=app, fixture=fixture)
except Exception as exc:
    result = dict(error=type(exc).__name__, reason=str(exc)[:100] if isinstance(exc, RuntimeError) else "")
with Path("stall.json").open("x") as output:
    json.dump(result, output)
"""


def installed_stall(app, home, env, fixture):
    from benchmarks import chrome_lab as lab
    from unittest.mock import patch
    from uuid import uuid4
    lab.api()
    name = "OCU-"+uuid4().hex
    desk = lab.user.CreateDesktopW(name, None, None, 0, 0x00c7, None)
    check(desk, "inactive desktop")
    try:
        args = [app/"runtime/python.exe", "-I", "-B", "-S", "-c", STALL, app,
                Path(__file__).resolve().parents[1], fixture, name]
        with patch.dict(os.environ, env, clear=True), lab.launch(desk, name, args, home) as reader:
            check(lab.kernel.WaitForSingleObject(reader.process, 60000) == 0, "stall timeout")
        rows = json.loads((home/"stall.json").read_bytes())
        check(isinstance(rows, list) and len(rows) == 6, str(rows))
        print("Installed stall trials", json.dumps(rows), flush=True)
    finally:
        lab.user.CloseDesktop(desk)


def main():
    if os.name != "nt" or not branch().startswith("lab/") or len(sys.argv) not in (2, 3):
        raise SystemExit("Use the Windows lab with the verified installer digest.")
    folder = Path("artifacts/distributions")
    previous = (folder / "SkyFall-0.29.0-Setup.pyw").resolve(strict=True)
    current = (folder / "Open-Computer-Use-0.211.0-Windows-x64-Setup.exe").read_bytes()
    check(sha256(previous.read_bytes()).hexdigest() == OLD and sha256(current).hexdigest() == sys.argv[1],
          "installer digest")
    with TemporaryDirectory(prefix="SkyFall lab ") as tmp:
        home = Path(tmp).resolve()
        env = {k:v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR", "COMSPEC", "SYSTEMDRIVE")}
        env.update(PATH=str(Path(os.environ["WINDIR"])/"System32"), TEMP=tmp, TMP=tmp, HOME=tmp,
                   USERPROFILE=tmp, LOCALAPPDATA=tmp, APPDATA=tmp)
        root = home/"SkyFall"
        app = root/"app"
        installer = home/"TestSetup.exe"
        installer.write_bytes(current)
        (home/"fixture-only").touch()
        ui = home/"Fixture.exe"
        compiler = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([compiler, "/nologo", "/platform:x64", "/out:"+str(ui), Path(__file__).with_name("SetupWindowLab.cs").resolve()],
                       check=True, timeout=30)

        def invoke(*args, expected=0):
            start = time.perf_counter()
            r = subprocess.run(args, env=env, cwd=home, timeout=80, capture_output=True, text=True)
            if r.returncode != expected:
                raise RuntimeError((Path(args[0]).name, r.returncode, r.stdout[:100], r.stderr[-400:]))
            if args[0] in (installer, ui):
                print(r.stdout.strip() or f"{args[-1]} {expected} {time.perf_counter()-start:.3f}s", flush=True)

        invoke(ui, "setup")
        check(not root.exists(), "unrequested install")
        invoke(sys.executable, "-I", "-B", previous, "install")
        check(inspect_app(app) == "0.29.0", "prior build")
        note = root/"data/My notes.txt"
        note.write_bytes(b"stay")
        settings = root/"data/config.local.yaml"
        config = json.loads((root/"data/config.yaml").read_bytes())
        config["ollama"]["panel_inventory"] = False
        config["safety"]["max_batch"] = 5
        settings.write_text(json.dumps(config), encoding="utf8")
        with locked(root):
            invoke(installer, "update", expected=2)
        invoke(installer, "update")
        check(inspect_app(app) == "0.211.0" and (app/"runtime/LICENSE.txt").is_file(), "update")
        check(json.loads(settings.read_bytes()) == config and note.read_bytes() == b"stay", "upgrade retention")
        check(inspect_app(next(root.glob("recovery-0.29.0-*"))) == "0.29.0", "recovery")
        invoke(ui, "panel")
        invoke(ui, "panel")
        summaries = [json.loads(f.read_bytes().splitlines()[-1]) for f in (root/"data/artifacts/runs").glob("*/run.jsonl")]
        check(len(summaries) == 2 and all(s["status"] == "complete" for s in summaries), "panel shutdown")
        config["ollama"]["url"] = "http://127.0.0.1:11555"
        settings.write_text(json.dumps(config), encoding="utf8")
        # The legacy build predates reminders. Save the synthetic item in the upgraded runtime.
        invoke(app/"runtime/python.exe", "-I", "-B", "-S", "-c", DRIVER, app/"Open Computer Use.pyw", "seed-reminder", root)
        invoke(app/"runtime/python.exe", "-I", "-B", "-S", "-c", DRIVER, app/"Open Computer Use.pyw", "restart", root)
        from benchmarks.chart_lab import fixture as chart_fixture
        (home/"Chart").mkdir()
        (home/"Chart"/"Synthetic.pptx").write_bytes(chart_fixture())
        from benchmarks.table_lab import fixture as pdf_fixture
        (home/"Chart"/"Synthetic.pdf").write_bytes(pdf_fixture())
        if len(sys.argv) == 3:
            from benchmarks.video_lab import windows_fixture
            (home/"Chart"/"Synthetic.mp4").write_bytes(windows_fixture(sys.argv[2]))
        with compiled_helper(SimpleNamespace(directory=home), "ControlFixture") as program, helper_process(
                program, "menus") as (fixture, reply):
            check(reply() == "ready", "fixture startup")
            invoke(app/"runtime/python.exe", "-I", "-B", "-S", "-c", LOOKUP, str(app), str(fixture.pid))
            fixture.stdin.write(b"count\n")
            fixture.stdin.flush()
            check(reply() == "0", "unexpected action")
            fixture.stdin.write(b"opened\n")
            fixture.stdin.flush()
            check(reply() == "0", "unexpected popup")
            print("Verified helper locks, tamper refusal, menu path, UIA and ink with zero actions.", flush=True)
        with compiled_helper(SimpleNamespace(directory=home), "ControlFixture") as program:
            installed_stall(app, home, env, program)
        invoke(installer, "update", expected=2)
        library = app/"runtime/Lib/colorsys.py"
        original = library.read_bytes()
        library.write_bytes(original+b"\n")
        before = set((root/"data/artifacts/runs").iterdir())
        invoke(app/"Open Computer Use.exe", "doctor", expected=2)
        check(set((root/"data/artifacts/runs").iterdir()) == before, "tampered runtime started")
        invoke(installer, "uninstall", expected=2)
        library.write_bytes(original)
        invoke(installer, "uninstall")
        check(not app.exists(), "uninstall")
        invoke(installer, "install")
        check(inspect_app(app) == "0.211.0", "install")
        check(json.loads(settings.read_bytes()) == config and note.read_bytes() == b"stay", "retention")
        invoke(app/"runtime/python.exe", "-I", "-B", "-S", "-c", DRIVER, app/"Open Computer Use.pyw", "restart", root)
        invoke(ui, "panel")
        invoke(installer, "uninstall")
        check(not app.exists() and not list(home.glob("OCU-*/runtime")), "cleanup")
        print("Verified prior release, update, installation, private runtime, panel, tamper refusal and data retention.")


if __name__ == "__main__":
    main()
