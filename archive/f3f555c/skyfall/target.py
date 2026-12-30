"""Hold a process identity across adapter changes and potentially slow model calls."""

from contextlib import contextmanager
import os
import sys

from .ollama import ProbeError


def _require(value):
    if not value:
        raise ProbeError("tabs_window")
    return value


@contextmanager
def _windows(pid, window):
    import ctypes as c
    from ctypes import wintypes as w

    kernel, advapi, user = (c.WinDLL(lib, use_last_error=True) for lib in ("kernel32", "advapi32", "user32"))

    def api(fn, returns, *arguments):
        fn.restype, fn.argtypes = returns, arguments
        return fn

    open_process = api(kernel.OpenProcess, w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
    close = api(kernel.CloseHandle, w.BOOL, w.HANDLE)
    wait = api(kernel.WaitForSingleObject, w.DWORD, w.HANDLE, w.DWORD)
    current = api(kernel.GetCurrentProcess, w.HANDLE)
    owner = api(user.GetWindowThreadProcessId, w.DWORD, w.HWND, c.POINTER(w.DWORD))
    token = api(advapi.OpenProcessToken, w.BOOL, w.HANDLE, w.DWORD, c.POINTER(w.HANDLE))
    info = api(advapi.GetTokenInformation, w.BOOL, w.HANDLE, w.DWORD, c.c_void_p,
               w.DWORD, c.POINTER(w.DWORD))
    same = api(advapi.EqualSid, w.BOOL, c.c_void_p, c.c_void_p)

    @contextmanager
    def identity(process):
        handle, size, elevated = w.HANDLE(), w.DWORD(), w.DWORD()
        _require(token(process, 8, c.byref(handle)))  # TOKEN_QUERY
        try:
            _require(info(handle, 20, c.byref(elevated), c.sizeof(elevated), c.byref(size)))
            _require(size.value == c.sizeof(elevated) and elevated.value == 0)
            data = c.create_string_buffer(1024)
            _require(info(handle, 1, data, len(data), c.byref(size)))
            yield _require(c.c_void_p.from_buffer(data).value)  # TOKEN_USER starts with PSID
        finally:
            close(handle)

    # A live process handle avoids treating a recycled process number as a new grant.
    process = _require(open_process(0x101000, False, pid))  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
    try:
        with identity(current()) as caller, identity(process) as target:
            _require(same(caller, target))

        def check():
            _require(wait(process, 0) == 258)  # WAIT_TIMEOUT
            if window:
                result = w.DWORD()
                _require(owner(window, c.byref(result)) and result.value == pid)

        def image_path():
            check()
            query = api(kernel.QueryFullProcessImageNameW, w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD))
            size = w.DWORD(32768)
            buf = c.create_unicode_buffer(size.value)
            if not query(process, 0, buf, c.byref(size)):
                return None
            check()
            return buf.value

        def image_name():
            # Never authorize an action by image name alone.
            path = image_path()
            return os.path.basename(path) if path else None

        def package_identity():
            check()
            values = []
            for fn in (kernel.GetPackageFullName, kernel.GetApplicationUserModelId):
                query = api(fn, w.LONG, w.HANDLE, c.POINTER(w.UINT), w.LPWSTR)
                buf = c.create_unicode_buffer(256)
                size = w.UINT(len(buf))
                if query(process, c.byref(size), buf) or not buf.value:
                    return None
                values.append(buf.value)
            check()
            return tuple(values)

        check.package_identity = package_identity
        check.image_path = image_path
        check.image_name = image_name
        check()
        yield check
    finally:
        close(process)


@contextmanager
def caller(window):
    """Verify our own unelevated panel before starting any other application."""
    _require(os.name == "nt" and type(window) is int and 0 < window < 2**63)
    with _windows(os.getpid(), window) as check:
        yield check


@contextmanager
def bind(pid, window=0):
    _require(type(pid) is int and 0 < pid < 2**31 and pid != os.getpid()
             and type(window) is int and 0 <= window < 2**63)
    if os.name == "nt":
        with _windows(pid, window) as check:
            yield check
        return
    _require(sys.platform == "linux" and not window and hasattr(os, "pidfd_open"))
    import select
    from .linux_tabs import same_user
    try:
        fd = os.pidfd_open(pid)
    except OSError:
        raise ProbeError("tabs_window") from None
    try:
        def check():
            try:
                _require(not select.select([fd], [], [], 0)[0] and same_user(pid))
            except (OSError, ValueError):
                raise ProbeError("tabs_window") from None

        def image_name():
            # Only use the basename to select a read-only menu guide.
            check()
            try:
                name = os.path.basename(os.readlink(f"/proc/{pid}/exe"))
            except OSError:
                return None
            check()
            return name if name in ("geany", "mousepad", "chromium") else None

        check.image_name = image_name
        check()
        yield check
    finally:
        os.close(fd)
