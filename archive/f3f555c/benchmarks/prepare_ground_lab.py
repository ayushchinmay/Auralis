"""Compare identical read-only previews with and without Windows helper preparation."""
import json
import os
from pathlib import Path
import time
from unittest.mock import patch

from benchmarks.ask_lab import grounding, check, view_lab
from skyfall import views
from skyfall.audit import Run, branch, timings
from skyfall.config import load_config
from skyfall.router import elapsed
from skyfall.windows import PreparedHelpers, compiled_helper, materialize


def trial(config, enabled):
    run = Run()
    result = dict(prepared=enabled)
    used = []

    def track(owner, name, image):
        used.append(name)
        return materialize(owner, name, image)

    def prepare(session):
        start = time.perf_counter_ns()
        task = session.prepare_model(helpers=enabled)
        check(task.done.wait(90) and not task.error, "preparation failed")
        session.models.join()
        result["ready_ms"] = elapsed(start)
        if enabled:
            result["ready_count"] = sum(session.helpers.get(n) is not None for n in PreparedHelpers.names)

    def guards(session):
        # Scored view previews use the lab bridge. Test the production refusal separately.
        production = views.connect
        with compiled_helper(run, "ViewFixture") as exe, view_lab.fixture(exe) as (pid, send):
            with production(run, pid) as client:
                view_lab.refuse(lambda: client.preview("show gridlines", config["safety"]),
                                "view_hidden", "view_missing")
            view_lab.verify(send, 0)
        start = time.perf_counter_ns()
        session.ink.open()
        session.ink.dismiss()
        result["ink_open_ms"] = elapsed(start)
        session.ink.close()

    with patch("skyfall.windows.materialize", side_effect=track):
        grounding(run, config, prepare=prepare, guards=guards)
    check(getattr(run, "prepared_helpers", None) is None, "helper cache still attached")
    run.finish(False)
    stats = timings(run.events)["ground_ms"]
    check(stats["n"] == stats["correct"] == 16, "grounding regression")
    result["previews"] = [e["ground_ms"] for e in run.events if e["event"] == "ask_ground"]
    result["summary"] = stats
    result["used"] = used
    print(json.dumps(result), flush=True)
    check(used == (["TabBridge", "ControlBridge", "FilterBridge", "ViewBridge", "Annotations"] if enabled else []),
          "unexpected prepared helper use")
    return result


def main():
    if os.name != "nt" or not branch().startswith("lab/"):
        raise SystemExit("Requires Windows fixtures on a lab branch.")
    config = load_config(Path("config.yaml"))
    print(json.dumps([trial(config, flag) for flag in (False, True, True, False)]))


if __name__ == "__main__":
    main()
