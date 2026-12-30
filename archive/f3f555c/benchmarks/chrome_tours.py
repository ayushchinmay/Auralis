"""Windows walkthrough checks. Simulate input metadata, never send input to a desktop."""

from threading import Event, Timer
import time
from unittest.mock import patch

from benchmarks.linux_lab import check
from skyfall.ollama import ProbeError
from skyfall.requests import plan


FIRST = "Circle Solo in the Vocals group"
TASK = FIRST + " then point to Solo in the Drums group then underline Align button in the Formatting toolbar"


def exercise(session, positions, verify):
    check(plan(TASK, windows=True, limit=6).kind == "find", "tour routing")
    baseline = (100, 1)
    sample = baseline
    cancellations = []
    trace = []

    def read():
        return sample

    def visible(index, total):
        verify()
        check(index == len(trace)+1 and total == 3, "walkthrough sequence")
        limit = time.monotonic()+1
        while not session.backend.showing():
            check(time.monotonic() < limit, "walkthrough frame timeout")
            time.sleep(.003)
        ys = positions()
        check(len(ys) == 1, "overlapping hints")
        trace.append(ys[0])

    def cleared(start):
        while positions():
            check(time.monotonic()-start < .6, "walkthrough clear timeout")
            time.sleep(.001)
        return round(1000*(time.monotonic()-start), 3)

    # Only the OS sampler is replaced. DispatchGuard, its named event, UIA,
    # rendering and the Python command channel all run unchanged.
    with patch("skyfall.interruption.input_reader", return_value=read):
        for label, outcome in (("Solo in Bass group", "missing"), ("Align in Formatting toolbar", "ambiguous")):
            result = session.preview(FIRST+" then underline "+label, True, progress=visible)
            check(result["result"] == outcome and result["step"] == 2 and not trace
                  and not positions() and not session.router, "unsafe preflight")

        result = session.preview(TASK, False, progress=visible)
        check(result["result"] == "verified" and result["shown"] == len(trace) == 3, "walkthrough failed")
        check(trace[1]-trace[0] > 55 and trace[0]-trace[2] > 55, "wrong walkthrough rows")
        cleared(time.monotonic())
        expected = trace.copy()

        for n in range(12):
            sample = baseline
            trace.clear()
            stop = Event()
            index_to_stop = 2 if n >= 10 else 1
            event = "input" if n % 2 == 0 else "focus"
            hold = n % 4 in (2, 3)
            start = native_ms = timer = None

            def change():
                nonlocal sample, start
                start = time.monotonic()
                sample = (101, 1) if event == "input" else (100, 2)

            def interrupt(index, total):
                nonlocal timer, native_ms
                check(index <= index_to_stop, "later step after interruption")
                visible(index, total)
                if index == index_to_stop:
                    check(positions() == [trace[-1]], "missing before interruption")
                    timer = Timer((18 + n * 13 % 67) / 1000, change)
                    timer.start()
                    if hold:
                        # Delay the caller's finally/clear until the native layer is gone.
                        timer.join()
                        native_ms = cleared(start)

            try:
                session.preview(TASK, False, cancelled=stop, progress=interrupt)
                raise RuntimeError("continued after interruption")
            except ProbeError as error:
                check(str(error) == "tabs_cancelled" and stop.is_set() and start is not None, "wrong stop")
            finally:
                if timer is not None:
                    timer.cancel()
                    timer.join()
            elapsed = cleared(start)
            check(trace == expected[:index_to_stop] and not session.backend.showing(), "incorrect stopped tour")
            check(not session.pending and not session.fallback_request and not session.router, "unexpected fallback")
            verify()
            cancellations.append(dict(event=event, step=index_to_stop, total_ms=elapsed, native_ms=native_ms))

        # Start a tour so that the second parent changes during the first step.
        # Monitor keeps the same label, geometry and element identity throughout.
        sample = baseline
        trace.clear()
        deadline = time.monotonic()+5
        while True:
            check(time.monotonic() < deadline, "no stable rename interval")
            phase, stamp = verify()
            if 1100 <= time.time_ns()/1e6 - stamp < 1250:
                break
            time.sleep(.005)
        group = "Level" if phase % 2 else "Meter"
        result = session.preview(FIRST+" then point to Monitor in the "+group+" group then underline Reverse",
                                 False, progress=visible)
        check(verify()[0] == phase+1 and trace == expected[:1] and result["result"] == "stale"
              and result["shown"] == 1 and result["step"] == 2, "followed a renamed parent")
        cleared(time.monotonic())
    return cancellations
