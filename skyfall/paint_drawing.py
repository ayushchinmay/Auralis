"""Render a fresh drawing locally and open it as a separate document in Paint."""
import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass
import re
import subprocess
from struct import pack
from time import monotonic
from uuid import uuid4
import zlib

from . import launch, named_window, store_apps, target
from .ollama import ProbeError


@dataclass(frozen=True)
class Sketch:
    subject: str
    color: str


COLORS = dict(red="e25c45", blue="5e9cdf", green="64be83", pink="f79da7",
              yellow="ffd376", orange="ff9346", purple="b38ee9", white="fff9ed")


def request(text):
    text = " ".join(text.lower().split()).strip(".!?, ")
    match = re.fullmatch(
        r"(?:(?:can|could|would) you )?(?:please )?"
        r"(?:(?:open|start|launch) (?:ms |microsoft )?paint,? (?:(?:and )?(?:then )?))?"
        r"(?:draw|paint|sketch|make) (?:me )?(?:(?:a|an|the) )?(?:picture of (?:a )?)?"
        r"(?:(?:simple|small|little|cute|beautiful|nice) )?"
        r"(?:(\w+) )?(house|home|cottage|tree|sun|flower)"
        r"(?: (?:in|on|using) (?:ms |microsoft )?paint)?(?: for me)?(?: please)?", text)
    if match and (not match[1] or match[1] in COLORS):
        return Sketch({"home": "house", "cottage": "house"}.get(match[2], match[2]), match[1] or "")


def render(sketch):
    """Draw antialiased vector shapes into a memory bitmap using Windows GDI+."""
    width, height = 960, 640
    pixels = c.create_string_buffer(width * height * 4)
    gdip = c.WinDLL("gdiplus", winmode=0x800)
    token, bitmap, graphics = c.c_void_p(), c.c_void_p(), c.c_void_p()

    def run(fn, *args):
        if fn(*args):
            raise OSError("GDI+ drawing failed")

    def shape(color, points=None, oval=None):
        brush = c.c_void_p()
        run(gdip.GdipCreateSolidFill, c.c_uint32(0xff000000 | int(color, 16)), c.byref(brush))
        try:
            if oval:
                run(gdip.GdipFillEllipseI, graphics, brush, *oval)
            else:
                coords = (c.c_int * len(points))(*points)
                run(gdip.GdipFillPolygonI, graphics, brush, coords, len(points)//2, 0)
        finally:
            gdip.GdipDeleteBrush(brush)

    def oval(color, x, y, a, b):
        shape(color, oval=(x, y, a, b))

    def box(color, x, y, a, b):
        shape(color, (x,y, x+a,y, x+a,y+b, x,y+b))

    def tree(x, y, color):
        box("794635", x-12, y-155, 24, 155)
        oval("206b60", x-86, y-254, 172, 184)
        oval(color, x-88, y-277, 158, 176)
        oval(color, x-60, y-310, 118, 150)
        oval("b2d868", x-46, y-276, 23, 36)
        oval("b2d868", x-63, y-231, 14, 17)

    def flower(x, y, color):
        box("286b51", x-6, y-180, 12, 180)
        oval("3b9b61", x, y-90, 85, 42)
        oval("287d59", x-78, y-61, 80, 37)
        for dx, dy in ((0,-70), (62,-35), (62,35), (0,70), (-62,35), (-62,-35)):
            oval(color, x+dx-50, y+dy-230, 100, 100)
        oval("ffcd52", x-48, y-228, 96, 96)

    def house(color):
        box("e48b67", 593, 155, 54, 140)
        box("893e3b", 585, 145, 70, 22)
        box("af6652", 268, 322, 424, 187)
        box(color, 268, 312, 424, 184)
        shape(color, (268,316, 480,151, 692,316))
        shape("743744", (215,323, 480,110, 745,323, 691,323, 480,162, 269,323))
        shape("d65441", (206,309, 480,89, 754,309, 700,309, 480,134, 260,309))
        for x in (310, 560):
            box("fff7df", x, 336, 90, 97)
            box("34627b", x+8, 344, 74, 81)
            box("80c9db", x+8, 352, 74, 73)
            box("fff7df", x+41, 341, 8, 90)
            box("fff7df", x+6, 379, 78, 8)
            box("ac5041", x-6, 433, 102, 10)
        oval("fff8df", 445, 210, 70, 70)
        oval("39758a", 454, 219, 52, 52)
        box("fff8df", 477, 218, 6, 54)
        box("fff8df", 453, 242, 54, 6)
        oval("21505b", 432, 322, 96, 96)
        box("21505b", 432, 370, 96, 132)
        oval("397984", 440, 330, 80, 80)
        box("397984", 440, 370, 80, 132)
        oval("ffd965", 494, 420, 14, 14)
        box("f6ead0", 418, 500, 124, 13)
        box("ceab91", 407, 513, 146, 14)

    params = (c.c_uint32 * 6)(1)
    run(gdip.GdiplusStartup, c.byref(token), params, None)
    try:
        run(gdip.GdipCreateBitmapFromScan0, width, height, width*4, 0x26200a, pixels, c.byref(bitmap))
        run(gdip.GdipGetImageGraphicsContext, bitmap, c.byref(graphics))
        run(gdip.GdipSetSmoothingMode, graphics, 4)
        box("aee5f2", 0, 0, width, height)
        color = COLORS.get(sketch.color)
        if sketch.subject == "sun":
            oval(color or "ffbb46", 317, 63, 326, 326)
        else:
            oval("ffdc6a", 741, 61, 132, 132)
        for x,y in ((53,112),(661,189)):
            for dx,dy,d in ((0,19,55),(29,-12,86),(98,10,64)):
                oval("fffdf4", x+dx, y+dy, d, d)
            box("fffdf4", x+26, y+43, 105, 31)
        oval("75b69a", -283, 340, 1040, 460)
        oval("59a887", 366, 321, 1040, 480)
        oval("98cd75", -300, 435, 1560, 462)
        if sketch.subject == "house":
            tree(163, 493, "409966")
            tree(798, 518, "378859")
            shape("f3d2a0", (437,500, 518,500, 643,640, 323,640))
            house(color or "ffcf89")
        elif sketch.subject == "tree":
            tree(480, 510, color or "409966")
        elif sketch.subject == "flower":
            flower(480, 510, color or "f4616b")
        for x,y in ((55,518),(258,564),(791,575),(881,490),(123,597),(708,538)):
            for dx,dy in ((0,0),(28,12),(53,-6)):
                oval("fff6db", x+dx, y+dy, 12, 9)
    finally:
        if graphics:
            gdip.GdipDeleteGraphics(graphics)
        if bitmap:
            gdip.GdipDisposeImage(bitmap)
        gdip.GdiplusShutdown(token)

    def chunk(tag, data):
        return pack(">I", len(data)) + tag + data + pack(">I", zlib.crc32(tag + data))
    rgb = bytearray(width*height*3)
    for channel in range(3):
        rgb[channel::3] = pixels.raw[2-channel::4]
    rows = b"".join(b"\0"+rgb[i:i+width*3] for i in range(0, len(rgb), width*3))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def draw(sketch, directory, origin, stop):
    if stop.is_set():
        raise ProbeError("tabs_cancelled")
    image = render(sketch)
    path = (directory / f"{sketch.subject}-{uuid4().hex[:10]}.png").resolve()
    desktop = named_window.Desktop()
    with target.caller(origin) as check, launch.executable("mspaint", desktop) as exe:
        check()
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        with path.open("xb") as output:
            output.write(image)
        try:
            if stop.is_set() or not store_apps._input_desktop():
                raise ProbeError("tabs_cancelled")
            check()
            subprocess.Popen([str(exe), str(path)], executable=str(exe), cwd=exe.parent,
                             env=launch.application_environment(), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            deadline = monotonic() + 8
            while not stop.is_set() and monotonic() < deadline:
                for _, hwnd, _ in named_window._matching(desktop, "mspaint", {str(exe).lower()}, stop):
                    if desktop.ready(hwnd) and path.stem in desktop.window_title(hwnd):
                        return f"{sketch.subject.title()} opened in Paint", "Use Save As to keep a copy."
                stop.wait(.08)
        except (OSError, ProbeError):
            if stop.is_set():
                raise
    return "Drawing saved. Could not verify Paint.", str(path)
