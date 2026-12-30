"""Paired, read-only checks on a stock GTK color chooser and a synthetic editing toolbar."""

import argparse
from contextlib import closing
import json
import os
import sys
import time

from benchmarks.grounding_lab import COMMIT, FIXTURE, RESOLVER, read_reference, sky
from benchmarks.linux_lab import check, overlay, owned_server, private_x11, process, reply, vanished
from skyfall.ask import Workspace
from skyfall.atspi import LinuxFinder, control_roles
from skyfall.audit import Run, branch
from skyfall.finder import parse_target
from skyfall.grounding import shortened
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session


# The English GTK3 palette has seven hue columns, two grayscale columns and three buttons.
PALETTE = tuple(tone+hue for hue in ("Blue", "Green", "Yellow", "Orange", "Red", "Purple", "Brown")
                for tone in ("Very Light ", "Light ", "", "Dark ", "Very Dark ")) + (
    "White", "Light Gray 1", "Light Gray 2", "Light Gray 3", "Light Gray 4",
    "Dark Gray 1", "Dark Gray 2", "Dark Gray 3", "Dark Gray 4", "Black", "Custom color", "Cancel", "Select")
TOOLS = ("Preferences", "Presets", "Normalize Audio", "Hue Saturation Lightness",
         "Night mode", "Night light", "Playback Speed", "Page Setup",
         "Print Preview", "Save As", "Edit Profile", "Format",
         "Reset", "Archive Message", "Delete project", "Password settings",
         "Show Gridlines", "Hide Gridlines", "Snap to Grid", "Show Guides")
LABELS = {"palette": PALETTE, "tools": TOOLS}
ROLES = {"palette": ("radio",)*45 + ("button",)*3, "tools": ("button",)*16 + ("checkbox",)*4}
AX = {"button": "AXButton", "radio": "AXRadioButton", "checkbox": "AXCheckBox"}

# Expected titles are independent of provider order. Include unsupported positive requests.
CASES = {
    "palette": (
        ("exact", "Blue", "Blue"),
        ("exact", "Dark Yellow radio button", "Dark Yellow"),
        ("exact", "Light Gray 2", "Light Gray 2"),
        ("exact", "Select button", "Select"),
        ("exact", "Very Dark Green", "Very Dark Green"),
        ("prefix", "Very light blu radio button", "Very Light Blue"),
        ("prefix", "Very dark bro radio button", "Very Dark Brown"),
        ("prefix", "custom col button", "Custom color"),
        ("prefix", "color button", "Custom color"),
        ("prefix", "whi radio button", "White"),
        ("initials", "VLG radio button", "Very Light Green"),
        ("initials", "VDP radio button", "Very Dark Purple"),
        ("typo", "Purpel radio button", "Purple"),
        ("typo", "BalcK radio button", "Black"),
        ("typo", "Ornge radio button", "Orange"),
        ("informal", "custom col", "Custom color"),
        ("informal", "the light green swatch", "Light Green"),
        ("collision", "VLB radio button", None),
        ("collision", "Dark gray radio button", None),
        ("collision", "yel radio button", None),
        ("collision", "Very dark radio button", None),
        ("wrong_role", "Custom color radio button", None),
        ("wrong_role", "White checkbox", None),
        ("absent", "Gray 5 radio button", None),
        ("absent", "ink radio button", None),
    ),
    "tools": (
        ("exact", "Presets button", "Presets"),
        ("exact", "Show Guides checkbox", "Show Guides"),
        ("exact", "PlayBack Speed", "Playback Speed"),
        ("exact", "Reset button", "Reset"),
        ("prefix", "Pref button", "Preferences"),
        ("prefix", "audio button", "Normalize Audio"),
        ("prefix", "playback spe button", "Playback Speed"),
        ("prefix", "guides checkbox", "Show Guides"),
        ("prefix", "lightness button", "Hue Saturation Lightness"),
        ("initials", "HSL button", "Hue Saturation Lightness"),
        ("initials", "STG checkbox", "Snap to Grid"),
        ("typo", "Prestes button", "Presets"),
        ("typo", "Foramt button", "Format"),
        ("typo", "Preferenes button", "Preferences"),
        ("informal", "grid snap checkbox", "Snap to Grid"),
        ("informal", "audio normalization button", "Normalize Audio"),
        ("collision", "pre button", None),
        ("collision", "night button", None),
        ("collision", "grid checkbox", None),
        ("collision", "show checkbox", None),
        ("wrong_role", "pref checkbox", None),
        ("absent", "ormat button", None),
        ("absent", "rofile button", None),
        ("absent", "pr button", None),
        ("absent", "save button", None),
        ("absent", "print button", None),
        ("excluded", "passw button", None),
        ("excluded", "project button", None),
    ),
}
# Named requests through Ask, checked independently of benchmark rows.
GUIDES = {"palette": (5, 11, 12), "tools": (5, 10, 4)}


def fixture(key, labels=LABELS, roles=ROLES):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib

    actions, buttons = [], []
    if key == "palette":
        window = Gtk.ColorChooserDialog()
        window.connect("response", lambda *_: actions.append("response"))
        window.connect("color-activated", lambda *_: actions.append("activate"))
    else:
        window = Gtk.Window(title="Synthetic editor")
        grid = Gtk.Grid(column_spacing=8, row_spacing=14)
        window.add(grid)
        for i, label in enumerate(labels[key]):
            cls = Gtk.Button if roles[key][i] == "button" else Gtk.CheckButton
            button = cls(label=label)
            button.set_size_request(194, 42)
            button.connect("clicked", lambda *_: actions.append("click"))
            grid.attach(button, i % 4, i // 4, 1, 1)
            buttons.append(button)
    window.move(120 if key == "palette" else 92, 140)
    window.show() if key == "palette" else window.show_all()
    if key == "palette":
        start = window.get_rgba()
        window.connect("notify::rgba", lambda *_: actions.append("change"))

    def command(*_):
        op = sys.stdin.readline().strip()
        if op == "state":
            unchanged = key != "palette" or window.get_rgba().equal(start)
            print(len(actions) if unchanged else -1, flush=True)
        elif op == "compete" and key == "tools":
            buttons[1].set_label("Preferred tools")
            print("ok", flush=True)
        else:
            Gtk.main_quit()
            return False
        return True

    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, command)
    GLib.idle_add(lambda: print("ready", window.get_window().get_xid(), flush=True))
    Gtk.main()


def snapshot(finder, key, titles=LABELS, expected_roles=ROLES):
    api, nodes = finder.api, []
    roles, flags = control_roles(api.Role), api.StateType
    stack = [finder.app]
    while stack:
        node = stack.pop()
        category, state = node.get_role(), node.get_state_set()
        if (node.get_process_id() != finder.pid or state.contains(flags.EDITABLE)
                or state.contains(flags.DEFUNCT) or category in (api.Role.TEXT, api.Role.ENTRY,
                api.Role.COMBO_BOX, api.Role.SPIN_BUTTON, api.Role.PASSWORD_TEXT)):
            continue
        role = roles.get(category)
        if role and state.contains(flags.ENABLED) and state.contains(flags.SHOWING):
            rect = node.get_extents(api.CoordType.SCREEN)
            nodes.append((node.path, dict(title=node.get_name(), role=AX[role], x=rect.x, y=rect.y,
                                          w=rect.width, h=rect.height)))
        if not role or role in ("tab", "menu"):
            stack.extend(node.get_child_at_index(i) for i in range(node.get_child_count()))
    check(len(nodes) == len(titles[key]) == len(set(path for path, _ in nodes)), "unexpected count")
    check({(row["title"], row["role"]) for _, row in nodes} ==
          {(title, AX[kind]) for title, kind in zip(titles[key], expected_roles[key], strict=True)}, "unexpected controls")
    return nodes


def scan_cases(key):
    for i, (group, text, _) in enumerate(CASES[key]):
        if group not in ("prefix", "initials", "typo", "collision"):
            continue
        role, name = parse_target(text)
        query = shortened(role, name)
        if query:
            yield i, role, name, query


def paired_scans(finder, key, ids, rows):
    """Alternate order. The control arm tries an exact-only scan before the same fallback."""
    samples = []
    for i, role, name, query in scan_cases(key):
        pair = []
        for modes in ((1, 2), (2, 1)):
            for scans in modes:
                start = time.perf_counter_ns()
                if scans == 2:
                    check(finder.find(role, name).state == "missing", "unexpected exact hit")
                match = finder.find(role, query)
                path = finder.pending[-1].path if match.state == "found" else None
                pair.append(elapsed(start))
                check((ids[path] if path is not None else None) == rows[i][2], "scan disagreement")
        samples.append([i, *pair])
    return samples


def observe(key, matcher, app, display, target, finder, nodes):
    from Xlib.ext import shape

    labels = LABELS[key]
    ids = {path: labels.index(cell["title"]) for path, cell in nodes}
    frame = [cell for _, cell in nodes]
    rows = []
    for group, text, expected in CASES[key]:
        started = time.perf_counter_ns()
        path = sky(finder, text)
        took = elapsed(started)
        actual = ids[path] if path is not None else None
        hit = matcher(text, frame)
        other = next(ids[p] for p, cell in nodes if cell is hit[0]) if hit else None
        rows.append([group, labels.index(expected) if expected else None, actual, other, took])
    paired = paired_scans(finder, key, ids, rows)
    check(snapshot(finder, key) == nodes, "changed fixture")
    check(reply(app, "state") == "0", "action during lookup")
    run, guides = Run(), []
    with closing(Session({"safety": {"max_batch": 6}}, run)) as session, closing(Workspace(session)) as work:
        work.connect(app.pid)
        steps = ["Circle " + CASES[key][i][1] for i in GUIDES[key]]
        tour = work.preview(" then ".join(steps), ai=True)
        check(tour.outcome == "verified" and "Possible matches" in tour.detail and work.pending is None,
              "read-only tour")
        for i, prompt in zip(GUIDES[key], steps, strict=True):
            review = work.preview(prompt, ai=True)
            check(review.outcome == "scheduled" and review.title.startswith("Possible match") and
                  work.pending is None and session.router is None, "unexpected review")
            helper = session.backend.guide.child
            time.sleep(.68)
            layer = overlay(display, helper)
            check(layer and not layer.shape_get_rectangles(shape.SK.Input).rectangles, "not click-through")
            pos = display.screen().root.translate_coords(layer, 0, 0)
            expected = CASES[key][i][2]
            matches = [cell["title"] for cell in frame if
                       (max(0, cell["x"]-126), max(0, cell["y"]-106)) == (pos.x, pos.y)]
            check(matches == [expected], "unexpected overlay placement")
            check(display.get_input_focus().focus == target, "overlay changed focus")
            guides.append(labels.index(matches[0]))
            if key == "tools" and i == GUIDES[key][-1]:
                check(reply(app, "compete") == "ok", "competing control")
                vanished(display, helper, timeout=1.45)
                check(work.preview(prompt, ai=True).outcome == "ambiguous", "lost collision")
            work.discard()
            vanished(display, helper)
        check(display.get_input_focus().focus == target and reply(app, "state") == "0", "action or focus change")
    run.finish(False)
    return dict(order=list(ids.values()), rows=rows, paired=paired, overlays=guides, tour=tour.outcome, actions=0,
                collision_cleared=key == "tools")


def trial(key, matcher, server, display):
    from Xlib import X

    with process(sys.executable, "-m", "benchmarks.short_lab", "--fixture", key) as app:
        ready, xid = reply(app).split()
        check(ready == "ready", "fixture not ready")
        owned_server(display, server)
        target = display.create_resource_object("window", int(xid))
        target.set_input_focus(X.RevertToParent, X.CurrentTime)
        display.sync()
        deadline = time.monotonic()+6
        while True:
            try:
                finder = LinuxFinder(app.pid)
                nodes = snapshot(finder, key)
                break
            except (ProbeError, RuntimeError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.12)
        with closing(finder):
            return observe(key, matcher, app, display, target, finder, nodes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", choices=LABELS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/"):
        raise SystemExit("Use the unprivileged isolated Linux guest on a lab/* branch.")
    if args.fixture:
        return fixture(args.fixture)
    matcher, _, _ = read_reference()
    result = dict(commit=COMMIT, resolver=RESOLVER, fixture=FIXTURE)
    with private_x11() as (server, display, _):
        os.environ.update(GSETTINGS_BACKEND="memory", GIO_USE_VFS="local")
        for key in LABELS:
            result[key] = trial(key, matcher, server, display)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
