"""Time cold and warm drafts from a local, idle Windows installation. No desktop actions."""

import argparse
from contextlib import closing, nullcontext
import json
import os
from pathlib import Path
from threading import Event
import time
from unittest.mock import patch

from benchmarks.letter_lab import TASK
from benchmarks.linux_lab import check
from skyfall import local
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.documents import draft
from skyfall.ollama import Ollama, probe_lock
from skyfall.router import elapsed
from skyfall.session import Session


def trial(config, run):
    phases = []
    original_call, original_offline = Ollama.call, local.offline
    pick = getattr(local, "backend", None)
    choice = {}

    def inspect(*args):
        start = time.perf_counter_ns()
        library, free = pick(*args)
        choice.update(device_ms=elapsed(start), backend=library, free_bytes=free)
        return library, free

    def offline(port):
        start = time.perf_counter_ns()
        refused = original_offline(port)
        phases.append(["refusal", elapsed(start), refused])
        check(refused, "requires an idle machine with no default service")
        return refused

    def call(client, endpoint, body=None):
        start, ok = time.perf_counter_ns(), False
        kind = endpoint
        if endpoint == "generate":
            kind = ("release" if body["keep_alive"] == 0 else
                    "draft" if "text" in body["format"]["properties"] else "probe")
        try:
            result = original_call(client, endpoint, body)
            ok = True
            if endpoint == "ps" and any(item[0] == "release" for item in phases):
                ok = not result["models"]
            return result
        finally:
            phases.append([kind, elapsed(start), ok])

    with (closing(Session(config, run)) as session,
          patch.object(local, "backend", inspect) if pick else nullcontext(),
          patch.object(local, "offline", offline), patch.object(Ollama, "call", call)):
        start = time.perf_counter_ns()
        first = draft(session, TASK, Event())
        cold = elapsed(start)
        check(all(key in first.lower() for key in ("alex", "friday", "3 pm", "demo"))
              and first.count("\n") >= 1, "draft missing details")
        check(session.router is not None, "no active session")
        start = time.perf_counter_ns()
        second = draft(session, TASK, Event())
        warm = elapsed(start)
        check(second == first, "different warm result")
        start = time.perf_counter_ns()
        session.release_model()
        cleanup = elapsed(start)
        check(not session.models.busy and session.router is None, "worker still active")
        with probe_lock(run.directory.parent):
            pass
    check(phases[-1][0] == "ps" and phases[-1][2], "unverified unload")
    return dict(cold_ms=cold, warm_ms=warm, cleanup_ms=cleanup, phases=phases, verified=True, **choice)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()
    if os.name != "nt" or not branch().startswith("lab/") or not 1 <= args.trials <= 5:
        raise SystemExit("Use a Windows lab branch and 1 to 5 trials.")
    config, run = load_config(Path("config.yaml")), Run()
    print(run.directory.name, flush=True)
    rows = []
    for i in range(args.trials):
        if i:
            time.sleep(.6)
        row = trial(config, run)
        rows.append(row)
        print(row, flush=True)
    run.finish(False)
    print(json.dumps(dict(rows=rows, probes=[e for e in run.events if e["event"] == "probe"]), allow_nan=False))


if __name__ == "__main__":
    main()
