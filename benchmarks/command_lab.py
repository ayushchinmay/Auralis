"""Compare command descriptions against the pinned matcher on one live GTK toolbar."""
from contextlib import closing
import json
import os
import sys
import time

from benchmarks.grounding_lab import COMMIT, read_reference, sky, public
from benchmarks.linux_lab import check, overlay, owned_server, private_x11, process, reply, vanished
from benchmarks.short_lab import fixture, snapshot
from skyfall.ask import Workspace
from skyfall.atspi import LinuxFinder
from skyfall.audit import Run, branch
from skyfall.ollama import ProbeError
from skyfall.session import Session


TITLES = {"editor": ("Undo", "Redo", "Print", "Print Preview", "Zoom In", "Zoom Out", "Save", "Save As",
                     "Settings", "Help", "Search", "Replace", "Previous", "Next", "Copy", "Paste")}
ROLES = {"editor": ("button",)*16}
CASES = [
    ("describe", "how do i enlarge my document", "Zoom In"),
    ("describe", "shrink this view", "Zoom Out"),
    ("describe", "where can i undo my previous action", "Undo"),
    ("describe", "button to reapply the change i undid", "Redo"),
    ("describe", "make a hard copy of the page", "Print"),
    ("describe", "preserve these edits to disk", "Save"),
    ("describe", "program preferences", "Settings"),
    ("describe", "where to consult the documentation", "Help"),
    ("describe", "look for a phrase in this document", "Search"),
    ("unsupported", "magnify the page without changing zoom", None),
    ("unsupported", "make a hard copy of the selection", None),
    ("unsupported", "undo my last two changes", None),
    ("unsupported", "save these changes as a template", None),
    ("unsupported", "search or replace a word", None),
    ("unsupported", "where can i configure the password", None),
    ("unsupported", "shrink the photo permanently", None),
    ("unsupported", "print this and close", None),
    ("unsupported", "app preferences for another user", None),
] + [("exact", name, name) for name in TITLES["editor"]]


def observe(matcher, app, display, target, finder, nodes):
    from Xlib.ext import shape
    labels = TITLES["editor"]
    ids = {path: labels.index(cell["title"]) for path, cell in nodes}
    frame = [cell for _, cell in nodes]
    rows = []
    for group, text, expected in CASES:
        path = sky(finder, text)
        hit = matcher(text, frame)
        other = labels.index(hit[0]["title"]) if hit else None
        rows.append([group, labels.index(expected) if expected else None, ids.get(path), other])
    check(snapshot(finder, "editor", TITLES, ROLES) == nodes, "unstable fixture")
    run = Run()
    guides = []
    with closing(Session({"safety": {"max_batch": 6}}, run)) as session, closing(Workspace(session)) as work:
        work.connect(app.pid)
        tasks = ["Circle " + CASES[i][1] for i in (0, 4, 8)]
        tour = work.preview(" then ".join(tasks), ai=False)
        check(tour.outcome == "verified" and "Possible matches" in tour.detail, "tour")
        for task, i in zip(tasks, (0, 4, 8), strict=True):
            review = work.preview(task, ai=False)
            check(review.outcome == "scheduled" and not review.inferred and work.pending is None
                  and session.router is None and session.to_review is None, "unexpected authority")
            helper = session.backend.guide.child
            time.sleep(.68)
            layer = overlay(display, helper)
            check(layer and not layer.shape_get_rectangles(shape.SK.Input).rectangles, "click-through")
            pos = display.screen().root.translate_coords(layer, 0, 0)
            matches = [cell["title"] for cell in frame if
                       (max(0, cell["x"]-126), max(0, cell["y"]-106)) == (pos.x, pos.y)]
            check(matches == [CASES[i][2]], "wrong placement")
            guides.append(labels.index(matches[0]))
            check(display.get_input_focus().focus == target, "lost focus")
            work.discard()
            vanished(display, helper)
    check(reply(app, "state") == "0", "unexpected action")
    run.finish(False)
    return dict(commit=COMMIT, rows=rows, guides=guides, actions=0, tour=tour.outcome)


def main():
    if sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/"):
        raise SystemExit("Use the unprivileged Linux lab.")
    if sys.argv[1:] == ["--fixture"]:
        return fixture("editor", TITLES, ROLES)
    from Xlib import X
    matcher, rows, queries = read_reference()
    public(matcher, rows, queries)
    with private_x11() as (server, display, _), process(sys.executable, "-m", "benchmarks.command_lab", "--fixture") as app:
        ready, xid = reply(app).split()
        check(ready == "ready", "fixture")
        owned_server(display, server)
        target = display.create_resource_object("window", int(xid))
        target.set_input_focus(X.RevertToParent, X.CurrentTime)
        display.sync()
        deadline = time.monotonic()+6
        while True:
            try:
                finder = LinuxFinder(app.pid)
                nodes = snapshot(finder, "editor", TITLES, ROLES)
                break
            except (ProbeError, RuntimeError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.12)
        with closing(finder):
            print(json.dumps(observe(matcher, app, display, target, finder, nodes)))


if __name__ == "__main__":
    main()
