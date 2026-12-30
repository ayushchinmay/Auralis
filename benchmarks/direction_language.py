"""Fresh synthetic direction requests. No browser, user data or application authority."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import time

from skyfall.audit import Run, branch, public_row
from skyfall.ask import Workspace
from skyfall.config import load_config
from skyfall.directions import check_meaning, interpret
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.windows import compiled_helper, helper_process
from skyfall.interruption import input_boundary
from benchmarks.linux_lab import check


CASES = (
    ("On tabs, press left, right three times", None, "LR3"),
    ("Press right, right, left twice on the tab strip", None, "RRL2"),
    ("Press the left arrow four times on the tab bar", None, "L4"),
    ("On the tab strip, tap right and left twice", None, "RL2"),
    ("Press up, down three times", "Map", "UD3"),
    ("Play Maze: tap down, down, left, up twice", "Maze", "DDLU2"),
    ("Use right then up then left", "Map", "RUL1"),
    ("Atlas: press left, up, right, down six times", "Atlas", "LURD6"),
    ("On tabs, press Ctrl and then right", None, None),
    ("Tap right twice then delete a file", "Map", None),
    ("On tabs, tap down", None, None),
    ("Press left twice and right three times", "Map", None),
)


def tabs(session):
    """Use one real model check, then exercise zero-model approval, undo and replay."""
    with (compiled_helper(session.run, "TabBridge") as exe,
          helper_process(exe, "fixture") as (app, read), closing(Workspace(session)) as work):
        check(read() == "ready", "fixture startup")
        work.connect(app.pid, writable=True)

        def verify(number, count):
            app.stdin.write(b"state\n")
            app.stdin.flush()
            check(read() == f"state {number} {count}", "tab destination or count mismatch")

        review = work.preview(CASES[1][0], True)
        check(review.inferred and review.detail == "Tab 1 → 2 → 3 → 2 → 3 → 4 → 3", "unexpected review")
        verify(1, 0)
        session.release_model()
        for operation, destination, count in ((None, 3, 6), ("undo", 1, 7), ("replay", 3, 13), ("undo", 1, 14)):
            if operation:
                review = work.preview(operation, True)
            check(review is work.pending and session.router is None, "missing approval or unexpected model")
            check(work.confirm(review, input_boundary()) == (1 if operation == "undo" else 6), "wrong batch")
            verify(destination, count)
        print("Model-checked tab sequence, undo, replay and second undo verified on 14 selections.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tabs", action="store_true", help="apply only in an owned Windows tab fixture")
    args = parser.parse_args()
    if not branch().startswith("lab/"):
        raise SystemExit("Use a lab/* branch.")
    run = Run()
    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        if args.tabs:
            check(os.name == "nt", "Windows fixture only")
            try:
                tabs(session)
            finally:
                run.finish(False)
            return
        session._infer(lambda router: router.row["status"])
        for n, (request, title, expected) in enumerate(CASES, 1):
            start = time.perf_counter_ns()
            pattern = interpret(request, 8, title=title)
            accepted = pattern and session._infer(lambda router: check_meaning(router, request, pattern))
            actual = "".join(k[0].upper() for k in pattern.cycle) + str(pattern.repeats) if accepted else None
            run.emit(dict(event="ask_lab", case=n, status="verified" if actual == expected else "wrong",
                          ai=pattern is not None, abstained=actual is None, interpret_ms=elapsed(start)))
    run.finish(False)
    print(json.dumps([public_row(row) for row in run.events]))


if __name__ == "__main__":
    main()
