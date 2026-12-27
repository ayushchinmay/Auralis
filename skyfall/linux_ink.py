"""A local X11 guide. Keep GTK on its own main thread, separate from Tk and AT-SPI."""

import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import time

from .annotations import GUIDES
from .config import MOTION


class X11Guide:
    def __init__(self, run=None):
        self.motion = getattr(run, "motion", "standard")
        self.child = None
        self.active = False

    @staticmethod
    def available():
        return (sys.platform == "linux" and not os.environ.get("WAYLAND_DISPLAY")
                and not os.environ.get("SSH_CONNECTION")
                and os.environ.get("XDG_SESSION_TYPE", "x11").lower() == "x11"
                and bool(re.fullmatch(r":[0-9]{1,5}(?:\.0)?", os.environ.get("DISPLAY", ""))))

    def _ask(self, request, timeout):
        data = json.dumps(request, ensure_ascii=True).encode("ascii")
        if len(data) > 4000:
            raise ValueError
        child = self.child
        child.stdin.write(data + b"\n")
        child.stdin.flush()
        if not select.select([child.stdout], [], [], timeout)[0]:
            raise TimeoutError
        reply = child.stdout.readline(32).strip().decode("ascii")
        if request is None:
            allowed = ("cleared",)
        elif request == "showing":
            allowed = ("scheduled", "drawing", "hidden")
        elif isinstance(request, dict) and request.get("probe"):
            allowed = ("ready", "hidden", "preview", "stale")
        else:
            allowed = ("scheduled", "hidden", "preview", "stale")
        if reply not in allowed:
            raise ValueError
        self.active = reply in ("scheduled", "drawing")
        return reply

    def show(self, request):
        if not self.available():
            return "preview"
        try:
            if self.child is None or self.child.poll() is not None:
                self.close()
                self.child = subprocess.Popen(
                    [sys.executable, "-B", "-E", "-s", "-m", "skyfall.linux_ink"], stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    cwd=Path(__file__).resolve().parent.parent,
                    env=dict(os.environ, OCU_GUIDE_MOTION=self.motion, GDK_BACKEND="x11", NO_AT_BRIDGE="1"))
            return self._ask(request, 3)
        except (OSError, ValueError):
            self.close()
            return "preview"

    def dismiss(self):
        if self.active:
            try:
                if self._ask(None, .25) == "cleared":
                    return
            except (OSError, ValueError):
                pass
            self.close()

    def showing(self):
        if self.active and self.child is not None:
            try:
                return self._ask("showing", .5) == "scheduled"
            except (OSError, ValueError):
                self.close()
        return False

    def close(self):
        child, self.child = self.child, None
        self.active = False
        if child is not None:
            with child:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=.5)
                    except subprocess.TimeoutExpired:
                        child.kill()


def visible_owner(display, box, own, pid):
    """Accept only the topmost client containing the entire rectangle, through WM frames."""
    from Xlib import X, Xatom

    root = display.screen().root
    x, y, w, h = box
    screen = display.screen()
    if (min(x, y) < 0 or x + w > screen.width_in_pixels or y + h > screen.height_in_pixels
            or not 6 <= w <= 1200 or not 6 <= h <= 480):
        return None
    atom = display.intern_atom("_NET_WM_PID")
    parent = root
    for _ in range(5):
        for window in reversed(parent.query_tree().children):
            if window.id == own:
                continue
            flags = window.get_attributes()
            if flags.map_state != X.IsViewable or flags.win_class == X.InputOnly:
                continue
            geo = window.get_geometry()
            pos = root.translate_coords(window, 0, 0)
            left, top = pos.x, pos.y
            right, bottom = left + geo.width, top + geo.height
            if right <= x or bottom <= y or left >= x + w or top >= y + h:
                continue
            if left > x or top > y or right < x + w or bottom < y + h:
                return None
            prop = window.get_full_property(atom, Xatom.CARDINAL)
            if prop is not None:
                return window.id if list(prop.value) == [pid] else None
            parent = window
            break
        else:
            break
    return None


def resolve(api, request):
    """Resolve the original query again on this connection. Never read a numbered tab's name."""
    from .atspi import LinuxFinder, LinuxTabs
    pid = request["pid"]
    if "index" in request:
        backend = LinuxTabs(pid, api=api)
        view = backend.read()
        index = request["index"]
        if ((view.count, view.active) != (request["count"], request["active"])
                or not 1 <= index <= view.count):
            return None
        node = backend.pending[1][index - 1]
        title = f"Tab {index}"
    elif "menu_path" in request:
        from .linux_menus import discover
        status, path, node = discover(LinuxFinder(pid, api=api), request["menu_path"][-1],
                                      prefix=request.get("menu_prefix", ()))
        if status != "found" or path != tuple(request["menu_path"]) or path[0] != request["name"]:
            return None
        title = "Menu"
    else:
        backend = LinuxFinder(pid, api=api)
        if "within" in request:
            match = backend.find(request["kind"], request["name"], within=request["within"])
            if not backend.signature or backend.signature != request["signature"]:
                return None
        elif "position" in request or "short" in request:
            from .grounding import Position, ShortLabel
            query = ShortLabel(**request["short"]) if "short" in request else Position(**request["position"])
            match = backend.find(request["kind"], query)
            if backend.signature != request["signature"]:
                return None
            request["related"] = backend.rectangles
        else:
            match = backend.find(request["kind"], request["name"])
        if match.state != "found" or match.kind != request["role"]:
            return None
        node = backend.pending[-1]
        title = "Search box" if match.kind == "searchbox" else match.kind.title()
    if node.path != request["path"] or not current(api, node, request, resolved=True):
        return None
    return node, title


def indicator(api, node, request):
    """Read only the selected or checked bit on a verified, unambiguous control."""
    if "short" in request or request.get("inferred") or "index" in request:
        return None
    role = request.get("role")
    if role not in ("checkbox", "radio", "tab"):
        return None
    flags = node.get_state_set()
    state = api.StateType
    if role == "tab":
        return "Selected" if flags.contains(state.SELECTED) else "Not selected"
    if flags.contains(state.INDETERMINATE):
        return "Mixed"
    if role == "radio":
        return "Selected" if flags.contains(state.CHECKED) else "Not selected"
    return "Checked" if flags.contains(state.CHECKED) else "Unchecked"


def current(api, node, request, *, resolved=False):
    from .atspi import _normalize, control_roles
    state, flags = api.StateType, node.get_state_set()
    if request.get("kind") == "searchbox":
        if not resolved:
            return resolve(api, request) is not None
        from .atspi import is_search_box
        if node.get_process_id() != request["pid"] or not is_search_box(api, node, flags):
            return False
        area = node.get_extents(api.CoordType.SCREEN)
        return [area.x, area.y, area.width, area.height] == request["box"]
    if (node.get_process_id() != request["pid"] or flags.contains(state.DEFUNCT)
            or flags.contains(state.EDITABLE) or not flags.contains(state.SHOWING)
            or not flags.contains(state.ENABLED)):
        return False
    if "index" in request:
        if node.get_role() != api.Role.PAGE_TAB or node.get_index_in_parent() + 1 != request["index"]:
            return False
    elif ("position" in request or "short" in request or "within" in request or request.get("inferred") is True
          or "goal" in request or "menu_path" in request):
        if not resolved and resolve(api, request) is None:
            return False
    else:
        if (control_roles(api.Role).get(node.get_role()) != request["role"]
                or _normalize(node.get_name()) != _normalize(request["name"])):
            return False
    area = node.get_extents(api.CoordType.SCREEN)
    return [area.x, area.y, area.width, area.height] == request["box"]


class Layer:
    """Create the popup only after checking both the accessibility node and its X11 owner."""

    def __init__(self, display, api):
        self.display, self.api = display, api
        self.duration_scale = MOTION.get(os.environ.get("OCU_GUIDE_MOTION"), 1.0)
        self.window = self.timer = self.activity = None

    def clear(self):
        from gi.repository import GLib
        if self.activity is not None:
            self.activity.close()
            self.activity = None
        if self.timer is not None:
            GLib.source_remove(self.timer)
            self.timer = None
        if self.window is not None:
            self.window.destroy()
            self.window = None
            self.native.get_display().sync()
        self.request = self.node = self.surface = None
        signal.alarm(0)

    def draw(self, window, cr):
        import cairo
        if window is not self.window:
            return False
        cr.set_operator(cairo.OPERATOR_SOURCE)
        if not self.composited:
            # SHAPE clips to whole pixels. Flatten only those pixels against the white edge.
            cr.set_source_rgb(1, 1, 1)
            cr.paint()
            cr.set_operator(cairo.OPERATOR_OVER)
        cr.set_source_surface(self.surface, 0, 0)
        cr.paint()
        self.painted = self.final_frame
        return True

    def related_visible(self, own):
        return all(self.owner == visible_owner(self.display, box, own, self.request["pid"])
                   for box in self.request.get("related", ()) if list(box) != self.request["box"])

    def frame(self, elapsed):
        from gi.repository import Gdk, Gtk
        from .linux_paint import paint
        self.surface = paint(self.bounds, self.request["box"], self.title, self.request["tool"], elapsed,
                             self.window.get_direction() == Gtk.TextDirection.RTL, self.request.get("step"),
                             partial="short" in self.request, inferred=self.request.get("inferred") is True,
                             name=self.request.get("name"), state=self.indicator, goal=self.request.get("goal"))
        if not self.composited:
            self.native.shape_combine_region(Gdk.cairo_region_create_from_surface(self.surface), 0, 0)
        self.window.queue_draw()

    def tick(self):
        elapsed = time.monotonic() - self.start
        try:
            if self.activity is not None:
                self.activity.verify()
            valid = elapsed < 3.55
            if valid and elapsed >= self.next_check:
                valid = (current(self.api, self.node, self.request)
                         and self.indicator == indicator(self.api, self.node, self.request)
                         and self.owner == visible_owner(self.display, self.request["box"],
                                                        self.native.get_xid(), self.request["pid"])
                         and self.related_visible(self.native.get_xid()))
                self.next_check = time.monotonic() - self.start + .09
            if valid:
                if not self.final_frame:
                    progress = elapsed / self.duration_scale
                    self.final_frame = progress >= (.64 if self.request["tool"] == "ring" else .49)
                    self.frame(progress)
                return True
        except Exception:
            pass
        self.timer = None
        self.clear()
        return False

    def show(self, request):
        import cairo
        from gi.repository import Gdk, GLib, Gtk
        from Xlib.ext import shape
        from .linux_paint import canvas

        if request == "showing":
            if self.window is None:
                return "hidden"
            return "scheduled" if self.painted else "drawing"
        self.clear()
        if request is None:
            return "cleared"
        signal.alarm(5)  # Bound the layer lifetime even if a native provider hangs.
        if request["tool"] not in GUIDES:
            return "hidden"
        if "step" in request:
            index, count = request["step"]
            if type(index) is not int or type(count) is not int or not 1 <= index <= count <= 6:
                return "hidden"
        if "step" in request or "menu_path" in request:
            from .linux_input import X11Boundary
            self.activity = X11Boundary()
        self.request = request
        resolved = resolve(self.api, request)
        if resolved is None:
            return "stale"
        self.node, self.title = resolved
        self.owner = visible_owner(self.display, request["box"], None, request["pid"])
        gdk = Gdk.Display.get_default()
        if (not self.owner or not self.related_visible(None)
                or gdk.get_n_monitors() != 1 or gdk.get_monitor(0).get_scale_factor() != 1
                or not gdk.supports_input_shapes() or not gdk.supports_shapes()):
            return "hidden"
        if request.get("probe") is True:
            return "ready"
        self.indicator = indicator(self.api, self.node, request)
        if "goal" in request and (not self.indicator or request.get("expected") != self.indicator):
            return "stale"
        screen = self.display.screen()
        self.bounds = canvas(screen.width_in_pixels, screen.height_in_pixels, request["box"])
        left, top, width, height = self.bounds
        window = self.window = Gtk.Window.new(Gtk.WindowType.POPUP)
        window.set_accept_focus(False)
        window.set_focus_on_map(False)
        window.set_app_paintable(True)
        window.set_resizable(False)
        window.set_size_request(width, height)
        window.move(left, top)
        self.composited = window.get_screen().is_composited()
        if self.composited:
            visual = window.get_screen().get_rgba_visual()
            if visual is None:
                return "hidden"
            window.set_visual(visual)
        window.connect("draw", self.draw)
        window.realize()
        self.native = window.get_window()
        self.native.set_pass_through(True)
        self.native.input_shape_combine_region(cairo.Region(), 0, 0)
        self.final_frame = not self.duration_scale
        self.painted = False
        self.frame(1 if self.final_frame else 0)
        gdk.sync()
        layer = self.display.create_resource_object("window", self.native.get_xid())
        if layer.shape_get_rectangles(shape.SK.Input).rectangles:
            return "hidden"
        if self.activity is not None:
            self.activity.verify()
        window.show_all()
        gdk.sync()
        pos = screen.root.translate_coords(layer, 0, 0)
        if ((pos.x, pos.y) != (left, top) or layer.shape_get_rectangles(shape.SK.Input).rectangles
                or not self.native.get_pass_through()
                or self.owner != visible_owner(self.display, request["box"], layer.id, request["pid"])):
            return "hidden"
        self.start = time.monotonic()
        self.next_check = .09
        self.timer = GLib.timeout_add(16, self.tick)
        return "scheduled"


def main():
    if not X11Guide.available():
        return
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("GdkX11", "3.0")
    gi.require_version("Atspi", "2.0")
    gi.require_foreign("cairo")
    from gi.repository import Atspi, GdkX11, GLib, Gtk
    from Xlib import display

    Atspi.set_timeout(250, 500)
    connection = display.Display()
    layer = Layer(connection, Atspi)

    def receive(*_):
        line = sys.stdin.buffer.readline(4002)
        if not line or len(line) > 4001:
            Gtk.main_quit()
            return False
        try:
            result = layer.show(json.loads(line))
        except Exception:
            result = "hidden"
        if result not in ("scheduled", "drawing"):
            layer.clear()
        print(result, flush=True)
        return True

    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, receive)
    try:
        Gtk.main()
    finally:
        layer.clear()
        connection.close()


if __name__ == "__main__":
    main()
