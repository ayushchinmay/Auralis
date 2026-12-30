"""Read-only Ask through an owned Windows UIA process with a fixed independent answer key."""
from contextlib import closing
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

from benchmarks.view_lab import check, fixture, verify
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.local import offline
from skyfall.ollama import ProbeError, probe_lock
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.windows import compiled_helper


CASES = (
    ("I want dividing lines between cells in my spreadsheet", ("show_gridlines", True)),
    ("Hide the ruler across the top of the document", ("ruler", False)),
    ("I need the long lines to fit the editor window", ("word_wrap", True)),
    ("Display my line numbers in the gutter", ("line_numbers", True)),
    ("I want the status strip gone", ("status_bar", False)),
    ("Bring back the tiny map in the editor", ("minimap", True)),
    ("Restore my keyword coloring", ("syntax_highlighting", True)),
    ("I want to see the alignment guides", ("show_guides", True)),
    ("Bring back my panel at the side", ("sidebar", True)),
    ("Display my strip of tool icons", ("toolbar", True)),
    ("Show the symbols for spaces in my document", ("whitespace", True)),
    ("Show the ruler in pixels", None),
    ("Make the sidebar narrower", None),
    ("Make spreadsheet cells appear in pink", None),
    ("Show the selected columns", None),
    ("Hide the password checkbox", None),
    ("Hide status bar and send a file", None),
)


def trial(exe, rank):
    check(offline(11434), "requires idle local Ollama")
    config = load_config(Path("config.yaml"))
    role = config["roles"]["reflex_router"]
    tag = role["candidates"][rank-1]
    role["candidates"] = [tag]
    run, rows = Run(), []
    with (fixture(exe) as (pid, send), closing(Session(config, run)) as session,
          closing(Workspace(session)) as work, patch.object(session, "model_call", wraps=session.model_call) as calls):
        work.connect(pid, writable=False)
        for number, (phrase, expected) in enumerate(CASES, 1):
            prior = calls.call_count
            start = time.perf_counter_ns()
            try:
                result = work.preview(phrase, True)
                proposal = session.pending
                correct = (result.kind == "views" and proposal is not None and proposal.changes == (expected,)
                           if expected else result.outcome == "abstain" and proposal is None)
                status = "verified" if correct else ("wrong" if proposal else "miss")
            except ProbeError as error:
                if str(error) != "view_missing":
                    raise
                status = "missing"
            rows.append(dict(case=number, status=status, ai=calls.call_count > prior, preview_ms=elapsed(start)))
            check(work.ticket is None and work.pending is None, "unexpected writable review")
            verify(send, 0)
    with probe_lock(run.directory.parent):
        pass
    run.finish(False)
    probe, = [row for row in run.events if row["event"] == "probe"]
    check(probe["selected_model"] == tag and probe["vram_spill"] is False
          and probe["schema_ok"] is True and not session.models.failed.is_set(), "admission or unload")
    return dict(rank=rank, probe=probe, rows=rows, changes=0)


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    run = Run()
    with compiled_helper(run, "ViewFixture") as exe:
        for rank in (2, 1):
            print(json.dumps(trial(exe, rank), allow_nan=False), flush=True)
    run.finish(False)


if __name__ == "__main__":
    main()
