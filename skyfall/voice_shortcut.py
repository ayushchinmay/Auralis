"""Explicit, session-only Windows shortcut. No hooks or keystroke history."""

import ctypes as c
from functools import lru_cache
from threading import Event, Lock, Thread


_ID = 0x4F43
_CTRL_ALT = 0x0002 | 0x0001
_NOREPEAT = 0x4000
_HOTKEY = 0x0312
_CONTROL, _ALT, _SPACE = 0x11, 0x12, 0x20
_CHORD = (_CONTROL, _ALT, _SPACE)
# Right Alt can be AltGr. Typing a space with that modifier must never
# start a microphone turn, even if Windows also reports synthetic Ctrl.
_BLOCK = (0x1B, 0x10, 0x5B, 0x5C, 0xA5)  # Esc, Shift, Win, Right Alt
_FRESH_MS = 1000


class _Message(c.Structure):
    # MSG includes pointer-width WPARAM/LPARAM and two 32-bit POINT coordinates.
    _fields_ = (("hwnd", c.c_void_p), ("message", c.c_uint32), ("wParam", c.c_size_t),
                ("lParam", c.c_ssize_t), ("time", c.c_uint32), ("x", c.c_int32),
                ("y", c.c_int32), ("private", c.c_uint32))


@lru_cache(maxsize=1)
def _api():
    user = c.WinDLL("user32", winmode=0x800)
    kernel = c.WinDLL("kernel32", winmode=0x800)

    def bind(fn, result, *args):
        fn.restype, fn.argtypes = result, args

    handle, dword, boolean = c.c_void_p, c.c_uint32, c.c_int
    bind(user.RegisterHotKey, boolean, handle, c.c_int, dword, dword)
    bind(user.UnregisterHotKey, boolean, handle, c.c_int)
    bind(user.PeekMessageW, boolean, c.POINTER(_Message), handle, dword, dword, dword)
    bind(user.MsgWaitForMultipleObjectsEx, dword, dword, c.POINTER(handle), dword, dword, dword)
    bind(user.GetAsyncKeyState, c.c_short, c.c_int)
    bind(user.GetForegroundWindow, handle)
    bind(user.SetForegroundWindow, boolean, handle)
    bind(kernel.GetTickCount64, c.c_uint64)
    bind(kernel.CreateEventW, handle, handle, boolean, boolean, c.c_wchar_p)
    bind(kernel.SetEvent, boolean, handle)
    bind(kernel.CloseHandle, boolean, handle)
    return user, kernel


_ERRORS = (AttributeError, OSError, RuntimeError, ValueError, c.ArgumentError)


def _down(user, key):
    return bool(user.GetAsyncKeyState(key) & 0x8000)


def ready_for_voice() -> bool | None:
    """False waits for the activating keys. None cancels this press permanently."""
    try:
        user, _ = _api()
        if any(_down(user, key) for key in _BLOCK):
            return None
        return not any(_down(user, key) for key in _CHORD)
    except _ERRORS:
        return None


def bring_forward(hwnd: int) -> bool:
    """Ask Windows once. Only the exact foreground window can proceed."""
    if type(hwnd) is not int or not 0 < hwnd < 1 << (8 * c.sizeof(c.c_void_p)):
        return False
    try:
        user, _ = _api()
        return bool(user.SetForegroundWindow(hwnd) and user.GetForegroundWindow() == hwnd)
    except _ERRORS:
        return False


class VoiceShortcut:
    """One thread owns one registration. The UI consumes at most one pending press."""

    def __init__(self):
        self._lifecycle, self._state = Lock(), Lock()
        self._thread = self._registration = self._pending = None

    @property
    def active(self) -> bool:
        with self._state:
            return self._registration is not None

    def start(self) -> bool:
        with self._lifecycle:
            if self.active:
                return True
            if self._thread is not None:
                self._thread.join()
            ready = Event()
            try:
                thread = Thread(target=self._run, args=(ready,), name="ocu-voice-shortcut", daemon=True)
                thread.start()
            except _ERRORS:
                return False
            self._thread = thread
            ready.wait()
            return self.active

    def stop(self):
        with self._lifecycle:
            with self._state:
                registration = self._registration
                self._pending = self._registration = None
                if registration:
                    _, kernel, cancel = registration
                    try:
                        kernel.SetEvent(cancel)
                    except _ERRORS:
                        pass  # The bounded wait below also checks for shutdown.
            if self._thread is not None:
                self._thread.join()
                self._thread = None

    def take(self) -> int | None:
        with self._state:
            press, self._pending = self._pending, None
            if press and self._registration:
                user, kernel, _ = self._registration
                hwnd, stamp = press
                try:
                    if (0 <= kernel.GetTickCount64() - stamp < _FRESH_MS
                            and not any(_down(user, key) for key in _BLOCK)
                            and user.GetForegroundWindow() == hwnd):
                        return hwnd
                except _ERRORS:
                    pass
        return None

    def _run(self, ready):
        registered = False
        cancel = None
        try:
            user, kernel = _api()
            cancel = c.c_void_p(kernel.CreateEventW(None, True, False, None))
            if not cancel:
                return
            msg = _Message()
            # Create the worker's message queue before registration.
            user.PeekMessageW(c.byref(msg), None, 0, 0, 0)
            registered = user.RegisterHotKey(None, _ID, _CTRL_ALT | _NOREPEAT, _SPACE)
            if not registered:
                return
            with self._state:
                self._registration = user, kernel, cancel
            ready.set()
            previous = None
            while self.active:
                # Wait for cancellation or QS_HOTKEY, including queued messages.
                result = user.MsgWaitForMultipleObjectsEx(1, c.byref(cancel), 250, 0x0080, 0x0004)
                if result == 258:  # WAIT_TIMEOUT
                    continue
                if result != 1:
                    return
                if not user.PeekMessageW(c.byref(msg), None, _HOTKEY, _HOTKEY, 1):
                    continue
                if msg.message == 0x0012:  # WM_QUIT
                    return
                if (msg.hwnd or msg.message != _HOTKEY or msg.wParam != _ID
                        or (msg.lParam & ~_NOREPEAT) != (_SPACE << 16 | _CTRL_ALT)):
                    continue
                # WM_HOTKEY has no sender HWND. Sample immediately and reject
                # focus changes, stale queue entries and messages with no chord.
                hwnd = user.GetForegroundWindow()
                now = kernel.GetTickCount64()
                age = (now - msg.time) & 0xFFFFFFFF  # MSG.time wraps every 49.7 days.
                stamp = now - age
                if (not hwnd or age >= _FRESH_MS or (previous is not None and stamp - previous < 300)
                        or not all(_down(user, key) for key in _CHORD)
                        or any(_down(user, key) for key in _BLOCK)
                        or user.GetForegroundWindow() != hwnd):
                    continue
                previous = stamp
                with self._state:
                    if self._registration and (not self._pending or now - self._pending[1] >= _FRESH_MS):
                        self._pending = hwnd, stamp
        except _ERRORS:
            pass
        finally:
            with self._state:
                self._registration = self._pending = None
            try:
                if registered:
                    user.UnregisterHotKey(None, _ID)
            except _ERRORS:
                pass  # Windows also releases thread registrations on thread exit.
            try:
                if cancel:
                    kernel.CloseHandle(cancel)
            except _ERRORS:
                pass
            finally:
                ready.set()
