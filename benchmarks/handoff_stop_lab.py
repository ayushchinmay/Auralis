"""Stall real Windows pipes after simulated Settings and Explorer dispatch."""

from contextlib import contextmanager, nullcontext
from pathlib import Path
import sys
from threading import Event, Timer
from time import perf_counter
from unittest.mock import Mock, patch

from benchmarks.linux_lab import check
from skyfall import explorer, interruption, settings_navigation as settings
from skyfall.audit import branch
from skyfall.windows import helper_process


FIXTURE = """
import os, sys, time
if sys.argv[1] == 'explorer':
    assert sys.stdin.readline().strip()
print('ready', flush=True)
assert sys.stdin.readline().strip() == 'go 123 456'
if sys.argv[2] != 'result':
    print('verified', flush=True)
print('waiting', flush=True)
if sys.argv[2] == 'exit':
    os.close(1)
time.sleep(2)
"""


def trial(app, phase, cause):
    stop = Event()
    tick = Mock(return_value=123)
    stopped = []
    helpers = []

    def interrupt():
        stopped.append(perf_counter())
        if cause == "input":
            tick.return_value = 124
        else:
            stop.set()

    @contextmanager
    def fixture(*args, **kwargs):
        with helper_process(sys.executable, "-I", "-B", "-c", FIXTURE, app, phase) as (child, receive):
            helpers.append(child)
            timer = Timer(.05, interrupt)
            calls = 0

            def read(**options):
                nonlocal calls
                calls += 1
                if calls == (2 if phase == "result" else 3):
                    check(receive() == "waiting", "fixture did not reach the stall")
                    if phase == "exit":
                        check(options.get("eof") and receive(**options) is None, "missing EOF")
                        timer.start()
                        return None
                    timer.start()
                return receive(**options)

            yield child, read

    module = explorer if app == "explorer" else settings
    with (patch.object(module, "compiled_helper", return_value=nullcontext("fixture")),
          patch.object(module, "helper_process", fixture),
          patch.object(interruption, "_tick_reader", return_value=tick)):
        if module is explorer:
            with (patch.object(explorer.named_window, "Desktop"),
                  patch.object(explorer.launch, "executable", return_value=nullcontext("fixture")),
                  patch.object(explorer.launch, "_shell_pid", return_value=1)):
                result = explorer._launch(None, Path("Synthetic"), None, stop, (123, 456), lambda: None)
        else:
            with (patch.object(settings.target, "caller", return_value=nullcontext(lambda: None)),
                  patch.object(settings, "DispatchGuard", return_value=nullcontext(Mock()))):
                result = settings._launch(None, settings.PAGES["sound"], stop, (123, 456))
    check(len(helpers) == 1 and helpers[0].poll() is not None, "fixture still running or retried")
    check(result == "uncertain" and stop.is_set() and len(stopped) == 1, "lost interruption")
    elapsed = (perf_counter() - stopped[0]) * 1000
    check(elapsed < 250, "stalled helper held the controller")
    print(app, phase, cause, round(elapsed, 2), "ms")
    return [app, phase, cause, round(elapsed, 3)]


if __name__ == "__main__":
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    for app in ("settings", "explorer"):
        for phase in ("result", "eof", "exit"):
            for cause in ("stop", "input"):
                trial(app, phase, cause)
