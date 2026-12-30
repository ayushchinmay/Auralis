"""Create a reviewed page and independently check Edge on a private Windows desktop."""
from contextlib import closing, contextmanager
import ctypes as c
from ctypes import byref, wintypes as w
import json
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from benchmarks.page_lab import CASES, Readback
from benchmarks.photo_panel_lab import wait
from skyfall import local, pages
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.router import elapsed
from skyfall.session import Session


def wheel(folder, version):
    filename = f"open_computer_use-{version}-py3-none-any.whl"
    raw = (Path("artifacts/distributions")/filename).read_bytes()
    digest = sha256(raw).hexdigest()
    check(digest+"  "+filename in Path(f"docs/SHA256SUMS-{version}.txt").read_text().splitlines(), "wheel hash")
    with ZipFile(BytesIO(raw)) as package:
        for member in package.namelist():
            if member.startswith("skyfall/"):
                path = Path(member)
                check(path.parent == Path("skyfall") and path.suffix in (".py", ".cs", ".json"), "wheel layout")
                package.extract(member, folder)
    return digest


@contextmanager
def timings(times):
    """Time the real operations. Retain neither prompts nor generated text."""
    server = local.private_server
    compose = pages.compose

    @contextmanager
    def measured_server(*args, **kwargs):
        start = time.perf_counter_ns()
        with server(*args, **kwargs) as client:
            times["server_ms"].append(elapsed(start))
            yield client

    def measured_compose(*args):
        start = time.perf_counter_ns()
        result = compose(*args)
        times["compose_ms"].append(elapsed(start))
        return result

    with patch.object(local, "private_server", measured_server), patch.object(pages, "compose", measured_compose):
        yield


def contain():
    """Keep browser handoffs inside the observer's lifetime, even on exceptions."""
    class Limits(c.Structure):
        _fields_ = [("times", c.c_uint64 * 2), ("flags", w.DWORD), ("reserved", c.c_byte * 124)]

    k = lab.kernel
    k.CreateJobObjectW.restype = w.HANDLE
    job = w.HANDLE(k.CreateJobObjectW(None, None))
    limits = Limits(flags=0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    check(job and c.sizeof(limits) == 144 and k.SetInformationJobObject(job, 9, byref(limits), 144)
          and k.AssignProcessToJobObject(job, w.HANDLE(-1)), "observer containment")
    return job


def owned(desk, job, exe):
    k = lab.kernel
    k.OpenProcess.restype = w.HANDLE
    result = []

    @lab.visit
    def visit(hwnd, _):
        pid = w.DWORD()
        if lab.user.IsWindowVisible(hwnd) and lab.user.GetWindowThreadProcessId(hwnd, byref(pid)):
            handle = w.HANDLE(k.OpenProcess(0x1000, False, pid))
            if handle:
                try:
                    member = w.BOOL()
                    path, size = c.create_unicode_buffer(1024), w.DWORD(1024)
                    if (k.IsProcessInJob(handle, job, byref(member)) and member.value
                            and k.QueryFullProcessImageNameW(handle, 0, path, byref(size)) and Path(path.value) == exe):
                        title = c.create_unicode_buffer(256)
                        lab.user.GetWindowTextW(hwnd, title, len(title))
                        result.append((hwnd, pid.value, title.value))
                finally:
                    k.CloseHandle(handle)
        return True

    lab.user.EnumDesktopWindows(desk, visit, 0)
    return result


def compile_reader(home):
    fw = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319"
    refs = [fw/"WPF"/(n+".dll") for n in ("UIAutomationClient", "UIAutomationTypes", "WindowsBase")]
    exe = home/"Readback.exe"
    subprocess.run([fw/"csc.exe", "/nologo", "/target:exe", "/out:"+str(exe),
                    *("/r:"+str(path) for path in refs), Path(__file__).resolve().with_name("EdgeReadback.cs")],
                   check=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    return exe


def readback(reader, hwnd, pid, uri, lines):
    data = ("\n".join([uri, *lines])+"\n").encode()
    return subprocess.run([reader, str(hwnd), str(pid)], input=data, capture_output=True,
                          timeout=6, creationflags=subprocess.CREATE_NO_WINDOW)


def exercise(panel, home, name, desk, job, reader, index, ai):
    task, filename, heading, count = CASES[index]
    folder = home/str(index)/"Desktop"/"osd-compare"
    folder.mkdir(parents=True)
    target = folder/filename
    browser = pages.browser()
    check(browser and Path(browser[0]).name == "msedge.exe" and browser[1:] == ("--inprivate", "--new-window"),
          "Edge unavailable")
    private = (*browser, "--user-data-dir="+str(home/str(index)/"profile"), "--no-first-run",
               "--no-default-browser-check", "--disable-extensions", "--disable-sync",
               "--disable-background-networking", "--disable-background-mode", "--disable-component-update",
               "--disable-gpu", "--disable-default-apps", "--no-pings", "--host-resolver-rules=MAP * ~NOTFOUND",
               "--proxy-server=127.0.0.1:1", "--force-renderer-accessibility", "--window-size=1250,960")
    panel.document_button.invoke()
    dialog = panel.documents
    dialog.win.update()
    dialog.page_box.invoke()
    with patch("tkinter.filedialog.askdirectory", return_value=str(folder)):
        dialog.pick.invoke()
    check(not dialog.browser.get() and not dialog.accept.get(), "default permission")
    dialog.reader.invoke()
    start = time.perf_counter_ns()
    if ai:
        dialog.task.set(task)
        dialog.generate.invoke()
        until = time.monotonic()+100
        while dialog.busy:
            check(time.monotonic() < until, "draft timeout")
            dialog.win.update()
            time.sleep(.005)
    else:
        dialog.name.set("fish")
        dialog.body.insert("1.0", "Fish facts\nTest & review\n<literal>\nA < B")
    wait(dialog)
    draft_ms = elapsed(start)
    lines = dialog.text().splitlines()
    check(dialog.target() == filename and len(lines) == count+1 and lines[0] == heading, "outline")
    with patch("skyfall.pages.browser", return_value=private):
        dialog.inspect.invoke()
        wait(dialog)
        check(dialog.review and dialog.review.browser == private and not dialog.accept.get()
              and not list(folder.iterdir()), "review")
        dialog.accept_box.invoke()
        frame = int(dialog.win.wm_frame(), 0)
        lab.isolated(desk, name)
        with patch("skyfall.document_dialog.input_boundary", return_value=(10, frame)), patch(
                "skyfall.interruption.input_reader", return_value=lambda: (10, frame)):
            dialog.save.invoke()
            wait(dialog)
    panel_ms = elapsed(start)
    child = dialog.store.process
    check(child is not None, "browser launch failed")
    try:
        check(dialog.store.verified and dialog.saved == dialog.text()
              and child.args == [*private, target.as_uri()], "handoff")
        source = target.read_bytes()
        Readback.verify(source.decode(), lines)
        check(source == pages.render(dialog.saved), "saved content")
        deadline = time.monotonic()+15
        polls = []
        reason = "no matching window"
        while time.monotonic() < deadline:
            lab.isolated(desk, name)
            polls.append(elapsed(start))
            current = owned(desk, job, Path(browser[0]))
            matches = [(h, pid) for h, pid, title in current if heading in title]
            if not matches:
                reason = "window count "+str(len(current))
            if len(matches) == 1:
                result = readback(reader, *matches[0], target.as_uri(), lines)
                if result.returncode == 0:
                    break
                reason = "verification code "+str(result.returncode)
            time.sleep(.25)
        else:
            raise RuntimeError("readback "+reason)
        read_ms = elapsed(start)
        check(target.read_bytes() == source, "changed file")
        check(readback(reader, *matches[0], target.as_uri()+"x", lines).returncode == 4,
              "wrong URI accepted")
        check(readback(reader, *matches[0], target.as_uri(), [*lines[:-1], "wrong"]).returncode == 7,
              "wrong text accepted")
        dialog.close()
        return dict(draft_ms=draft_ms, panel_ms=panel_ms, read_ms=read_ms, polls=polls, items=count,
                    exact=True, visible=True, uri=True, rejected_mismatches=2)
    finally:
        lab.isolated(desk, name)
        for hwnd, _, _ in owned(desk, job, Path(browser[0])):
            lab.user.PostMessageW(hwnd, 0x10, 0, 0)
        child.wait(timeout=15)
        limit = time.monotonic()+10
        while owned(desk, job, Path(browser[0])):
            check(time.monotonic() < limit, "test window did not close")
            time.sleep(.05)


def observe(name, home, ai):
    import tkinter as tk
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.is_absolute() and home.name == name and home.resolve() == home and not any(home.iterdir()), "lab home")
    job = contain()
    reader = compile_reader(home)
    run = Run()
    config = load_config(Path("config.yaml"))
    config["ollama"]["panel_inventory"] = False
    check(not config["ollama"]["auto_pull"], "no model downloads")
    times = dict(server_ms=[], compose_ms=[])
    with closing(Session(config, run)) as session, timings(times):
        panel = Panel(tk.Tk(), session)
        panel.root.update()
        try:
            rows = [exercise(panel, home, name, desk, job, reader, i, ai) for i in range(len(CASES) if ai else 1)]
            check(not any(token in str(run.events) for token in ("Fish facts", "fish.html", str(home))), "private log")
        finally:
            with patch("tkinter.messagebox.askyesno", return_value=True):
                panel.close()
    run.finish(False)
    return dict(ai=ai, rows=rows, probes=[e for e in run.events if e["event"] == "probe"], **times)


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    ai = sys.argv[-1] == "--ai"
    if ai:
        sys.argv.pop()
    if len(sys.argv) == 3:
        name, home = sys.argv[1], Path(sys.argv[2])
        check(Path(pages.__file__).resolve().parent == home.parent/"package"/"skyfall", "wrong package")
        try:
            data = observe(name, home, ai)
            with (home/"results.json").open("x") as out:
                json.dump(data, out, allow_nan=False)
        except Exception as exc:
            if home.name == name and lab.uuid_valid(name[4:]) and (home/"Readback.exe").exists():
                with (home/"error").open("x") as out:
                    out.write(type(exc).__name__ + (" "+str(exc)[:360] if type(exc) is RuntimeError else ""))
            raise
        return
    check(len(sys.argv) == 1, "unexpected arguments")
    name = "OCU-"+uuid4().hex
    Path("artifacts/runs").mkdir(parents=True, exist_ok=True)
    desk = lab.user.CreateDesktopW(name, None, None, 0, 0x00c7, None)
    check(desk, "desktop unavailable")
    try:
        with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as directory:
            home = Path(directory)/name
            home.mkdir()
            version = "0.56.0"
            package = home.parent/"package"
            digest = wheel(package, version)
            command = ("import runpy,sys;sys.path.insert(0,sys.argv.pop(1));"
                       "runpy.run_module('benchmarks.edge_page_lab',run_name='__main__')")
            args = [sys.executable, "-B", "-c", command, package, name, home]
            if ai:
                args.append("--ai")
            with lab.launch(desk, name, args, Path.cwd()) as observer:
                check(lab.kernel.WaitForSingleObject(observer.process, 300000) == 0, "observer timeout")
                status = w.DWORD()
                check(lab.kernel.GetExitCodeProcess(observer.process, byref(status)), "observer result")
                time.sleep(.6)
                if status.value:
                    raise RuntimeError((home/"error").read_text() if (home/"error").exists() else "observer failed")
                result = json.loads((home/"results.json").read_bytes())
                print(json.dumps(dict(version=version, wheel_sha256=digest, **result), allow_nan=False))
    finally:
        lab.user.CloseDesktop(desk)


if __name__ == "__main__":
    main()
