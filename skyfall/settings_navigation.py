"""One Windows Settings handoff. Never send the user's words to the OS."""
from contextlib import ExitStack
import os
import re
from subprocess import TimeoutExpired

from . import target
from .interruption import DispatchGuard, HandoffStop
from .ollama import ProbeError
from .settings_pages import CHILD_PAGES, PAGES, Page
from .windows import compiled_helper, helper_process


def outcome(page, state):
    """OS acceptance and a confirmed destination are different observations."""
    if state == "verified":
        return "Page confirmed", f"{page.path}\nNo settings changed."
    if state == "accepted":
        if page.uri == "ms-settings:display-advanced":
            return "Check Windows Settings", "If Windows opened Display, choose Advanced display for refresh rate."
        return "Check Windows Settings", f"Windows accepted the request. I couldn’t confirm {page.path}."
    if state == "uncertain":
        return "Check Windows Settings", "The page may have opened. I won’t retry automatically."
    if state == "cancelled":
        return "Stopped", "The launch was cancelled."
    if state == "unavailable":
        return "Settings unavailable", "I couldn’t verify the Windows Settings handler. Nothing was opened."
    return "Could not open Settings", "Windows declined the request. Check that this page is available on your device."


def _launch(run, page, stop, boundary, *, follow=False):
    # The helper is single-use. Nothing can be dispatched until both sides
    # agree the foreground window and last input tick still match approval.
    sent = False
    try:
        with ExitStack() as stack:
            caller = stack.enter_context(target.caller(boundary[1]))
            with DispatchGuard(boundary, stop) as guard:
                program = stack.enter_context(compiled_helper(run, "SettingsPage"))
                guard.check()
                child, receive = stack.enter_context(
                    helper_process(program, "route" if follow else "open", page.uri, page.heading, run=run))
                ready = receive(cancelled=stop)
                if ready == "unavailable":
                    receive(cancelled=stop, eof=True)
                    return "unavailable"
                if ready != "ready":
                    raise ProbeError("native_failed")
                caller()
                guard.check()
                sent = True
                child.stdin.write(f"go {boundary[0]} {boundary[1]}\n".encode("ascii"))
                child.stdin.flush()
            # Launch moves focus. Only the pinned Settings window may receive
            # a second approval, still bound to the original input timestamp.
            waiting = HandoffStop(stop, boundary[0])
            result = receive(cancelled=waiting)
            parent = re.fullmatch(r"parent ([1-9][0-9]{0,18})", result or "")
            if parent and (not follow or int(parent[1]) >= 2**63 or int(parent[1]) == boundary[1]):
                raise ProbeError("native_failed")
            if parent:
                with DispatchGuard((boundary[0], int(parent[1])), stop) as guard:
                    guard.check()
                    child.stdin.write(f"follow {guard.signal.key}\n".encode("ascii"))
                    child.stdin.flush()
                    result = receive(cancelled=stop)
                    guard.check()
            if result not in ("verified", "accepted", "cancelled", "failed"):
                raise ProbeError("native_failed")
            receive(cancelled=waiting, eof=True)
            return result
    except (ProbeError, OSError, TimeoutExpired):
        if sent:
            return "uncertain"
        return "cancelled" if stop.is_set() else "unavailable"


def navigate(run, page, stop, boundary, *, follow=False):
    if (os.name != "nt" or type(page) is not Page or not any(page is known for known in PAGES.values())
            or type(boundary) is not tuple or len(boundary) != 2 or type(boundary[0]) is not int
            or not 0 <= boundary[0] < 2**32 or type(boundary[1]) is not int
            or not 0 < boundary[1] < 2**63 or stop is None):
        raise ProbeError("tabs_window")
    if type(follow) is not bool or (follow and page not in CHILD_PAGES):
        raise ProbeError("tabs_window")
    if stop.is_set():
        return "cancelled"
    if follow:
        return _launch(run, page, stop, boundary, follow=True)
    return _launch(run, page, stop, boundary)
