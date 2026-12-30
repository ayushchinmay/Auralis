"""Exercise our real launcher on an isolated Windows desktop. No microphone or input injection."""
from ctypes import wintypes as w
import ctypes as c
import os
from pathlib import Path
import struct
import sys
import traceback
from threading import Event
import zlib

from benchmarks import windows_lab as lab


def png(hwnd, path):
    owner = w.DWORD()
    lab.user.GetWindowThreadProcessId(hwnd, c.byref(owner))
    lab.check(owner.value == os.getpid(), "only capture the test app")
    user, gdi = lab.user, c.WinDLL("gdi32")
    rect = w.RECT()
    user.GetWindowRect(hwnd, c.byref(rect))
    x,y=rect.right-rect.left,rect.bottom-rect.top
    assert 0<x<=2400 and 0<y<=1600
    count=x*y*4
    header=struct.pack("<IiiHHIIiiII",40,x,-y,1,32,0,count,0,0,0,0)
    gdi.CreateCompatibleDC.restype=gdi.CreateDIBSection.restype=gdi.SelectObject.restype=w.HANDLE
    data=c.c_void_p()
    dc=w.HDC(gdi.CreateCompatibleDC(None))
    bmp=w.HANDLE(gdi.CreateDIBSection(dc,header,0,c.byref(data),None,0))
    old=w.HANDLE(gdi.SelectObject(dc,bmp))
    try:
        if not data.value or not user.PrintWindow(w.HWND(hwnd),dc,2):
            raise RuntimeError("PrintWindow failed")
        raw=c.string_at(data,count)
    finally:
        gdi.SelectObject(dc,old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(dc)
    rgb=bytearray(x*y*3)
    for channel in range(3):
        rgb[channel::3]=raw[2-channel::4]
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))
    scan=b"".join(b"\0"+rgb[i:i+3*x] for i in range(0,len(rgb),3*x))
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b'IHDR',struct.pack('>IIBBBBB',x,y,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(scan))+chunk(b'IEND',b''))
    return x,y,len(set(rgb))


def child(name, folder):
    lab.api()
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    from skyfall import desktop_bar
    from skyfall.cli import main
    from skyfall.windows import compiled_helper
    original = desktop_bar.DesktopBar
    results = []

    class Inspect(original):
        def __init__(self, root):
            super().__init__(root)
            root.after(250, self.verify)

        def verify(self):
            try:
                visible = lab.windows(desk, os.getpid())
                lab.check(len(visible) == 1 and visible[0][0] == self.hwnd, "unexpected windows " + str(visible))
                lab.check(self.root.winfo_height() == self.height and self.ticket is None, "bar only, mic idle")
                results.append("Startup, one visible window " + str(png(self.hwnd, folder / "idle.png")))
                self.reveal()
                self.gear.invoke()
                self.root.update()
                lab.check(self.exit.winfo_viewable() and self.options.winfo_viewable(), f"hover {self.exit.winfo_viewable()}, settings {self.options.winfo_viewable()}, {self.root.geometry()}")
                results.append("Settings " + str(png(self.hwnd, folder / "settings.png")))
                self.escape()
                ticket = self.ticket = Event()
                self.entry.insert(0, "A draft")
                self.events.put((ticket, "text", "stale transcript"))
                self.poll()
                lab.check(self.text.get() == "A draft" and ticket.is_set(), "late voice result overwrote draft")
                results.append("Draft preserved after revoking speech")
                self.escape()
                lab.check(not self.text.get() and not self.options.winfo_manager(), "esc resets")
                self.exit.invoke()
                results.append("Close button exited")
            except Exception:
                traceback.print_exc()
                self.root.quit()

    desktop_bar.DesktopBar = Inspect
    main(["panel"])
    lab.check(len(results) == 4, "bar test failed")
    with compiled_helper(None, "VoiceInput") as exe:
        lab.check(Path(exe).is_file(), "voice helper missing")
    results.append("VoiceInput compiled without opening the microphone")
    (folder / "result.txt").write_text("\n".join(results), encoding="utf8")


def run():
    with lab.desktop() as (desk, name):
        folder = Path("artifacts/runs", name).resolve()
        folder.mkdir(parents=True)
        print(folder, flush=True)
        args = [sys.executable, "-B", "-m", "benchmarks.bar_smoke", name, str(folder)]
        with lab.launch(desk, name, args, Path.cwd()) as proc:
            lab.check(lab.kernel.WaitForSingleObject(proc.process, 30000) == 0, "bar timeout")
        if (folder / "error.txt").stat().st_size:
            raise RuntimeError((folder / "error.txt").read_text(encoding="utf8"))
        print((folder / "result.txt").read_text(encoding="utf8"))


if __name__ == "__main__":
    if len(sys.argv) == 1:
        run()
    else:
        with (Path(sys.argv[2]) / "error.txt").open("x", encoding="utf8") as log:
            sys.stderr = log
            try:
                child(sys.argv[1], Path(sys.argv[2]))
            except Exception:
                traceback.print_exc()
                sys.exit(1)
