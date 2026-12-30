"""A fresh, never-activated Windows desktop for integration tests."""
from contextlib import contextmanager
from ctypes import wintypes as w
import ctypes as c
import subprocess
from uuid import uuid4


def check(ok, reason):
    if not ok:
        raise RuntimeError(reason)


class Startup(c.Structure):
    _fields_ = [("cb", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR),
                ("fields", w.DWORD*8), ("show", w.WORD), ("bytes", w.WORD), ("data", c.c_void_p),
                ("streams", w.HANDLE*3)]


class Child(c.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


def api():
    global user, kernel, visit
    user = c.WinDLL("user32", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)
    visit = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    user.CreateDesktopW.restype = user.GetThreadDesktop.restype = w.HANDLE
    user.CreateDesktopW.argtypes = [w.LPCWSTR, w.LPCWSTR, c.c_void_p, w.DWORD, w.DWORD, c.c_void_p]
    user.CloseDesktop.argtypes = [w.HANDLE]
    user.GetUserObjectInformationW.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.POINTER(w.DWORD)]
    user.EnumDesktopWindows.argtypes = [w.HANDLE, visit, w.LPARAM]
    user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, c.c_int]
    user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    user.IsWindowVisible.argtypes = [w.HWND]
    user.GetWindowRect.argtypes = [w.HWND, c.POINTER(w.RECT)]
    user.GetWindowLongW.argtypes = [w.HWND, c.c_int]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    kernel.GetExitCodeProcess.argtypes = [w.HANDLE, c.POINTER(w.DWORD)]
    kernel.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, c.c_void_p, c.c_void_p, w.BOOL, w.DWORD,
                                     c.c_void_p, w.LPCWSTR, c.POINTER(Startup), c.POINTER(Child)]


def isolated(desk, name):
    size, flag, actual = w.DWORD(), w.BOOL(), c.create_unicode_buffer(128)
    check(user.GetUserObjectInformationW(desk, 2, actual, c.sizeof(actual), c.byref(size))
          and actual.value == name and name.startswith("OCU-") and uuid_valid(name[4:])
          and user.GetUserObjectInformationW(desk, 6, c.byref(flag), 4, c.byref(size))
          and size.value == 4 and flag.value == 0, "inactive desktop required")


def uuid_valid(value):
    return len(value) == 32 and all(i in "0123456789abcdef" for i in value)


def windows(desk, pid):
    found = []
    @visit
    def collect(hwnd, _):
        owner = w.DWORD()
        if user.GetWindowThreadProcessId(hwnd, c.byref(owner)) and owner.value == pid and user.IsWindowVisible(hwnd):
            text = c.create_unicode_buffer(160)
            user.GetWindowTextW(hwnd, text, len(text))
            found.append((hwnd, text.value))
        return True
    user.EnumDesktopWindows(desk, collect, 0)
    return found


@contextmanager
def launch(desk, name, args, cwd):
    isolated(desk, name)
    info = Startup(cb=c.sizeof(Startup), desktop=name)
    child = Child()
    line = c.create_unicode_buffer(subprocess.list2cmdline(args))
    if not kernel.CreateProcessW(str(args[0]), line, None, None, False, subprocess.CREATE_NO_WINDOW,
                                 None, str(cwd), c.byref(info), c.byref(child)):
        raise c.WinError(c.get_last_error())
    kernel.CloseHandle(child.thread)
    try:
        yield child
    finally:
        kernel.CloseHandle(child.process)



@contextmanager
def desktop():
    api()
    name = "OCU-" + uuid4().hex
    desk = user.CreateDesktopW(name, None, None, 0, 0xc7, None)
    if not desk:
        raise c.WinError(c.get_last_error())
    try:
        isolated(desk, name)
        yield desk, name
    finally:
        user.CloseDesktop(desk)
