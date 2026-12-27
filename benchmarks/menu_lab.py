"""Measure Windows menu discovery without opening menus or invoking commands."""
from contextlib import closing
from pathlib import Path
from statistics import median
import time
from unittest.mock import patch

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
            preview = workspace.preview("Where is the Reset menu item?", False)
            check(preview.outcome == "abstain" and "under View" in preview.detail, "clarification")
            preview = workspace.preview("Where is the Reset menu item under Tools?", False)
            check(preview.title == "Menu path" and "Tools → Reset" in preview.detail, "Ask branch")
            # Substitute only the advisory basename. Keep the original fixture
            # process handle, owner checks, real menu reads and UIA path.
            with patch.object(workspace.check, "image_name", return_value="FL64.exe"):
                from skyfall.app_guide import FL_MENUS
                samples = []
                for title, path, _, aliases in FL_MENUS[4:]:
                    for term in (title, aliases.split("|")[0]):
                        before = time.perf_counter()
                        preview = workspace.preview(f"Where is the {term} in FL Studio?", True)
                        samples.append(round((time.perf_counter()-before)*1000, 3))
                        check(preview.title == "Menu path" and path in preview.detail
                              and preview.outcome == "hidden" and not preview.inferred
                              and not workspace.pending and not workspace.ticket, "FL path " + term)
                        if title == "Wave export":
                            check("Ctrl+F4" in preview.detail and "F3" not in preview.detail
                                  and "Ctrl+R" not in preview.detail, "export remap")
                print("FL menu ms", samples)
                for topic, label, key in (("mixer", "Mixer", "F9"), ("audio mixer", "Mixer", "F9"),
                                          ("channels", "Channel rack", "F6"), ("piano roll", "Piano roll", "F7")):
                    preview = workspace.preview("Where is the " + topic + "?", True)
                    check(preview.title == "Menu path" and ("View → " + label) in preview.detail
                          and key in preview.detail and preview.outcome == "hidden", "automatic path")
                preview = workspace.preview("Where is the playlist?", True)
                check(preview.kind == "reference" and "No live match" in preview.detail and "F5" in preview.detail,
                      "static fallback")
                check(send("remap-mixer") == "ok", "remap")
                named = []
                for text in ("Where is the mixer in FL Studio?", "In FL Studio, where can I find audio mixer?")*10:
                    before = time.perf_counter()
                    preview = workspace.preview(text, True)
                    named.append(round((time.perf_counter()-before)*1000, 3))
                    check(preview.title == "Menu path" and "View → Mixer" in preview.detail
                          and "F8" in preview.detail and "F9" not in preview.detail and "F2" not in preview.detail
                          and not preview.inferred and not workspace.pending, "live remap")
                print("named remap ms", named)
                preview = workspace.preview("Guide for mixer in FL Studio", True)
                check(preview.kind == "reference" and "F9" in preview.detail, "explicit default")
                preview = workspace.preview("Where is the mixer in Premiere?", True)
                check(preview.kind == "reference" and "Shift+6" in preview.detail, "wrong process")
                check(workspace.pending is None and not session.fallback_request and session.router is None,
                      "advisory only")
        session.attach(fixture.pid, find=True)
        for label, expected in (("Password", "missing"), ("Unavailable", "missing"), ("Reset", "ambiguous")):
            check(session.preview("circle the "+label+" menu item", False)["result"] == expected, label)
        samples = []
        for prefix in ("Tools", "View") * 10:
            before = time.perf_counter()
            result = session.preview("circle the Reset menu item under " + prefix, True)
            samples.append(round((time.perf_counter()-before)*1000, 3))
            check(result.get("menu_path") == (prefix, "Reset") and result["result"] == "hidden", "branch")
        print("20 scoped lookups median ms", median(samples), "p95", sorted(samples)[18])
        scoped = "Where is the Zoom In menu item under View > Zoom?"
        check(session.preview(scoped, True).get("shortcut") == "Ctrl+I", "two levels")
        for scope in ("Tools", "View > Other", "View > Recent", "View > Password", "View >> Zoom"):
            check(session.preview("Zoom In menu item under " + scope, True)["result"] == "missing"
                  and not session.fallback_request, "branch boundary")
        check(send("disable-menu") == "ok" and session.preview(query, False)["result"] == "missing", "disabled")
        check(session.preview(scoped, True)["result"] == "missing", "disabled branch")
        check(send("enable-menu") == "ok" and send("rename-menu") == "ok", "rename")
        check(session.preview(scoped, True)["result"] == "missing", "renamed branch")
        check(session.preview(query, False).get("menu_path") == ("View", "Magnification", "Zoom In"), "layout")
        check(send("duplicate-menu") == "ok" and session.preview(query, False)["result"] == "ambiguous", "collision")
        check(session.preview("Zoom In menu item under View", True)["result"] == "ambiguous", "within branch")
        check(session.preview("Zoom In menu item under View > Magnification", True).get("shortcut") == "Ctrl+I",
              "nested disambiguation")
        check(send("count") == "0" and send("opened") == "0" and session.router is None
              and session.pending is None and session.fallback_request is None, "side effect")
        check(not any("Magnification" in str(row) or "Zoom In" in str(row) for row in run.events), "private label")
        print("Verified changed hierarchy, disabled branch, duplicates, protected label and zero popup or click events.")
    run.finish(False)


if __name__ == "__main__":
    main()
