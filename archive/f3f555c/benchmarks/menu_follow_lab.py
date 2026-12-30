"""Exercise only the synthetic Windows menu fixture on a new non-input desktop."""
import ctypes as c
from ctypes import wintypes as w
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from uuid import uuid4

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall.audit import Run, branch
from skyfall.windows import compiled_helper, helper_process


class Bar(c.Structure):
    _fields_ = [("size", w.DWORD), ("rect", w.RECT), ("menu", w.HANDLE),
                ("window", w.HWND), ("flags", w.DWORD)]


def wait_popup(desk, pid, menu):
    u = lab.user
    until = monotonic()+1
    while monotonic() < until:
        for h, _ in lab.windows(desk, pid):
            cls = c.create_unicode_buffer(50)
            u.GetClassNameW(h, cls, 50)
            info = Bar(size=c.sizeof(Bar))
            if cls.value == "#32768" and u.GetMenuBarInfo(h, -4, 0, c.byref(info)) and info.menu == menu:
                return h
        sleep(.005)
    raise RuntimeError("popup absent")


def wait_hidden(desk, helper):
    until = monotonic()+.8
    while lab.layers(desk, helper):
        check(monotonic() < until, "layer remained")
        sleep(.005)


def wait_target(desk, pid, owner, helper, menu, index, caption, start, travel):
    u = lab.user
    try:
        popup = wait_popup(desk, pid, menu)
    except RuntimeError as exc:
        raise RuntimeError(f"{caption[:5]} fixture {exc}") from exc
    r = w.RECT()
    check(u.GetMenuItemRect(None, menu, index, c.byref(r)), "row bounds")
    a, b = w.POINT(r.left, r.top), w.POINT(r.right, r.bottom)
    u.LogicalToPhysicalPointForPerMonitorDPI.argtypes = [w.HWND, c.POINTER(w.POINT)]
    for point in (a, b):
        check(u.LogicalToPhysicalPointForPerMonitorDPI(owner, c.byref(point)), "display scaling")
    x = (a.x+b.x)//2
    check(u.WindowFromPoint(w.POINT(x, (a.y+b.y)//2)) == popup, "obscured popup")
    # Independent expected bounds of the passive point layer, clipped at the display edge.
    pad = int(max(165, min(560, 70+len(caption)*15))*1.12)
    width = b.x - a.x
    wide = width >= 4 * (b.y - a.y)
    anchor = x + min(width//5, 72) if wide else x
    extra = min(width//2, int(240*1.12)) if wide else 0
    right = u.GetSystemMetrics(0)
    expected = (max(0, anchor-pad-(extra if x*2 > right else 0)),
                min(right, anchor+pad+(extra if x*2 <= right else 0)), b.y+140)
    last = None
    while monotonic()-start < 1.5:
        for h, _ in lab.windows(desk, helper):
            rect = w.RECT()
            if not u.GetWindowRect(h, c.byref(rect)):
                continue
            last = (rect.left, rect.right, rect.bottom)
            if rect.right-rect.left == rect.bottom-rect.top == 106:
                travel.add((rect.left, rect.top))
            if all(abs(got-want) <= 2 for got, want in zip(last, expected)):
                check(len(lab.layers(desk, helper)) == 1, "passive layer")
                return round((monotonic()-start)*1000, 3)
        sleep(.005)
    raise RuntimeError(f"did not follow {last} {expected}")


def inspect(name, aware, motion=False):
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    u = lab.user
    u.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    u.WindowFromPoint.argtypes = [w.POINT]
    u.WindowFromPoint.restype = w.HWND
    u.GetMenu.restype = u.GetSubMenu.restype = w.HANDLE
    u.GetMenu.argtypes = [w.HWND]
    u.GetSubMenu.argtypes = [w.HANDLE, c.c_int]
    u.GetMenuBarInfo.argtypes = [w.HWND, w.LONG, w.LONG, c.POINTER(Bar)]
    u.GetMenuItemRect.argtypes = [w.HWND, w.HANDLE, w.UINT, c.POINTER(w.RECT)]
    u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, c.c_int]
    u.MoveWindow.argtypes = [w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.BOOL]
    run = Run()
    run.motion = "standard" if motion else "instant"
    travel = set()
    with compiled_helper(run, "ControlFixture") as app, helper_process(app, "menus-dpi" if aware else "menus") as (child, receive):
        check(receive() == "ready", "fixture")
        hwnd, = [h for h, title in lab.windows(desk, child.pid) if title == "Synthetic control lab"]
        check(u.MoveWindow(hwnd, 80, 100, 790, 430, True), "position")
        root = u.GetMenu(hwnd)
        view = u.GetSubMenu(root, 0)
        zoom = u.GetSubMenu(view, 0)
        check(root and view and zoom, "menus")

        def post(message, arg, extra=0):
            lab.isolated(desk, name)
            owner = w.DWORD()
            check(child.poll() is None and u.GetWindowThreadProcessId(hwnd, c.byref(owner))
                  and owner.value == child.pid and u.GetMenu(hwnd) == root, "fixture changed")
            check(u.PostMessageW(hwnd, message, arg, extra), "fixture message")

        from contextlib import closing
        from skyfall.config import load_config
        from skyfall.session import Session
        rows = []

        def command(line):
            child.stdin.write(line + b"\n")
            child.stdin.flush()

        with closing(Session(load_config(Path("config.yaml")), run)) as session:
            session.attach(child.pid, find=True)
            helper = session.backend.process.pid

            def ready():
                result = session.preview("Where is the Zoom In menu item under View > Zoom?", False)
                check(result["result"] == "scheduled" and result["menu_path"] == ("View", "Zoom", "Zoom In")
                      and not session.router and not session.pending, "menu hint")
                until = monotonic()+2
                while not session.backend.showing():
                    check(monotonic() < until, f"no initial drawing {aware=} {case=} {len(rows)=}")
                    sleep(.005)
                check(len(lab.layers(desk, helper)) == 1, "initial layer")

            for case in ["nested"]*5 + ["clear", "wrong"]:
                wait_hidden(desk, helper)
                ready()
                sleep(.2 if len(rows) % 2 else 0)
                try:
                    start = monotonic()
                    command(b"fixture-tools" if case == "wrong" else b"fixture-view")
                    if case == "wrong":
                        other = u.GetSubMenu(root, 1)
                        wait_popup(desk, child.pid, other)
                        sleep(.3)
                        check(not lab.layers(desk, helper), "wrong branch followed")
                        continue
                    first = wait_target(desk, child.pid, hwnd, helper, view, 0, "2 / 3   ·   Zoom\nZoom In", start, travel)
                    if case == "clear":
                        session.discard()
                        wait_hidden(desk, helper)
                        wait_popup(desk, child.pid, view)
                        continue
                    post(0x100, 0x28)
                    sleep(.04)
                    start = monotonic()
                    post(0x100, 0x27)
                    second = wait_target(desk, child.pid, hwnd, helper, zoom, 0,
                                         "3 / 3   ·   Zoom In\nShortcut   Ctrl+I", start, travel)
                finally:
                    start = monotonic()
                    post(0x1f, 0)
                    check(receive() == "ok", "popup")
                    if sys.exc_info()[0] is None:
                        wait_hidden(desk, helper)
                rows.append([first, second, round((monotonic()-start)*1000, 3)])
        child.stdin.write(b"count\n")
        child.stdin.flush()
        check(receive() == "0", "unexpected activation")
    run.finish(False)
    if motion:
        check(len(travel) >= 2, "missing visible menu glide")
    else:
        check(not travel, "unexpected animation")
    return dict(aware=aware, travel_positions=len(travel), follow_ms=rows, cleared=True, wrong_declined=True, activations=0)


def accessible(name, motion=False):
    from contextlib import closing
    from skyfall.config import load_config
    from skyfall.session import Session
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    u = lab.user
    u.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    u.MoveWindow.argtypes = [w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.BOOL]
    u.GetMenu.argtypes = [w.HWND]
    run = Run()
    run.motion = "standard" if motion else "instant"
    with compiled_helper(run, "ControlFixture") as app, helper_process(app, "accessible") as (child, receive):
        check(receive() == "ready", "fixture")
        hwnd, = [h for h, title in lab.windows(desk, child.pid) if title == "Synthetic control lab"]
        check(not u.GetMenu(hwnd) and u.MoveWindow(hwnd, 120, 110, 890, 475, True), "custom menu fixture")
        def send(command, expected="ok"):
            child.stdin.write(command.encode()+b"\n")
            child.stdin.flush()
            check(receive() == expected, "fixture reply")
        with closing(Session(load_config(Path("config.yaml")), run)) as session:
            session.attach(child.pid, find=True)
            helper = session.backend.process.pid
            def preview(depth):
                response = session.preview("Where is the Minimap menu item under View > Appearance?", False)
                check(response["result"] == "scheduled" and response["menu_path"] ==
                      ("View", "Appearance", "Minimap")[:depth], "branch lookup " + str(response)[:65])
                check(not session.pending and not session.router, "unexpected work")
            child.stdin.write(b"item-handles\n")
            child.stdin.flush()
            items = list(map(int, receive().split()))
            travel = set()
            def changed(depth):
                start = monotonic()
                rect = w.RECT()
                owner = w.DWORD()
                handle = items[depth-1]
                check(u.GetWindowThreadProcessId(handle, c.byref(owner)) and owner.value == child.pid
                      and u.GetWindowRect(handle, c.byref(rect)), "item bounds")
                y = (rect.top + rect.bottom) // 2
                while monotonic()-start < 1.5:
                    layer = lab.layers(desk, helper)
                    if motion and layer:
                        for h, _ in lab.windows(desk, helper):
                            bounds = w.RECT()
                            if u.GetWindowRect(h, c.byref(bounds)) and bounds.right-bounds.left == 106:
                                travel.add((bounds.left, bounds.top))
                    if len(layer) == 1 and abs(layer[0]-y) <= 2:
                        return layer, round((monotonic()-start)*1000, 3)
                    sleep(.005)
                raise RuntimeError("unexpected pointer position " + str((depth, layer, y)))
            preview(1)
            first, _ = changed(1)
            send("show-appearance")
            second, middle = changed(2)
            send("show-minimap")
            third, leaf = changed(3)
            send("hide-appearance")
            wait_hidden(desk, helper)
            send("show-appearance")
            preview(3)
            changed(3)
            with helper_process(app, "accessible") as (other, ready):
                check(ready() == "ready", "second menu fixture")
                foreign, = [h for h, title in lab.windows(desk, other.pid) if title == "Synthetic control lab"]
                check(u.MoveWindow(foreign, 120, 110, 890, 475, True), "cover window")
                other.stdin.write(b"show-appearance\nshow-minimap\n")
                other.stdin.flush()
                check(ready() == ready() == "ok", "cover menu")
                wait_hidden(desk, helper)
                other.stdin.write(b"count\n")
                other.stdin.flush()
                check(ready() == "0", "other window activation")
            preview(3)
            changed(3)
            send("duplicate-minimap")
            wait_hidden(desk, helper)
            result = session.preview("Where is the Minimap menu item under View > Appearance?", False)
            check(result["result"] == "ambiguous", "duplicate accepted")
            send("hide-view")
            result = session.preview("Where is the Minimap menu item under View > Appearance?", False)
            check(result["result"] == "missing" and not lab.layers(desk, helper), "wrong branch")
            send("count", "0")
            send("opened", "0")
    run.finish(False)
    if motion:
        check(len(travel) >= 2, "no visible handoffs")
    return dict(travel_positions=len(travel), middle_ms=middle, leaf_ms=leaf, positions=[first, second, third], activations=0,
                covered_hidden=True, duplicate_declined=True, wrong_branch_declined=True)


def stalled(name, *, installed=None, fixture=None):
    from contextlib import closing, nullcontext
    from threading import Event, Timer
    from skyfall.config import load_config
    from skyfall.ollama import ProbeError
    from skyfall.session import Session
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    if installed is None:
        run = Run()
        image = compiled_helper(run, "ControlFixture")
        config = Path("config.yaml")
    else:
        from skyfall.windows import bundled_helpers
        check(bundled_helpers() and fixture.name == "ControlFixture.exe", "installed lab")
        run = Run(installed.parent/"data/artifacts")
        image = nullcontext(fixture)
        config = installed.parent/"data/config.local.yaml"
    run.motion = "instant"
    rows = []
    query = "Where is the Minimap menu item under View > Appearance?"
    with image as app, helper_process(app, "accessible") as (child, receive):
        check(receive() == "ready", "fixture")
        hwnd, = [h for h, title in lab.windows(desk, child.pid) if title == "Synthetic control lab"]
        lab.user.MoveWindow.argtypes = [w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.BOOL]
        check(lab.user.MoveWindow(hwnd, 120, 110, 890, 475, True), "fixture bounds")

        def send(command, expected):
            child.stdin.write(command.encode()+b"\n")
            child.stdin.flush()
            check(receive() == expected, "fixture reply")

        with closing(Session(load_config(config), run)) as session:
            for polling, delay in ((False, 51), (True, 51), (True, 87), (False, 87),
                                   (False, 124), (True, 124)):
                lab.isolated(desk, name)
                session.attach(child.pid, handle=hwnd, find=True)
                finder = session.backend
                if installed is not None:
                    check(Path(finder.process.args[0]) == installed/"runtime/bridges/ControlBridge.exe",
                          "unexpected helper")
                helper = finder.process.pid
                check(finder.interruptible, "missing cancellation support")
                finder.interruptible = polling
                check(session.preview(query, False)["result"] == "scheduled", "initial hint")
                deadline = monotonic()+2
                while not lab.layers(desk, helper) or not finder.showing():
                    check(monotonic() < deadline, "layer missing")
                    sleep(.005)
                send("stall-menu", "blocked")
                sleep(.12)  # allow the watchdog to enter UIA
                before = monotonic()
                check(lab.layers(desk, helper), "layer expired")
                session.discard()
                wait_hidden(desk, helper)
                hide = (monotonic()-before)*1000
                check(hide < 250, "slow dismissal")
                stop, stamps = Event(), []
                def cancel():
                    stamps.append(monotonic())
                    stop.set()
                timer = Timer(delay / 1000, cancel)
                timer.start()
                try:
                    session.preview(query, False, cancelled=stop)
                    raise RuntimeError("late lookup accepted")
                except ProbeError as error:
                    stopped = monotonic()
                    check(str(error) == "control_cancelled" and stamps,
                          f"unexpected refusal {error} polling={polling} delay={delay}")
                finally:
                    timer.cancel()
                    timer.join()
                elapsed = (stopped-stamps[0])*1000
                check(finder.closed == polling and not session.pending and not session.guiding, "helper state")
                if polling:
                    check(session.backend is None and finder.process.poll() is not None, "reader still running")
                check(receive() == "resumed" and not lab.layers(desk, helper), "stale hint")
                send("count", "0")
                send("opened", "0")
                check(elapsed < 250 if polling else elapsed > 400, "unexpected stop latency")
                rows.append(dict(polling=polling, delay_ms=delay, hide_ms=round(hide, 3),
                                 cancel_ms=round(elapsed, 3)))
            session.attach(child.pid, handle=hwnd, find=True)
            check(session.preview(query, False)["result"] == "scheduled", "reconnect")
            session.discard()
    run.finish(False)
    return rows


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    if len(sys.argv) == 3 or len(sys.argv) == 4 and sys.argv[3] in ("--accessible", "--stall", "--motion", "--accessible-motion"):
        _, name, folder = sys.argv[:3]
        lab.isolated(lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId()), name)
        out = Path(folder)
        check(out.resolve() == out and out.parent == Path("artifacts/runs").resolve() and out.name.startswith("menu-"),
              "lab folder")
        try:
            if len(sys.argv) == 4 and sys.argv[3] != "--motion":
                result = stalled(name) if sys.argv[3] == "--stall" else accessible(name, sys.argv[3] == "--accessible-motion")
            else:
                result = [inspect(name, aware, len(sys.argv) == 4) for aware in (False, True)]
        except Exception as exc:
            result = dict(error=type(exc).__name__, reason=str(exc)[:90] if type(exc) is RuntimeError else "")
        with (out/"report.json").open("x") as stream:
            json.dump(result, stream)
        return
    name = "OCU-"+uuid4().hex
    desk = lab.user.CreateDesktopW(name, None, None, 0, 0x00c7, None)
    check(desk, "private desktop")
    try:
        with TemporaryDirectory(prefix="menu-", dir=Path("artifacts/runs").resolve()) as tmp:
            args = [sys.executable, "-B", "-m", "benchmarks.menu_follow_lab", name, tmp]
            if sys.argv[1:] == ["--wheel"]:
                from benchmarks.edge_page_lab import wheel
                package = Path(tmp)/"package"
                digest = wheel(package, "0.64.0")
                script = ("import sys,runpy,pathlib;sys.path.insert(0,sys.argv.pop(1));import skyfall;"
                          "assert pathlib.Path(skyfall.__file__).resolve().parent==pathlib.Path(sys.path[0])/'skyfall';"
                          "runpy.run_module('benchmarks.menu_follow_lab',run_name='__main__')")
                args = [sys.executable, "-B", "-c", script, package, name, tmp]
            else:
                check(len(sys.argv) == 1 or sys.argv[1:] in (["--accessible"], ["--stall"], ["--motion"], ["--accessible-motion"]), "arguments")
                args.extend(sys.argv[1:])
                digest = None
            with lab.launch(desk, name, args, Path.cwd()) as child:
                check(lab.kernel.WaitForSingleObject(child.process, 60000) == 0, "timeout")
                result = json.loads((Path(tmp)/"report.json").read_bytes())
                check("error" not in result, str(result))
                print(json.dumps(dict(wheel_sha256=digest, sessions=result)))
    finally:
        lab.user.CloseDesktop(desk)


if __name__ == "__main__":
    main()
