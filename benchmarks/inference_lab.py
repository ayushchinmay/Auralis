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
from skyfall.local import offline, panel_client
from skyfall.ollama import ProbeError, probe_lock
from skyfall.session import Session
from skyfall.startup import vram_monitor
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
            # Issue a fresh, deterministic request before joining the worker.
            # No new AI task or UI action is authorized by the cancelled turn.
            draining = session.models.busy
            start = time.perf_counter_ns()
            direct = session.preview("Track Volume", False)
            times["direct"] = time.perf_counter_ns()
            check(direct["result"] == "hidden" and session.pending is None and not session.can_undo,
                  "direct lookup")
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
    check(events == {"probe": int(phase == "probe"), "user": int(phase == "user"), "unload": 1},
          "unexpected request or retry")
    return dict(phase=phase, calls=events, draining=draining,
                direct_ms=round((times["direct"]-start)/1e6, 3),
                direct_before_empty=times["direct"] < times["empty"],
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
    settings = config["ollama"]
    check(settings["url"] == "http://127.0.0.1:11434" and not settings["auto_pull"]
          and offline(11434), "private server required")
    print(run.directory.name, flush=True)
    with (compiled_helper(run, "ControlFixture") as program,
          helper_process(program, "studio") as (fixture, reply),
          vram_monitor() as read_free,
          panel_client(settings) as client,
          patch("skyfall.session.panel_client", return_value=nullcontext(client)),
          closing(Session(config, run)) as session):
        check(client.port != 11434 and client.private_cuda and read_free, "private CUDA required")
        check(reply() == "ready" and not client.models("ps"), "fixture or daemon busy")
        free_before = read_free()
        check(type(free_before) is int, "VRAM telemetry unavailable")
        session.attach(fixture.pid, find=True)
        rows = []
        for phase in ("probe", *(["user"] * args.trials)):
            row = trial(session, client, phase)
            rows.append(row)
            row["free_after_bytes"] = read_free()
            check(type(row["free_after_bytes"]) is int, "lost VRAM telemetry")
            print(json.dumps(row), flush=True)
        # Prove the next independent request works after repeated cancellation and cleanup.
        result = session.preview("audio normalization button", True)
        session.release_model()
        check(result["result"] == "hidden" and result.get("suggestion") == "normalize audio"
              and not client.models("ps") and session.pending is None, "fresh consent")
        fixture.stdin.write(b"count\n")
        fixture.stdin.flush()
        check(reply() == "0", "fixture activated")
    probes = [e for e in run.events if e["event"] == "probe"]
    interrupted = [p for p in probes if p["status"] == "control_cancelled"]
    check(len(interrupted) == 1 and interrupted[0].get("evicted") and not interrupted[0]["selected_model"]
          and interrupted[0]["vram_spill"] is not None, "missing interrupted load evidence")
    selected = [p for p in probes if p["selected_model"]]
    check(len(selected) == args.trials + 1 and all(
        p["vram_spill"] is False and p["resident_bytes"] == p["vram_bytes"] > 0
        for p in selected), "unverified GPU admission")
    run.finish(False)
    report = dict(rows=rows, probes=probes, activations=0, resumed=True, free_before_bytes=free_before)
    with (run.directory / "takeover.json").open("x", encoding="utf8") as output:
        json.dump(report, output, indent=2, allow_nan=False)
    print(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    main()
