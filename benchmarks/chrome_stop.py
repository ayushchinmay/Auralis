"""Interrupt a real Chrome UIA tour on an inactive desktop. Only the input sampler is simulated."""
from threading import Event
import time
from unittest.mock import patch

from benchmarks.chrome_lab import PAGE
from benchmarks.chrome_tours import TASK
from benchmarks.compare_tours import CASES
from benchmarks.linux_lab import check
from skyfall.ollama import ProbeError


def exercise(session, phase, layers, *, motion):
    baseline = (100, 1)
    sample = baseline
    rows = []
    expected = []

    def wait_layer(ready):
        deadline = time.monotonic() + 1.3
        while time.monotonic() < deadline:
            positions = layers()
            if len(positions) == 1 and (not ready or session.backend.showing()):
                return positions[0]
            time.sleep(.002)
        raise RuntimeError("no guide layer")

    def clean():
        phase()  # Also checks for unexpected click, keyboard or field activity.
        check(not session.pending and not session.fallback_request and not session.router, "unexpected proposal")
        check(not session.backend.showing() and not layers(), "layer persisted")

    def reference(index, count):
        check(index == len(expected)+1 and count == 3, "reference order")
        expected.append(wait_layer(True))

    with patch("skyfall.interruption.input_reader", return_value=lambda: sample):
        result = session.preview(TASK, False, progress=reference)
        check(result["result"] == "verified" and result["shown"] == len(expected) == 3, "reference failed")
        check(expected[1]-expected[0] > 55 and expected[0]-expected[2] > 55, "wrong controls")
        clean()
        for step, event, delay in CASES:
            sample = baseline
            stop = Event()
            seen = []
            start = gone = None

            def interrupt(index, count):
                nonlocal sample, start, gone
                check(index == len(seen)+1 and index <= step and count == 3, "advanced after stop")
                seen.append(wait_layer(index < step or motion == "instant"))
                check(seen == expected[:index], "wrong layer")
                if index != step:
                    return
                time.sleep(delay / 1000)
                check(layers() == [seen[-1]], "hint gone before stop")
                check(session.backend.showing() == (motion == "instant"), "wrong animation phase")
                start = time.perf_counter()
                sample = (101, 1) if event == "input" else (100, 2)
                # Keep Python's tour cleanup blocked. Only the native bridge can remove the layer.
                while layers():
                    check(time.perf_counter()-start < .55, "native dismissal timeout")
                    time.sleep(.001)
                gone = time.perf_counter()
                check(stop.is_set(), "layer disappeared without cancellation")
                sample = baseline  # A transient change must stay latched.
                time.sleep(.025)
                check(not layers(), "cancelled animation reappeared")

            try:
                session.preview(TASK, False, cancelled=stop, progress=interrupt)
            except ProbeError as error:
                check(str(error) == "tabs_cancelled" and stop.is_set() and gone is not None, "wrong stop")
            else:
                raise RuntimeError("tour survived interruption")
            check(seen == expected[:step], "unexpected steps")
            clean()
            rows.append(dict(step=step, event=event, delay_ms=delay, native_ms=round(1000*(gone-start), 3)))
        expected.clear()
        result = session.preview(TASK, False, progress=reference)
        check(result["result"] == "verified" and result["shown"] == len(expected) == 3, "failed to resume")
        clean()
    return dict(motion=motion, quiet_steps=3, resumed_steps=3, stops=rows)
