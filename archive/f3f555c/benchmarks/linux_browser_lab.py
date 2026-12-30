"""Chromium toolbar lab, private Xvfb and temporary browser profile only."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from benchmarks.linux_lab import check, overlay, owned_server, private_x11, process, vanished
from skyfall.audit import Run, branch
from skyfall.ask import Workspace
from skyfall.config import load_config
from skyfall.session import Session

PAGE = """<!doctype html><title>Toolbar lab</title>
<div role="toolbar" aria-label="Navigation" style="margin-top:200px">
<button>Back</button><button>Forward</button><button>Reload</button>
<button>Chromium</button><input aria-label="Address and search bar">
<input type="password" aria-label="Address bar"></div>
<script>for(const e of ['click','input','keydown']) addEventListener(e,()=>document.title='Unexpected',true);
history.pushState({}, '', '#two'); history.pushState({}, '', '#three'); history.back()</script>"""


CASES = (("Where is the address bar?", "Alt+D", 120, 796),
         ("Where is Back?", "Alt+Left", 5, 34),
         ("Where is forward?", "Alt+Right", 41, 34),
         ("Where is refresh?", "Ctrl+R", 77, 34),
         ("Where are downloads?", "Ctrl+J", 961, 34),
         ("Where is history in Chromium?", "Ctrl+H", 961, 34))


MARKS = ("Underline the URL bar", "Circle Back", "Point to Forward", "Draw an arrow to Reload",
         "Highlight Downloads", "Underline History in Chromium")


def measure(display, helper, x, width, tool):
    from Xlib.ext import shape
    layer = overlay(display, helper)
    check(layer and not layer.shape_get_rectangles(shape.SK.Input).rectangles, "input interception")
    origin = display.screen().root.translate_coords(layer, 0, 0)
    geom = layer.get_geometry()
    rect = [origin.x, origin.y, origin.x+geom.width, origin.y+geom.height]
    check(rect == [max(0, x-126), 0, min(display.screen().width_in_pixels, x+width+150), 186],
          "wrong target "+str(rect))
    ink = layer.shape_get_rectangles(shape.SK.Bounding).rectangles
    mid = x + width//2
    probes = {"ring": ((mid, 39), (mid, 87)), "pen": ((mid, 77),),
              "point": ((mid+13, 66),), "arrow": ((mid-6, 66),)}
    for px, py in probes[tool]:
        check(any(r.x <= px-origin.x < r.x+r.width and r.y <= py-origin.y < r.y+r.height
                  for r in ink), tool + " missing")
    return rect


def main():
    check(branch().startswith("lab/") and os.getuid() != 0, "unprivileged lab only")
    baseline = sys.argv[-1] == "--baseline"
    if baseline:
        sys.argv.pop()
    tour = sys.argv[-1] == "--tour"
    marks = sys.argv[-1] == "--marks"
    if marks or tour:
        sys.argv.pop()
    check(sys.argv[1:] in ([], ["--compact"], ["--wide"]), "arguments")
    compact, wide = "--compact" in sys.argv, "--wide" in sys.argv
    import gi
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi
    with private_x11(wide=wide) as (server, display, stack):
        Atspi.init()
        desktop = Atspi.get_desktop(0)
        check(desktop.get_child_count() == 0, "private registry required")
        os.environ["ACCESSIBILITY_ENABLED"] = "1"
        page = Path.home()/"test.html"
        page.write_text(PAGE)
        browser = stack.enter_context(process("chromium", "--user-data-dir="+str(Path.home()/"profile"),
            "--disable-background-networking", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
            "--ozone-platform=x11", "--window-size=1800,700" if wide else "--window-size=1000,700",
            "--window-position=0,0",
            "--force-renderer-accessibility", "--disable-extensions", ("--app=" if compact else "") + page.as_uri(),
            stderr=subprocess.DEVNULL))
        time.sleep(3)
        owned_server(display, server)
        check(browser.poll() is None, "browser exited")
        check(b"--no-sandbox" not in Path(f"/proc/{browser.pid}/cmdline").read_bytes(), "sandbox required")
        run, rows = Run(), []
        window = overlay(display, browser)
        title = display.intern_atom("_NET_WM_NAME")
        utf8 = display.intern_atom("UTF8_STRING")
        def unchanged():
            owned_server(display, server)
            check(browser.poll() is None and window and b"Toolbar lab" in window.get_full_property(title, utf8).value,
                  "unexpected input or window")
        unchanged()
        with closing(Session(load_config(Path("config.yaml")), run)) as session, closing(Workspace(session)) as work:
            work.connect(browser.pid)
            if tour:
                from Xlib import X
                from benchmarks.browser_tour_lab import exercise
                owned_server(display, server)
                window.set_input_focus(X.RevertToParent, X.CurrentTime)
                display.sync()

                def inspect(index):
                    _, _, x, width = CASES[index-1]
                    tool = ("pen", "ring", "point", "arrow", "ring", "pen")[index-1]
                    return measure(display, session.backend.guide.child, x + (800 if wide and x == 961 else 0),
                                   width + (800 if wide and width == 796 else 0), tool)

                def empty():
                    child = session.backend.guide.child
                    return child is None or overlay(display, child) is None

                def motion():
                    from Xlib.ext import xtest
                    unchanged()
                    check(display.get_input_focus().focus == window, "lost lab focus")
                    display.xtest_fake_input(X.MotionNotify, x=20, y=640)
                    display.sync()

                trials = exercise(work, compact, inspect, empty, unchanged, motion)
                if not compact:
                    from benchmarks.browser_tour_lab import TASK
                    seen = []

                    def shift(index, count):
                        check(index == 1 and count == 6 and not seen, "advanced after geometry change")
                        unchanged()
                        check(display.get_input_focus().focus == window, "lost lab focus")
                        window.configure(y=15)
                        display.sync()
                        check(window.get_geometry().y == 15, "fixture did not move")
                        seen.append(index)

                    start = time.monotonic()
                    result = work.preview(TASK, False, progress=shift)
                    check(seen == [1] and result.outcome == "stale" and empty() and not work.ticket,
                          "moved window did not cancel")
                    unchanged()
                    trials.append(dict(outcome=result.outcome, moved_at=seen[0],
                                       elapsed_ms=round(1000*(time.monotonic()-start), 3)))
                run.finish(False)
                print(json.dumps(dict(compact=compact, wide=wide, trials=trials)))
                return
            check(work.check.image_name() == (None if baseline and not marks else "chromium"), "wrong browser")
            for index, (task, key, x, width) in enumerate(CASES):
                tool = "ring"
                if marks:
                    task = MARKS[index]
                    tool = ("pen", "ring", "point", "arrow", "ring", "pen")[index]
                start = time.monotonic()
                result = work.preview(task, False)
                queued = time.monotonic()
                if baseline:
                    check(not work.ticket and not work.pending and not session.router, "unexpected action")
                    geometry = None
                    if result.outcome == "scheduled":
                        helper = session.backend.guide.child
                        while not session.backend.showing():
                            check(time.monotonic()-queued < 2, "missing baseline hint")
                            time.sleep(.005)
                        layer = overlay(display, helper)
                        pos = display.screen().root.translate_coords(layer, 0, 0)
                        geo = layer.get_geometry()
                        geometry = [pos.x, pos.y, pos.x+geo.width, pos.y+geo.height]
                    rows.append([key, result.outcome, geometry, key in result.detail])
                    work.discard()
                    unchanged()
                    continue
                check(key in result.detail and not work.ticket and not work.pending and not session.router,
                      "unexpected route")
                helper = session.backend.guide.child
                rect = None
                if compact:
                    check(result.kind == "reference" and helper is None, "page decoy chosen")
                else:
                    check(result.outcome == "scheduled", "missing hint")
                    while not session.backend.showing():
                        check(time.monotonic()-queued < 2, "no finished hint")
                        time.sleep(.005)
                    rect = measure(display, helper, x + (800 if wide and x == 961 else 0),
                                   width + (800 if wide and width == 796 else 0), tool)
                shown = time.monotonic()
                work.discard()
                if helper:
                    vanished(display, helper)
                cleared = time.monotonic()
                unchanged()
                rows.append([key, result.outcome, rect, round((queued-start)*1000, 3),
                             round((shown-start)*1000, 3), round((cleared-shown)*1000, 3)])
        run.finish(False)
        print(json.dumps(dict(compact=compact, wide=wide, rows=rows)))


if __name__ == "__main__":
    main()
