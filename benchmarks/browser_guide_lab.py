"""Browser defaults must never point at same-name controls inside a page."""
from contextlib import closing, contextmanager
import ctypes as c
import json
import os
import subprocess
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.session import Session


PAGE = """<!doctype html><meta charset=utf-8>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>OCU test ready</title>
<div style="margin:250px 30px" role="toolbar" aria-label="Chrome">
<button>Downloads</button><button>History</button>
<button>Back</button><button>Forward</button><button>Reload</button><button>Refresh</button>
<button>Customize and control Google Chrome</button><button>Settings and more</button>
<input type=password aria-label="Downloads"><input aria-label="Address bar">
<input type=password aria-label="Address and search bar"></div>
<script>for(const e of ['click','keydown','input']) addEventListener(e,()=>document.title='Unexpected action',true)
history.pushState({}, '', '#second'); history.pushState({}, '', '#third'); history.back()</script>
"""
APPS = {"Chrome": Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        "Edge": Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")}


def inspect_toolbar(pid, hwnd):
    script = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient
$root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]WINDOW)
$q=New-Object System.Collections.Queue
$q.Enqueue($root)
$n=0
while($q.Count -and $n -lt 300){
    $p=$q.Dequeue()
    $nodes=$p.FindAll([System.Windows.Automation.TreeScope]::Children,
                      [System.Windows.Automation.Automation]::ControlViewCondition)
    foreach($node in $nodes) {
        $n++
        $m=$node.Current
        if($m.ProcessId -ne PROCESS_ID -or $m.IsPassword -or $m.IsOffscreen){continue}
        $type=$m.ControlType.ProgrammaticName.Split('.')[-1]
        if($type -eq 'Edit' -and $p.Current.ClassName -eq 'LocationBarView' -and
           $m.ClassName -eq 'OmniboxViewViews' -and $m.IsEnabled){
            $r=$m.BoundingRectangle
            $outer=$p.Current.BoundingRectangle
            "5 $([int]($r.Left+$r.Width/2)) $([int]($r.Top+$r.Height/2)) $([int]$outer.Right) $([int]$outer.Bottom)"
        }
        if($type -eq 'Button' -and $m.IsEnabled -and $p.Current.ClassName -in 'ToolbarView','EdgeToolbarView' -and
           $m.ClassName -in 'BackForwardButton','ReloadButton') {
            $code=@{Back=2;Forward=3;Reload=4;Refresh=4}[$m.Name]
            if ($code) {
                $r=$m.BoundingRectangle
                "$code $([int]($r.Left+$r.Width/2)) $([int]($r.Top+$r.Height/2)) $([int]$r.Right) $([int]$r.Bottom)"
            }
        }
        if($type -in 'Pane','Group','ToolBar','Custom','Window','Document'){$q.Enqueue($node)}
        if($type -eq 'Button' -and $m.ClassName -eq 'BrowserAppMenuButton' -and
            $p.Current.ClassName -in 'ToolbarView','EdgeToolbarView') {
            $r=$m.BoundingRectangle
            "1 $([int]($r.Left+$r.Width/2)) $([int]($r.Top+$r.Height/2))"
        } elseif($type -eq 'Button' -and $m.Name -eq 'Downloads') {
            $r=$m.BoundingRectangle
            "0 $([int]($r.Left+$r.Width/2)) $([int]($r.Top+$r.Height/2))"
        }
    }
}
"""
    exe = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command",
                             script.replace("WINDOW", str(hwnd)).replace("PROCESS_ID", str(pid))],
                            capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
    check(not result.returncode, "toolbar inspection failed")
    return [list(map(int, line.split())) for line in result.stdout.decode("ascii").splitlines()]


def bounds(desk, pid):
    result = []
    for hwnd, _ in lab.windows(desk, pid):
        required = 0x80000 | 0x08000000 | 0x20
        if lab.user.GetWindowLongW(hwnd, -20) & required == required:
            rect = lab.w.RECT()
            check(lab.user.GetWindowRect(hwnd, c.byref(rect)), "missing layer")
            result.append([rect.left, rect.top, rect.right, rect.bottom])
    return result


def observe(name, home, app, compact, spoken=False, address_voice=False, marks=False, tour=False, paths=False):
    from benchmarks.edge_page_lab import contain, owned
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    # UI Automation returns physical pixels. GetWindowRect must use them too.
    awareness = lab.user.SetThreadDpiAwarenessContext
    awareness.argtypes, awareness.restype = [c.c_void_p], c.c_void_p
    check(awareness(-4), "per-monitor DPI awareness unavailable")
    check(home.name == name and home.resolve() == home and not any(home.iterdir()), "lab home")
    favorites = app == "Edge" and paths == 2 and os.environ.get("OCU_EDGE_DOWNLOADS", "").startswith("favorites")
    if (favorites or (app == "Chrome" and paths in (1, 2))) and not compact:
        # A user-created menu row with the exact same name as the native command.
        profile = home/"profile"/"Default"
        profile.mkdir(parents=True)
        roots = {key: dict(id=str(index), name=key, type="folder", children=[])
                 for index, key in enumerate(("bookmark_bar", "other", "synced"), 1)}
        roots["bookmark_bar"]["children"].append(dict(
            id="4", type="url", name="Favorites" if favorites else "Open bookmarks manager Ctrl+Shift+O", url="https://decoy.invalid/"))
        if app == "Chrome" and paths == 2 and os.environ.get("OCU_RESUME_TRIAL") == "bookmarks":
            roots["bookmark_bar"]["children"].append(dict(
                id="5", type="url", name="Task manager", url="https://decoy.invalid/task"))
        with (profile/"Bookmarks").open("x", encoding="utf8") as output:
            json.dump(dict(version=1, roots=roots), output)
    if (app == "Chrome" and paths == 3 and os.environ.get("OCU_CONTENT_LINKS") == "1"
            and os.environ.get("OCU_REVERSE_CONTENT") == "1"):
        profile = home/"profile"/"Default"
        profile.mkdir(parents=True)
        with (profile/"Preferences").open("x", encoding="utf8") as output:
            json.dump({"profile": {"default_content_setting_values": {"javascript": 2, "images": 2, "popups": 1}}}, output)
    if app == "Chrome" and paths == 3 and os.environ.get("OCU_DEVICES") == "1":
        profile = home/"profile"/"Default"
        profile.mkdir(parents=True)
        with (profile/"Preferences").open("x", encoding="utf8") as output:
            blocked = "geolocation" if os.environ.get("OCU_LOCATION_BLOCK") == "1" else "notifications"
            json.dump({"profile": {"default_content_setting_values": {"media_stream_mic": 2, blocked: 2}}}, output)
    if app == "Chrome" and paths == 3 and os.environ.get("OCU_SWITCH_TRIAL") == "1":
        profile = home/"profile"/"Default"
        profile.mkdir(parents=True)
        with (profile/"Preferences").open("x", encoding="utf8") as output:
            # Chrome protects the Home button preference against direct file
            # changes. Leave it alone and vary the download prompt only.
            json.dump({"download": {"prompt_for_download": compact}}, output)
    page = home/"guide.html"
    ready = "Settings - Appearance" if paths in (3, 6) else "OCU test ready"
    if app == "Chrome" and paths == 2 and os.environ.get("OCU_HISTORY_TRIAL"):
        ready = "History - OCU test ready"
    with page.open("x", encoding="utf8") as f:
        if paths:
            decoys = "".join(f"<button>{label}</button>" for label in (
                "Task manager", "Manage extensions", "Settings", "Find on page", "Print page", "Favorites",
                "Open history page Ctrl+H",
                "More options", "Open downloads page", "Bookmarks and lists", "Open bookmarks manager Ctrl+Shift+O"))
            if paths == 2 and os.environ.get("OCU_FIND_TRIAL") in ("open", "stop"):
                decoys += ('<div role="search" class="FindBarView"><input aria-label="Find on page">'
                           '<span role="status" class="FindBarMatchCountLabel">1</span>'
                           '<button role="menuitem">Find... Ctrl+F</button></div>')
            if paths == 2 and os.environ.get("OCU_TOPIC_TRIAL") == "1":
                page_html = PAGE.replace('<div style=', '<h1>Help library</h1>'
                    '<a href="#target">Refund policy</a><p>Refund policy</p><div style=').replace(
                    "</div>", '</div><h3>Delivery times</h3><h2>Shipping fees</h2>'
                    '<input type="password" value="Refund policy">'
                    '<div contenteditable="true"><h2>Refund policy</h2></div>'
                    '<div style="height:1900px"></div><main><h2 id="target">Refund policy</h2>'
                    '<h4 id="confirmed" hidden>Destination visible</h4><div style="height:1900px"></div></main>'
                    '<script>addEventListener("scroll",()=>{const r=document.getElementById("target").getBoundingClientRect();'
                    'if(r.top>=0 && r.bottom<=innerHeight)document.getElementById("confirmed").hidden=false;})</script>', 1)
            elif paths == 2 and os.environ.get("OCU_SECTION_TRIAL") == "1":
                page_html = PAGE.replace('<div style=', '<h1>Handbook</h1><a href="#target">Installation</a>'
                                         '<p>Installation</p><div style=').replace("</div>", '</div>'
                    '<h3>Installation notes</h3><input type="password" value="Installation">'
                    '<div contenteditable="true"><h2>Draft only</h2></div>'
                    '<h2 hidden>Installation</h2><h2>Frequently asked questions</h2>'
                    '<div style="height:1900px"></div><main><h2 id="target">Installation</h2>'
                    '<h4 id="confirmed" hidden>Reached destination</h4>'
                    '<h3>Frequently asked questions</h3><p>Plain example</p>'
                    '<div style="height:1900px"></div><h2 id="moving">Troubleshooting</h2></main>'
                    '<script>addEventListener("scroll",()=>{const target=document.getElementById("moving");'
                    'const r=document.getElementById("target").getBoundingClientRect();'
                    'if(r.top>=0 && r.bottom<=innerHeight)document.getElementById("confirmed").hidden=false;'
                    'if(target.getBoundingClientRect().top<innerHeight)target.replaceWith("Troubleshooting");})</script>', 1)
            elif paths == 2 and os.environ.get("OCU_TEXT_TRIAL") == "1":
                page_html = PAGE.replace("</div>", '</div><div role="group"><input value="Marzipan example">'
                                         '<input type="password" value="Hidden biscuit">'
                                         '<div contenteditable="true">Draft biscuit</div></div>'
                                         '<div style="height:1900px"></div>'
                                         '<p>One marzipan example in a paragraph</p>', 1)
                if os.environ.get("OCU_OCCURRENCES") == "1":
                    page_html = page_html.replace('<p>One marzipan example in a paragraph</p>',
                        '<p id="moving">One marzipan example, another Marzipan Example.</p>'
                        '<div style="height:1900px"></div><p>Third marzipan example.</p>'
                        '<p id="ref">Vanishing reference</p><div style="height:1900px"></div>'
                        '<p id="end">Final biscuit</p>'
                        '<p>Action items more action items</p>'
                        '<input value="Action items"><p>' + 'too many ' * 65 + '</p>'
                        '<script>addEventListener("scroll",()=>{'
                        'if(document.getElementById("end").getBoundingClientRect().top<innerHeight)'
                        'document.getElementById("ref").textContent="Replaced";});'
                        'addEventListener("scroll",()=>{'
                        'document.getElementById("moving").animate([{transform:"translateX(0)"},'
                        '{transform:"translateX(70px)"}],{duration:320,fill:"forwards"})'
                        '},{once:true})</script>')
            else:
                page_html = PAGE
            if paths == 3:
                decoys += '<div role="menu"><button role="menuitem">Appearance</button></div>'
            if paths == 6:
                decoys += '<button role="switch" aria-checked="false">Show home button</button>'
            if paths == 7:
                from benchmarks.tab_title_lab import DECOY
                decoys += DECOY
            f.write(page_html.replace("</div>", decoys + "</div>", 1).replace("OCU test ready", ready))
        else:
            f.write(PAGE)
    args = [APPS[app], "--user-data-dir="+str(home/"profile"), "--no-first-run", "--no-default-browser-check",
            "--disable-extensions", "--disable-sync", "--disable-background-networking", "--disable-background-mode",
            "--disable-component-update", "--disable-gpu", "--disable-default-apps", "--no-pings",
            "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=127.0.0.1:1",
            "--force-renderer-accessibility", "--window-position=10,10", "--window-size=940,720", page.as_uri()]
    job = contain()
    if paths == 4:
        from benchmarks.sudoku_lab import address
        args.remove("--force-renderer-accessibility")
        # Keep the board visible and rendering on the inactive lab desktop.
        args[-2] = "--window-size=1300,940"
        args.insert(1, "--disable-backgrounding-occluded-windows")
        ready = "Sudoku | Open Computer Use"
        args[-1] = address(compact)
    if paths in (5, 6, 7, 9):
        args.remove("--force-renderer-accessibility")
    if app == "Edge" and paths not in (2, 3, 5, 7, 9):
        args[1:1] = ["--inprivate", "--new-window"]
    if paths in (3, 6) and not compact:
        args[-2] = "--window-size=1440,900"
    if compact and paths not in (3, 4, 6):
        args[-1] = "--app=" + args[-1]
    if paths == 2 and app == "Edge" and os.environ.get("OCU_EDGE_DOWNLOADS"):
        args[-2] = "--window-size=1300,940"
    # Native browser menus and the page decoy must both render on the
    # inactive desktop, even when the window is completely occluded.
    if paths in (2, 3, 7):
        args.insert(1, "--disable-backgrounding-occluded-windows")
    if paths == 7:
        from benchmarks.tab_title_lab import pages
        args.extend(pages(home))
    with lab.launch(desk, name, args, home):
        try:
            def window():
                lab.isolated(desk, name)
                return [(h, pid) for h, pid, t in owned(desk, job, APPS[app]) if t.startswith(ready)]

            until = time.monotonic()+18
            while len(window()) != 1:
                check(time.monotonic() < until, "isolated browser not ready")
                time.sleep(.08)
            (hwnd, pid), = window()
            time.sleep(.7)
            if paths in (5, 9):
                from benchmarks.named_window_lab import ambiguous
                second = [args[0], "--user-data-dir="+str(home/"second"), *args[2:]]
                if paths == 9:
                    from benchmarks.tab_title_lab import pages
                    second.extend(pages(home))
                with lab.launch(desk, name, second, home):
                    until = time.monotonic()+18
                    while len(window()) != 2:
                        check(time.monotonic() < until, "missing second window")
                        time.sleep(.08)
                    report = ambiguous(desk, name, app, window)
                    if paths == 9:
                        from benchmarks.tab_title_lab import across_windows
                        other, = [pair for pair in window() if pair[0] != hwnd]
                        report = across_windows(desk, name, app, (hwnd, pid), other)
                    with (home/"results.json").open("x") as out:
                        json.dump(report, out)
                return
            if paths in (4, 6, 7):
                if paths == 4:
                    from benchmarks.sudoku_lab import exercise
                elif paths == 7:
                    from benchmarks.tab_title_lab import exercise
                else:
                    from benchmarks.chrome_appearance_lab import exercise
                report = exercise(desk, name, pid, hwnd, app, compact)
                with (home/"results.json").open("x") as out:
                    json.dump(report, out)
                return
            locations = inspect_toolbar(pid, hwnd)
            # The title can arrive before Chromium mounts the fixture document.
            # Only retry observation, before giving the product a window.
            for _ in range(2):
                if any(not row[0] and row[2] > 250 for row in locations):
                    break
                check(window() == [(hwnd, pid)], "fixture changed while waiting for controls")
                time.sleep(.15)
                locations = inspect_toolbar(pid, hwnd)
            address = [row[1:] for row in locations if row[0] == 5]
            toolbar = [row[1:] for row in locations if row[0] == 1]
            navigation = [[row[1:3] for row in locations if row[0] == code] for code in (2, 3, 4)]
            decoys = [row[1:] for row in locations if not row[0] and row[2] > 250]
            check(len(decoys) == 1, "fixture button count " + str(len(decoys)) + ", toolbar count " + str(len(toolbar)))
            decoy, = decoys
            check(len(toolbar) == int(not compact or paths == 3), "unexpected browser toolbar")
            if paths:
                if paths == 3:
                    from benchmarks.browser_settings_lab import exercise
                elif paths == 2:
                    from benchmarks.browser_navigation_lab import exercise
                elif paths == 8:
                    from functools import partial
                    from benchmarks.browser_navigation_lab import exercise
                    exercise = partial(exercise, speech_home=home)
                else:
                    from benchmarks.browser_paths_lab import exercise
                report = exercise(desk, name, pid, hwnd, app, compact, toolbar, decoy, window)
                with (home/"results.json").open("x") as out:
                    json.dump(report, out)
                return
            run, rows, timings = Run(), [], []
            run.motion = "standard"
            with closing(Session(load_config(Path("config.yaml")), run)) as session, closing(Workspace(session)) as work:
                work.connect(pid, hwnd)
                if tour:
                    from benchmarks.browser_tour_lab import exercise

                    def layers():
                        return bounds(desk, session.backend.process.pid)

                    def unchanged():
                        check(window() == [(hwnd, pid)], "page input or lost browser")

                    def inspect(index):
                        layer, = layers()
                        (x, y, *_), = [address, *navigation, toolbar, toolbar][index-1]
                        left, top, right, bottom = layer
                        check(left <= x < right and top <= y < bottom < decoy[1], "not on toolbar")
                        return layer

                    trials = exercise(work, compact, inspect, lambda: not layers(), unchanged)
                    with (home/"results.json").open("x") as out:
                        json.dump(dict(app=app, compact=compact, trials=trials, address=address,
                                       navigation=navigation, toolbar=toolbar, decoy=decoy), out)
                    run.finish(False)
                    return
                if spoken:
                    from benchmarks.spoken_browser import measure
                    result = measure(desk, run, work, app, compact, locations,
                                     lambda: window() == [(hwnd, pid)], address_voice=address_voice)
                    run.finish(False)
                    with (home/"results.json").open("x") as out:
                        json.dump(result, out)
                    return
                tasks = ("Where are downloads in " + app, "Where is history in " + app,
                         "Where are my downloads", "Where is history", "Where is the back button?",
                         "Where is forward in " + app, "Where is refresh?",
                         "Where is the address bar in " + app, "Where is the URL bar?")
                if marks:
                    from benchmarks.linux_browser_lab import MARKS
                    tasks = (*MARKS[:-1], "Underline History in " + app)
                for task in tasks:
                    check(window() == [(hwnd, pid)], "window changed")
                    start = time.perf_counter_ns()
                    review = work.preview(task, False)
                    ms = round((time.perf_counter_ns()-start)/1e6, 3)
                    positions = []
                    visible_ms = None
                    if review.outcome == "scheduled":
                        limit = time.monotonic()+2
                        while not session.backend.showing():
                            check(time.monotonic() < limit, "no visible hint")
                            time.sleep(.01)
                        positions = bounds(desk, session.backend.process.pid)
                        visible_ms = round((time.perf_counter_ns()-start)/1e6, 3)
                    check(not work.ticket and not session.router and window() == [(hwnd, pid)], "unexpected action")
                    shortcut = next((key for key in ("Ctrl+J", "Ctrl+H", "Alt+Left", "Alt+Right", "Ctrl+R", "Alt+D")
                                     if key in review.detail), None)
                    rows.append([review.kind, review.outcome, ms, positions, shortcut])
                    clear = time.perf_counter_ns()
                    work.discard()
                    while bounds(desk, session.backend.process.pid):
                        check(time.perf_counter_ns()-clear < 1_000_000_000, "hint survived dismissal")
                        time.sleep(.002)
                    timings.append([visible_ms, round((time.perf_counter_ns()-clear)/1e6, 3)])
            run.finish(False)
            with (home/"results.json").open("x") as out:
                json.dump(dict(app=app, compact=compact, rows=rows, toolbar=toolbar, decoy=decoy,
                               timings=timings, navigation=navigation, address=address), out)
        finally:
            lab.isolated(desk, name)
            for h, _, _ in owned(desk, job, APPS[app]):
                lab.user.PostMessageW(h, 0x10, 0, 0)
            until = time.monotonic()+5
            while owned(desk, job, APPS[app]) and time.monotonic() < until:
                time.sleep(.05)
            time.sleep(.4)


@contextmanager
def profile_directory():
    temp = TemporaryDirectory(dir=Path("artifacts/runs").resolve())
    try:
        yield temp.name
    finally:
        # Windows can briefly hold Session Storage after the observer's job exits.
        deadline = time.monotonic() + 5
        while True:
            try:
                temp.cleanup()
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) != 32 or time.monotonic() >= deadline:
                    raise
                time.sleep(.1)


def trial(app, installed=None, compact=False, spoken=False, address_voice=False, marks=False, tour=False,
          *, source=None, paths=False):
    name = "OCU-"+uuid4().hex
    desk = lab.user.CreateDesktopW(name, None, None, 0, 0x00c7, None)
    check(desk, "desktop unavailable")
    try:
        with profile_directory() as directory:
            home = Path(directory)/name
            home.mkdir()
            package = installed[0] if installed else source or Path.cwd()
            python = package/"runtime/python.exe" if installed else sys.executable
            command = ("import sys,runpy,pathlib;sys.path.insert(0,str(pathlib.Path.cwd()));"
                       "sys.path.insert(0,sys.argv.pop(1));import skyfall;"
                       "assert pathlib.Path(skyfall.__file__).resolve().parent==pathlib.Path(sys.path[0])/'skyfall';"
                       "runpy.run_module('benchmarks.browser_guide_lab',run_name='__main__')")
            mode = 10 + 2*(int(paths)-1) if paths else 8 if tour else 6 if marks else 4 if address_voice else 2*int(spoken)
            args = [python, "-I", "-B", "-S", "-c", command, package, name, home, app,
                    str(int(compact) + mode)]
            with lab.launch(desk, name, args, Path.cwd()) as reader:
                long_trial = spoken or address_voice or paths in (3, 4, 6, 7) or os.environ.get("OCU_TOPIC_TRIAL") == "1"
                check(lab.kernel.WaitForSingleObject(reader.process, 150000 if long_trial else 70000) == 0,
                      "observer timeout")
                if (home/"error").exists():
                    raise RuntimeError((home/"error").read_text())
                exit_code = lab.w.DWORD()
                check(lab.kernel.GetExitCodeProcess(reader.process, c.byref(exit_code)), "observer status")
                check(exit_code.value == 0 and (home/"results.json").exists(),
                      f"observer exit {exit_code.value:#x}, fixture created {(home/'guide.html').exists()}")
                return json.loads((home/"results.json").read_bytes())
    finally:
        lab.user.CloseDesktop(desk)


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    if len(sys.argv) == 5:
        home = Path(sys.argv[2])
        try:
            check(sys.argv[4] in tuple(map(str, (*range(19), 20, 21, 22, 24, 26))), "unknown lab mode")
            mode = int(sys.argv[4])
            observe(sys.argv[1], home, sys.argv[3], bool(mode % 2), 2 <= mode < 6, 4 <= mode < 6,
                    6 <= mode < 8, 8 <= mode < 10, max(0, (mode-8)//2))
        except Exception as exc:
            if home.name == sys.argv[1] and lab.uuid_valid(home.name[4:]) and (home/"guide.html").exists():
                with (home/"error").open("x") as out:
                    out.write(type(exc).__name__+" "+str(exc)[:100])
            raise
        return
    check(sys.argv[1:] in ([], ["--installed"], ["--prior"], ["--legacy"]), "unexpected arguments")
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        from benchmarks.installed_menu_lab import install
        version = "0.82.0" if "--legacy" in sys.argv else "0.82.1" if "--prior" in sys.argv else "0.82.3"
        installed = install(Path(tmp)/"private", version) if len(sys.argv) == 2 else None
        for app in APPS:
            print(json.dumps(trial(app, installed)), flush=True)
        print(json.dumps(trial("Chrome", installed, True)), flush=True)


if __name__ == "__main__":
    main()
