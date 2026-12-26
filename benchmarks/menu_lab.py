"""Measure Windows menu discovery without opening menus or invoking commands."""
from contextlib import closing
from pathlib import Path
from statistics import median
import time

from benchmarks.linux_lab import check
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.session import Session
from skyfall.windows import compiled_helper, helper_process


def main():
    if not branch().startswith("lab/"):
        raise SystemExit("Use a lab branch.")
    run = Run()
    with (compiled_helper(run, "ControlFixture") as program,
          helper_process(program, "menus") as (fixture, reply),
          closing(Session(load_config(Path("config.yaml")), run)) as session):
        check(reply() == "ready", "fixture")
        def send(command):
            fixture.stdin.write((command + "\n").encode("ascii"))
            fixture.stdin.flush()
            return reply()

        query = "Where is the Zoom In menu item?"
        start = time.perf_counter()
        session.attach(fixture.pid, find=True)
        connected = time.perf_counter()
        times = []
        for _ in range(21):
            before = time.perf_counter()
            result = session.preview(query, False)
            times.append(round((time.perf_counter()-before)*1000, 3))
            check(result.get("menu_path") == ("View", "Zoom", "Zoom In") and result["shortcut"] == "Ctrl+I"
                  and result["result"] == "hidden" and session.pending is None, "menu route")
        print("attach ms", round(1000*(connected-start), 1), "first ms", times[0],
              "20 warm median ms", median(times[1:]), "p95", sorted(times[1:])[18])
        paths = []
        for _ in range(20):
            before = time.perf_counter()
            path = session.backend.menu_path("Zoom In")
            paths.append(round((time.perf_counter()-before)*1000, 3))
            check(path["menu_path"] == ("View", "Zoom", "Zoom In"), "native")
        print("20 path-only median ms", median(paths), "p95", sorted(paths)[18])
        with closing(Workspace(session)) as workspace:
            workspace.connect(fixture.pid)
            preview = workspace.preview(query, False)
            check(preview.title == "Menu path" and "View → Zoom → Zoom In" in preview.detail
                  and "Ctrl+I" in preview.detail and workspace.pending is None, "Ask")
        session.attach(fixture.pid, find=True)
        for label, expected in (("Password", "missing"), ("Unavailable", "missing"), ("Reset", "ambiguous")):
            check(session.preview("circle the "+label+" menu item", False)["result"] == expected, label)
        check(send("disable-menu") == "ok" and session.preview(query, False)["result"] == "missing", "disabled")
        check(send("enable-menu") == "ok" and send("rename-menu") == "ok", "rename")
        check(session.preview(query, False).get("menu_path") == ("View", "Magnification", "Zoom In"), "layout")
        check(send("duplicate-menu") == "ok" and session.preview(query, False)["result"] == "ambiguous", "collision")
        check(send("count") == "0" and send("opened") == "0" and session.router is None
              and session.pending is None and session.fallback_request is None, "side effect")
        check(not any("Magnification" in str(row) or "Zoom In" in str(row) for row in run.events), "private label")
        print("Verified changed hierarchy, disabled branch, duplicates, protected label and zero popup or click events.")
    run.finish(False)


if __name__ == "__main__":
    main()
