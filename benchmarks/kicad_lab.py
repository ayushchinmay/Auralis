"""Inspect menus in a blank KiCad PCB editor on a private non-input Windows desktop."""
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall.audit import branch

EXE = Path(r"C:\Program Files\KiCad\10.0\bin\pcbnew.exe")
SCHEMATIC = EXE.with_name("eeschema.exe")


def inspect(desk, hwnd, pid, name, phrases, spoken=False, schematic=False):
    from contextlib import closing
    from skyfall import windows
    from skyfall import app_guide
    from skyfall.audit import Run
    from skyfall.config import load_config
    from skyfall.session import Session
    from skyfall.ask import Workspace

    user = lab.user
    user.GetMenu.restype = user.GetSubMenu.restype = w.HANDLE
    user.GetMenu.argtypes = [w.HWND]
    user.GetSubMenu.argtypes = [w.HANDLE, c.c_int]
    user.GetMenuItemCount.argtypes = [w.HANDLE]
    user.GetMenuStringW.argtypes = [w.HANDLE, w.UINT, w.LPWSTR, c.c_int, w.UINT]
    user.GetMenuState.argtypes = [w.HANDLE, w.UINT, w.UINT]

    def verify(path, key):
        menu = user.GetMenu(hwnd)
        for part in path.split(" → "):
            check(menu and 0 < user.GetMenuItemCount(menu) < 100, "invalid menu")
            found = []
            for i in range(user.GetMenuItemCount(menu)):
                text = c.create_unicode_buffer(128)
                if user.GetMenuStringW(menu, i, text, 128, 0x400):
                    label, _, binding = text.value.partition("\t")
                    if label.replace("&", "").rstrip(".…") == part:
                        found.append((i, binding))
            check(len(found) == 1, "path not unique "+part)
            index, binding = found[0]
            check(not user.GetMenuState(menu, index, 0x400) & 3, "disabled "+part)
            menu = user.GetSubMenu(menu, index)
        check(binding == key, "shortcut changed "+part)

    catalog = app_guide.SCHEMATIC_MENUS if schematic else app_guide.PCB_MENUS
    run = Run()
    timed = spoken in ("standard", "instant")
    run.motion = spoken if timed else "instant"
    rows = []
    with closing(Session(load_config(Path("config.yaml")), run)) as session, closing(Workspace(session)) as work:
        connect_start = time.perf_counter()
        work.connect(pid, hwnd)
        connect_ms = round((time.perf_counter()-connect_start)*1000, 3)
        check(work.check.image_name().lower() == (SCHEMATIC if schematic else EXE).name, "wrong editor")
        cases = []
        for index, (title, path, key, aliases) in enumerate(catalog):
            text = (f"Where is {title} in KiCad?" if index%2 == 0 else
                    "In KiCad, where can I find "+aliases.split("|")[0]+"?")
            cases.append((text, title))
        if timed:
            from benchmarks.kicad_speech import measure
            prepared = session.backend
            if prepared is not None:
                check(prepared.starting and prepared.unused and not session.guiding
                      and not work.ticket and not work.pending, "unexpected early read")

            def inspect_layer():
                lab.isolated(desk, name)
                check(prepared is None or prepared is session.backend, "prepared helper replaced")
                helper = session.backend.process
                check(Path(helper.args[0]) == Path(windows.__file__).parents[1] /
                      "runtime/bridges/ControlBridge.exe", "wrong installed helper")
                return lab.layers(desk, helper.pid)

            rows = measure(run, session, work, schematic, verify, inspect_layer)
            cases = []
        elif schematic:
            for term in ("labels", "symbols", "sheets", "buses"):
                lab.isolated(desk, name)
                answer = work.preview("Where are the "+term+" in KiCad?", True)
                check(answer.title == "Which schematic tool?" and answer.outcome == "abstain"
                      and not session.router and not work.pending and not work.ticket, "ambiguous tool")
            answer = work.preview("Where is the differential pair router in KiCad?", True)
            check(answer.kind == "reference" and not session.guiding and not work.pending, "wrong KiCad editor")
        elif spoken:
            from benchmarks.installed_voice_lab import pcb_drafts
            cases = pcb_drafts(run)
        elif phrases:
            from benchmarks.menu_phrases import QUESTIONS, AMBIGUOUS
            cases = QUESTIONS
            for text in AMBIGUOUS:
                lab.isolated(desk, name)
                answer = work.preview(text, True)
                check(answer.title == "Which PCB tool?" and answer.outcome == "abstain"
                      and not session.router and not work.pending and not work.ticket, "unclear request")
        commands = {title: (path, key) for title, path, key, _ in catalog}
        for text, title in cases:
            path, key = commands[title]
            verify(path, key)
            lab.isolated(desk, name)
            start = time.monotonic()
            result = work.preview(text, True)
            expected = path + ("  ·  "+key if key else "")
            check(result.title == "Menu path" and result.detail.splitlines()[0] == expected
                  and result.outcome == "scheduled", title+" "+result.outcome)
            while not session.backend.showing():
                check(time.monotonic()-start < 4, "drawing timeout")
                time.sleep(.005)
            helper = session.backend.process.pid
            if getattr(windows, "_BUNDLED", None):
                check(Path(session.backend.process.args[0]) == Path(windows.__file__).parents[1] /
                      "runtime/bridges/ControlBridge.exe", "wrong installed helper")
            check(len(lab.layers(desk, helper)) == 1, "native layer")
            rows.append(round((time.monotonic()-start)*1000, 3))
            verify(path, key)
            check(not session.pending and not session.router and not work.pending
                  and not session.fallback_request and not result.inferred, "unexpected dispatch")
            work.discard()
            until = time.monotonic()+1
            while lab.layers(desk, helper):
                check(time.monotonic() < until, "layer remained")
                time.sleep(.002)
        check(work.preview("Where is mixer in FL Studio?", True).kind == "reference", "wrong app")
        check(not any(title in str(run.events) for title, *_ in catalog), "leaked label")
        if timed and prepared is not None:
            # Drop the used helper, then disconnect a new one before any preview.
            lab.isolated(desk, name)
            work.connect(pid, hwnd)
            idle = session.backend
            check(prepared.process.poll() == 0 and idle is not prepared and idle.unused, "reconnect leak")
            check(work.preview("Guide for mixer in FL Studio").kind == "reference"
                  and idle.unused and not lab.layers(desk, idle.process.pid), "offline guide read target")
            work.close()
            check(idle.process.poll() == 0 and session.backend is None, "unused helper remained")
    run.finish(False)
    if timed:
        return dict(editor="schematic" if schematic else "pcb", motion=spoken, rows=rows,
                    connect_ms=connect_ms, prepared=prepared is not None,
                    checked_bindings=True, wrong_app_declined=True)
    return dict(draw_ms=rows, checked_bindings=True, wrong_app_declined=True,
                clarifications=len(AMBIGUOUS) if phrases else 4 if schematic else 0)


def observe(name, home, phrases, spoken=False, schematic=False, *, exercise=None):
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir()), "lab home")
    env = {k:v for k,v in os.environ.items() if k.upper() in
           ("WINDIR", "SYSTEMROOT", "SYSTEMDRIVE", "PROGRAMFILES", "PROGRAMFILES(X86)", "COMSPEC")}
    env.update(PATH=str(EXE.parent)+";"+str(Path(env["WINDIR"])/"System32"), PYTHONNOUSERSITE="1")
    for key in ("APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "USERPROFILE", "HOME",
                "KICAD_CONFIG_HOME", "KICAD_DOCUMENTS_HOME", "KICAD_CACHE_HOME"):
        (home/key).mkdir()
        env[key] = str(home/key)
    config = home/"KICAD_CONFIG_HOME"/"10.0"
    config.mkdir(parents=True)
    exe = SCHEMATIC if schematic else EXE
    for file in ("kicad.json", "kicad_common.json", exe.stem+".json"):
        (config/file).write_text("{}")
    for table in ("fp-lib-table", "sym-lib-table", "design-block-lib-table"):
        (config/table).write_text("("+table.replace("-", "_")+" (version 7))")
    with subprocess.Popen([exe], cwd=home, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as child:
        try:
            deadline = time.monotonic()+12
            while time.monotonic() < deadline:
                lab.isolated(desk, name)
                check(child.poll() is None, "editor exited")
                titles = lab.windows(desk, child.pid)
                if len(titles) == 1 and titles[0][1] == "KiCad Setup":
                    labels = {}
                    @lab.visit
                    def visit(h, _):
                        owner = w.DWORD()
                        if not lab.user.GetWindowThreadProcessId(h, c.byref(owner)) or owner.value != child.pid:
                            return True
                        text = c.create_unicode_buffer(256)
                        cls = c.create_unicode_buffer(64)
                        lab.user.GetWindowTextW(h,text,len(text))
                        lab.user.GetClassNameW(h,cls,len(cls))
                        if cls.value == "Button" and lab.user.IsWindowVisible(h):
                            labels[text.value] = h
                        return True
                    lab.user.EnumChildWindows.argtypes=[w.HWND,lab.visit,w.LPARAM]
                    lab.user.GetClassNameW.argtypes=[w.HWND,w.LPWSTR,c.c_int]
                    lab.user.SendMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]
                    lab.user.EnumChildWindows(titles[0][0],visit,0)
                    if set(labels) == {"&Next >", "&Cancel", "< &Back"}:
                        lab.user.PostMessageW(labels["&Next >"], 0xf5, 0, 0)
                        time.sleep(.4)
                        continue
                    options = ("Check for KiCad updates on startup", "Check for package updates on startup",
                               "Enable anonymous data collection")
                    check(set(labels) == {"&Finish", "&Cancel", "< &Back", "Updates", "Data Collection", *options}
                          and all(lab.user.SendMessageW(labels[k], 0xf0, 0, 0) == 0
                          for k in options), "unexpected setup")
                    lab.user.PostMessageW(labels["&Finish"],0xf5,0,0)
                    time.sleep(.6)
                    continue
                if len(titles) == 1 and ("Schematic Editor" if schematic else "PCB Editor") in titles[0][1]:
                    time.sleep(.5)
                    if titles == lab.windows(desk, child.pid):
                        if exercise is not None:
                            return exercise(desk, name, child.pid, titles[0][0])
                        return inspect(desk, titles[0][0], child.pid, name, phrases, spoken, schematic)
                time.sleep(.1)
            raise RuntimeError("blank editor unavailable")
        finally:
            if child.poll() is None:
                for hwnd, _ in lab.windows(desk, child.pid):
                    lab.user.PostMessageW(hwnd, 0x10, 0, 0)
                try:
                    child.wait(4)
                except subprocess.TimeoutExpired:
                    child.terminate()
                    child.wait(5)


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    if sys.argv[1:] == ["--compare-closed"]:
        for version in ("0.63.0", "0.64.0", "0.64.0", "0.63.0"):
            print(json.dumps(trial(False, version=version)), flush=True)
        return
    schematic = sys.argv[1:2] == ["--schematic"]
    if schematic:
        sys.argv.pop(1)
    spoken = sys.argv[1:2] == ["--spoken"]
    if sys.argv[1:2] in (["--standard"], ["--instant"]):
        spoken = sys.argv[1][2:]
    if spoken:
        sys.argv.pop(1)
        check(len(sys.argv) == 3, "use installed voice lab")
    phrases = sys.argv[1:2] == ["--phrases"]
    if phrases:
        sys.argv.pop(1)
    check(len(sys.argv) in (1, 3) and not (schematic and (spoken is True or phrases)), "unexpected arguments")
    if len(sys.argv) == 3:
        _, name, folder = sys.argv
        home = Path(folder)
        try:
            result = observe(name, home, phrases, spoken, schematic)
            with (home/"result").open("x") as file:
                json.dump(result, file)
        except Exception as error:
            if home.name == name and lab.uuid_valid(name[4:]) and name.startswith("OCU-"):
                with (home/"error").open("x") as file:
                    file.write(type(error).__name__ + (" "+str(error)[:100] if type(error) is RuntimeError else ""))
            raise
        return
    print(json.dumps(trial(phrases, schematic=schematic)))


def trial(phrases, installed=None, *, spoken=False, version=None, schematic=False):
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    check(not spoken or (installed and not phrases), "installed voice only")
    name = "OCU-"+uuid4().hex
    desk = lab.user.CreateDesktopW(name, None, None, 0, 0x00c7, None)
    check(desk, "desktop unavailable")
    try:
        with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as directory:
            home = Path(directory)/name
            home.mkdir()
            from benchmarks.edge_page_lab import wheel
            if installed:
                package, digest = installed
                python = package/"runtime/python.exe"
            else:
                package = home.parent/"package"
                digest = wheel(package, version or ("0.70.0" if schematic else "0.60.0" if phrases else "0.59.0"))
                python = sys.executable
            command = ("import sys,runpy,pathlib;sys.path.insert(0,str(pathlib.Path.cwd()));"
                       "sys.path.insert(0,sys.argv.pop(1));import skyfall;"
                       "assert pathlib.Path(skyfall.__file__).resolve().parent==pathlib.Path(sys.path[0])/'skyfall';"
                       "runpy.run_module('benchmarks.kicad_lab',run_name='__main__')")
            args = [python, "-I", "-B", "-S", "-c", command, package, name, home]
            if schematic:
                args.insert(-2, "--schematic")
            if phrases:
                args.insert(-2, "--phrases")
            if spoken:
                args.insert(-2, "--spoken" if spoken is True else "--"+spoken)
            with lab.launch(desk, name, args, Path.cwd()) as child:
                check(lab.kernel.WaitForSingleObject(child.process, 60000) == 0, "timeout")
                if (home/"error").exists():
                    raise RuntimeError((home/"error").read_text())
                result = json.loads((home/"result").read_bytes())
                result["installer_sha256" if installed else "wheel_sha256"] = digest
                return result
    finally:
        lab.user.CloseDesktop(desk)


if __name__ == "__main__":
    main()
