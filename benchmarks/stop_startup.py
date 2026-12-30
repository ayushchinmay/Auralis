"""Compare cancellation of actual private Ollama startup in two release wheels."""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time
from unittest.mock import patch

from benchmarks.linux_lab import check
from skyfall import local
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.ollama import Ollama, probe_lock
from skyfall.router import elapsed
from skyfall.session import Session


REPORT = Path(__file__).resolve().parents[1]/"docs"/"stop-startup-evidence.json"
VERSIONS = ("0.56.0", "0.57.0")


def sequence():
    for index, offset in enumerate((150, 500, 900, 150, 500, 900)):
        for version in (VERSIONS[::-1] if index%2 else VERSIONS):
            yield version, offset


def score(rows):
    from benchmarks.compare_short import elapsed, stats
    groups = {v: [] for v in VERSIONS}
    check(len(rows) == 12, "incomplete pairs")
    for (version, offset), row in zip(sequence(), rows, strict=True):
        hashes = REPORT.with_name(f"SHA256SUMS-{version}.txt").read_text(encoding="ascii").splitlines()
        check(row["version"] == version and row["offset_ms"] == offset
              and row["wheel_sha256"]+f"  open_computer_use-{version}-py3-none-any.whl" in hashes,
              "wrong trial")
        check(row["admitted"] is False and type(row["readiness_calls"]) is int and row["readiness_calls"] > 0,
              "unexpected admission")
        groups[version].append(elapsed(row["release_ms"]))
    return {v: stats(samples) for v, samples in groups.items()}


def trial(offset):
    run = Run()
    config = load_config(Path("config.yaml"))
    check(not config["ollama"]["auto_pull"], "pull disabled")
    entered = Event()
    original = Ollama.call
    calls = []
    def observe(client, endpoint, body=None):
        check(client.port != 11434 and endpoint == "version" and body is None, "unexpected request")
        calls.append(endpoint)
        entered.set()
        return original(client, endpoint, body)

    with closing(Session(config, run)) as session, patch.object(Ollama, "call", observe):
        pending = session.prepare_model()
        try:
            check(entered.wait(15), "private startup unavailable")
            time.sleep(offset/1000)
            start = time.perf_counter_ns()
            check(pending.cancel(), "already prepared")
            check(pending.done.wait(10), "worker timed out")
            session.models.join()
            check(pending.error == "control_cancelled" and not session.models.failed.is_set()
                  and not session.router and not session.release_at, "unsafe handoff")
            with probe_lock(run.directory.parent):
                released = elapsed(start)
        finally:
            pending.cancel()
    check(not run.events, "unexpected probe")
    run.finish(False)
    return dict(offset_ms=offset, release_ms=released, readiness_calls=len(calls), admitted=False)


def measure(version, offset):
    from benchmarks.edge_page_lab import wheel
    with TemporaryDirectory(dir="artifacts/runs") as folder:
        root = Path(folder).resolve()
        digest = wheel(root, version)
        script = ("import sys;sys.path.insert(0,sys.argv.pop(1));"
                  "from benchmarks.stop_startup import trial;import skyfall,json;"
                  "from pathlib import Path;"
                  "assert Path(skyfall.__file__).resolve().parent==Path(sys.path[0])/'skyfall';"
                  "print(json.dumps(trial(int(sys.argv[1]))))")
        proc = subprocess.run([sys.executable, "-B", "-c", script, root, str(offset)],
                              check=True, stdout=subprocess.PIPE, timeout=50)
        return dict(version=version, wheel_sha256=digest, **json.loads(proc.stdout))


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    check(local.offline(11434), "default service must be offline")
    for version, delay in sequence():
        print(json.dumps(measure(version, delay)), flush=True)
        time.sleep(.6)


if __name__ == "__main__":
    main()
