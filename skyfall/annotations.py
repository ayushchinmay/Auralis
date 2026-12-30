"""Pipe to the owned Windows ink process. No text is written to the run log."""

from base64 import b64encode
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
import os
from threading import Condition, Thread
from time import monotonic

from .ollama import ProbeError
from .windows import compiled_helper, helper_process


GUIDES = ("point", "ring", "arrow", "pen")
TOOLS = (*GUIDES, "text")
COLORS = ("blue", "coral", "mint")


def encode_stroke(tool, color, caption):
    if tool not in TOOLS or color not in COLORS:
        raise ProbeError("ink_invalid")
    if not isinstance(caption, str) or len(caption) > 60 or not caption.isprintable():
        raise ProbeError("ink_caption")
    if tool == "text" and not caption.strip():
        raise ProbeError("ink_empty")
    payload = b64encode(caption.strip().encode("utf-8")).decode("ascii") or "-"
    return f"{tool} {color} {payload}"


class Annotations:
    def __init__(self, run):
        self.run = run
        self.stack = ExitStack()
        self.pipe = None

    def open(self):
        if self.pipe is None:
            with ExitStack() as start:
                path = start.enter_context(compiled_helper(self.run, "Annotations"))
                pipe = start.enter_context(helper_process(path, str(os.getpid()), run=self.run))
                if pipe[1]() != "ready":
                    raise ProbeError("ink_unavailable")
                self.stack = start.pop_all()
                self.pipe = pipe

    def close(self):
        self.pipe = None
        self.stack.close()

    def _send(self, command):
        if self.pipe is None:
            return
        child, receive = self.pipe
        try:
            child.stdin.write((command + "\n").encode("ascii"))
            child.stdin.flush()
            result = receive()
            if command.startswith(("guide ", "confirm ", "task ")) and result == "skipped":
                return False
            if result != "ok":
                raise ProbeError("ink_unavailable")
            return True
        except (OSError, ProbeError):
            self.close()
            raise ProbeError("ink_unavailable") from None

    def draw(self, tool, color, caption):
        command = encode_stroke(tool, color, caption)
        self.open()
        if os.name == "nt":
            # Delegate foreground activation to our child for this explicit stroke only.
            import ctypes
            if not ctypes.WinDLL("user32").AllowSetForegroundWindow(self.pipe[0].pid):
                raise ProbeError("ink_unavailable")
        self._send(command)

    def guide(self, handle, target, tool):
        if (type(handle) is not int or not 0 < handle < 2**63 or
                type(target) is not int or not 1 <= target <= 5 or tool not in GUIDES):
            raise ProbeError("ink_invalid")
        self.open()
        return self._send(f"guide {handle} {target} {tool}")

    def confirm(self, pid, handle, tick, action, state):
        from .navigation import LABELS
        if (type(pid) is not int or not 0 < pid < 2**31 or type(handle) is not int or not 0 < handle < 2**63
                or type(tick) is not int or not 0 <= tick < 2**32 or action not in LABELS
                or state not in ("opened", "present")):
            raise ProbeError("ink_invalid")
        self.open()
        return self._send(f"confirm {pid} {handle} {tick} {state} {LABELS[action]}")

    def lookup(self, pid, handle, tick, status):
        """Only fixed explanations may be shown over the shortcut's browser."""
        if (type(pid) is not int or not 0 < pid < 2**31 or type(handle) is not int or not 0 < handle < 2**63
                or type(tick) is not int or not 0 <= tick < 2**32 or type(status) is not str
                or status not in ("notab", "manytabs", "notext", "manyheadings", "first", "last",
                                  "expired", "changed", "limited", "unavailable", "gamehandoff", "gamecheck")):
            raise ProbeError("ink_invalid")
        self.open()
        return self._send(f"confirm {pid} {handle} {tick} lookup {status}")

    def audio_timing(self, pid, handle, tick, sample):
        from .tree_navigation import AudacityTiming
        if (type(pid) is not int or not 0 < pid < 2**31 or type(handle) is not int or not 0 < handle < 2**63
                or type(tick) is not int or not 0 <= tick < 2**32 or type(sample) is not AudacityTiming
                or any(type(n) is not int or not 8000 <= n <= 768000 for n in (sample.project, sample.default))
                or type(sample.buffer_ms) is not int or not 1 <= sample.buffer_ms <= 9999):
            raise ProbeError("ink_invalid")
        self.open()
        return self._send(f"confirm {pid} {handle} {tick} timing {sample.project} {sample.default} {sample.buffer_ms}")

    def chrome_switches(self, pid, handle, tick, readings):
        from .chrome_status import valid
        if (type(pid) is not int or not 0 < pid < 2**31 or type(handle) is not int or not 0 < handle < 2**63
                or type(tick) is not int or not 0 <= tick < 2**32 or not valid(readings)):
            raise ProbeError("ink_invalid")
        payload = " ".join(f"{key} {value}" for key, value in readings.items())
        self.open()
        return self._send(f"confirm {pid} {handle} {tick} switches {payload}")

    def device_defaults(self, pid, handle, tick, defaults):
        from .navigation import CONTENT_NAMES, DEFAULT_NAMES, valid_default
        if (type(pid) is not int or not 0 < pid < 2**31 or type(handle) is not int or not 0 < handle < 2**63
                or type(tick) is not int or not 0 <= tick < 2**32 or type(defaults) is not dict
                or not defaults or (len(defaults) > 1 and defaults.keys() & CONTENT_NAMES.keys())
                or len(defaults) > 2
                or any(not valid_default(k, v) for k, v in defaults.items())):
            raise ProbeError("ink_invalid")
        payload = " ".join(f"{name} {defaults[key]}" for key, name in DEFAULT_NAMES.items() if key in defaults)
        self.open()
        return self._send(f"confirm {pid} {handle} {tick} devices {payload}")

    def dismiss(self):
        self._send("dismiss")

    def undo(self):
        self._send("undo")

    def clear(self):
        self._send("clear")


_pointer = ContextVar("navigation_pointer", default=None)


@contextmanager
def pointer_batch(run, stop, count):
    """One passive surface per approved sequence, never shared across requests."""
    from .audit import Run
    from .interruption import ApprovalStop, StopSignal
    if (count < 2 or os.name != "nt" or not isinstance(run, Run)
            or not isinstance(stop, ApprovalStop) or stop.is_set() or _pointer.get() is not None):
        yield
        return

    stack = ExitStack()
    token = None
    try:
        try:
            path = stack.enter_context(compiled_helper(run, "Annotations"))
            signal = StopSignal()
            stack.callback(signal.close)
            stop.attach(signal)
            stack.callback(stop.detach, signal)
            child, _ = stack.enter_context(helper_process(path, "pointer", signal.key, run=run))
            stack.callback(signal.set)
            token = _pointer.set((run, stop, child))
        except (OSError, ProbeError, RuntimeError):
            # A missing renderer leaves each navigator's own pointer in use.
            pass
        yield
    finally:
        if token is not None:
            _pointer.reset(token)
        try:
            stack.close()
        except (OSError, ProbeError, RuntimeError):
            # Never invalidate a completed action because its overlay failed.
            pass


def pointer_stream(run, stop):
    active = _pointer.get()
    if active is not None and active[0] is run and active[1] is stop and not stop.is_set():
        child = active[2]
        if child.poll() is None and not child.stdin.closed:
            return child.stdin
    return None


class TaskBadge:
    """One replaceable update and an independent pipe. Navigation never waits for painting."""

    def __init__(self, run):
        self.ink = Annotations(run)
        self.changed = Condition()
        self.pending = self.thread = self.displaying = None
        self.closed = False
        self.prepared = False

    def prepare(self):
        # Start only the passive renderer. Never replace a queued voice prompt
        # or wait for the native process on the UI thread.
        with self.changed:
            if not self.closed and not self.prepared:
                self.prepared = True
                self._start()

    def _start(self):
        # Caller holds self.changed. An existing worker already owns the pipe.
        if self.thread is None:
            try:
                worker = Thread(target=self._render, name="cursor-progress", daemon=True)
                worker.start()
                self.thread = worker
            except RuntimeError:
                self.closed = True

    def post(self, tick, index, total, app, state, *, reading=None):
        from .launch import CATALOG
        if (type(tick) is not int or not 0 <= tick < 2**32 or type(index) is not int
                or type(total) is not int or not 1 <= index <= total <= 16
                or state not in ("running", "verified", "stopped", "check")
                or (state == "verified" and index != total)
                or (app not in (entry.title for entry in CATALOG.values())
                    and not (app in ("Windows Settings", "PowerToys") and total == 1 and reading is None))):
            return
        if reading is not None:
            from .navigation import TabComparison, TabReading
            if state != "verified":
                return
            if type(reading) is TabComparison:
                cpu = self._fields(reading.cpu)
                memory = self._fields(reading.memory)
                if (not cpu or not memory or cpu[0] != "cpu" or memory[0] != "memory"
                        or reading.cpu.count + reading.cpu.missing != reading.memory.count):
                    return
                state, app = "both", cpu[1] + " " + memory[1]
            elif type(reading) is TabReading and (fields := self._fields(reading)):
                state, app = fields
            else:
                return
        self._queue(f"task {tick} {index} {total} {state} {app}")

    def sampling(self, tick, total, metric):
        """Only the terminal browser step can show a measurement in progress."""
        labels = {"memory": "Reading tab RAM", "cpu": "Reading tab CPU", "both": "CPU and RAM",
                  "topmemory": "Reading tab RAM", "topcpu": "Reading tab CPU"}
        if (type(tick) is not int or not 0 <= tick < 2**32 or type(total) is not int
                or not 1 <= total <= 16 or type(metric) is not str or metric not in labels):
            return
        # Fast replies replace the delayed update before it can flash.
        self._queue(f"task {tick} {total} {total} running {labels[metric]}", delay=.30)

    def capacity(self, origin, sample):
        """Send only a local measurement, rounded to tenths of a GiB."""
        from .system_status import Capacity
        if (type(sample) is not Capacity or type(origin) is not tuple or len(origin) != 2 or
                type(origin[0]) is not int or not 0 <= origin[0] < 2**32 or
                type(origin[1]) is not int or not 0 < origin[1] < 2**63):
            return
        free, total, installed = (round(n * 10 / (1 << 30)) for n in
                                  (sample.available, sample.total, sample.installed))
        if not total or max(total, installed) > 9999999:
            return
        self._queue(f"task {origin[0]} 1 1 capacity {origin[1]} {sample.kind} {free} {total} {installed}")

    def voice_prompt(self, origin, state):
        """Only fixed prompts may leave Ask. Never forward recognition text."""
        if (type(origin) is not tuple or len(origin) != 2 or
                type(origin[0]) is not int or not 0 <= origin[0] < 2**32 or
                type(origin[1]) is not int or not 0 < origin[1] < 2**63 or
                type(state) is not str or state not in ("missed", "review", "choose", "reuse", "scope")):
            return
        self._queue(f"task {origin[0]} 1 1 {state} {origin[1]}")

    @contextmanager
    def thinking(self):
        from .interruption import input_boundary
        try:
            tick, window = input_boundary()
        except (OSError, ProbeError):
            yield
            return
        with self._activity(f"task {tick} 1 1 thinking {window}", .12):
            yield

    @contextmanager
    def recognizing(self, origin):
        if (type(origin) is not tuple or len(origin) != 2 or
                type(origin[0]) is not int or not 0 <= origin[0] < 2**32 or
                type(origin[1]) is not int or not 0 < origin[1] < 2**63):
            yield
            return
        with self._activity(f"task {origin[0]} 1 1 recognizing {origin[1]}", .08):
            yield

    @contextmanager
    def _activity(self, command, delay):
        message = self._queue(command, delay=delay)
        try:
            yield
        finally:
            with self.changed:
                if message is not None and self.pending is message:
                    # The call finished before the badge could paint.
                    self.pending = None
                    self.changed.notify()
                if message is not None and self.displaying is message and self.pending is None:
                    self._queue("dismiss")

    def _queue(self, command, delay=0):
        with self.changed:
            if self.closed:
                return
            self._start()
            if self.closed:
                return
            self.pending = (monotonic() + delay, command)
            self.changed.notify()
            return self.pending

    @staticmethod
    def _fields(reading):
        from .navigation import TabReading
        if (type(reading) is not TabReading
                or type(reading.tied) is not bool or type(reading.metric) is not str
                or reading.metric not in ("cpu", "memory")
                or any(type(n) is not int or not 1 <= n <= limit for n, limit in
                       ((reading.row, 100), (reading.pid, 2**32-1), (reading.count, 100)))
                or (reading.tied and reading.count == 1) or type(reading.value) is not int
                or type(reading.missing) is not int or not 0 <= reading.missing <= 100 - reading.count):
            return
        state = reading.metric
        if state == "memory" and (reading.missing or not 1 <= reading.value < 10**12):
            return
        if state == "cpu" and not 0 <= reading.value <= 99999:
            return
        app = f"{reading.row} {reading.value} {reading.count} {int(reading.tied)}"
        if state == "cpu":
            app += f" {reading.missing}"
        return state, app

    def _render(self):
        try:
            if self.prepared:
                self.ink.open()
            while True:
                with self.changed:
                    self.changed.wait_for(lambda: self.closed or self.pending is not None)
                    if self.closed:
                        return
                    delay = self.pending[0] - monotonic()
                    if delay > 0:
                        self.changed.wait(delay)
                        continue
                self.ink.open()
                with self.changed:
                    if self.closed:
                        return
                    if self.pending is None or self.pending[0] > monotonic():
                        continue
                    started, command = self.pending
                    self.displaying = self.pending
                    self.pending = None
                if command == "dismiss" or monotonic() - started < 1.5:
                    self.ink._send(command)
        except (OSError, ProbeError, RuntimeError):
            # A failed overlay must never retry an approved action.
            with self.changed:
                self.closed = True
        finally:
            try:
                self.ink.close()
            except (OSError, ProbeError):
                pass

    def close(self):
        with self.changed:
            self.closed = True
            self.changed.notify()
        if self.thread:
            self.thread.join()
