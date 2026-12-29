"""One approval, one irreversible stop signal. No input hooks or captured keystrokes."""

import ctypes
from threading import Event, Lock, Thread
import time
from uuid import uuid4

from .ollama import ProbeError


def _tick_reader(user):
    info = (ctypes.c_uint32 * 2)()
    info[0] = ctypes.sizeof(info)

    def tick():
        if not user.GetLastInputInfo(ctypes.byref(info)):
            raise ProbeError("tabs_input_unavailable")
        return info[1]

    return tick


def session_tick_reader():
    """Opt-in Settings check. Observe only the timestamp used by the stop guard."""
    return _tick_reader(ctypes.WinDLL("user32", use_last_error=True))


def input_reader():
    """Sample only the last input timestamp and foreground handle for this session."""
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = ctypes.c_void_p
    tick = _tick_reader(user)

    def sample():
        foreground = user.GetForegroundWindow()
        if not foreground:
            raise ProbeError("tabs_input_unavailable")
        return tick(), foreground

    return sample


class HandoffStop:
    """Check input while waiting for an OS launch that can itself change focus.

    Only for observing a dispatched request. A subsequent action still needs
    its own foreground check. Poll on the pipe reader's existing deadline.
    """
    def __init__(self, stop, approved_tick):
        self.stop = stop
        self.approved_tick = approved_tick
        self.tick = None

    def is_set(self):
        if self.stop.is_set():
            return True
        try:
            if self.tick is None:
                self.tick = _tick_reader(ctypes.WinDLL("user32", use_last_error=True))
            if self.tick() == self.approved_tick:
                return self.stop.is_set()
        except (OSError, ProbeError):
            pass
        self.stop.set()
        return True


def input_boundary():
    return input_reader()()


class _SessionEvent:
    """A fresh, single-use Windows event scoped to one desktop request."""
    def __init__(self):
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.CreateEventW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p)
        api.CreateEventW.restype = ctypes.c_void_p
        api.SetEvent.argtypes = api.CloseHandle.argtypes = (ctypes.c_void_p,)
        self.api = api
        self.key = uuid4().hex
        ctypes.set_last_error(0)
        self.handle = api.CreateEventW(None, True, False, self.prefix + self.key)
        if not self.handle or ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            self.close()
            raise ProbeError("tabs_input_unavailable")

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


class StopSignal(_SessionEvent):
    """Native helpers can only wait for the controller's stop event."""
    prefix = "Local\\SkyFall-"

    def set(self):
        if not self.api.SetEvent(self.handle):
            raise ProbeError("tabs_input_unavailable")


class DispatchNotice(_SessionEvent):
    """A separate event signaled just before a checked browser command opens another window."""
    prefix = "Local\\OCU-TaskDispatch-"

    def is_set(self):
        wait = self.api.WaitForSingleObject
        wait.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        result = wait(self.handle, 0)
        if result not in (0, 258):  # WAIT_OBJECT_0, WAIT_TIMEOUT
            raise ProbeError("tabs_input_unavailable")
        return result == 0


class ApprovalStop(Event):
    """Forward a UI stop to native helpers even while the watcher is busy."""
    def __init__(self):
        super().__init__()
        self._gate = Lock()
        self._signals = set()

    def attach(self, signal):
        with self._gate:
            if self.is_set():
                raise ProbeError("tabs_cancelled")
            self._signals.add(signal)

    def detach(self, signal):
        # Serialize with set() before the owner closes the native handle.
        with self._gate:
            self._signals.discard(signal)

    def set(self):
        with self._gate:
            super().set()
            for signal in self._signals:
                try:
                    signal.set()
                except ProbeError:
                    # Keep Stop latched. The guard also signals independently
                    # on its next check and revokes the handle at teardown.
                    continue

    def clear(self):
        with self._gate:
            if not self._signals:
                super().clear()


class DispatchGuard:
    """Latch input or focus changes even while Python waits on a native provider."""
    def __init__(self, boundary, stop=None, *, target_focus=None):
        self.boundary = boundary
        self.target_focus = target_focus
        self.stop = stop if stop is not None else Event()
        self.finished = Event()
        self.lock = Lock()
        self.thread = self.signal = None
        self.sample = None
        self.entered = False
        self.cancelled = False

    def __enter__(self):
        with self.lock:
            if self.entered or self.finished.is_set():
                raise ProbeError("tabs_input_unavailable")
            self.entered = True
        if self.boundary is not None:
            try:
                self.sample = input_reader()
                self.signal = StopSignal()
                if isinstance(self.stop, ApprovalStop):
                    self.stop.attach(self.signal)
                self.check()
                self.thread = Thread(target=self._watch, daemon=True, name="approval-watch")
                self.thread.start()
            except BaseException:
                self.finished.set()
                if self.signal:
                    if isinstance(self.stop, ApprovalStop):
                        self.stop.detach(self.signal)
                    self.signal.close()
                raise
        return self

    def _watch(self):
        try:
            while not self.finished.wait(.005):
                self.check()
        except ProbeError:
            return

    def _allows_focus(self, hwnd):
        return bool(self.target_focus and self.target_focus == hwnd)

    def check(self):
        with self.lock:
            if self.finished.is_set() or (self.boundary is not None and self.signal is None):
                raise ProbeError("tabs_input_unavailable")
            try:
                if self.cancelled or self.stop.is_set():
                    raise ProbeError("tabs_cancelled")
                if self.sample is not None:
                    current = self.sample()
                    if current[0] == self.boundary[0] and self._allows_focus(current[1]):
                        # A native popup may transfer focus from the panel to the
                        # picked browser. Never accept a changed input timestamp.
                        self.boundary, self.target_focus = current, None
                    if current != self.boundary or self.stop.is_set():
                        raise ProbeError("tabs_cancelled")
            except Exception:
                self.cancelled = True
                self.stop.set()
                if self.signal:
                    self.signal.set()
                raise ProbeError("tabs_cancelled") from None

    def dwell(self, seconds):
        deadline = time.monotonic() + seconds
        self.check()
        self.stop.wait(max(0, deadline - time.monotonic()))
        self.check()

    def __exit__(self, *_):
        self.finished.set()
        if self.thread:
            self.thread.join()
        if self.signal:
            if isinstance(self.stop, ApprovalStop):
                self.stop.detach(self.signal)
            try:
                self.signal.set()
            finally:
                self.signal.close()
