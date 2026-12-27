"""CI smoke timing for in-process practice previews. No display, GPU, input or daemon."""

from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

from benchmarks.compare_short import stats
from benchmarks.linux_lab import check
from skyfall.audit import Run
from skyfall.config import load_config
from skyfall.session import Session


def measure():
    samples = []
    with (TemporaryDirectory() as folder,
          closing(Session(load_config(Path("config.yaml")), Run(Path(folder)))) as session,
          patch.object(session, "model_call", side_effect=AssertionError("direct request used AI"))):
        for _ in range(100):
            for task, target in (("next tab", 2), ("tab 3", 3), ("last tab", 5)):
                start = time.perf_counter_ns()
                result = session.preview(task, True)
                samples.append((time.perf_counter_ns() - start) / 1e6)
                check(result["target"] == target and session.backend.read().active == 1, "unexpected preview")
    return dict(first_ms=round(samples[0], 4), **stats(samples))


if __name__ == "__main__":
    result = measure()
    print(json.dumps(result))
    check(result["p95_ms"] < 10, "practice preview p95 exceeded 10 ms")
