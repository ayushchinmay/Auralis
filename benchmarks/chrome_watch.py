"""Observe real tab changes in the isolated Chrome lab. Never send input."""
import ctypes
from ctypes import wintypes
from math import isfinite
from statistics import median
import time

from benchmarks.chrome_links import PAGE as SOURCE
from benchmarks.linux_lab import check

PAGE = SOURCE.replace("},2500);", "},1500);")
OFFSETS = (450, 603, 532, 678, 515, 761, 620, 495, 740, 586, 710, 548)


def helper_cpu_ms(process):
    """Only the test bridge process, excluding Chrome, Python and the desktop."""
    times = [ctypes.c_ulonglong() for _ in range(4)]
    check(ctypes.windll.kernel32.GetProcessTimes(wintypes.HANDLE(int(process._handle)),
                                                *(ctypes.byref(t) for t in times)), "process times")
    return sum(t.value for t in times[2:])/10000


def exercise(session, phase, layers):
    process = session.backend.process
    rows = []
    last = 0
    for offset in OFFSETS:
        deadline = time.monotonic()+6
        while time.monotonic() < deadline:
            number, stamp = phase()
            if number > last and number % 2 == 0 and time.time_ns()/1e6 - stamp < offset:
                break
            time.sleep(.005)
        else:
            raise RuntimeError(f"no start phase after {last}, observed {number}")
        if last:
            check(number == last+2, "missed interval")
        last = number
        time.sleep(max(0, (stamp+offset-time.time_ns()/1e6)/1000))
        start = time.monotonic()
        cpu = helper_cpu_ms(process)
        result = session.preview("Docs link in Resources group on Build tab", False)
        check(result["result"] == "scheduled", "no scheduled link")
        while not session.backend.showing():
            check(time.monotonic()-start < .65, "draw timeout")
            time.sleep(.003)
        checked = round((time.monotonic()-start)*1000, 3)
        before = layers()
        check(len(before) == 1 and phase()[0] == number, "late hint")
        deadline = start+2.2
        gone = None
        while time.monotonic() < deadline:
            changed, mutation = phase()
            visible = layers()
            if not visible:
                if gone is None:
                    gone = time.time_ns()/1e6
            else:
                check(gone is None and visible == before, "stale layer moved or returned")
            if changed != number and gone is not None:
                break
            time.sleep(.002)
        check(gone is not None and changed == number+1, "panel mutation")
        delay = round(gone-mutation, 3)
        check(-2 <= delay < 650, f"unexpected dismissal delay {delay}")
        active = round((time.monotonic()-start)*1000, 3)
        cost = round(helper_cpu_ms(process)-cpu, 4)
        session.discard()
        check(not session.router and not session.pending and not session.fallback_request, "unexpected fallback")
        rows.append(["removed" if changed % 4 == 1 else "reassigned", offset, checked, delay, active, cost])
    time.sleep(.3)
    idle = helper_cpu_ms(process)
    time.sleep(1)
    check(not layers() and not session.backend.showing(), "stale overlay")
    return dict(rows=rows, idle_ms=round(helper_cpu_ms(process)-idle, 4))


def score(run):
    rows = run["rows"]
    check(len(rows) == len(OFFSETS) and isfinite(run["idle_ms"]) and run["idle_ms"] >= 0, "missing observations")
    for i, (row, offset) in enumerate(zip(rows, OFFSETS)):
        check(len(row) == 6 and row[0] in ("removed", "reassigned") and row[1] == offset and
              (not i or rows[i-1][0] != row[0]) and all(isfinite(t) for t in row[2:]) and
              0 < row[2] < row[4] and -2 <= row[3] < 650 and row[5] >= 0, "invalid timing or change")
    delays = [r[3] for r in rows]
    return dict(median_ms=round(median(delays), 4), max_ms=max(delays),
                drawn_ms=round(median(r[2] for r in rows), 4),
                cpu_ms_per_second=round(1000*sum(r[5] for r in rows)/sum(r[4] for r in rows), 3))
