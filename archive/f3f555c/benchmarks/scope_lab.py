"""Named container grounding in a lab-owned GTK window under a private X server."""
from contextlib import closing, ExitStack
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


ROWS = (("Vocals group", "Solo", "Normalize"), ("Drums group", "Solo", "Reverse"),
        ("Formatting toolbar", "Align", "Reset"), ("Home tab", "Align", "Paste"))


def fixture(reverse):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib
    win = Gtk.Window(title="Local mixer")
    win.move(230, 130)
    layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
    win.add(layout)
    actions, groups = [], []
    for index in ([1, 0, 2, 3] if reverse else range(4)):
        location, *titles = ROWS[index]
        name, kind = location.split()
        row = Gtk.Box(spacing=12)
        if kind == "group":
            parent = Gtk.Frame(label=name)
            parent.add(row)
            groups.append(parent)
        elif kind == "toolbar":
            parent = Gtk.Toolbar()
            item = Gtk.ToolItem()
            item.add(row)
            parent.insert(item, -1)
        else:
            parent = Gtk.Notebook()
            parent.append_page(row, Gtk.Label(label=name))
            parent.append_page(Gtk.Button(label="Hidden"), Gtk.Label(label="Remote"))
            tabs = parent
        if kind != "tab":
            parent.get_accessible().set_name(name)
        for title in titles:
            control = Gtk.Button(label=title)
            control.set_size_request(175, 44)
            control.connect("clicked", lambda *_: actions.append(1))
            row.pack_start(control, False, False, 0)
        layout.pack_start(parent, False, False, 0)
    win.show_all()
    tabs.connect("switch-page", lambda *_: actions.append(1))

    def command(*_):
        op = sys.stdin.readline().strip()
        if op == "state":
            print(len(actions), flush=True)
        elif op in ("rename", "duplicate", "restore"):
            groups[int(reverse)].get_accessible().set_name(
                {"rename": "Bass", "duplicate": "Drums", "restore": "Vocals"}[op])
            print("ok", flush=True)
        else:
            Gtk.main_quit()
            return False
        return True
    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, command)
    GLib.idle_add(lambda: print("ready", win.get_window().get_xid(), flush=True))
    Gtk.main()


def snapshot(finder, reverse):
    """Identify fixture slots by screen order independently of the query and returned hierarchy."""
    stack, nodes = [finder.app], []
    api = finder.api
    while stack:
        node = stack.pop()
        check(node.get_process_id() == finder.pid, "unexpected owner")
        if node.get_role() == api.Role.PUSH_BUTTON and node.get_state_set().contains(api.StateType.SHOWING):
            r = node.get_extents(api.CoordType.SCREEN)
            nodes.append((node.path, dict(role="AXButton", title=node.get_name(), x=r.x, y=r.y,
                                          w=r.width, h=r.height)))
        else:
            stack.extend(node.get_child_at_index(i) for i in range(node.get_child_count()))
    nodes.sort(key=lambda item: (item[1]["y"], item[1]["x"]))
    check(len(nodes) == 8, "button count %d" % len(nodes))
    order = [2, 3, 0, 1, 4, 5, 6, 7] if reverse else list(range(8))
    for slot, (_, cell) in zip(order, nodes):
        check(cell["title"] == ROWS[slot//2][1+slot%2], "layout")
    return nodes, order


def cases():
    for i, (parent, *labels) in enumerate(ROWS):
        for j, label in enumerate(labels):
            yield label+" button in the "+parent, 2*i+j
    for i in (1, 3, 5, 7):
        yield ROWS[i//2][2]+" button", i
    for label in ("Solo button", "Align button", "Solo button in Bass group",
                  "Normalize button in Drums group", "Align button in Home toolbar",
                  "Hidden button on Remote tab", "Absent button in Formatting toolbar"):
        yield label, None


def run_layout(reverse, matcher, server, display):
    from Xlib import X
    from Xlib.ext import shape
    with ExitStack() as stack:
        app = stack.enter_context(process(sys.executable, "-m", "benchmarks.scope_lab", "--fixture", str(int(reverse))))
        ready, xid = reply(app).split()
        check(ready == "ready", "startup")
        owned_server(display, server)
        target = display.create_resource_object("window", int(xid))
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
                nodes, order = snapshot(finder, reverse)
                break
            except (ProbeError, RuntimeError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.08)
        slots = {path: slot for (path, _), slot in zip(nodes, order)}
        frame = [cell for _, cell in nodes]
        enriched = [dict(cell, label=ROWS[slot//2][0]) for cell, slot in zip(frame, order)]
        results = []
        for query, expected in cases():
            start = time.monotonic()
            if match := within_request(query):
                kind, label, within = scoped_target(match)
                hit = finder.find(kind, label, within=within)
            else:
                hit = finder.find("button", query.removesuffix(" button"))
            took = round(1000*(time.monotonic()-start), 3)
            actual = slots[finder.pending[-1].path] if hit.state == "found" else None
            check(hit.state in ("found", "missing", "ambiguous") and actual == expected,
                  "lookup %s returned %s %s" % (query, hit.state, actual))
            picks = []
            for cells in (frame, enriched):
                guess = matcher(query, cells)
                picks.append(next(slot for slot, cell in zip(order, cells) if cell is guess[0]) if guess else None)
            results.append([expected, actual, *picks, took])

        shown = []
        def observe(index, count):
            layer = overlay(display, finder.guide.child)
            check(layer and not layer.shape_get_rectangles(shape.SK.Input).rectangles, "interactive layer")
            point = display.screen().root.translate_coords(layer, 0, 0)
            slot = (0, 2, 4, 6)[index-1]
            box = frame[order.index(slot)]
            check((point.x, point.y) == (box["x"]-126, box["y"]-106), "wrong layer position")
            shown.append(slot)
        task = ("Circle Solo in Vocals group then point to Solo in Drums group then "
                "underline Align button in Formatting toolbar then circle Align button on Home tab")
        result = session.preview(task, True, progress=observe)
        check(result["result"] == "verified" and shown == [0, 2, 4, 6] and not session.router, "tour")
        vanished(display, finder.guide.child)
        removed = []
        for op, parent in (("rename", "Vocals"), ("duplicate", "Drums")):
            result = session.preview("Circle Solo in "+parent+" group", True)
            check(result["result"] == "scheduled" and overlay(display, finder.guide.child), "missing overlay")
            start = time.monotonic()
            check(reply(app, op) == "ok", "change")
            vanished(display, finder.guide.child)
            removed.append(round(1000*(time.monotonic()-start), 3))
            check(reply(app, "restore") == "ok", "restore")
            session.discard()
        check(display.get_input_focus().focus == target and reply(app, "state") == "0", "activation")
        run.finish(False)
        return dict(order=order, rows=results, shown=shown, removal_ms=removed, actions=0)


def score(data):
    check(data["commit"] == COMMIT and len(data["layouts"]) == 2, "reference or layout count")
    times = []
    hits = [0, 0, 0]
    refusals = [0, 0, 0]
    for n, layout in enumerate(data["layouts"]):
        order = [2, 3, 0, 1, 4, 5, 6, 7] if n else list(range(8))
        check(layout["order"] == order and layout["actions"] == 0 and layout["shown"] == [0, 2, 4, 6],
              "layout, actions or overlay order")
        check(len(layout["removal_ms"]) == 2 and all(0 <= t < 850 for t in layout["removal_ms"]),
              "stale overlay")
        check(len(layout["rows"]) == len(list(cases())), "case count")
        for (_, expected), row in zip(cases(), layout["rows"], strict=True):
            check(len(row) == 5 and row[0] == expected and isfinite(row[-1]) and row[-1] >= 0, "case")
            times.append(row[-1])
            for i, picked in enumerate(row[1:4]):
                check(picked is None or type(picked) is int and picked in order, "invalid slot")
                counts = refusals if expected is None else hits
                counts[i] += int(picked == expected)
    return dict(hits=hits, refusals=refusals, median_ms=median(times))


def main():
    if sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/"):
        raise SystemExit("Unprivileged Linux lab only")
    if sys.argv[1:2] == ["--fixture"]:
        return fixture(bool(int(sys.argv[2])))
    matcher, entries, queries = read_reference()
    check(all(row[-1] for row in public(matcher, entries, queries)), "reference self-test")
    with private_x11() as (server, display, _):
        layouts = [run_layout(r, matcher, server, display) for r in (False, True)]
    data = dict(commit=COMMIT, layouts=layouts)
    print(score(data), file=sys.stderr)
    print(json.dumps(data, allow_nan=False))


if __name__ == "__main__":
    main()
