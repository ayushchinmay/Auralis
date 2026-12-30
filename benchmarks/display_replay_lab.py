"""Measure repeated, separately approved changes to an owned offscreen checkbox."""
from contextlib import closing
import json
from pathlib import Path
import sys
from threading import Event
import time
from unittest.mock import patch

from benchmarks.view_lab import START, check, fixture, refuse, verify
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.interruption import input_boundary
from skyfall.local import offline
from skyfall.ollama import probe_lock
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.windows import compiled_helper


TASK = "I need boundaries between the spreadsheet cells"


def cycle(work, send, count, source):
    start = time.perf_counter_ns()
    proposal = work.preview(TASK, True, stop=Event())
    ms = elapsed(start)
    check(proposal.inferred == (source == "direct") and work.ticket.source == source
          and work.ticket.changes == (("show_gridlines", True),), "unexpected proposal")
    verify(send, count)
    work.confirm(proposal, input_boundary())
    verify(send, count + 1, "1" + START[1:])
    undo = work.preview("undo")
    check(work.ticket.source == "undo" and work.ticket.changes == (("show_gridlines", False),), "undo")
    work.confirm(undo, input_boundary())
    verify(send, count + 2)
    return ms


def main():
    if sys.platform != "win32" or not branch().startswith("lab/") or not offline(11434):
        raise SystemExit("Requires Windows, lab branch and idle Ollama")
    run = Run()
    config = load_config(Path("config.yaml"))
    with compiled_helper(run, "ViewFixture") as exe, fixture(exe) as (pid, send):
        with closing(Session(config, run)) as session, closing(Workspace(session)) as work:
            work.connect(pid, writable=True)
            first = cycle(work, send, 0, "direct")
            session.release_model()
            check(not session.router and not session.models.failed.is_set(), "release")
            with probe_lock(run.directory.parent), patch.object(session, "model_call", side_effect=AssertionError):
                repeats = [cycle(work, send, n, "replay") for n in (2, 4, 6)]
                send("checked")
                refuse(lambda: work.preview(TASK, True), "view_stale")
                check(work.ticket is None, "unexpected ticket")
                verify(send, 9, "1" + START[1:])
    run.finish(False)
    probe, = [row for row in run.events if row["event"] == "probe"]
    check(probe["vram_spill"] is False and probe["schema_ok"] is True, "probe")
    print(json.dumps(dict(model=probe["selected_model"], first_preview_ms=first,
                          repeat_preview_ms=repeats, verified_undo_cycles=4, drift_refused=True)))


if __name__ == "__main__":
    main()
