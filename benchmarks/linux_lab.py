"""Linux AT-SPI, GTK and input-shape tests on an owned, authenticated Xvfb display."""

import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import secrets
import select
import socket
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from skyfall.audit import Run, branch, public_row, timings
from skyfall.ollama import ProbeError


def check(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def fixture():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk

    window = Gtk.Window(title="Open Computer Use accessibility fixture")
    window.set_default_size(480, 340)
    window.move(270, 155)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    box.set_border_width(24)
    window.add(box)
    tabs = Gtk.Notebook()
    for name in ("First", "Second", "Third"):
        tabs.append_page(Gtk.Label(label="Preview"), Gtk.Label(label=name))
    box.pack_start(tabs, True, True, 0)
    button = Gtk.Button(label="Print")
    grid = Gtk.CheckButton(label="Grid")
    items = (button, grid, Gtk.Button(label="Export"), Gtk.Button(label="Export"))
    password = Gtk.Entry()
    password.set_visibility(False)
    password.set_placeholder_text("Search")
    password.get_accessible().set_name("Password")
    field = Gtk.SearchEntry()
    field.set_placeholder_text("Search")
    field.set_text("synthetic query")
    other = Gtk.Entry()
    other.set_placeholder_text("Filter")
    for widget in (field, other):
        box.pack_start(widget, False, False, 0)
    for widget in (*items, password):
        box.pack_start(widget, False, False, 0)
    clicks = []
    button.connect("clicked", lambda *_: clicks.append(1))
    window.show_all()
    history = []
    tabs.connect("switch-page", lambda _, page, index: history.append(index + 1))

    def command(*_):
        text = sys.stdin.readline().strip()
        if text == "state":
            print("state", tabs.get_current_page()+1, len(clicks), flush=True)
        elif text == "history":
            print("history", *history, flush=True)
            history.clear()
        elif text == "replace-tab":
            tabs.remove_page(1)
            tabs.insert_page(Gtk.Label(label="Preview"), Gtk.Label(label="Second"), 1)
            tabs.show_all()
            print("ok", flush=True)
        elif text in ("disable", "enable"):
            button.set_sensitive(text == "enable")
            print("ok", flush=True)
        elif text in ("duplicate-search", "remove-search", "restore-search"):
            other.set_placeholder_text("Search" if text == "duplicate-search" else "Filter")
            field.set_placeholder_text("Filter" if text == "remove-search" else "Search")
            print("ok" if field.get_text() == "synthetic query" and not field.has_focus() else "changed", flush=True)
        elif text == "toggle-grid":
            grid.set_active(not grid.get_active())
            print("ok", flush=True)
        elif text == "move":
            window.move(530, 215)
            print("ok", flush=True)
        elif text == "rename":
            button.set_label("Replacement")
            print("ok", flush=True)
        else:
            Gtk.main_quit()
            return False
        return True

    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, command)
    GLib.idle_add(lambda: print("ready", window.get_window().get_xid(), flush=True))
    Gtk.main()


@contextmanager
def process(*args, **kwargs):
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, **kwargs) as child:
        try:
            yield child
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=2)


def reply(child, text=None):
    if text is not None:
        child.stdin.write(text + "\n")
        child.stdin.flush()
    check(select.select([child.stdout], [], [], 6)[0], "lab reply timed out")
    answer = child.stdout.readline().strip()
    check(answer, "lab process stopped")
    return answer


def owned_server(display, xvfb):
    """Do not send even a test event until the actual server socket identifies our child."""
    stream = display.display.socket
    check(stream.family == socket.AF_UNIX and xvfb.poll() is None, "unexpected display")
    pid, uid, _ = struct.unpack("3i", stream.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    check(pid == xvfb.pid and uid == os.getuid(), "not the private Xvfb server")


@contextmanager
def private_x11(*, wide=False):
    from Xlib import display

    with TemporaryDirectory() as directory, ExitStack() as stack:
        # Never inherit a personal session, user extensions, bus or X credentials.
        address = ":" + str(200 + secrets.randbelow(500))
        auth = Path(directory) / ".Xauthority"
        auth.touch(mode=0o600)
        previous = os.environ.copy()
        os.environ.clear()
        stack.callback(os.environ.update, previous)
        stack.callback(os.environ.clear)
        os.environ.update(PATH="/usr/bin:/bin", HOME=directory, XDG_RUNTIME_DIR=directory,
                          XDG_SESSION_TYPE="x11", GDK_BACKEND="x11", DISPLAY=address,
                          XAUTHORITY=str(auth), LANG="C.UTF-8", LIBGL_ALWAYS_SOFTWARE="1")
        subprocess.run(["xauth", "-f", str(auth)], input=f"add {address} . {secrets.token_hex(16)}\n",
                       text=True, check=True, timeout=5)
        server = stack.enter_context(process(
            "Xvfb", address, "-auth", str(auth), "-nolisten", "tcp", "-screen", "0",
            "1920x1080x24" if wide else "1024x720x24"))
        for _ in range(100):
            check(server.poll() is None, "private display startup failed")
            if Path("/tmp/.X11-unix/X" + address[1:]).exists():
                break
            time.sleep(.02)
        dpy = display.Display(address)
        stack.callback(dpy.close)
        owned_server(dpy, server)
        bus = stack.enter_context(process("dbus-daemon", "--session", "--nofork", "--print-address=1"))
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = reply(bus)
        yield server, dpy, stack


@contextmanager
def desktop():
    with private_x11() as (server, dpy, stack):
        app = stack.enter_context(process(sys.executable, "-m", "benchmarks.linux_lab", "--fixture"))
        ready, xid = reply(app).split()
        check(ready == "ready", "fixture unavailable")
        yield server, dpy, app, int(xid)


def overlay(display, child):
    from Xlib import X, Xatom
    from Xlib.error import BadWindow
    atom = display.intern_atom("_NET_WM_PID")
    for window in display.screen().root.query_tree().children:
        try:
            if window.get_attributes().map_state == X.IsViewable:
                prop = window.get_full_property(atom, Xatom.CARDINAL)
                if prop is not None and list(prop.value) == [child.pid]:
                    return window
        except BadWindow:
            # Expiry can destroy a popup between QueryTree and GetWindowAttributes.
            continue


def vanished(display, child, timeout=.8):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if overlay(display, child) is None:
            check(child.poll() is None, "guide exited during dismissal")
            return
        time.sleep(.02)
    raise RuntimeError("overlay still visible")


def click_through(server, display, app, xid, child, box):
    """Prove an actual click traverses drawn ink, exclusively on our Xvfb child."""
    from Xlib import X
    from Xlib.ext import shape, xtest
    from skyfall.linux_ink import visible_owner

    layer = overlay(display, child)
    check(layer is not None and not layer.shape_get_rectangles(shape.SK.Input).rectangles,
          "overlay missing or accepting input")
    pos = display.screen().root.translate_coords(layer, 0, 0)
    x, y, w, h = box
    px, py = x + w // 2 + 28 + 8, y + h // 2 + 9
    check(x < px < x + w and y < py < y + h, "outside button")
    check(any(r.x <= px - pos.x < r.x + r.width and r.y <= py - pos.y < r.y + r.height
              for r in layer.shape_get_rectangles(shape.SK.Bounding).rectangles), "outside ink")
    owned_server(display, server)
    check(app.poll() is None and child.poll() is None and visible_owner(display, box, layer.id, app.pid) == xid,
          "unexpected client")
    display.xtest_fake_input(X.MotionNotify, x=px, y=py)
    display.sync()
    hit = display.screen().root.query_pointer().child
    check(hit and hit.id == xid and app.poll() is None, "pointer missed GTK fixture")
    display.xtest_fake_input(X.ButtonPress, 1)
    display.xtest_fake_input(X.ButtonRelease, 1)
    display.sync()
    time.sleep(.08)
    check(reply(app, "state") == "state 1 1", "button did not receive one click")


def check_clients(run, display, app):
    import tkinter as tk
    from benchmarks.panel_lab import pump
    from skyfall.config import load_config
    from skyfall.panel import Panel
    from skyfall.session import Session

    config = load_config(Path("config.yaml"))
    config["ollama"]["panel_inventory"] = False
    session = Session(config, run)
    window = tk.Tk()
    # The GTK fixture has moved to x=530. Keep the entire button exposed
    # even when wider branding or different Tk fonts increase the panel width.
    window.geometry("500x610+0+0")
    panel = Panel(window, session)
    try:
        panel.pid_text.set(str(app.pid))
        panel.connect()
        pump(panel)
        panel.quick("point to tab 2")
        pump(panel)
        check(session.guiding and not panel.plan and panel.apply["state"] == "disabled", "panel tab hint")
        child = session.backend.guide.child
        panel.cancel()
        vanished(display, child)
        panel.mode_button.invoke()
        pump(panel)
        panel.pid_text.set(str(app.pid))
        panel.connect()
        pump(panel)
        panel.quick("underline the Replacement button")
        pump(panel)
        check(session.guiding and not panel.plan and panel.summary["text"] == "Found button",
              ("panel finder", window.geometry(), panel.summary["text"], session.guiding, session.finding))
        panel.cancel()
        vanished(display, session.backend.guide.child)
    finally:
        panel.close()
        session.close()

    def cli(mode, request, *options, overrides=None):
        return subprocess.run([sys.executable, "-m", "skyfall", mode, "--pid", str(app.pid),
                               "--task", request, *options], text=True, capture_output=True,
                              timeout=12, env={**os.environ, **(overrides or {})})

    hint = cli("tabs", "circle tab 2")
    check(hint.returncode == 0 and json.loads(hint.stdout.splitlines()[0])["result"] == "guide",
          "CLI tab hint")
    refused = cli("tabs", "next tab", "--apply", overrides={"XDG_SESSION_TYPE": "wayland"})
    check(refused.returncode == 2 and "tabs_preview_only" in refused.stdout, "CLI accepted selection")
    fallback = cli("find", "Replacement button", overrides={"XDG_SESSION_TYPE": "wayland"})
    check(fallback.returncode == 0 and json.loads(fallback.stdout.splitlines()[0])["result"] == "preview",
          "Wayland fallback")
    check(reply(app, "state") == "state 1 1", "unexpected change by a client")
    print("Tk panel, CLI, Wayland apply refusal and preview fallback verified.", flush=True)


def exercise(run, server, display, app, xid, trials):
    from Xlib import X
    from Xlib.ext import shape
    from skyfall.atspi import LinuxFinder, LinuxTabs
    from skyfall.finder import locate
    from skyfall.linux_ink import visible_owner
    from skyfall.router import elapsed
    from skyfall.session import Session
    from skyfall.tabs import Strip

    end = time.monotonic() + 6
    while True:
        try:
            finder = LinuxFinder(app.pid)
            break
        except ProbeError:
            if time.monotonic() >= end:
                raise
            time.sleep(.08)
    tabs = LinuxTabs(app.pid)
    check(tabs.read() == Strip(3, 1), "tab state mismatch")
    for query, expected in [("Export button", "ambiguous"), ("Password", "missing"),
                            ("No such button", "missing"), ("Print checkbox", "missing")]:
        check(locate(finder, query, "point")["result"] == expected, "unsafe or ambiguous match")
    print("AT-SPI tabs, roles, duplicates and password exclusion verified.", flush=True)
    for _ in range(trials):
        start = time.perf_counter_ns()
        found = finder.find("button", "Print")
        took = elapsed(start)
        check(found.state == "found", "button missing")
        run.emit(dict(event="control_lab", status="ok", lookup_ms=took))
    node = finder.pending[-1]
    area = node.get_extents(finder.api.CoordType.SCREEN)
    box = [area.x, area.y, area.width, area.height]
    check(visible_owner(display, box, None, app.pid) == xid, "fixture client identity")
    check(reply(app, "disable") == "ok", "disable")
    time.sleep(.08)
    check(finder.show("point") == "stale", "stale item accepted")
    check(reply(app, "enable") == "ok", "enable")
    time.sleep(.08)
    focus = display.get_input_focus().focus
    for mode, minimum in (("slow", .42), ("standard", .28), ("fast", .14), ("instant", 0)):
        run.motion = mode
        with ExitStack() as motion_stack:
            preview = Session({}, run)
            motion_stack.callback(preview.close)
            preview.attach(app.pid, find=True)
            guide = preview.backend.guide
            check(preview.preview("Circle Print button", False)["result"] == "scheduled", "warmup")
            preview.discard()
            vanished(display, guide.child)
            samples = []
            for _ in range(3):
                start = time.monotonic()
                check(preview.preview("Circle Print button", False)["result"] == "scheduled", "motion")
                while not guide.showing() and time.monotonic() - start < 2:
                    time.sleep(.005)
                duration = time.monotonic() - start
                check(minimum <= duration < minimum + .5, "motion timing")
                window = overlay(display, guide.child)
                check(window is not None and not window.shape_get_rectangles(shape.SK.Input).rectangles
                      and window.shape_get_rectangles(shape.SK.Bounding).rectangles, "motion window")
                check(display.get_input_focus().focus == focus, "motion focus")
                preview.discard()
                vanished(display, guide.child)
                samples.append(round(duration*1000, 1))
            print(mode, "hint through final draw ms", samples, flush=True)
    run.motion = "standard"
    with ExitStack() as stack:
        session = Session({}, run)
        stack.callback(session.close)
        session.attach(app.pid, find=True)
        guide = session.backend.guide
        for index in range(max(trials, 4)):
            request = ("Point to", "Circle", "Draw an arrow to", "Underline")[index % 4] + " Print button"
            start = time.perf_counter_ns()
            result = session.preview(request, False)
            check(result["result"] == "scheduled" and session.pending is None, "guide rejected")
            window = overlay(display, guide.child)
            check(window is not None, "no visible popup")
            took = elapsed(start)
            if index < 4:
                time.sleep(.6)
            check(not window.shape_get_rectangles(shape.SK.Input).rectangles, "click interception")
            check(window.shape_get_rectangles(shape.SK.Bounding).rectangles, "empty artwork")
            check(display.get_input_focus().focus == focus, "focus changed")
            check(reply(app, "state") == "state 1 0", "unexpected activation")
            start = time.perf_counter_ns()
            session.discard()
            vanished(display, guide.child)
            if index < trials:
                run.emit(dict(event="linux_lab", status="verified", guide_ms=took, dismiss_ms=elapsed(start)))
        print("Four guide styles, input shape, dismissal and focus verified.", flush=True)
        for change, outcome in (("duplicate-search", "ambiguous"), ("remove-search", "missing")):
            result = session.preview("Circle the search box", True)
            check(result["result"] == "scheduled" and session.pending is None, "search hint " + str(result))
            time.sleep(.25)
            check(overlay(display, guide.child), "search hint absent")
            check(reply(app, change) == "ok", "search field altered")
            vanished(display, guide.child)
            check(session.preview("Search field", True)["result"] == outcome, "unsafe search fallback")
            check(reply(app, "restore-search") == "ok", "restore fixture")
            session.discard()
        print("Search entry, duplicate, placeholder change and password decoy verified.", flush=True)
        from skyfall.linux_ink import indicator
        for expected in ("Unchecked", "Checked"):
            backend = session.backend
            check(backend.find("checkbox", "Grid").state == "found", "fixture checkbox lookup")
            check(indicator(backend.api, backend.pending[-1], {"role": "checkbox"}) == expected,
                  "unexpected AT-SPI checkbox state")
            backend.clear()
            answer = session.preview("Is the Grid checkbox checked?", True)
            check(answer["result"] == "scheduled" and answer["indicator"] == expected
                  and answer["answer"] == ("Yes, it's checked." if expected == "Checked" else "No, it's unchecked.")
                  and not session.pending and session.router is None, "checkbox answer")
            time.sleep(.25)
            check(overlay(display, guide.child), "missing initial checkbox hint")
            started = time.monotonic()
            check(reply(app, "toggle-grid") == "ok", "fixture state change")
            vanished(display, guide.child, timeout=.5)
            print(expected, "hint cleared after fixture change ms",
                  round((time.monotonic() - started)*1000, 2), flush=True)
            session.discard()
        cover = display.screen().root.create_window(box[0], box[1], 24, 24, 0, X.CopyFromParent)
        cover.map()
        display.sync()
        check(session.preview("Print button", False)["result"] == "hidden", "covered target accepted")
        cover.destroy()
        display.sync()
        check(session.preview("Print button", False)["result"] == "scheduled", "button hint")
        time.sleep(.6)
        click_through(server, display, app, xid, guide.child, box)
        print("Click passed through the pointer to the GTK fixture exactly once.", flush=True)
        check(reply(app, "move") == "ok", "move")
        vanished(display, guide.child)
        check(session.preview("Print button", False)["result"] == "scheduled", "moved target")
        check(reply(app, "rename") == "ok", "rename")
        vanished(display, guide.child)
        session.attach(app.pid)
        check(session.preview("circle tab 2", False)["result"] == "guide", "tab hint")
        check(session.pending is None and reply(app, "state") == "state 1 1", "tab changed")
        child = session.backend.guide.child
        time.sleep(.6)
        check(overlay(display, child) is not None, "tab hint vanished early")
        vanished(display, child, timeout=4)
        check(child.poll() is None, "guide crashed")
        check(session.preview("next tab", False)["result"] == "preview" and session.pending is None,
              "attempted Linux action")
        print("Occlusion, target movement, renaming, tab guidance and expiry verified.", flush=True)
    check_clients(run, display, app)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--trials", type=int, default=10)
    parser.add_argument("--evidence", action="store_true", help="print only public timing fields after success")
    args = parser.parse_args()
    if (sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/")
            or not 1 <= args.trials <= 100):
        raise SystemExit("Use a Linux lab/* checkout, non-root user and 1 to 100 trials.")
    if args.fixture:
        return fixture()
    run, status = Run(), "failed"
    try:
        with desktop() as lab:
            exercise(run, *lab, args.trials)
        status = "complete"
    finally:
        run.emit(dict(event="summary", status=status))
        run.finish(False)
        print(status, timings(run.events), flush=True)
    if args.evidence:
        samples = [public_row(r) for r in run.events if r["event"] in ("linux_lab", "control_lab")]
        print(json.dumps({"metrics": timings(samples), "samples": samples}, allow_nan=False))


if __name__ == "__main__":
    main()
