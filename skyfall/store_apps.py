"""Fixed Windows Store apps. Only activation and window selection are authorized."""
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
import ntpath
import re
from uuid import UUID

from .ollama import ProbeError
from .win_trust import _api


# Package name, top-level window class and executable relative to the package.
APPS = {
    "mspaint": ("Microsoft.Paint", "MSPaintApp", r"PaintApp\mspaint.exe"),
    "notepad": ("Microsoft.WindowsNotepad", "Notepad", r"Notepad\Notepad.exe"),
}
PUBLISHER = "8wekyb3d8bbwe"


def _family(app):
    return APPS[app][0] + "_" + PUBLISHER


def _main(app, names):
    pattern = re.escape(APPS[app][0]) + r"_(?:[0-9]{1,5}\.){3}[0-9]{1,5}_x64__" + PUBLISHER
    matches = [s for s in names if s and re.fullmatch(pattern, s)]
    if not matches:
        raise ProbeError("launch_missing")
    if len(matches) != 1:
        raise ProbeError("launch_ambiguous")
    return matches[0]


def _checked_path(app, programs, full, origin, location):
    # PackageOrigin_Store only. Refuse developer, unsigned and sideloaded packages.
    if (origin != 3 or not programs or not ntpath.isabs(programs) or
            ntpath.normcase(location) != ntpath.normcase(ntpath.join(programs, "WindowsApps", full))):
        raise ProbeError("launch_untrusted")
    return ntpath.normcase(ntpath.join(location, APPS[app][2]))


def path(app, programs):
    """Resolve the current user's registration without searching PATH or WindowsApps."""
    try:
        api = c.WinDLL("kernelbase.dll", winmode=0x800)
        ref = c.POINTER(w.UINT)
        packages = _api(api.GetPackagesByPackageFamily, w.LONG, w.LPCWSTR, ref,
                        c.POINTER(w.LPWSTR), ref, w.LPWSTR)
        source = _api(api.GetStagedPackageOrigin, w.LONG, w.LPCWSTR, c.POINTER(c.c_int))
        directory = _api(api.GetPackagePathByFullName, w.LONG, w.LPCWSTR, ref, w.LPWSTR)
        names, data = (w.LPWSTR * 64)(), c.create_unicode_buffer(8192)
        count, size = w.UINT(len(names)), w.UINT(len(data))
        if packages(_family(app), c.byref(count), names, c.byref(size), data) or count.value > len(names):
            raise ProbeError("launch_untrusted")
        full = _main(app, names[:count.value])
        origin = c.c_int()
        location = c.create_unicode_buffer(512)
        size.value = len(location)
        if source(full, c.byref(origin)) or directory(full, c.byref(size), location):
            raise ProbeError("launch_untrusted")
        return _checked_path(app, programs, full, origin.value, location.value)
    except (OSError, AttributeError) as exc:
        raise ProbeError("launch_untrusted") from exc


def matches(app, image, identity):
    full = ntpath.basename(ntpath.dirname(ntpath.dirname(image)))
    return (identity is not None and identity[0].casefold() == full.casefold()
            and identity[1] == _family(app) + "!App")


def _input_desktop():
    # Activation is brokered and may appear outside a private desktop.
    user = c.WinDLL("user32.dll", winmode=0x800)
    kernel = c.WinDLL("kernel32.dll", winmode=0x800)
    tid = _api(kernel.GetCurrentThreadId, w.DWORD)()
    desk = _api(user.GetThreadDesktop, w.HANDLE, w.DWORD)(tid)
    info = _api(user.GetUserObjectInformationW, w.BOOL, w.HANDLE, c.c_int, c.c_void_p,
                w.DWORD, c.POINTER(w.DWORD))
    active, size = w.BOOL(), w.DWORD()
    return bool(desk and info(desk, 6, c.byref(active), c.sizeof(active), c.byref(size))
                and size.value == c.sizeof(active) and active.value)


@contextmanager
def manager():
    """Bind IApplicationActivationManager on this worker thread, without activating an app."""
    ole = c.WinDLL("ole32.dll", winmode=0x800)
    ptr = c.c_void_p
    init = _api(ole.CoInitializeEx, w.LONG, ptr, w.DWORD)
    create = _api(ole.CoCreateInstance, w.LONG, ptr, ptr, w.DWORD, ptr, c.POINTER(ptr))
    uninit = _api(ole.CoUninitialize, None)
    cls = UUID("45ba127d-10a8-46ea-8ab7-56ea9078943c").bytes_le
    iid = UUID("2e941141-7f97-4756-ba1d-9decde894a3d").bytes_le
    instance = ptr()
    if init(None, 0) < 0:
        raise ProbeError("launch_untrusted")
    try:
        # CLSCTX_LOCAL_SERVER. No in-process extension loading.
        if create(cls, None, 4, iid, c.byref(instance)) < 0 or not instance:
            raise ProbeError("launch_untrusted")
        table = c.cast(instance, c.POINTER(c.POINTER(ptr))).contents
        release = c.WINFUNCTYPE(w.ULONG, ptr)(table[2])
        try:
            activate = c.WINFUNCTYPE(w.LONG, ptr, w.LPCWSTR, w.LPCWSTR, w.DWORD, c.POINTER(w.DWORD))(table[3])

            def start(app):
                if not instance or not _input_desktop():
                    raise ProbeError("launch_failed")
                pid = w.DWORD()
                if activate(instance, _family(app)+"!App", None, 0, c.byref(pid)) != 0 or not pid.value:
                    raise ProbeError("launch_failed")
                return pid.value

            yield start
        finally:
            release(instance)
            instance.value = None
    finally:
        uninit()
