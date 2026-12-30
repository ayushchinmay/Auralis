"""Render just the private desktop's own empty bar for visual checks."""
import ctypes as c
from ctypes import wintypes as w
import os
import struct


def capture(bar, path):
    user, gdi = c.WinDLL("user32"), c.WinDLL("gdi32")
    pid = w.DWORD()
    user.GetWindowThreadProcessId(w.HWND(bar.hwnd), c.byref(pid))
    if pid.value != os.getpid() or bar.text.get() or bar.advanced:
        raise RuntimeError("Only render our empty test bar")
    width, height = bar.width, bar.height
    count = width * height * 4
    header = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, count, 0, 0, 0, 0)
    gdi.CreateCompatibleDC.restype = gdi.CreateDIBSection.restype = gdi.SelectObject.restype = w.HANDLE
    data = c.c_void_p()
    dc = w.HDC(gdi.CreateCompatibleDC(None))
    bmp = w.HANDLE(gdi.CreateDIBSection(dc, header, 0, c.byref(data), None, 0))
    old = w.HANDLE(gdi.SelectObject(dc, bmp))
    try:
        if not data.value or not user.PrintWindow(w.HWND(bar.hwnd), dc, 2):
            raise RuntimeError("Bar render failed")
        with path.open("xb") as out:
            out.write(struct.pack("<2sIHHI", b"BM", 54+count, 0, 0, 54) + header + c.string_at(data, count))
    finally:
        gdi.SelectObject(dc, old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(dc)
