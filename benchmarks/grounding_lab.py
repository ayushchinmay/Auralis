"""Paired control grounding with a public fixture and three live private GTK grids."""

import argparse
import ast
from contextlib import closing, ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import time
from types import SimpleNamespace

from benchmarks.linux_lab import check, overlay, owned_server, private_x11, process, reply, vanished
from skyfall import grounding
from skyfall.ask import Workspace
from skyfall.atspi import LinuxFinder
from skyfall.audit import Run, branch
from skyfall.finder import lookup, parse_target
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session


COMMIT = "855d3eeb535fd69f07bb223c2dac695e5e71addf"
RESOLVER = "37c34edc5fb58eaa715531f3b3296ecabd8dea26b17d784c1872ab6b229812bd"
FIXTURE = "3d189cc465508183e28af91987a991bcbe774999a536b6df54b5431367514866"
GRIDS = (
    ("Export", "Print", "preview", "Grid", "Settings"),
    ("Duplicate", "Zoom", "controls", "Guides", "History"),
    ("Bookmark", "Color", "palette", "Rulers", "Layout"),
)
ORDERS = (tuple(range(9)), tuple(reversed(range(9))), (3, 2, 8, 1, 5, 0, 7, 4, 6))


def layout(n):
    repeated, center, suffix, check_label, right = GRIDS[n]
    # A, C, G and I are four buttons with the same name. H is a namesake checkbox.
    return ((repeated, center, repeated, center+" "+suffix, check_label, right, repeated, repeated, repeated),
            ("button", "button", "button", "button", "checkbox", "button", "button", "checkbox", "button"))


def cases(n):
    """Expected row-major slots are fixed by construction, independent of tree order or search."""
    repeated, center, suffix, check_label, right = GRIDS[n]
    return [
        ("exact", f"the {center} button", 1),
        ("exact", f"{center} {suffix} button", 3),
        ("exact", f"{check_label} checkbox", 4),
        ("exact", f"{right} button", 5),
        ("exact", f"{repeated} checkbox", 7),
        ("ordinal", f"first {repeated} button", 0),
        ("ordinal", f"the second {repeated} button", 2),
        ("ordinal", f"third {repeated} button", 6),
        ("ordinal", f"4th {repeated} button", 8),
        ("ordinal", f"last {repeated} button", 8),
        ("relative", f"{repeated} button left of {center}", 0),
        ("relative", f"{repeated} button to the right of the {center} button", 2),
        ("relative", f"{repeated} button above {center} {suffix}", 0),
        ("relative", f"{repeated} button below {center} {suffix}", 6),
        ("relative", f"{repeated} button above {right}", 2),
        ("relative", f"{repeated} button below {right}", 8),
        ("loose", f"{suffix} button", 3),
        ("loose", f"{right[:3]} button", 5),
        ("loose", f"{check_label[:3]} checkbox", 4),
        ("refuse", f"{repeated} button", None),
        ("refuse", f"{repeated}", None),
        ("refuse", f"fifth {repeated} button", None),
        ("refuse", f"{center} checkbox", None),
        ("refuse", "Unlisted button", None),
    ]


def read_reference():
    """Accept only the inspected UTF-8 slices. Never import or run a full third-party package."""
    source, tests = Path("resolver.txt").read_bytes(), Path("fixture.txt").read_bytes()
    check(sha256(source).hexdigest() == RESOLVER and sha256(tests).hexdigest() == FIXTURE, "reference mismatch")
    parsed = ast.parse(source)
    parsed.body = [node for node in parsed.body if isinstance(node, (ast.Assign, ast.AnnAssign, ast.FunctionDef))]
    namespace = {"re": re, "__builtins__": {k: getattr(__import__("builtins"), k) for k in
                 ("list", "set", "str", "dict", "tuple", "float", "int", "bool", "len", "next", "sum",
                  "any", "max", "min", "round", "sorted")}}
    exec(compile(parsed, "<pinned-resolver>", "exec"), namespace)
    assignment, test = ast.parse(tests).body
    rows = [{kw.arg: ast.literal_eval(kw.value) for kw in node.keywords} for node in assignment.value.elts]
    queries = [(ast.literal_eval(node.test.left.args[0]), ast.literal_eval(node.test.comparators[0]))
               for node in test.body if isinstance(node, ast.Assert)]
    check(len(rows) == 7 and len(queries) == 6, "reference fixture")
    return namespace["match_ax"], rows, queries


def sky(finder, text):
    query = grounding.parse(text)
    kind, name = (query.kind, query) if query else parse_target(text)
    match = lookup(finder, kind, name, lambda: None, allow_short='"' not in text)
    return finder.pending[-1].path if match.state == "found" else None


def recorded(rows):
    """Adapt the external fixture's role/name/geometry to the same AT-SPI accessors."""
    roles = SimpleNamespace(PUSH_BUTTON="AXButton", TEXT="AXStaticText", ENTRY="AXTextField",
                            CHECK_BOX="AXCheckBox", RADIO_BUTTON="AXRadioButton", MENU_ITEM="AXMenuItem",
                            LINK="AXLink", PAGE_TAB="AXTab", PASSWORD_TEXT="AXSecureTextField",
                            COMBO_BOX="AXComboBox", SPIN_BUTTON="AXSpinButton")
    flags = SimpleNamespace(EDITABLE=1, DEFUNCT=2, ENABLED=3, SHOWING=4, SINGLE_LINE=5, MULTI_LINE=6)

    def node(info, children):
        # AXTextField maps to a single-line editable entry. Expose only the fixture's actual placeholder.
        states = (1, 3, 4, 5) if info.get("role") == roles.ENTRY else (3, 4)
        def attributes():
            check(info.get("role") == roles.ENTRY, "unexpected attribute read")
            return {"placeholder-text": info.get("placeholder")}
        def name():
            check(info.get("role") == roles.PUSH_BUTTON, "unexpected field read")
            return info.get("title") or info.get("label")
        return SimpleNamespace(path=info.get("id"), get_child_count=lambda: len(children),
            get_child_at_index=children.__getitem__, get_process_id=lambda: 111, get_name=name,
            get_role=lambda: info.get("role"), get_state_set=lambda: SimpleNamespace(contains=states.__contains__),
            get_attributes=attributes,
            get_extents=lambda _: SimpleNamespace(x=info["x"], y=info["y"], width=info["w"], height=info["h"]))
    root = node({}, [node({}, [node(row, []) for row in rows])])
    api = SimpleNamespace(Role=roles, StateType=flags, CoordType=SimpleNamespace(SCREEN=0), get_desktop=lambda _: root)
    return LinuxFinder(111, api=api)


def public(matcher, rows, queries):
    result = []
    finder = recorded(rows)
    for text, expected in queries:
        guess = matcher(text, rows)
        original = guess[0].get("id") if guess else None
        check(original == expected and (expected is not None or guess is None), "upstream self-test failed")
        actual = sky(finder, text)
        result.append([expected is not None, actual == expected, original == expected])
    return result


def fixture(n):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib
    win = Gtk.Window(title="Synthetic toolbar")
    win.move(175, 170)
    grid = Gtk.Grid(column_spacing=16, row_spacing=18)
    grid.set_border_width(20)
    win.add(grid)
    labels, roles = layout(n)
    widgets, actions = {}, []
    for slot in ORDERS[n]:
        cls = Gtk.Button if roles[slot] == "button" else Gtk.CheckButton
        button = cls(label=labels[slot])
        button.set_size_request(175, 46)
        button.connect("clicked", lambda *_: actions.append(1))
        grid.attach(button, slot % 3, slot // 3, 1, 1)
        widgets[slot] = button
    win.show_all()
    def command(*_):
        op = sys.stdin.readline().strip()
        if op == "state":
            print(len(actions), flush=True)
        elif op in ("change", "earlier", "restore"):
            slot = 1 if op == "change" else 0
            widgets[slot].set_label(labels[slot] if op == "restore" else "Replacement")
            print("ok", flush=True)
        else:
            Gtk.main_quit()
            return False
        return True
    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, command)
    GLib.idle_add(lambda: print("ready", win.get_window().get_xid(), flush=True))
    Gtk.main()


def snapshot(finder, n):
    """Use all nine GTK controls. Derive the answer key by row and column, never from search results."""
    api = finder.api
    nodes = []
    stack = [finder.app]
    while stack:
        node = stack.pop()
        role = node.get_role()
        if role in (api.Role.PUSH_BUTTON, api.Role.CHECK_BOX):
            rect = node.get_extents(api.CoordType.SCREEN)
            nodes.append((node.path, dict(title=node.get_name(), role="AXButton" if role == api.Role.PUSH_BUTTON
                                         else "AXCheckBox", x=rect.x, y=rect.y, w=rect.width, h=rect.height)))
        else:
            stack.extend(node.get_child_at_index(i) for i in range(node.get_child_count()))
    check(len(nodes) == 9, "grid not ready")
    horizontal = sorted({item["x"] for _, item in nodes})
    vertical = sorted({item["y"] for _, item in nodes})
    check(len(horizontal) == len(vertical) == 3, "layout")
    labels, roles = layout(n)
    ids = {}
    for path, row in nodes:
        slot = vertical.index(row["y"])*3 + horizontal.index(row["x"])
        check(row["title"] == labels[slot] and (row["role"] == "AXButton") == (roles[slot] == "button"),
              "wrong fixture identity")
        ids[path] = slot
    check(set(ids.values()) == set(range(9)), "missing cell")
    return nodes, ids


def grid_trial(n, matcher, server, display):
    from Xlib import X
    from Xlib.ext import shape
    with ExitStack() as stack:
        app = stack.enter_context(process(sys.executable, "-m", "benchmarks.grounding_lab", "--fixture", str(n)))
        ready, xid = reply(app).split()
        check(ready == "ready", "fixture startup")
        owned_server(display, server)
        target = display.create_resource_object("window", int(xid))
        target.set_input_focus(X.RevertToParent, X.CurrentTime)
        display.sync()
        deadline = time.monotonic()+5
        while True:
            try:
                finder = LinuxFinder(app.pid)
                nodes, slots = snapshot(finder, n)
                break
            except (ProbeError, RuntimeError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.08)
        stack.enter_context(closing(finder))
        frame = [c for _, c in nodes]
        results = []
        for group, text, expected in cases(n):
            start = time.perf_counter_ns()
            path = sky(finder, text)
            took = elapsed(start)
            actual = slots[path] if path is not None else None
            guess = matcher(text, frame)
            other = next(slots[p] for p, cell in nodes if cell is guess[0]) if guess else None
            results.append([group, expected, actual, other, took])
        check(snapshot(finder, n) == (nodes, slots), "grid changed during comparison")
        run = Run()
        with closing(Session({"safety": {"max_batch": 8}}, run)) as session, closing(Workspace(session)) as work:
            work.connect(app.pid)
            first, second = cases(n)[6][1], cases(n)[15][1]
            tour = work.preview(f"Circle {first} then underline the {second}", ai=True)
            check(tour.outcome == "verified" and tour.kind == "find" and work.pending is None
                  and session.router is None, "positional walkthrough")
        run.finish(False)
        # Examine displayed hints independently, before any content changes.
        shown, cleared = [], []
        for index in (6, 10, 15, 11):
            _, query, expected = cases(n)[index]
            actual = slots[sky(finder, query)]
            check(actual == expected, "wrong overlay target")
            check(finder.show("ring") == "scheduled", "overlay unavailable")
            time.sleep(.7)
            layer = overlay(display, finder.guide.child)
            check(layer and not layer.shape_get_rectangles(shape.SK.Input).rectangles, "non-passive overlay")
            box = next(c for p, c in nodes if slots[p] == expected)
            absolute = display.screen().root.translate_coords(layer, 0, 0)
            check((absolute.x, absolute.y) == (box["x"]-126, box["y"]-106), "incorrect overlay placement")
            shown.append(actual)
            if index in (6, 11):
                operation = "change" if index == 11 else "earlier"
                check(reply(app, operation) == "ok", "label change")
                vanished(display, finder.guide.child, timeout=1.3)
                cleared.append(operation)
                if index == 6:
                    check(reply(app, "restore") == "ok", "restore duplicate")
            finder.clear()
            vanished(display, finder.guide.child)
        check(display.get_input_focus().focus == target and reply(app, "state") == "0", "unexpected action")
        return {"order": [slots[p] for p, _ in nodes], "rows": results, "overlays": shown,
                "cleared": cleared, "tour": tour.outcome, "actions": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=int, choices=range(len(GRIDS)), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/"):
        raise SystemExit("Run unprivileged in an isolated Linux guest on a lab/* branch.")
    if args.fixture is not None:
        return fixture(args.fixture)
    matcher, rows, queries = read_reference()
    result = dict(commit=COMMIT, resolver=RESOLVER, fixture=FIXTURE, upstream=public(matcher, rows, queries))
    print("Public cases", result["upstream"], file=sys.stderr, flush=True)
    with private_x11() as (server, display, _):
        result["grids"] = [grid_trial(n, matcher, server, display) for n in range(len(GRIDS))]
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
