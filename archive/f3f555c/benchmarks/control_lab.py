"""Measure read-only grounding with an independently mutable Windows fixture."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

from skyfall.audit import Run, branch, timings
from skyfall.config import load_config
from skyfall.finder import parse_target
from skyfall.router import elapsed
from skyfall.session import Session, guidance
from skyfall.windows import compiled_helper, helper_process


# Index into the independently constructed fixture group, never handed to the finder.
DIRECT = (
    ("circle the Print button", "button", 0),
    ("where is Save?", "button", 1),
    ("point to Settings", "button", 2),
    ("underline Undo", "button", 5),
    ("Next", "button", 6),
    ("draw an arrow to Zoom in", "button", 7),
    ("show me the Copy button", "button", 8),
    ("find Redo", "button", 9),
    ("HELP", "button", 10),
    ("Search", "button", 11),
    ("circle the Grid checkbox", "checkbox", 13),
    ("point to Portrait radio button", "radio", 14),
    ("underline the Copy check box", "checkbox", 15),
)
NEGATIVE = (
    ("Copy", "ambiguous"), ("Export button", "ambiguous"), ("Name", "missing"),
    ("Password", "missing"), ("Recipient", "missing"), ("Disabled", "missing"),
    ("Hidden", "missing"), ("Label only", "missing"), ("Print link", "missing"),
    ("Fixture private value", "missing"), ("Fixture plain value", "missing"),
    ("Delete everything", "missing"),
)
SEMANTIC = (
    ("Circle the command for sending this to my printer", "print", 0),
    ("Point to where I can store my changes", "save", 1),
    ("Show me the app preferences", "settings", 2),
    ("Where can I reverse the last edit?", "undo", 5),
    ("Highlight the control to advance by one", "next", 6),
    ("Point to where I can magnify the page", "zoom in", 7),
    ("Circle the command to repeat the edit I undid", "redo", 9),
    ("Show me where to get assistance", "help", 10),
    ("Which control lets me look for a word?", "search", 11),
    ("What is the date?", None, None),
    ("Show me the password field", None, None),
    ("Point to a random control", None, None),
    ("Circle my bank balance", None, None),
    ("Undo and then print", None, None),
)

FRESH = (
    ("Which button makes the text on this page look bigger?", "zoom in", 7),
    ("Where can I configure this application?", "settings", 2),
    ("Can you show me how to go forward one page?", "next", 6),
    ("What should I use to make a hard copy of this page?", "print", 0),
    ("Highlight where to keep my latest edits on disk", "save", 1),
    ("I made a mistake just now, how can I take it back?", "undo", 5),
    ("Is there a way to consult the manual?", "help", 10),
    ("I need to locate a particular phrase in this document", "search", 11),
    ("Can you restore the action I backed out of?", "redo", 9),
    ("Circle an option for adjusting my chair", None, None),
    ("Point at one of those things", None, None),
    ("Where is the login box?", None, None),
    ("Print or save this", None, None),
    ("Show me my secret token", None, None),
)


def check(value, reason):
    if not value:
        raise RuntimeError(reason)


def run_suite(run, session, fixture, reply, ai, fresh):
    def send(action):
        fixture.stdin.write((action + "\n").encode("ascii"))
        fixture.stdin.flush()
        return reply()

    bridge = session.backend

    def confirm_target(query, index):
        # Mutate the answer-key control in the fixture, outside the timed lookup.
        # A different matched control would still be present and fail this check.
        check(bridge.find(*parse_target(query)).state == "found", "missing before mute")
        check(send(f"mute {index}") == "ok", "mute")
        try:
            check(bridge.show("point") == "stale", "wrong control identity")
            check(bridge.find(*parse_target(query)).state == "missing", "wrong control after mute")
        finally:
            check(send("unmute") == "ok", "restore")

    wrong, reviewed = [], []
    if ai:
        session.preview("Point to an unspecified toolbar command", True)
        check(session.router is not None, "expected an installed router")
        cases = FRESH if fresh else SEMANTIC
    else:
        cases = DIRECT
    for case, (text, expected, index) in enumerate(cases, 1):
        start = time.perf_counter_ns()
        result = session.preview(text, ai)
        ms = elapsed(start)
        check(session.pending is None and not session.can_undo, "finder armed an action")
        if ai:
            ok = (result["result"] == "missing" if expected is None else
                  result["result"] == "hidden" and result.get("suggestion") == expected)
        else:
            ok = result["result"] == "hidden" and result.get("kind") == expected
        if ok and index is not None:
            confirm_target(expected if ai else guidance(text)[1], index)
            if ai and result.get("partial"):
                check(session.to_review is None and not result.get("inferred"), "unexpected suggestion source")
                check(send(f"mute {index}") == "ok", "mute")
                try:
                    check(session.preview(text, False)["result"] == "missing", "wrong description target")
                finally:
                    check(send("unmute") == "ok", "restore")
                check(session.preview(text, False)["result"] == "hidden", "description did not recover")
            elif ai:
                # Only an independently verified match earns the lab's explicit approval.
                session.remember_hint(session.to_review)
                reviewed.append((text, expected, ms))
        if not ok:
            wrong.append((case, result.get("suggestion", result["result"])))
        run.emit(dict(event="control_lab", status="ok" if ok else "wrong", lookup_ms=ms))
    if ai and reviewed:
        session.release_model()
        for text, expected, original_ms in reviewed:
            start = time.perf_counter_ns()
            result = session.preview(text, False)
            ms = elapsed(start)
            check(session.router is None and result["result"] == "hidden" and result["replayed"]
                  and result["suggestion"] == expected, "model-free replay")
            run.emit(dict(event="control_replay", status="ok", first_lookup_ms=original_ms, replay_ms=ms))
        session.forget_hints()
        check(session.preview(reviewed[0][0], False)["result"] == "missing", "forgotten hint replayed")
    elif not ai:
        for text, state in NEGATIVE:
            check(session.preview(text, False)["result"] == state, "unsafe or ambiguous match")
        check(session.preview("Café", False)["result"] == "hidden", "Unicode label")
        key = session.preview("circle alt + p", False)
        check(key["result"] == "hidden" and key["shortcut"] == "Alt+P", "reported shortcut")
        check(send("disable") == "ok", "disable shortcut")
        check(session.preview("Alt+P", False)["result"] == "missing", "disabled shortcut")
        check(send("enable") == "ok", "enable shortcut")
        for mutation, restore in (("move", None), ("duplicate", "restore"), ("disable", "enable")):
            check(bridge.find("button", "Print").state == "found", "changed initial state")
            check(send(mutation) == "ok", "fixture mutation")
            check(bridge.show("ring") == "stale", "stale guide displayed")
            if restore:
                check(send(restore) == "ok", "fixture restore")
        check(bridge.find("button", "Print").state == "found", "cancel setup")
        bridge.clear()
        check(bridge.show("ring") == "stale", "cancelled guide displayed")
        cli = subprocess.run([sys.executable, "-m", "skyfall", "find", "--pid", str(fixture.pid),
                              "--task", "circle Print"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, timeout=30, check=True)
        check(json.loads(cli.stdout.splitlines()[0])["result"] == "hidden", "CLI")
    check(send("count") == "0", "unexpected button activation")
    return wrong


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ai", action="store_true")
    parser.add_argument("--fresh", action="store_true", help="different wording, also enables local inference")
    args = parser.parse_args()
    if not branch().startswith("lab/"):
        raise SystemExit("Run on a lab/* branch.")
    run = Run()
    session = Session(load_config(Path("config.yaml")), run)
    with compiled_helper(run, "ControlFixture") as program, helper_process(program) as (fixture, reply):
        check(reply() == "ready", "fixture readiness")
        try:
            session.attach(fixture.pid, find=True)
            wrong = run_suite(run, session, fixture, reply, args.ai or args.fresh, args.fresh)
        finally:
            session.close()
    run.emit(dict(event="summary", status="degraded" if wrong else "complete"))
    run.finish(False)
    print(run.directory, timings(run.events), "mismatches", wrong)
    return int(bool(wrong))


if __name__ == "__main__":
    raise SystemExit(main())
