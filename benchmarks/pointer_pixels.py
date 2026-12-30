"""Live Windows cursor check. Run with python -m benchmarks.pointer_pixels."""
import ctypes as c
from ctypes import wintypes as w
import time
import tkinter as tk

from skyfall.live_pointer import LivePointer


def read_popup(pointer):
    user, gdi = pointer.user, c.WinDLL("gdi32")
    user.GetDC.restype = gdi.CreateCompatibleDC.restype = w.HDC
    gdi.SelectObject.restype = gdi.CreateCompatibleBitmap.restype = w.HANDLE
    key, opacity, flags = w.DWORD(), w.BYTE(), w.DWORD()
    hwnd = pointer.hwnd
    if not user.GetLayeredWindowAttributes(hwnd, c.byref(key), c.byref(opacity), c.byref(flags)):
        raise c.WinError()
    if not flags.value & 1 or key.value != 0x030201:
        raise AssertionError("Unexpected color key")
    n = pointer.frames[0].width()
    source = w.HDC(user.GetDC(hwnd))
    dc = w.HDC(gdi.CreateCompatibleDC(source))
    bmp = w.HBITMAP(gdi.CreateCompatibleBitmap(source, n, n))
    old = w.HANDLE(gdi.SelectObject(dc, bmp))
    try:
        if not user.PrintWindow(hwnd, dc, 2):
            raise c.WinError()
        return {(x, y) for y in range(n) for x in range(n) if gdi.GetPixel(dc, x, y) not in (0, key.value)}
    finally:
        gdi.SelectObject(dc, old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(dc)
        user.ReleaseDC(hwnd, source)


def main():
    c.windll.user32.SetProcessDpiAwarenessContext(-4)
    root = tk.Tk()
    root.withdraw()
    try:
        pointer = LivePointer(root, 1)
        pointer.position = (300, 300)
        for index, frame in enumerate(pointer.frames):
            pointer._show(index)
            root.update()
            time.sleep(.06)
            pixels = read_popup(pointer)
            # DWM resampling may extend an edge by one device pixel.
            expected = {(x, y) for y in range(frame.height()) for x in range(frame.width())
                        if frame.get(x, y) != (1, 2, 3)}
            neighborhood = {(x+dx, y+dy) for x, y in expected
                            for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
            outside = pixels - neighborhood
            print(index, len(pixels), "painted,", len(outside), "outside silhouette")
            if outside or len(pixels & expected) < .85*len(expected):
                raise AssertionError("Unexpected popup backing or missing cursor")
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
