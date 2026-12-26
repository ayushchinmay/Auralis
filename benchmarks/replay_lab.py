"""Measure reviewed replay on a child-owned offscreen Windows tab strip."""

from contextlib import closing
import json
import os
from pathlib import Path
from threading import Event, Timer
import time
from unittest.mock import patch

from benchmarks.linux_lab import check
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.interruption import input_boundary
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.windows import compiled_helper, helper_process


def main():
    if os.name != "nt" or not branch().startswith("lab/"):
        raise SystemExit("Requires a Windows lab branch.")
    run, config = Run(), load_config(Path("config.yaml"))
    policy = config["safety"]
    slow, fast = policy["step_pause_ms"], policy["replay_pause_ms"]
    check(300 <= fast < slow, "expected two distinct pauses")
    rows = []
    print(run.directory.name, flush=True)
    with (closing(Session(config, run)) as session, closing(Workspace(session)) as work,
          patch.object(session, "model_call", side_effect=AssertionError("inference")),
          compiled_helper(run, "TabBridge") as exe, helper_process(exe, "fixture") as (app, read)):
        check(read() == "ready", "fixture")
        work.connect(app.pid, writable=True)
        count = 0

        def state(active, delta):
            nonlocal count
            count += delta
            app.stdin.write(b"state\n")
            app.stdin.flush()
            check(read() == f"state {active} {count}", "unverified selection count")

        def apply(text, steps, active):
            review = work.preview(text)
            if text == "replay":
                check(f"{policy['replay_pause_ms']} ms" in review.detail, "missing replay timing")
            boundary = input_boundary()
            start = time.perf_counter_ns()
            check(work.confirm(review, boundary) == steps, "incomplete")
            duration = elapsed(start)
            state(active, steps)
            return duration

        for trial in range(4):
            row = dict(initial_ms=apply("next tab then last tab", 2, 5))
            apply("undo", 1, 1)
            for delay in ((slow, fast) if trial % 2 == 0 else (fast, slow)):
                policy["replay_pause_ms"] = delay
                row["standard_ms" if delay == slow else "replay_ms"] = apply("replay", 2, 5)
                apply("undo", 1, 1)
            policy["replay_pause_ms"] = fast
            review = work.preview("replay")
            stop, stamps = Event(), []

            def cancel():
                stamps.append(time.perf_counter_ns())
                stop.set()

            row["stop_after_ms"] = round(fast * (2*trial + 1) / 8)
            timer = Timer(row["stop_after_ms"]/1000, cancel)
            try:
                work.confirm(review, input_boundary(), stop=stop,
                             progress=lambda i, total: timer.start() if i == 1 else None)
                raise AssertionError("second selection escaped cancellation")
            except ProbeError as error:
                check(str(error) == "tabs_cancelled" and stamps and work.completed == 1, "unexpected interruption")
                row["stop_ms"] = elapsed(stamps[0])
            finally:
                timer.cancel()
                if timer.ident is not None:
                    timer.join()
            time.sleep(fast/1000)
            state(2, 1)
            check(work.can_undo and not work.can_replay, "interrupted route retained")
            apply("undo", 1, 1)
            row.update(selections=count, restored=True)
            rows.append(row)
            print(row, flush=True)
    run.finish(False)
    print(json.dumps(dict(standard_pause_ms=slow, replay_pause_ms=fast, rows=rows), allow_nan=False))


if __name__ == "__main__":
    main()
