"""Render an illustrative walkthrough using the X11 layer's production Cairo artwork."""

import io
import sys

from skyfall.audit import branch
from skyfall.linux_paint import canvas, paint


W, H = 888, 332
STEPS = (
    ((108, 145, 148, 48), "Button", "ring"),
    ((394, 148, 108, 42), "Checkbox", "arrow"),
    ((635, 147, 124, 44), "Tab", "pen"),
)


def scene(index, seconds):
    import cairo

    page = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(page)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)

    def color(hex_rgb):
        cr.set_source_rgb(*(n/255 for n in bytes.fromhex(hex_rgb)))

    def box(x, y, w, h, r, fill):
        from math import pi
        cr.new_path()
        for a, b, i in ((x+w-r, y+r, -1), (x+w-r, y+h-r, 0), (x+r, y+h-r, 1), (x+r, y+r, 2)):
            cr.arc(a, b, r, i*pi/2, (i+1)*pi/2)
        cr.close_path()
        color(fill)
        cr.fill()

    def label(x, y, string, size, ink="152637", bold=False):
        cr.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL,
                            cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(size)
        color(ink)
        cr.move_to(x, y)
        cr.show_text(string)

    def line(x, y, u, v, ink="d3dee5", weight=1.5):
        color(ink)
        cr.set_line_width(weight)
        cr.move_to(x, y)
        cr.line_to(u, v)
        cr.stroke()

    color("eff4f7")
    cr.paint()
    cr.move_to(34, 22)
    cr.line_to(61, 22)
    cr.line_to(48, 45)
    cr.close_path()
    color("086654")
    cr.fill()
    line(42, 24, 48, 34, "92f0ce", 4)
    label(72, 40, "Open Computer Use", 18, bold=True)
    line(295, 23, 295, 43)
    label(316, 39, "Control walkthrough", 16, "4d6175")
    for i in range(3):
        box(710+i*50, 30, 42, 6, 3, "086654" if i <= index else "cad8df")

    box(30, 65, 828, 201, 18, "e0e9ee")
    box(30, 63, 828, 201, 18, "ffffff")
    line(314, 140, 314, 200, "e6ecef")
    line(562, 140, 562, 200, "e6ecef")
    box(108, 145, 148, 48, 10, "e9eff6")
    box(143, 159, 17, 20, 2, "253b50")
    box(145, 161, 13, 16, 1, "ffffff")
    box(139, 164, 25, 11, 3, "253b50")
    box(145, 171, 13, 6, 1, "ffffff")
    label(177, 176, "Print", 19, bold=True)
    box(394, 159, 20, 20, 4, "516c83")
    box(396, 161, 16, 16, 2, "ffffff")
    label(427, 176, "Grid", 19, bold=True)
    label(654, 175, "Preview", 19, bold=True)
    line(599, 192, 797, 192, "d2dce7")
    label(35, 305, "Circle Print, then draw an arrow to Grid, then underline Preview.", 17, "354c62")

    rect, role, tool = STEPS[index]
    bounds = canvas(W, H, rect)
    layer = paint(bounds, rect, role, tool, seconds, step=(index+1, len(STEPS)),
                  name=("Print", "Grid", "Preview")[index], state=(None, "Unchecked", "Not selected")[index])
    cr.set_source_surface(layer, bounds[0], bounds[1])
    cr.paint()
    return page


def main():
    if not branch().startswith("lab/"):
        raise SystemExit("Run only on a lab/* branch.")
    if "--still" in sys.argv:
        scene(int(sys.argv[2]) if len(sys.argv) == 3 else 0, .75).write_to_png(sys.stdout.buffer)
        return
    from PIL import Image
    frames = []
    durations = []
    for i in range(len(STEPS)):
        for frame in range(15):
            buffer = io.BytesIO()
            scene(i, frame*.05).write_to_png(buffer)
            buffer.seek(0)
            frames.append(Image.open(buffer).convert("RGB"))
            durations.append(50 if frame < 14 else 850)
    frames[0].save(sys.stdout.buffer, format="GIF", save_all=True, append_images=frames[1:],
                   duration=durations, loop=0, optimize=True, disposal=1)


if __name__ == "__main__":
    main()
