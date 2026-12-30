"""Compare repeated controls inside two independently selected GTK notebook tabs."""
from contextlib import ExitStack, closing
import json
from math import isfinite
import os
from statistics import median
import sys
import time

from benchmarks.grounding_lab import COMMIT, public, read_reference
from benchmarks.linux_lab import check, overlay, owned_server, private_x11, process, reply, vanished
from skyfall.audit import Run, branch
from skyfall.finder import scoped_target, within_request
from skyfall.ollama import ProbeError
from skyfall.session import Session

TABS = ("Recording", "Playback")
GROUPS = ("Vocals", "Drums")
CONTROLS = (("Solo", "button", "AXButton"), ("Mute", "checkbox", "AXCheckBox"))


def prompt(slot):
    title, kind, _ = CONTROLS[slot % 2]
    return f"{title} {kind} in {GROUPS[slot//2%2]} group on {TABS[slot//4]} tab"


def cases():
    for i in range(8):
        yield prompt(i), i
    for query in ("Solo button in Vocals group", "Mute checkbox in Drums group",
                  "Solo button on Playback tab", "Mute checkbox on Recording tab",
                  "Solo button in Vocals group on Remote tab", "Mute checkbox in Bass group on Playback tab",
                  "Solo checkbox in Drums group on Recording tab", "Reset button in Vocals group on Playback tab"):
        yield query, None


def fixture(reverse):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib
    win = Gtk.Window(title="Nested mixer")
    win.move(240, 118)
    layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
    win.add(layout)
    buttons, books, groups, actions = {}, {}, {}, []
    for t in ([1, 0] if reverse else [0, 1]):
        book = books[t] = Gtk.Notebook()
        pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        book.append_page(pane, Gtk.Label(label=TABS[t]))
        book.append_page(Gtk.Label(label="Other page"), Gtk.Label(label="Remote"))
        for g in ([1, 0] if reverse else [0, 1]):
            frame = groups[t, g] = Gtk.Frame(label=GROUPS[g])
            frame.get_accessible().set_name(GROUPS[g])
            row = Gtk.Box(spacing=10)
            frame.add(row)
            pane.pack_start(frame, False, False, 0)
            for c, widget in enumerate((Gtk.Button(label="Solo"), Gtk.CheckButton(label="Mute"))):
                widget.set_size_request(155, 44)
                widget.connect("clicked", lambda *_: actions.append("activation"))
                row.pack_start(widget, False, False, 0)
                buttons[4*t+2*g+c] = widget
        layout.pack_start(book, False, False, 0)
    win.show_all()
    def switched(*_):
        actions.append("switch")
    for book in books.values():
        book.connect("switch-page", switched)

    def command(*_):
        op = sys.stdin.readline().strip()
        if op == "positions":
            # Measure widget allocations directly, independently of AT-SPI names and parentage.
            _, x, y = win.get_window().get_origin()
            boxes = []
            for i in range(8):
                widget = buttons[i]
                dx, dy = widget.translate_coordinates(win, 0, 0)
                boxes.append([x+dx, y+dy, widget.get_allocated_width(), widget.get_allocated_height()])
            print(json.dumps(boxes), flush=True)
        elif op in ("duplicate", "restore"):
            groups[0, 1].get_accessible().set_name("Vocals" if op == "duplicate" else "Drums")
            print("ok", flush=True)
        elif op == "switch":
            books[0].set_current_page(1)
            print("ok", flush=True)
        elif op == "events":
            print(json.dumps(actions), flush=True)
        else:
            Gtk.main_quit()
            return False
        return True
    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, command)
    GLib.idle_add(lambda: print(win.get_window().get_xid(), flush=True))
    Gtk.main()


def trial(server, display, matcher, reverse):
    from Xlib import X
    from Xlib.ext import shape
    with ExitStack() as stack:
        app = stack.enter_context(process(sys.executable, "-m", "benchmarks.nested_lab", "--fixture", str(int(reverse))))
        xid = int(reply(app))
        owned_server(display, server)
        target = display.create_resource_object("window", xid)
        target.set_input_focus(X.RevertToParent, X.CurrentTime)
        display.sync()
        run = Run()
        run.motion = "instant"
        session = stack.enter_context(closing(Session({"safety": {"max_batch": 6}}, run)))
        deadline = time.monotonic()+5
        while True:
            try:
                session.attach(app.pid, find=True)
                finder = session.backend
                break
            except ProbeError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.08)
        boxes = json.loads(reply(app, "positions"))
        order = sorted(range(8), key=lambda i: (boxes[i][1], boxes[i][0]))
        cells = []
        for i in order:
            x, y, w, h = boxes[i]
            title, _, role = CONTROLS[i%2]
            cells.append(dict(title=title, role=role, x=x, y=y, w=w, h=h,
                              label=f"{GROUPS[i//2%2]} group {TABS[i//4]} tab"))
        names = [dict(cell, label=f"{GROUPS[i//2%2]} {TABS[i//4]}") for i, cell in zip(order, cells)]
        rows = []
        for query, expected in cases():
            start = time.monotonic()
            kind, label, within = scoped_target(within_request(query))
            match = finder.find(kind, label, within=within)
            elapsed = round((time.monotonic()-start)*1000, 3)
            actual = None
            if match.state == "found":
                rect = finder.pending[-1].get_extents(finder.api.CoordType.SCREEN)
                actual = boxes.index([rect.x, rect.y, rect.width, rect.height])
            check(match.state in ("found", "missing", "ambiguous") and actual == expected,
                  f"case {query} returned {match.state} {actual}")
            picks = []
            for candidates in (cells, names):
                guess = matcher(query, candidates)
                picks.append(next(i for i, cell in zip(order, candidates) if cell is guess[0]) if guess else None)
            rows.append([expected, actual, *picks, elapsed])

        shown = []
        def observe(index, count):
            layer = overlay(display, finder.guide.child)
            check(layer and not layer.shape_get_rectangles(shape.SK.Input).rectangles, "interactive layer")
            point = display.screen().root.translate_coords(layer, 0, 0)
            slot = (0, 5, 2, 7)[index-1]
            x, y, _, _ = boxes[slot]
            check((point.x, point.y) == (x-126, y-106), "wrong overlay")
            shown.append(slot)
        task = " then ".join("Circle "+prompt(i) for i in (0, 5, 2, 7))
        result = session.preview(task, True, progress=observe)
        check(result["result"] == "verified" and shown == [0, 5, 2, 7], "tour")
        vanished(display, finder.guide.child)
        removed = []
        for op in ("duplicate", "switch"):
            result = session.preview("Circle "+prompt(0), True)
            check(result["result"] == "scheduled" and overlay(display, finder.guide.child), "missing overlay")
            check(json.loads(reply(app, "events")) == [], "unexpected input")
            start = time.monotonic()
            check(reply(app, op) == "ok", "fixture change")
            vanished(display, finder.guide.child)
            removed.append(round((time.monotonic()-start)*1000, 3))
            session.discard()
            result = session.preview("Circle "+prompt(0), True)
            check(result["result"] == ("ambiguous" if op == "duplicate" else "missing"), "stale target")
            if op == "duplicate":
                check(reply(app, "restore") == "ok", "restore")
        check(json.loads(reply(app, "events")) == ["switch"] and display.get_input_focus().focus == target,
              "unexpected activation or focus change")
        check(not session.router and not session.pending and not session.fallback_request, "fallback")
        run.finish(False)
        return dict(order=order, rows=rows, shown=shown, removal_ms=removed, activations=0)


def score(data):
    check(data["commit"] == COMMIT and len(data["layouts"]) == 2, "reference or layouts")
    hits, refusals, times = [0, 0, 0], [0, 0, 0], []
    for n, layout in enumerate(data["layouts"]):
        order = [6, 7, 4, 5, 2, 3, 0, 1] if n else list(range(8))
        check(layout["order"] == order and layout["shown"] == [0, 5, 2, 7] and layout["activations"] == 0,
              "layout, tour or input")
        check(len(layout["removal_ms"]) == 2 and all(0 < t < 850 for t in layout["removal_ms"]), "dismissal")
        check(len(layout["rows"]) == len(list(cases())), "case count")
        for (_, expected), row in zip(cases(), layout["rows"], strict=True):
            check(len(row) == 5 and row[0] == expected and isfinite(row[-1]) and row[-1] > 0, "case")
            times.append(row[-1])
            for i, pick in enumerate(row[1:4]):
                check(pick is None or type(pick) is int and pick in order, "slot")
                counts = refusals if expected is None else hits
                counts[i] += int(pick == expected)
    return dict(hits=hits, refusals=refusals, median_ms=median(times))


def main():
    if sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/"):
        raise SystemExit("Unprivileged Linux lab only")
    if sys.argv[1:2] == ["--fixture"]:
        return fixture(bool(int(sys.argv[2])))
    matcher, entries, queries = read_reference()
    check(all(row[-1] for row in public(matcher, entries, queries)), "reference self-test")
    with private_x11() as (server, display, _):
        layouts = [trial(server, display, matcher, r) for r in (False, True)]
    data = dict(commit=COMMIT, layouts=layouts)
    print(score(data), file=sys.stderr)
    print(json.dumps(data, allow_nan=False))


if __name__ == "__main__":
    main()
