"""Hold one admission and exercise a second installation without letting it use a daemon."""

import argparse
from contextlib import closing, nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import skyfall
from benchmarks.compare_short import stats
from benchmarks.linux_lab import check
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.ollama import probe_lock
from skyfall.router import elapsed
from skyfall.session import Session


CONTENDER = """
import json, sys, time
from pathlib import Path
from unittest.mock import MagicMock
sys.path.insert(0, sys.argv[1])
from skyfall.ollama import ProbeError, admitted

source = MagicMock()
samples = []
for _ in range(100):
    begin = time.perf_counter_ns()
    try:
        with admitted(None, Path.cwd(), source):
            raise AssertionError("duplicate owner")
    except ProbeError as exc:
        if str(exc) != "probe_busy":
            raise
    samples.append((time.perf_counter_ns()-begin)/1e6)
source.__enter__.assert_not_called()
print(json.dumps(samples))
"""


def main(ai=False):
    if not branch().startswith("lab/") or (ai and os.name != "nt"):
        raise SystemExit("Use a lab branch. This live test requires an idle Windows installation.")
    run = Run()
    print(run.directory.name, flush=True)
    config = load_config(Path("config.yaml"))
    package = str(Path(skyfall.__file__).resolve().parents[1])
    with TemporaryDirectory() as folder, closing(Session(config, run)) as session:
        second = Path(folder).resolve()
        if ai:
            start = time.perf_counter_ns()
            handle = session.prepare_model()
            check(handle.done.wait(60) and not handle.error and session.router, "no approved local model")
            session.models.join()
            ready_ms = elapsed(start)
        with (nullcontext() if ai else probe_lock(run.directory.parent)):
            result = subprocess.run([sys.executable, "-I", "-c", CONTENDER, package], cwd=second,
                                    capture_output=True, text=True, timeout=10, check=True)
            samples = json.loads(result.stdout)
            check(len(samples) == 100 and not any(second.iterdir()), "unexpected second installation state")
            if ai:
                session.router._verify()
                check(session.preview("next tab", False)["target"] == 2 and session.backend.read().active == 1,
                      "practice move")
                session.release_model()
        released = []
        for _ in range(100):
            start = time.perf_counter_ns()
            with probe_lock(second):
                pass
            released.append((time.perf_counter_ns()-start)/1e6)
    run.finish(False)
    print(json.dumps(dict(live=ai, ready_ms=ready_ms if ai else None, refused=stats(samples),
                          reacquired=stats(released), probes=[e for e in run.events if e["event"] == "probe"]),
                     allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ai", action="store_true")
    main(parser.parse_args().ai)
