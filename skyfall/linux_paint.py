"""Cairo vector artwork for a temporary SkyFall guide. No desktop pixels are read."""

from math import cos, pi, sin


def canvas(screen_width, screen_height, box):
    x, y, w, h = box
    left, top = max(0, x - 126), max(0, y - 106)
    right, bottom = min(screen_width, x + w + 150), min(screen_height, y + h + 106)
    return left, top, right - left, bottom - top


def paint(bounds, box, title, tool, seconds, rtl=False):
    import cairo

    left, top, width, height = bounds
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    cr = cairo.Context(surface)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    ink, paper, mint = (.06, .10, .19), (1, 1, 1), (.35, .96, .78)
    blue, coral = (.17, .32, .96), (1, .27, .15)
    x, y, w, h = box
    x, y = x - left, y - top
    cx, cy = x + w / 2, y + h / 2
    if title in ("Checkbox", "Radio") and tool in ("point", "arrow") and w > 80:
        cx = x + (w - 10 if rtl else 10)
    glide = 1 - max(0, 1 - seconds / .23) ** 3
    progress = 1 - max(0, 1 - max(0, seconds - .15) / .34) ** 2

    def outline(color, size=3):
        cr.set_source_rgb(*paper)
        cr.set_line_width(size + 3)
        cr.stroke_preserve()
        cr.set_source_rgb(*color)
        cr.set_line_width(size)
        cr.stroke()

    # Leave the center readable. Sweep the ink in the same direction as the pointer.
    if progress and tool == "ring":
        for i in range(1 + round(128 * progress)):
            t = 2 * pi * i / 128 + .48
            cr.line_to(cx + (w / 2 + 7) * cos(t), cy + (h / 2 + 7) * sin(t) + 1.3 * sin(3 * t))
        outline(blue)
    elif progress and tool == "pen":
        for i in range(1 + round(64 * progress)):
            t = i / 64
            cr.line_to(x + w * t, y + h - 2.5 - sin(t * 2 * pi) * 1.6)
        outline(blue, 4)
    elif tool == "arrow":
        dx = 1 if title in ("Checkbox", "Radio") and rtl else -1
        if cx + dx * 85 < 0 or cx + dx * 85 > width:
            dx = -dx
        dy = 1 if height - cy >= 85 else -1
        for i in range(1 + round(56 * progress)):
            t = 1 - i / 56
            cr.line_to(cx + dx * (6 + 72 * t), cy + dy * (3 + 62 * t ** 2))
        if progress > .88:
            cr.move_to(cx + dx * 20, cy - dy * 5)
            cr.line_to(cx + dx * 6, cy + dy * 3)
            cr.line_to(cx + dx * 17, cy + dy * 15)
        outline(coral, 4)

    # A rounded badge only ever contains a role or a tab ordinal.
    cr.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(13)
    badge = 38 + cr.text_extents(title).x_advance
    bx = max(3, min(width - badge - 3, cx - badge / 2))
    if w >= badge:
        bx = max(x, min(x + w - badge, bx))
    by = y - 47 if y >= 50 else y + h + 15
    if by + 30 <= height:
        cr.arc(bx + badge - 14, by + 14, 14, -pi / 2, pi / 2)
        cr.arc(bx + 14, by + 14, 14, pi / 2, 3 * pi / 2)
        cr.close_path()
        cr.set_source_rgb(*ink)
        cr.fill_preserve()
        cr.set_source_rgb(*paper)
        cr.set_line_width(1.5)
        cr.stroke()
        cr.arc(bx + 14, by + 14, 3.5, 0, pi * 2)
        cr.set_source_rgb(*mint)
        cr.fill()
        cr.move_to(bx + 25, by + 18.5)
        cr.set_source_rgb(*paper)
        cr.show_text(title)

    px = cx if tool == "point" else x + .83 * w
    py = cy if tool == "point" else y + h - 3
    if tool == "point" and title not in ("Checkbox", "Radio"):
        px += min(28, .32 * w)
    if tool == "arrow":
        px, py = cx + dx * 78, cy + dy * 65
    flip_x, flip_y = (-1 if width - px < 36 else 1), (-1 if height - py < 40 else 1)
    cr.translate(px + flip_x * (1 - glide) * 43, py + flip_y * (1 - glide) * 27)
    cr.scale(flip_x, flip_y)
    cr.move_to(0, 0)
    for a, b in ((26, 15), (15, 17), (9, 29)):
        cr.line_to(a, b)
    cr.close_path()
    cr.set_source_rgb(*ink)
    cr.fill_preserve()
    cr.set_line_width(2.5)
    cr.set_source_rgb(*paper)
    cr.stroke()
    cr.move_to(5, 6)
    cr.line_to(19, 14)
    cr.line_to(12, 14)
    cr.line_to(9.5, 21)
    cr.close_path()
    cr.set_source_rgb(*mint)
    cr.fill()
    return surface
