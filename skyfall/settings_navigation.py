"""One Windows Settings handoff. Never send the user's words to the OS."""
from contextlib import ExitStack
import os
from subprocess import TimeoutExpired

from . import target
from .interruption import DispatchGuard
from .ollama import ProbeError
from .settings_pages import PAGES, Page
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


def _launch(run, page, stop, boundary):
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
                    helper_process(program, "open", page.uri, page.heading, run=run))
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
            # Launch intentionally moves focus. No further commands are sent,
            # including on timeout or a partial result from the native helper.
            result = receive()
            receive(eof=True)
            return result if result in ("verified", "accepted", "cancelled", "failed") else "uncertain"
    except (ProbeError, OSError, TimeoutExpired):
        if sent:
            return "uncertain"
        return "cancelled" if stop.is_set() else "unavailable"


def navigate(run, page, stop, boundary):
    if (os.name != "nt" or type(page) is not Page or not any(page is known for known in PAGES.values())
            or type(boundary) is not tuple or len(boundary) != 2 or type(boundary[0]) is not int
            or not 0 <= boundary[0] < 2**32 or type(boundary[1]) is not int
            or not 0 < boundary[1] < 2**63 or stop is None):
        raise ProbeError("tabs_window")
    if stop.is_set():
        return "cancelled"
    return _launch(run, page, stop, boundary)
