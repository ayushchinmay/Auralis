"""One X11 approval. A pending event invalidates the entire remaining batch."""

import os
import select
import socket
import time
from threading import Event

from .linux_ink import X11Guide
from .ollama import ProbeError


def local_display():
    if not X11Guide.available() or os.geteuid() == 0:
        raise ProbeError("tabs_preview_only")
    try:
        from Xlib import display
        connection = display.Display()
        if connection.display.socket.family != socket.AF_UNIX or connection.screen_count() != 1:
            connection.close()
            raise ProbeError("tabs_preview_only")
        return connection
    except ProbeError:
        raise
    except Exception:
        raise ProbeError("tabs_input_unavailable") from None


def _frame(window, root):
    # Tk often has an outer wrapper. Do not accept a sibling under another application.
    for _ in range(12):
        parent = window.query_tree().parent
        if parent == root:
            return window
        window = parent
    raise ProbeError("tabs_input_unavailable")


class MenuDismissal:
    """Cancel a passive pointer on any key. Never usable as an action boundary."""

    def __init__(self):
        from Xlib.ext import xinput as xi
        self.connection = display = local_display()
        try:
            self.failed = False
            display.set_error_handler(self._fail)
            wire = display.display
            version = xi.XIQueryVersion(display=wire, opcode=wire.get_extension_major(xi.extname),
                                        major_version=2, minor_version=2)
            if (version.major_version, version.minor_version) < (2, 2):
                raise ProbeError("tabs_input_unavailable")
            display.screen().root.xinput_select_events([
                (xi.AllMasterDevices, xi.RawKeyPressMask),
                (xi.AllDevices, xi.HierarchyChangedMask),
            ])
            display.sync()
            self.verify()
        except Exception:
            self.close()
            raise ProbeError("tabs_input_unavailable") from None

    def _fail(self, *_):
        self.failed = True

    def verify(self):
        self.connection.sync()
        if self.connection.pending_events() or self.failed:
            raise ProbeError("tabs_cancelled")

    def close(self):
        self.connection.close()


class X11Boundary:
    """Observe event presence only. No event payloads are consumed by Open Computer Use."""

    def __init__(self, panel=None):
        self.connection = local_display()
        self.started = time.monotonic()
        self.failed = False
        self.used = False
        try:
            self._subscribe(panel)
        except Exception:
            self.close()
            raise ProbeError("tabs_input_unavailable") from None

    def _subscribe(self, panel):
        from Xlib import X
        from Xlib.ext import xinput as xi

        display = self.connection
        display.set_error_handler(self._fail)
        root = display.screen().root
        wire = display.display
        version = xi.XIQueryVersion(display=wire, opcode=wire.get_extension_major(xi.extname),
                                    major_version=2, minor_version=2)
        if (version.major_version, version.minor_version) < (2, 2):
            raise ProbeError("tabs_input_unavailable")
        # XI 2.2 raw touch begin, update and end are event numbers 22 through 24.
        touch = (1 << 22) | (1 << 23) | (1 << 24)
        activity = (xi.RawKeyPressMask | xi.RawKeyReleaseMask | xi.RawButtonPressMask |
                    xi.RawButtonReleaseMask | xi.RawMotionMask | touch)
        root.xinput_select_events([(xi.AllMasterDevices, activity), (xi.AllDevices, xi.HierarchyChangedMask)])
        self.focus = display.get_input_focus().focus
        if not hasattr(self.focus, "id") or self.focus == root:
            raise ProbeError("tabs_input_unavailable")
        self.focus.change_attributes(event_mask=X.FocusChangeMask)
        if panel is not None:
            anchor = display.create_resource_object("window", panel)
            if _frame(anchor, root) != _frame(self.focus, root):
                raise ProbeError("tabs_input_unavailable")
        display.sync()
        self.verify()

    def _fail(self, *_):
        self.failed = True

    def verify(self):
        # The round trip flushes preceding input events. Leave the queue intact
        # until closing, including when the original focus has already returned.
        try:
            if (self.connection is not None and not self.failed
                    and self.connection.get_input_focus().focus == self.focus
                    and not self.connection.pending_events() and not self.failed
                    and time.monotonic() - self.started < 30):
                return
        except Exception:
            pass
        self.failed = True
        raise ProbeError("tabs_cancelled")

    def close(self):
        display, self.connection = self.connection, None
        if display is not None:
            try:
                display.close()
            except Exception:
                self.failed = True


class X11Guard:
    def __init__(self, boundary, stop=None):
        if not isinstance(boundary, X11Boundary) or boundary.used:
            raise ProbeError("tabs_input_unavailable")
        self.boundary, boundary.used = boundary, True
        self.entered = False
        self.cancelled = False
        self.stop = stop if stop is not None else Event()

    def __enter__(self):
        if self.entered:
            raise ProbeError("tabs_input_unavailable")
        self.entered = True
        try:
            self.check()
        except BaseException:
            self.boundary.close()
            raise
        return self

    def check(self):
        try:
            if self.cancelled or self.stop.is_set():
                raise ProbeError("tabs_cancelled")
            self.boundary.verify()
            if self.stop.is_set():
                raise ProbeError("tabs_cancelled")
        except ProbeError:
            self.cancelled = True
            self.stop.set()
            raise

    def dwell(self, seconds):
        end = time.monotonic() + seconds
        self.check()
        # The dedicated boundary has no outstanding requests after verify().
        # Input, focus changes and connection closure all wake the socket.
        # Do not consume events or poll the server throughout a long pause.
        while True:
            now = time.monotonic()
            remaining = end - now
            if remaining <= 0:
                self.check()
                return
            if self.stop.is_set() or self.boundary.failed or now - self.boundary.started >= 30:
                self.boundary.failed = True
                self.check()
            try:
                connection = self.boundary.connection
                readable, _, exceptional = select.select([connection], [], [connection], min(.002, remaining))
                if not readable and not exceptional:
                    continue
            except Exception:
                # An invalid descriptor or Xlib failure also revokes approval.
                pass
            self.boundary.failed = True
            self.check()

    def __exit__(self, *_):
        self.boundary.close()
