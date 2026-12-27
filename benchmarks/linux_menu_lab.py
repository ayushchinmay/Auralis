"""Verify closed GTK menu discovery on an isolated authenticated X11 display."""
from contextlib import closing
from statistics import median
import sys
import time

from benchmarks.linux_lab import check, overlay, owned_server, private_x11, process, reply, vanished
from skyfall.atspi import LinuxFinder
from skyfall.audit import branch
from skyfall.finder import locate
from skyfall.ollama import ProbeError


def fixture():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk

    win = Gtk.Window(title="Menu lab")
    win.set_default_size(520, 310)
    win.move(245, 165)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    win.add(box)
    bar = Gtk.MenuBar()
    box.pack_start(bar, False, False, 0)
    events = []

    def item(parent, name):
        entry = Gtk.MenuItem(label=name)
        entry.connect("activate", lambda *_: events.append("activate"))
        parent.append(entry)
        return entry

    def branch_menu(parent, name):
        entry = item(parent, name)
        sub = Gtk.Menu()
        sub.connect("map", lambda *_: events.append("popup"))
        entry.set_submenu(sub)
        return entry, sub

    _, view = branch_menu(bar, "View")
    zoom, nested = branch_menu(view, "Zoom")
    item(nested, "Zoom In")
    item(nested, "Zoom Out")
    item(nested, "Unavailable").set_sensitive(False)
    item(view, "Reset")
    _, tools = branch_menu(bar, "Tools")
    item(tools, "Reset")
    item(tools, "Password")
    _, private = branch_menu(tools, "Recent")
    item(private, "Secret Report")
    duplicate = item(tools, "Other")
    win.show_all()

    def command(*_):
        text = sys.stdin.readline().strip()
        if text == "events":
            print(len(events), flush=True)
            return True
        if text == "rename":
            zoom.set_label("Magnification")
        elif text in ("enable", "disable"):
            zoom.set_sensitive(text == "enable")
        elif text == "duplicate":
            duplicate.set_label("Zoom In")
        else:
            Gtk.main_quit()
            return False
        print("ok", flush=True)
        return True

    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, command)
    GLib.idle_add(lambda: print("ready", flush=True))
    Gtk.main()


def catalog(backend, name, display, window):
    from pathlib import Path
    from benchmarks.menu_pairs import snapshot
    from skyfall.app_guide import EDITOR_MENUS
    from skyfall.ask import Workspace
    from skyfall.audit import Run
    from skyfall.config import load_config
    from skyfall.session import Session

    paths = snapshot(backend)
    run = Run()
    with closing(Session(load_config(Path("config.yaml")), run)) as session, closing(Workspace(session)) as work:
        work.connect(backend.pid)
        check(work.check.image_name() == name, "editor identity")
        values = [[], [], []]
        for prefix, labels in EDITOR_MENUS[name].items():
            for label in labels:
                expected = (*prefix, label)
                check(paths.count(expected) == 1, "independent menu tree")
                repeated = sum(path[-1] == label for path in paths) > 1
                for mode in ((0, 1, 2) if len(values[0]) % 2 else (2, 1, 0)):
                    topic = prefix[0] + " " + label if repeated else label
                    text = "Where is the " + (topic + "?" if mode else label + " menu item?")
                    if mode == 2:
                        text = (f"In {name}, where can I find {topic}?" if len(values[2]) % 2
                                else f"Where is {topic} in {name}?")
                    start = time.monotonic()
                    review = work.preview(text, ai=True)
                    ms = round((time.monotonic()-start)*1000, 3)
                    if not repeated or mode == 2:
                        values[mode].append(ms)
                    if repeated and not mode:
                        check(review.outcome == "abstain", "ambiguous baseline")
                    else:
                        check(review.title == "Menu path" and review.detail.splitlines()[0] == " → ".join(expected)
                              and review.outcome == "scheduled", "menu lookup " + topic)
                    check(not work.pending and not session.pending and not session.router
                          and not session.fallback_request and not review.inferred, "unexpected action")
                    check(display.get_input_focus().focus == window, "focus change")
        if name == "geany":
            review = work.preview("Where is Properties?", True)
            check(review.outcome == "abstain" and "Project Properties" in review.detail, "ambiguous topic")
        check(snapshot(backend) == paths, "menu changed")
        for mode, samples in zip(("full", "automatic", "named"), values):
            print(name, mode, "median ms", median(samples), samples)
    run.finish(False)


def test(editor):
    from Xlib import X
    with private_x11() as (server, display, stack):
        if editor and "--mousepad" in sys.argv and any(k in sys.argv for k in ("--compare", "--catalog", "--follow")):
            app = stack.enter_context(process("/usr/bin/mousepad"))
            time.sleep(1)
        elif editor:
            app = stack.enter_context(process("/usr/bin/geany", "-i"))
            time.sleep(1)
        else:
            app = stack.enter_context(process(sys.executable, "-m", "benchmarks.linux_menu_lab", "--fixture"))
            check(reply(app) == "ready", "fixture")
        for attempt in range(40):
            try:
                backend = stack.enter_context(closing(LinuxFinder(app.pid)))
                break
            except ProbeError:
                if attempt == 39:
                    raise
                time.sleep(.08)

        if editor and "--compare" in sys.argv:
            from benchmarks.menu_pairs import compare
            compare(backend, "mousepad" if "--mousepad" in sys.argv else "geany")
            return

        owned_server(display, server)
        window = overlay(display, app)
        check(window and app.poll() is None, "application")
        window.set_input_focus(X.RevertToParent, X.CurrentTime)
        display.sync()
        if editor and "--follow" in sys.argv:
            from benchmarks.linux_follow_lab import measure
            measure(backend, server, display, window, "--mousepad" in sys.argv)
            return
        if editor and "--catalog" in sys.argv:
            catalog(backend, "mousepad" if "--mousepad" in sys.argv else "geany", display, window)
            return

        def find(label):
            return locate(backend, "Where is the " + label + " menu item?", "ring")

        def scoped(label, prefix):
            return locate(backend, label + " menu item under " + prefix, "ring")

        expected = ("View", "Zoom In") if editor else ("View", "Zoom", "Zoom In")
        times = []
        for _ in range(11):
            start = time.monotonic()
            result = find("Zoom In")
            times.append(round((time.monotonic()-start)*1000, 3))
            check(result.get("menu_path") == expected and result["result"] == "scheduled", str(result))
        child = backend.guide.child
        end = time.monotonic() + 1
        while overlay(display, child) is None:
            check(time.monotonic() < end, "missing overlay")
            time.sleep(.01)
        print("editor" if editor else "fixture", "first ms", times[0], "warm median ms", median(times[1:]), times)
        check(display.get_input_focus().focus == window, "focus changed")
        owned_server(display, server)
        start = time.monotonic()
        display.xtest_fake_input(X.MotionNotify, x=18, y=19)
        display.sync()
        vanished(display, child)
        print("motion dismissal ms", round((time.monotonic()-start)*1000, 3))
        check(find("Zoom In")["result"] == "scheduled", "restart after motion")
        if editor:
            paths = (("Edit", "Preferences"), ("View", "Zoom Out"), ("File", "Save As"),
                     ("Document", "Set Filetype", "Programming Languages"))
            samples = [[], []]
            for i in range(4):
                for j, path in enumerate(paths):
                    for mode in ((0, 1) if (i+j) % 2 else (1, 0)):
                        start = time.monotonic()
                        route = scoped(path[-1], " > ".join(path[:-1])) if mode else find(path[-1])
                        samples[mode].append(round((time.monotonic()-start)*1000, 3))
                        check(route.get("menu_path") == path and route["result"] == "scheduled", "editor path")
            for mode, values in zip(("unscoped", "scoped"), samples):
                print(mode, "median ms", median(values), "p95", max(values), values)
            check(scoped("Zoom In", "Edit")["result"] == "missing", "editor branch escape")
            check(display.get_input_focus().focus == window, "focus changed during scoped hints")
            print("Verified editor paths and overlays")
            return
        for prefix in ("Tools", "View"):
            route = scoped("Reset", prefix)
            check(route.get("menu_path") == (prefix, "Reset") and route["result"] == "scheduled", "branch")
        check(scoped("Zoom In", "Tools")["result"] == "missing", "wrong menu")
        check(scoped("Zoom In", "View > Zoom")["result"] == "scheduled", "nested menu")
        start = time.monotonic()
        check(reply(app, "rename") == "ok", "rename")
        vanished(display, child)
        print("rename dismissal ms", round((time.monotonic()-start)*1000, 3))
        check(scoped("Zoom In", "View > Zoom")["result"] == "missing", "old prefix")
        check(find("Zoom In").get("menu_path") == ("View", "Magnification", "Zoom In"), "rename")
        check(reply(app, "disable") == "ok", "disable")
        vanished(display, child)
        check(find("Zoom In")["result"] == "missing", "disabled parent")
        check(reply(app, "enable") == "ok", "enable")
        for label, expected in (("Reset", "ambiguous"), ("Unavailable", "missing"),
                                ("Password", "missing"), ("Secret Report", "missing")):
            check(find(label)["result"] == expected, label)
        check(reply(app, "duplicate") == "ok", "duplicate")
        time.sleep(.1)
        check(find("Zoom In")["result"] == "ambiguous", "ambiguous")
        check(scoped("Zoom In", "Tools").get("menu_path") == ("Tools", "Zoom In"), "duplicate under Tools")
        check(scoped("Zoom In", "View > Magnification").get("menu_path") ==
              ("View", "Magnification", "Zoom In"), "duplicate under View")
        check(reply(app, "events") == "0", "menu opened or command sent")
        print("Verified hierarchy, duplicates, exclusions and zero menu events")


if __name__ == "__main__":
    if "--fixture" in sys.argv:
        fixture()
    elif branch().startswith("lab/"):
        test("--editor" in sys.argv)
