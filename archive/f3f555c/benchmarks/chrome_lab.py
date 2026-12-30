"""Windows Chrome UIA lab. A fresh non-input desktop and a temporary, blank browser profile."""
from contextlib import closing, contextmanager
import ctypes as c
from ctypes import wintypes as w
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from benchmarks.linux_lab import check
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.session import Session


PAGE = """<!doctype html><html lang=en><meta charset=utf-8>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>OCU test ready</title>
<style>body{font:18px sans-serif;margin:50px}button,input{font:inherit;padding:12px;margin:10px}
section,div{margin:12px;padding:18px;border:1px solid #888}</style>
<h1>Local project</h1>
<div role=toolbar aria-label="Formatting"><button>Align</button><input type=checkbox aria-label="Align">
<button>Preview mix</button></div>
<section role=group aria-label="Vocals"><button>Solo</button><button>Normalize</button></section>
<section role=group aria-label="Drums"><button>Solo</button><button>Reverse</button>
<input type=password aria-label="Normalize"></section>
<div role=group aria-label="Meter" id=meter><button>Monitor</button>
<input aria-label="Reverse"></div>
<script>
let touched=false, phase=0;
for (const e of ['click','input','keydown']) addEventListener(e,()=>{
    touched=true; document.title='Unexpected action';
},true);
setInterval(()=>{
    if(touched) return;
    phase++;
    document.querySelector('#meter').setAttribute('aria-label',phase%2?'Level':'Meter');
    document.title='OCU test ready '+phase+' '+Date.now();
},2500);
</script>
</html>"""


class Startup(c.Structure):
    _fields_ = [("cb", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR),
                ("fields", w.DWORD*8), ("show", w.WORD), ("bytes", w.WORD), ("data", c.c_void_p),
                ("streams", w.HANDLE*3)]


class Child(c.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


def api():
    global user, kernel, visit
    user = c.WinDLL("user32", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)
    visit = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    user.CreateDesktopW.restype = user.GetThreadDesktop.restype = w.HANDLE
    user.CreateDesktopW.argtypes = [w.LPCWSTR, w.LPCWSTR, c.c_void_p, w.DWORD, w.DWORD, c.c_void_p]
    user.CloseDesktop.argtypes = [w.HANDLE]
    user.GetUserObjectInformationW.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.POINTER(w.DWORD)]
    user.EnumDesktopWindows.argtypes = [w.HANDLE, visit, w.LPARAM]
    user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, c.c_int]
    user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    user.IsWindowVisible.argtypes = [w.HWND]
    user.GetWindowRect.argtypes = [w.HWND, c.POINTER(w.RECT)]
    user.GetWindowLongW.argtypes = [w.HWND, c.c_int]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    kernel.GetExitCodeProcess.argtypes = [w.HANDLE, c.POINTER(w.DWORD)]
    kernel.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, c.c_void_p, c.c_void_p, w.BOOL, w.DWORD,
                                     c.c_void_p, w.LPCWSTR, c.POINTER(Startup), c.POINTER(Child)]


def isolated(desk, name):
    size, flag, actual = w.DWORD(), w.BOOL(), c.create_unicode_buffer(128)
    check(user.GetUserObjectInformationW(desk, 2, actual, c.sizeof(actual), c.byref(size))
          and actual.value == name and name.startswith("OCU-") and uuid_valid(name[4:])
          and user.GetUserObjectInformationW(desk, 6, c.byref(flag), 4, c.byref(size))
          and size.value == 4 and flag.value == 0, "inactive desktop required")


def uuid_valid(value):
    return len(value) == 32 and all(i in "0123456789abcdef" for i in value)


def windows(desk, pid):
    found = []
    @visit
    def collect(hwnd, _):
        owner = w.DWORD()
        if user.GetWindowThreadProcessId(hwnd, c.byref(owner)) and owner.value == pid and user.IsWindowVisible(hwnd):
            text = c.create_unicode_buffer(160)
            user.GetWindowTextW(hwnd, text, len(text))
            found.append((hwnd, text.value))
        return True
    user.EnumDesktopWindows(desk, collect, 0)
    return found


@contextmanager
def launch(desk, name, args, cwd):
    isolated(desk, name)
    info = Startup(cb=c.sizeof(Startup), desktop=name)
    child = Child()
    line = c.create_unicode_buffer(subprocess.list2cmdline(args))
    if not kernel.CreateProcessW(str(args[0]), line, None, None, False, subprocess.CREATE_NO_WINDOW,
                                 None, str(cwd), c.byref(info), c.byref(child)):
        raise c.WinError(c.get_last_error())
    kernel.CloseHandle(child.thread)
    try:
        yield child
    finally:
        kernel.CloseHandle(child.process)


def layers(desk, pid):
    positions = []
    for hwnd, _ in windows(desk, pid):
        required = 0x80000 | 0x08000000 | 0x20
        if user.GetWindowLongW(hwnd, -20) & required == required:
            rect = w.RECT()
            if user.GetWindowRect(hwnd, c.byref(rect)):
                positions.append((rect.top + rect.bottom) // 2)
    return positions


def observe(name, home, mode=None):
    desk = user.GetThreadDesktop(kernel.GetCurrentThreadId())
    isolated(desk, name)
    check(home.is_absolute() and home.name == name and home.resolve() == home and not any(home.iterdir()), "lab home")
    exe = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    page = home / "project.html"
    if mode == "--watch":
        from benchmarks import chrome_watch as scenario
    elif mode == "--links":
        from benchmarks import chrome_links as scenario
    elif mode == "--button-stop":
        from benchmarks import button_stop_lab as scenario
    elif mode in ("--moving-stop", "--instant-stop"):
        from benchmarks import chrome_stop as scenario
    with page.open("x", encoding="utf8") as f:
        f.write(scenario.PAGE if mode else PAGE)
    args = [exe, "--user-data-dir="+str(home/"profile"), "--no-first-run", "--no-default-browser-check",
            "--disable-extensions", "--disable-sync", "--disable-background-networking", "--disable-background-mode",
            "--disable-component-update", "--disable-gpu", "--disable-default-apps", "--no-pings",
            "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=127.0.0.1:1",
            "--force-renderer-accessibility", "--window-position=10,10", "--window-size=940,720", "--app="+page.as_uri()]
    with launch(desk, name, args, home) as browser:
        try:
            start = time.monotonic()
            while time.monotonic()-start < 15:
                check(kernel.WaitForSingleObject(browser.process, 0) == 258, "browser exited")
                matches = [h for h, t in windows(desk, browser.pid) if t.startswith("OCU test ready")]
                if len(matches) == 1:
                    break
                time.sleep(.05)
            else:
                raise RuntimeError("no isolated browser window")
            hwnd, = matches
            run = Run()
            run.motion = "standard" if mode in ("--moving-stop", "--button-stop") else "instant"
            with closing(Session(load_config(Path("config.yaml")), run)) as session:
                session.attach(browser.pid, find=True, handle=hwnd)
                rows = []
                clears = []
                helper = session.backend.process.pid

                def phase():
                    isolated(desk, name)
                    titles = [t for h, t in windows(desk, browser.pid) if h == hwnd and t.startswith("OCU test ready")]
                    check(len(titles) == 1, "unexpected page input")
                    number = titles[0].removeprefix("OCU test ready").strip().split()
                    return (int(number[0]), int(number[1])) if number and number[0].isdigit() else (0, 0)

                def find(text, expected):
                    isolated(desk, name)
                    session.discard()
                    limit = time.monotonic()+.8
                    while layers(desk, helper):
                        check(time.monotonic() < limit, "previous hint still visible")
                        time.sleep(.01)
                    start = time.monotonic()
                    result = session.preview(text, False)
                    lookup = round(1000*(time.monotonic()-start), 3)
                    check(result["result"] == expected, "case %d returned %s" % (len(rows), result["result"]))
                    if expected == "scheduled":
                        for _ in range(100):
                            if session.backend.showing():
                                break
                            time.sleep(.015)
                        else:
                            raise RuntimeError("hint never finished drawing")
                    positions = layers(desk, helper)
                    check(len(positions) == int(expected == "scheduled"), "wrong layer count")
                    check(not session.pending and not session.router and not session.fallback_request, "unexpected plan")
                    rows.append([expected, lookup, round(1000*(time.monotonic()-start), 3)])
                    return positions[0] if positions else None

                if mode:
                    options = {"motion": run.motion} if mode.endswith("-stop") else {}
                    report = scenario.exercise(session, phase, lambda: layers(desk, helper), **options)
                    phase()
                    with (home/"results.json").open("x") as output:
                        json.dump(report, output)
                    run.finish(False)
                    return
                find("Solo button", "ambiguous")
                find("Align checkbox in the Formatting toolbar", "missing")
                find("Align in the Formatting toolbar", "ambiguous")
                find("Align button in the Formatting toolbar", "scheduled")
                find("Normalize in Drums group", "missing")
                find("Reverse in the Vocals group", "missing")
                def clear_after(text, delay):
                    y = find(text, "scheduled")
                    time.sleep(delay / 1000)
                    check(layers(desk, helper) == [y], "hint disappeared before clear")
                    start = time.monotonic()
                    session.discard()
                    while layers(desk, helper):
                        check(time.monotonic()-start < .8, "clear timeout")
                        time.sleep(.001)
                    clears.append(round(1000*(time.monotonic()-start), 3))
                    check(not session.backend.showing(), "stale helper state")
                    return y

                for a, b in ((0, 43), (12, 69), (38, 57), (25, 81), (6, 49)):
                    top = clear_after("Where is Solo in the Vocals group?", a)
                    bottom = clear_after("Solo in the Drums group", b)
                    check(bottom - top > 55, "overlays did not follow distinct rows")
                old = phase()
                limit = time.monotonic()+5
                while phase() == old:
                    check(time.monotonic() < limit, "fixture timer")
                    time.sleep(.01)
                current = phase()
                group = "Level" if current[0] % 2 else "Meter"
                find("Monitor in the " + group + " group", "scheduled")
                start = time.monotonic()
                gone = None
                # Chrome can publish the native title after UIA sees the change.
                # Compare against the page's mutation time, never the title delivery time.
                while True:
                    check(time.monotonic()-start < 3.4, "fixture timer")
                    changed = phase()
                    if not layers(desk, helper):
                        if gone is None:
                            gone = time.time_ns()/1e6
                    else:
                        check(gone is None, "hint reappeared")
                    if gone is not None and changed != current:
                        break
                    time.sleep(.002)
                dismiss = round(gone-changed[1], 3)
                check(changed[0] == current[0]+1 and -2 <= dismiss < 650, "rename timing %s" % dismiss)
                find("Monitor in the " + group + " group", "missing")
                from benchmarks.chrome_tours import exercise

                def verify():
                    isolated(desk, name)
                    return phase()

                tours = exercise(session, lambda: layers(desk, helper), verify)
                phase()
                with (home/"results.json").open("x") as output:
                    json.dump(dict(rows=rows, dismiss_ms=dismiss, clear_ms=clears, tours=tours), output)
            run.finish(False)
        finally:
            isolated(desk, name)
            if kernel.WaitForSingleObject(browser.process, 0) == 258:
                for h, _ in windows(desk, browser.pid):
                    user.PostMessageW(h, 0x10, 0, 0)
                check(kernel.WaitForSingleObject(browser.process, 15000) == 0, "test browser still running")


def main():
    if sys.platform != "win32" or not branch().startswith("lab/"):
        raise SystemExit("Windows lab only")
    api()
    modes = ("--links", "--watch", "--moving-stop", "--instant-stop", "--button-stop")
    mode = sys.argv.pop() if sys.argv[-1] in modes else None
    if len(sys.argv) == 3:
        home = Path(sys.argv[2])
        try:
            observe(sys.argv[1], home, mode)
        except Exception as exc:
            if home.name == sys.argv[1] and uuid_valid(home.name[4:]) and (home/"project.html").exists():
                with (home/"error").open("x") as out:
                    out.write(type(exc).__name__ + (" " + str(exc)[:120] if type(exc) is RuntimeError else ""))
            raise
        return
    name = "OCU-" + uuid4().hex
    Path("artifacts/runs").mkdir(parents=True, exist_ok=True)
    desk = user.CreateDesktopW(name, None, None, 0, 0x00c7, None)
    check(desk, "desktop unavailable")
    try:
        with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as directory:
            home = Path(directory)/name
            home.mkdir()
            args = [sys.executable, "-B", "-m", "benchmarks.chrome_lab", name, home]
            if mode:
                args.append(mode)
            with launch(desk, name, args, Path.cwd()) as reader:
                check(kernel.WaitForSingleObject(reader.process, 70000) == 0, "observer timeout")
                status = w.DWORD()
                check(kernel.GetExitCodeProcess(reader.process, c.byref(status)), "observer result")
                if status.value:
                    raise RuntimeError((home/"error").read_text() if (home/"error").exists() else "observer failed")
                data = json.loads((home/"results.json").read_bytes())
                print(json.dumps(data))
                if mode:
                    return
                times = data["rows"][-12:-2]
                print("Median lookup and hint ms", median(r[1] for r in times), median(r[2] for r in times))
    finally:
        user.CloseDesktop(desk)


if __name__ == "__main__":
    main()
