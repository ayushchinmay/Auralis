"""Open only a verified expandable top menu on the lab's private X server."""
import time

from benchmarks.linux_lab import check, owned_server
from skyfall.linux_ink import visible_owner
from skyfall.linux_menus import discover


def measure(backend, server, display, window, mousepad):
    from Xlib import X, XK

    expected = ("View", "Color Scheme", "Solarized Dark") if mousepad else ("Edit", "Format", "Join Lines")
    api = backend.api

    def box(node):
        node.clear_cache()
        area = node.get_extents(api.CoordType.SCREEN)
        return [area.x, area.y, area.width, area.height]

    def move(node, owner, child):
        own = overlay(display, child).id
        rect = box(node)
        check(node.get_process_id() == backend.pid and node.get_role() == api.Role.MENU
              and node.get_child_count() > 0 and owner and visible_owner(display, rect, own, backend.pid) == owner
              and display.get_input_focus().focus == window, "expandable item")
        x, y, w, h = rect
        owned_server(display, server)
        display.xtest_fake_input(X.MotionNotify, x=x+w//2, y=y+h//2)
        display.sync()

    status, path, nodes = discover(backend, expected[-1], prefix=expected[:-1], chain=True)
    check(status == "found" and path == expected, "path")
    from contextlib import closing
    from pathlib import Path
    from Xlib.ext import shape
    from Xlib.error import BadWindow, BadDrawable
    from benchmarks.linux_lab import overlay, vanished
    from skyfall.ask import Workspace
    from skyfall.audit import Run
    from skyfall.config import load_config
    from skyfall.linux_paint import canvas
    from skyfall.session import Session

    def wait_for(index, child):
        screen = display.screen()
        end = time.monotonic() + 2
        while time.monotonic() < end:
            layer = overlay(display, child)
            rect = box(nodes[index])
            if layer and rect[0] >= 0:
                try:
                    pos = screen.root.translate_coords(layer, 0, 0)
                    geo = layer.get_geometry()
                except (BadWindow, BadDrawable):
                    # A transition replaces the old overlay between X requests.
                    continue
                actual = (pos.x, pos.y, geo.width, geo.height)
                if actual == canvas(screen.width_in_pixels, screen.height_in_pixels, rect):
                    check(not layer.shape_get_rectangles(shape.SK.Input).rectangles, "input shape")
                    return visible_owner(display, rect, layer.id, backend.pid)
            time.sleep(.01)
        raise AssertionError(f"missing step {index+1}")

    run = Run()
    with closing(Session(load_config(Path("config.yaml")), run)) as session, closing(Workspace(session)) as work:
        work.connect(backend.pid)
        scoped = f"{path[-1]} in the {path[1]} submenu of {path[0]}"
        for label in ("Password", "Unknown", "Join Lines then Save",
                      scoped + " then Save", f"{path[-1]} in the {path[1]} submenu of File",
                      f"{path[-1]} in the Other submenu of {path[0]}"):
            check(work.preview("Follow menu for " + label, ai=True).outcome == "abstain", "unknown")
        for label in (path[-1], scoped, scoped, path[-1], scoped):
            start = time.monotonic()
            review = work.preview("Follow menu for " + label, ai=True)
            check(review.outcome == "scheduled" and review.detail.startswith(" → ".join(path)), str(review.outcome))
            child = session.backend.guide.child
            check(wait_for(0, child) == window.id, "menu bar")
            first = time.monotonic()
            move(nodes[0], window.id, child)
            display.xtest_fake_input(X.ButtonPress, 1)
            display.xtest_fake_input(X.ButtonRelease, 1)
            display.sync()
            popup = wait_for(1, child)
            second = time.monotonic()
            check(popup and popup != window.id, "first popup")
            move(nodes[1], popup, child)
            nested = wait_for(2, child)
            third = time.monotonic()
            check(nested and nested not in (window.id, popup), "nested popup")
            check(not work.pending and not session.pending and not session.router and not session.fallback_request,
                  "unexpected action or inference")
            owned_server(display, server)
            check(display.get_input_focus().focus == window, "focus")
            for _ in range(2):
                key = display.keysym_to_keycode(XK.XK_Escape)
                display.xtest_fake_input(X.KeyPress, key)
                display.xtest_fake_input(X.KeyRelease, key)
            display.sync()
            vanished(display, child)
            print("follow ms", [round(1000*(b-a), 2) for a,b in zip((start, first, second, third),
                                                                      (first, second, third, time.monotonic()))])
            time.sleep(.1)
        check(work.preview("Follow menu for " + path[-1]).outcome == "scheduled", "reopen")
        check(wait_for(0, child) == window.id, "bar")
        owned_server(display, server)
        check(display.get_input_focus().focus == window, "focus")
        display.xtest_fake_input(X.KeyPress, key)
        display.xtest_fake_input(X.KeyRelease, key)
        display.sync()
        vanished(display, child)
        print("escape before opening verified")
    run.finish(False)
