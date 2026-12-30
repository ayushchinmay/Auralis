"""Qualified spoken-style menu questions on blank editors with independent path keys."""
from contextlib import closing
from hashlib import sha256
import json
import os
import sys
import time

from benchmarks.grounding_lab import COMMIT, RESOLVER, public, read_reference
from benchmarks.linux_lab import check, overlay, owned_server, private_x11, process, vanished
from benchmarks.menu_pairs import snapshot
from skyfall.ask import Workspace
from skyfall.atspi import LinuxFinder
from skyfall.audit import Run, branch
from skyfall.session import Session


# Each of the last four paths uses an existing leaf in the wrong branch.
PATHS = {
    "geany": (
        "File/Open", "Project/Open", "File/Properties", "Project/Properties",
        "Document/Indent Type/Detect from Content", "Document/Indent Width/Detect from Content",
        "File/Reload As/Unicode", "Document/Set Encoding/Unicode",
        "Edit/Open", "View/Properties", "Edit/Format/Unicode", "File/Reload As/Detect from Content",
    ),
    "mousepad": (
        "View/Line Numbers", "View/Fullscreen", "File/New Window", "File/New",
        "Edit/Paste Special/Paste as Column", "View/Color Scheme/Solarized Dark",
        "Edit/Convert/To Title Case", "Edit/Move/One Line Up",
        "File/Line Numbers", "View/New", "Edit/Move/To Title Case", "Edit/Convert/One Line Up",
    ),
}


def question(path):
    parent = path[0] + " menu" if len(path) == 2 else path[1] + " submenu of " + path[0]
    return f"Where is {path[-1]} in the {parent}?"


def measure(editor):
    from Xlib import X
    from Xlib.ext import shape
    matcher, fixture, queries = read_reference()
    public(matcher, fixture, queries)
    run = Run()
    run.motion = "instant"
    with private_x11() as (server, display, stack):
        app = stack.enter_context(process("/usr/bin/" + editor, *(["-i"] if editor == "geany" else [])))
        time.sleep(1)
        owned_server(display, server)
        window = overlay(display, app)
        check(window is not None and app.poll() is None, "editor unavailable")
        window.set_input_focus(X.RevertToParent, X.CurrentTime)
        display.sync()
        finder = stack.enter_context(closing(LinuxFinder(app.pid)))
        paths = snapshot(finder)
        entries = [dict(title=p[-1], label=" ".join(p[:-1]),
                        role="AXMenuBarItem" if len(p) == 1 else "AXMenuItem") for p in paths]

        def pick(query):
            result = matcher(query, entries)
            return next(i for i, item in enumerate(entries) if result[0] is item) if result else None

        session = stack.enter_context(closing(Session({"safety": {"max_batch": 8}}, run)))
        work = stack.enter_context(closing(Workspace(session)))
        work.connect(app.pid)
        rows = []
        for i, raw in enumerate(PATHS[editor]):
            path = tuple(raw.split("/"))
            check(paths.count(path) == int(i < 8) and path[:-1] in paths
                  and any(p[-1] == path[-1] for p in paths), "unexpected editor layout " + raw)
            target = paths.index(path) if i < 8 else None
            text = question(path)
            direct, compact = pick(text), pick(" ".join(reversed(path)))
            start = time.perf_counter()
            review = work.preview(text)
            check(not work.pending and not session.pending and not session.router, "unexpected action")
            actual = None
            if review.title == "Menu path":
                breadcrumb = tuple(review.detail.splitlines()[0].split("  ·  ")[0].split(" → "))
                actual = paths.index(breadcrumb)
            drawn = review.outcome == "scheduled"
            if drawn:
                guide = session.backend.guide
                while not guide.showing():
                    check(time.perf_counter() - start < 4, "draw timeout")
                    time.sleep(.002)
                layer = overlay(display, guide.child)
                check(layer is not None and not layer.shape_get_rectangles(shape.SK.Input).rectangles
                      and layer.shape_get_rectangles(shape.SK.Bounding).rectangles, "overlay shape")
            ms = round((time.perf_counter() - start)*1000, 3)
            check(display.get_input_focus().focus == window, "focus changed")
            rows.append([target, actual, direct, compact, drawn, review.outcome, ms])
            work.discard()
            if drawn:
                vanished(display, guide.child)
        check(snapshot(finder) == paths, "menu changed")
        result = dict(editor=editor, commit=COMMIT, resolver=RESOLVER, count=len(paths),
                      layout=sha256(json.dumps(paths).encode()).hexdigest(), rows=rows)
    run.finish(False)
    print(json.dumps(result))


if __name__ == "__main__":
    if (sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/")
            or len(sys.argv) != 2 or sys.argv[1] not in PATHS):
        raise SystemExit("Use a non-root Linux lab checkout with geany or mousepad.")
    measure(sys.argv[1])
