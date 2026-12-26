"""Measure takeover of real local model calls on an offscreen Windows fixture."""

import argparse
from contextlib import closing, nullcontext
import http.client
import json
import os
from pathlib import Path
from threading import Event, Thread, local
import time
from unittest.mock import patch

from benchmarks.linux_lab import check
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.interruption import DispatchGuard
from skyfall.local import panel_client
from skyfall.ollama import ProbeError, probe_lock
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.tours import parse
from skyfall.windows import compiled_helper, helper_process


TASK = "Circle audio normalization button then underline image resizing then point to clip splitting"


def trial(session, client, phase):
    """Signal 60 ms into the response wait. Never store prompts, user input or HTTP contents."""
    sent, finished, stop = Event(), Event(), Event()
    seen = local()
    events = {"probe": 0, "user": 0, "unload": 0}
    times = {}
    call, getresponse = client.call, http.client.HTTPConnection.getresponse

    def observe(endpoint, body=None):
        if endpoint == "generate":
            kind = ("unload" if body["keep_alive"] == 0 else
                    "user" if "labels" in body["format"]["properties"] else "probe")
            seen.kind = kind
            events[kind] += 1
        else:
            seen.kind = ""
        result = call(endpoint, body)
        if endpoint == "ps" and events["unload"] and not result["models"] and "empty" not in times:
            times["empty"] = time.perf_counter_ns()
        return result

    def wait(connection):
        if (getattr(seen, "kind", "") == phase and connection.host == "127.0.0.1"
                and connection.port == client.port and not sent.is_set()):
            times["sent"] = time.perf_counter_ns()
            sent.set()
        return getresponse(connection)

    def cancel():
        if sent.wait(45) and not finished.wait(.060):
            times["stop"] = time.perf_counter_ns()
            stop.set()

    if phase == "user":
        session._infer(lambda router: router.row["status"])
    check(session.pending is None and not session.can_undo, "pending change")
    with (patch.object(client, "call", observe), patch.object(http.client.HTTPConnection, "getresponse", wait),
          patch.object(session.backend, "show_step", side_effect=AssertionError("drew a step"))):
        timer = Thread(target=cancel)
        timer.start()
        try:
            with DispatchGuard(None, stop) as guard:
                try:
                    session.walkthrough(parse(TASK, 6), guard, ai=True)
                    raise RuntimeError("model returned before the requested interruption")
                except ProbeError as exc:
                    times["returned"] = time.perf_counter_ns()
                    check(str(exc) == "tabs_cancelled" and stop.is_set(), "cancellation reason")
        finally:
            finished.set()
            sent.set()
            timer.join()
            session.release_model()
        check(session.router is None and session.release_at is None and session.pending is None,
              "retained router or proposal")
        check(events["unload"] == 1 and "empty" in times and not client.models("ps"), "release")
        with probe_lock(session.run.directory.parent):
            pass
    start = time.perf_counter_ns()
    direct = session.preview("Track Volume", False)
    check(direct["result"] == "hidden" and not session.router and session.pending is None, "direct lookup")
    return dict(phase=phase, calls=events, direct_ms=elapsed(start),
                offset_ms=round((times["stop"]-times["sent"])/1e6, 3),
                return_ms=round((times["returned"]-times["stop"])/1e6, 3),
                empty_ms=round((times["empty"]-times["stop"])/1e6, 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=5)
    args = parser.parse_args()
    if os.name != "nt" or not branch().startswith("lab/") or not 1 <= args.trials <= 12:
        raise SystemExit("Use a Windows lab branch and 1 to 12 trials.")
    config, run = load_config(Path("config.yaml")), Run()
    print(run.directory.name, flush=True)
    with (compiled_helper(run, "ControlFixture") as program,
          helper_process(program, "studio") as (fixture, reply),
          panel_client(config["ollama"]) as client,
          patch("skyfall.session.panel_client", return_value=nullcontext(client)),
          closing(Session(config, run)) as session):
        check(reply() == "ready" and not client.models("ps"), "fixture or daemon busy")
        session.attach(fixture.pid, find=True)
        rows = []
        for phase in ("probe", *(["user"] * args.trials)):
            row = trial(session, client, phase)
            rows.append(row)
            print(phase, row["return_ms"], row["empty_ms"], row["calls"], flush=True)
        # Prove the next independent request works after repeated cancellation and cleanup.
        result = session.preview("audio normalization button", True)
        session.release_model()
        check(result["result"] == "hidden" and result.get("suggestion") == "normalize audio"
              and not client.models("ps") and session.pending is None, "fresh consent")
        fixture.stdin.write(b"count\n")
        fixture.stdin.flush()
        check(reply() == "0", "fixture activated")
    probes = [e for e in run.events if e["event"] == "probe"]
    run.finish(False)
    print(json.dumps(dict(rows=rows, probes=probes, activations=0, resumed=True), allow_nan=False))


if __name__ == "__main__":
    main()
