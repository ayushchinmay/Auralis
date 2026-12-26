"""Live local labels over a fixed two-task test pipe to an isolated Linux desktop."""

from contextlib import closing
import json
import os
from pathlib import Path
import sys
import time

from benchmarks.linux_lab import check, overlay, owned_server, private_x11, process, reply, vanished
from benchmarks.takeover_lab import inject
from skyfall import meaning
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session


TASKS = (
    ("Circle audio normalization button then underline the speed of playback then draw an arrow to image resizing",
     ("audio normalization", "image resizing"), (0, 1, 2)),
    ("Circle Print then draw an arrow to left rotation then underline right rotation then point to switch to full screen",
     ("left rotation", "right rotation", "switch to full screen"), (6, 3, 4, 5)),
)
ORDER = (0, 1, 0, 0, 0)


def serve(child):
    """Host end. Guest can only request the next predefined set of synthetic names."""
    if not branch().startswith("lab/"):
        raise RuntimeError("lab only")
    run = Run()
    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        session._infer(lambda router: meaning.infer(router, ("unspecified toolbar control",)))
        for expected in ORDER:
            line = child.stdout.readline(120)
            check(line.strip() == f"skyfall-request {expected}".encode(), "unexpected lab request")
            phrases = TASKS[expected][1]
            values = session._infer(lambda router: router.labels(meaning.prompt(phrases), len(phrases)))
            child.stdin.write(json.dumps(values).encode("ascii") + b"\n")
            child.stdin.flush()
        line = child.stdout.readline(2048)
        check(line.startswith(b"skyfall-result "), "guest failed")
        result = json.loads(line[15:])
        check(child.wait(timeout=10) == 0, "guest failed")
    result["probes"] = [e for e in run.events if e["event"] == "probe"]
    run.finish(False)
    print(json.dumps(result, allow_nan=False))


class Relay:
    def __init__(self):
        self.times = []
        self.interrupt = None

    def labels(self, prompt, count):
        index = ORDER[len(self.times)]
        phrases = TASKS[index][1]
        check(prompt == meaning.prompt(phrases) and count == len(phrases), "unexpected model input")
        start = time.perf_counter_ns()
        print("skyfall-request", index, flush=True)
        if self.interrupt:
            time.sleep(.06)
            self.interrupt()
        line = sys.stdin.readline(2048)
        self.times.append(elapsed(start))
        values = json.loads(line)
        check(type(values) is list and len(values) == count, "invalid response")
        return tuple(values)


def fixture():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk
    window = Gtk.Window(title="Open Computer Use studio fixture")
    window.move(175, 170)
    grid = Gtk.Grid(column_spacing=16, row_spacing=18)
    grid.set_border_width(20)
    window.add(grid)
    buttons, clicks = [], []
    for i, name in enumerate(("Normalize Audio", "Playback Speed", "Resize Image", "Rotate Left",
                              "Rotate Right", "Full Screen", "Print", "Track Volume", "Loop Region")):
        button = Gtk.Button(label=name)
        button.set_size_request(175, 46)
        button.connect("clicked", lambda *_: clicks.append(1))
        grid.attach(button, i % 3, i // 3, 1, 1)
        buttons.append(button)
    window.show_all()

    def command(*_):
        value = sys.stdin.readline().strip()
        if value == "state":
            print(len(clicks), flush=True)
        elif value == "duplicate":
            buttons[-1].set_label("Normalize Audio")
            print("ok", flush=True)
        else:
            Gtk.main_quit()
            return False
        return True

    def ready():
        x, y = window.get_position()
        boxes = [(x + b.get_allocation().x, y + b.get_allocation().y) for b in buttons]
        print(json.dumps([window.get_window().get_xid(), boxes]), flush=True)
    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, command)
    GLib.idle_add(ready)
    Gtk.main()


def exercise(run, server, display, app):
    from Xlib import X
    from Xlib.ext import shape

    owned_server(display, server)
    xid, boxes = json.loads(reply(app))
    target = display.create_resource_object("window", xid)
    target.set_input_focus(X.RevertToParent, X.CurrentTime)
    display.sync()
    relay = Relay()
    with closing(Session(load_config(Path("config.yaml")), run)) as session, closing(Workspace(session)) as work:
        end = time.monotonic() + 6
        while True:
            try:
                work.connect(app.pid)
                check(work.preview(TASKS[0][0]).outcome == "missing", "unexpected direct match")
                break
            except ProbeError as error:
                if time.monotonic() >= end or str(error) not in ("tabs_window", "control_provider"):
                    raise
                time.sleep(.08)
        session.router = relay
        finder = session.backend
        mapped, stops = [], []
        for n, mode in enumerate(("normal", "mixed", "waiting", "visible", "duplicate")):
            task, _, slots = TASKS[ORDER[n]]
            trace, inputs = [], []
            started = time.perf_counter_ns()

            def interrupt():
                inputs.append(time.perf_counter_ns())
                inject(server, display, "motion", n+1)

            def observe(i, total):
                check(total == len(slots) and i == len(trace)+1 and len(relay.times) == n+1, "sequence")
                layer = overlay(display, finder.guide.child)
                check(layer and not layer.shape_get_rectangles(shape.SK.Input).rectangles, "input shape")
                check(display.get_input_focus().focus == target, "lost focus")
                pos = display.screen().root.translate_coords(layer, 0, 0)
                check([pos.x + 126, pos.y + 106] == boxes[slots[i-1]], "wrong target")
                trace.append(elapsed(started))
                if mode == "visible":
                    interrupt()
                if mode == "duplicate":
                    check(reply(app, "duplicate") == "ok", "fixture")

            relay.interrupt = interrupt if mode == "waiting" else None
            try:
                result = work.preview(task, ai=True, progress=observe)
                if mode == "duplicate":
                    check(result.outcome == "stale" and len(trace) == 1, "duplicate ignored")
                else:
                    check(result.outcome == "verified" and result.inferred and len(trace) == len(slots),
                          "incomplete guidance")
                    mapped.append(trace)
            except ProbeError as error:
                check(str(error) == "tabs_cancelled" and len(inputs) == 1 and len(trace) == int(mode == "visible"),
                      "wrong interruption")
                vanished(display, finder.guide.child)
                stops.append(elapsed(inputs[0]))
                if mode == "waiting":
                    # Wait outside the stop timer. The lab pipe itself cannot interrupt the host.
                    session.release_model()
                    session.router = relay
            vanished(display, finder.guide.child)
            check(work.pending is None and session.pending is None and reply(app, "state") == "0"
                  and display.get_input_focus().focus == target, "action, ticket or focus changed")
        check(len(relay.times) == 5 and len(stops) == len(mapped) == 2, "missing trials")
    return dict(mapped_ms=mapped, relay_ms=relay.times, cancel_return_ms=stops, duplicate="stale", activations=0)


def main():
    if sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/"):
        raise SystemExit("Run only in an unprivileged isolated Linux lab.")
    if sys.argv[1:] == ["--fixture"]:
        fixture()
        return
    if sys.argv[1:] != ["--pipe"]:
        raise SystemExit("Requires the fixed task pipe from serve().")
    run = Run()
    with private_x11() as (server, display, stack):
        app = stack.enter_context(process(sys.executable, "-m", "benchmarks.meaning_tour", "--fixture"))
        result = exercise(run, server, display, app)
    run.finish(False)
    print("skyfall-result", json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
