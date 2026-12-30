"""Cairo vector artwork for a temporary Open Computer Use guide. No desktop pixels are read."""

from math import cos, hypot, pi, sin

from .config import guide_seconds


def canvas(screen_width, screen_height, box):
    x, y, w, h = box
    left, top = max(0, x - 126), max(0, y - 106)
    right, bottom = min(screen_width, x + w + 150), min(screen_height, y + h + 106)
    return left, top, right - left, bottom - top


def trace(points, progress):
    """Reveal the same distance along the stroke that the cursor travels."""
    distances = [hypot(x1-x0, y1-y0) for (x0, y0), (x1, y1) in zip(points, points[1:])]
    remaining = sum(distances) * min(1, max(0, progress))
    result = [points[0]]
    for (x, y), length in zip(points[1:], distances):
        if length > remaining:
            a, b = result[-1]
            result.append((a+(x-a)*remaining/length, b+(y-b)*remaining/length))
            break
        result.append((x, y))
        remaining -= length
    return result


def dart_position(px, py, width, height, glide):
    sx, sy = (-1 if width-px < 36 else 1), (-1 if height-py < 40 else 1)
    px = max(3, min(width-3, px + sx*(1-glide)*43))
    py = max(3, min(height-3, py + sy*(1-glide)*27))
    return px, py, sx, sy


def badge_top(y, h, height, bh, tip, direction):
    """Allow for the full pointer including the reflected shadow at the bottom edge."""
    above = min(y - 19, tip - (37 if direction < 0 else 8)) - bh
    if above >= 3:
        return above
    below = max(y + h + 15, tip + (37 if direction > 0 else 8))
    if below + bh + 3 <= height:
        return below
    return None


def pointer(cr, cairo, px, py, sx, sy):
    """Use the same rounded dart, rim and shading as the Windows layer."""
    cr.translate(px, py)
    cr.scale(1.10*sx, 1.10*sy)
    cr.move_to(0, 3)
    cr.curve_to(-.6, .9, .9, -.6, 3, 0)
    cr.line_to(22, 6.6)
    cr.curve_to(25, 7.8, 25, 11, 22, 12.3)
    cr.line_to(16, 14.4)
    cr.curve_to(14.9, 14.8, 14.6, 15.3, 14.2, 16.4)
    cr.line_to(12, 22.2)
    cr.curve_to(10.9, 25.1, 7.6, 25.1, 6.6, 22)
    cr.close_path()
    path = cr.copy_path()
    cr.new_path()
    cr.save()
    cr.translate(0, 2)
    cr.append_path(path)
    cr.set_source_rgba(.01, .04, .12, .095)
    for stroke in (8, 6, 4, 2):
        cr.set_line_width(stroke)
        cr.stroke_preserve()
    cr.new_path()
    cr.restore()
    cr.append_path(path)
    gradient = cairo.LinearGradient(0, 0, 15, 24)
    gradient.add_color_stop_rgb(0, .135, .137, .17)
    gradient.add_color_stop_rgb(1, .016, .027, .051)
    cr.set_source(gradient)
    cr.fill_preserve()
    cr.set_source_rgb(1, 1, 1)
    cr.set_line_width(2.1)
    cr.stroke()


KNOWN = {s.casefold(): s for s in (
    "Print", "Preview", "Save", "Save as", "Open", "New", "Close", "Cancel", "Apply", "Settings",
    "Preferences", "Help", "Home", "View", "File", "Edit", "Insert", "Format", "Tools", "Window",
    "Search", "Find", "Replace", "Undo", "Redo", "Copy", "Paste", "Zoom in", "Zoom out",
    "Show gridlines", "Grid", "Gridlines", "Snap to grid", "Show ruler", "Show hidden files",
    "Dark mode", "Full screen", "Play", "Pause", "Stop", "Mute", "Mixer", "Track volume",
    "Export", "Import", "Timeline", "Overview", "Files", "Layers", "Properties", "Extensions"
)}


def describe(title, name, state, step, partial, inferred):
    from .grounding import normalize
    role = "Radio button" if title == "Radio" else title
    known = KNOWN.get(normalize(name))
    if partial:
        role = "Possible " + role.lower()
    elif inferred:
        role = "AI suggestion · " + role.lower()
    elif known:
        role = known + " " + role.lower()
    detail = state if not partial and not inferred else None
    if step:
        return f"Step {step[0]} of {step[1]}", role + (" · " + detail if detail else "")
    return role, detail


def paint(bounds, box, title, tool, seconds, rtl=False, step=None, *, partial=False, inferred=False,
          name=None, state=None, goal=None):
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
    duration = guide_seconds(tool)
    glide = 1 - max(0, 1 - seconds / (.28*duration)) ** 3
    progress = 1 - max(0, 1 - max(0, seconds / duration - .28) / .62) ** 2

    def outline(color, size=3):
        cr.set_source_rgb(*paper)
        cr.set_line_width(size + 3)
        cr.stroke_preserve()
        cr.set_source_rgb(*color)
        cr.set_line_width(size)
        cr.stroke()

    px, py = cx, cy
    if tool == "point" and title not in ("Checkbox", "Radio"):
        px += min(28, .32*w)
    points = []
    color, size = blue, 3
    if tool == "ring":
        for i in range(129):
            t = 2 * pi * i / 128 + .48
            points.append((cx + (w / 2 + 7) * cos(t), cy + (h / 2 + 7) * sin(t) + 1.3 * sin(3*t)))
    elif tool == "pen":
        size = 4
        for i in range(65):
            t = i / 64
            points.append((x + w*t, y + h - 2.5 - sin(t*2*pi)*1.6))
    elif tool == "arrow":
        color, size = coral, 4
        dx = 1 if title in ("Checkbox", "Radio") and rtl else -1
        if cx + dx * 85 < 0 or cx + dx * 85 > width:
            dx = -dx
        dy = 1 if height - cy >= 85 else -1
        for i in range(57):
            t = 1 - i / 56
            points.append((cx + dx*(6 + 72*t), cy + dy*(3 + 62*t**2)))
    if points:
        path = trace(points, progress)
        px, py = path[-1]
        for a, b in path:
            cr.line_to(a, b)
        if tool == "arrow" and progress > .96:
            cr.move_to(cx + dx * 20, cy - dy * 5)
            cr.line_to(cx + dx * 6, cy + dy * 3)
            cr.line_to(cx + dx * 17, cy + dy * 15)
        outline(color, size)

    # Do not echo arbitrary text received from the desktop.
    caption, detail = describe(title, name, state, step, partial, inferred)
    if goal and state and not (partial or inferred or step):
        from .control_questions import answer
        detail = answer(goal, state)
    cr.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(13)
    badge = 38 + max(cr.text_extents(line).x_advance for line in (caption, detail or ""))
    bh = 50 if detail else 28
    bx = max(3, min(width - badge - 3, cx - badge / 2))
    if w >= badge:
        bx = max(x, min(x + w - badge, bx))
    dart = dart_position(px, py, width, height, glide)
    by = badge_top(y, h, height, bh, dart[1], dart[3])
    if badge + 6 <= width and by is not None:
        cr.arc(bx + badge - 14, by + 14, 14, -pi / 2, 0)
        cr.arc(bx + badge - 14, by + bh - 14, 14, 0, pi / 2)
        cr.arc(bx + 14, by + bh - 14, 14, pi / 2, pi)
        cr.arc(bx + 14, by + 14, 14, pi, 3 * pi / 2)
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
        cr.show_text(caption)
        if detail:
            cr.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.move_to(bx + 25, by + 38)
            cr.set_source_rgb(*mint)
            cr.show_text(detail)

    pointer(cr, cairo, *dart)
    return surface
