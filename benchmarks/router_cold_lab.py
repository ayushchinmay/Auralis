"""Time first use and repeated text-only requests without touching a desktop."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import time

from benchmarks.ask_lab import check, signature
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.local import offline
from skyfall.ollama import probe_lock
from skyfall.requests import resolve
from skyfall.router import elapsed
from skyfall.session import Session


HISTORICAL_CASES = (
    ("Go to the tab directly before the active one", ("tabs", "previous tab")),
    ("Jump to the tab at the far right edge", ("tabs", "last tab")),
    ("I want the tab one place to my right", ("tabs", "next tab")),
    ("Bring me to the leftmost of my tabs", ("tabs", "first tab")),
    ("Switch to the very next tab in this window", ("tabs", "next tab")),
    ("Navigate to the preceding tab in the strip", ("tabs", "previous tab")),
    ("Make the spreadsheet cell borders visible", ("views", "show gridlines")),
    ("Turn off the little code minimap on the right", ("views", "hide minimap")),
    ("I want each line numbered in the gutter", ("views", "show line numbers")),
    ("Stop wrapping my long lines in the editor", ("views", "hide word wrap")),
    ("Let long lines wrap at the window edge", ("views", "show word wrap")),
    ("Make the column letters visible in my spreadsheet", ("views", "show column headings")),
    ("Bring back the numbers down the side of the rows", ("views", "show row headings")),
    ("Hide the panel containing the document outline", ("views", "hide navigation pane")),
    ("Make the keywords appear in color again", ("views", "show syntax highlighting")),
    ("Remove the marks for invisible spaces", ("views", "hide whitespace")),
    ("Switch to the next tab with a red badge", None),
    ("Move this tab to the far right", None),
    ("Go back two tabs", None),
    ("Switch to the first tab unless it is locked", None),
    ("I want my ruler delivered on Monday", None),
    ("Turn off the computer after hiding the sidebar", None),
    ("Show the first line of my code", None),
    ("Take me to the last tab and submit my order", None),
)


# Keep the old scoring key for published measurements. Cell formatting
# and display gridlines cannot be treated as interchangeable in live runs.
CASES = tuple((text, None if "cell borders" in text else expected) for text, expected in HISTORICAL_CASES)
AI_CASE = ("I need boundaries between the spreadsheet cells", ("views", "show gridlines"))


def trial(config, rank, cases=(*CASES, AI_CASE)):
    config = deepcopy(config)
    role = config["roles"]["reflex_router"]
    tag = role["candidates"][rank-1]
    role["candidates"] = [tag]
    check(offline(11434), "requires an idle local machine")
    run = Run()
    rows = []
    with closing(Session(config, run)) as session:
        for i, (text, expected) in enumerate(cases, 1):
            used = False

            def infer(fn):
                nonlocal used
                used = True
                return session._infer(fn)

            start = time.perf_counter_ns()
            actual = signature(resolve(text, windows=True, limit=config["safety"]["max_batch"], infer=infer))
            ms = elapsed(start)
            row = dict(event="ask_lab", case=i, status="verified" if expected == actual else "wrong",
                       ai=used, interpret_ms=ms, abstained=actual is None)
            rows.append(row)
            run.emit(row)
    with probe_lock(run.directory.parent):
        pass
    run.finish(False)
    probe, = [e for e in run.events if e["event"] == "probe"]
    check(probe["selected_model"] == tag and probe["vram_spill"] is False
          and probe["schema_ok"] is True and not session.models.failed.is_set(), "router admission or unload")
    return dict(rank=rank, probe=probe, rows=rows)


def main():
    if not branch().startswith("lab/"):
        raise SystemExit("Lab branch required")
    config = load_config(Path("config.yaml"))
    for rank in (1, 2, 2, 1):
        print(json.dumps(trial(config, rank), allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
