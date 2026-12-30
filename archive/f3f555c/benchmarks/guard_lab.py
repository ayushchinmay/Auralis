"""Check real multi-step UIA selections, replay and stop races on a private WPF process."""

import argparse
from pathlib import Path
from threading import Event, Timer
import time
from unittest.mock import patch

from skyfall.audit import Run, branch, timings
from skyfall.config import load_config
from skyfall.interruption import StopSignal, input_boundary, input_reader
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.windows import compiled_helper, helper_process


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def exercise(run, app, ready, trials):
    config = load_config(Path("config.yaml"))
    config["safety"]["step_pause_ms"] = 0
    session = Session(config, run)

    def send(command):
        app.stdin.write((command + "\n").encode("ascii"))
        app.stdin.flush()
        if command != "resume":
            return ready()

    def state(active, count):
        # The fixture owns the independent selection counter. It never receives a destination.
        check(send("state") == f"state {active} {count}", "unexpected verified state or extra selection")

    def apply(text, active, count):
        session.preview(text, False)
        check(session.confirm(session.pending, input_boundary()).active == active, "incorrect target")
        state(active, count)

    def interrupt(mode):
        # Always retain the real physical-input check. Simulate a tick change or a stop button
        # without generating any desktop event, moving the pointer or changing focus.
        input_changed, stop, signalled = Event(), Event(), Event()
        sample, started = input_reader(), []
        original_set, receive = StopSignal.set, session.backend.receive
        held = False
        timer = None

        def augmented():
            tick, window = sample()
            return (tick ^ 1 if input_changed.is_set() else tick), window

        def interrupt_pause():
            started.append(time.perf_counter_ns())
            input_changed.set()

        def checkpoint(view, index, total):
            nonlocal held, timer
            check(index == 1 and total == 3 and view.active == 2, "extra dispatch")
            if mode == "stop_ms":
                timer = Timer(.025, interrupt_pause)
                timer.start()
            else:
                check(send("hold") == "held", "fixture did not pause")
                held = True

        def report_set(signal):
            original_set(signal)
            signalled.set()

        def after_write():
            nonlocal held
            if held:
                # Step two has entered the pipe. No further Python preflight can prevent it.
                time.sleep(.025)
                started.append(time.perf_counter_ns())
                stop.set()
                check(signalled.wait(.7), "watcher did not signal native helper")
                send("resume")
                held = False
            return receive()

        config["safety"]["step_pause_ms"] = 800 if mode == "stop_ms" else 0
        session.preview("tab 2 then tab 4 then first tab", False)
        with (patch("skyfall.interruption.input_reader", return_value=augmented),
              patch.object(StopSignal, "set", report_set),
              patch.object(session.backend, "receive", side_effect=after_write)):
            try:
                session.confirm(session.pending, input_boundary(), stop=stop, progress=checkpoint)
            except ProbeError as exc:
                if str(exc) != "tabs_cancelled" or len(started) != 1:
                    raise
                ms = elapsed(started[0])
            else:
                raise RuntimeError("stop ignored")
            finally:
                if held:
                    send("resume")
                if timer:
                    timer.cancel()
                    timer.join()
        check(session.completed == 1 and session.can_undo and session.pending is None,
              "wrong partial completion or stale approval")
        return ms

    try:
        session.attach(app.pid)
        state(1, 0)
        session.preview("tab 2 then tab 4 then previous tab", False)
        state(1, 0)
        session.discard()
        apply("tab 2 then tab 4 then previous tab", 3, 3)
        apply("undo", 1, 4)
        apply("replay", 3, 7)
        apply("undo", 1, 8)
        count = 8
        for _ in range(trials):
            for mode in ("stop_ms", "signal_ms"):
                ms = interrupt(mode)
                state(2, count + 1)
                apply("undo", 1, count + 2)
                count += 2
                run.emit({"event": "guard_lab", "status": "verified", mode: ms})
        check(send("replace") == "ok", "fixture replacement")
        try:
            session.preview("replay", False)
        except ProbeError as exc:
            check(str(exc) == "tabs_replay_stale", "unexpected replay failure")
        else:
            raise RuntimeError("stale tab identity accepted")
        state(1, count)
    finally:
        session.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=10)
    args = parser.parse_args()
    if not branch().startswith("lab/") or not 1 <= args.trials <= 100:
        raise SystemExit("Use a lab/* branch and 1 to 100 trials.")
    run, status = Run(), "failed"
    try:
        with compiled_helper(run, "TabBridge") as program, helper_process(program, "fixture") as (app, ready):
            check(ready() == "ready", "offscreen fixture startup")
            exercise(run, app, ready, args.trials)
        status = "complete"
    finally:
        run.emit(dict(event="summary", status=status))
        run.finish(False)
        print(run.directory, status, timings(run.events))


if __name__ == "__main__":
    main()
