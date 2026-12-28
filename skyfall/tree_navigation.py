"""Follow or discover a tree path in one picked window, one acknowledged move at a time."""

from base64 import b64encode
from contextlib import ExitStack
import os
from pathlib import Path
import re
from subprocess import TimeoutExpired

from . import launch, named_window, page_goals, tree_goals
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import compiled_helper, helper_process


OUTCOMES = {
    "opened": ("Page selected", "Verified the selection in the picked window."),
    "present": ("Already selected", "Verified the requested tree item is selected."),
    "missing": ("Page not found", "Check each label and start at the top level. Expanded categories stay open."),
    "ambiguous": ("Several matches", "Specify the parent, for example “Open the Colors page under Display”."),
    "limit": ("Move limit reached", "Expanded categories stay open. Check the path before continuing."),
    "changed": ("Tree changed", "Check the selected page. No more moves will run."),
    "budget": ("Move limit", "Opening KiCad Preferences and selecting a page requires at least three steps."),
    "unavailable": ("Tree unavailable", "Use a trusted window with one visible, accessible settings tree."),
    "interrupted": ("Stopped", "Check the last category. No more moves will run."),
    "uncertain": ("Check the selection", "A move may have taken effect. Nothing will be retried automatically."),
}


def _send(child, command):
    child.stdin.write((command + "\n").encode("ascii"))
    child.stdin.flush()


def _valid(goal):
    return type(goal) in (tree_goals.Goal, page_goals.Search) and tree_goals.request(goal.command()) == goal


def exchange(child, receive, goal, limit, verify, stop, progress):
    """Exact routes count path depth. Discovery counts individual approved moves."""
    discovering = type(goal) is page_goals.Search
    if not _valid(goal) or type(limit) is not int or not 1 <= limit <= 8:
        raise ProbeError("tabs_invalid_request")
    labels = [b64encode(label.encode("ascii")).decode("ascii") for label in goal.labels]
    last = moves = 0
    selected = False
    verify()
    mode = "discover" if discovering else "tree"
    _send(child, f"{mode} {limit} " + " ".join(labels))
    while True:
        line = receive(cancelled=stop)
        verify()
        if line in OUTCOMES:
            if (line == "budget" or (line == "opened" and not selected) or (line == "present" and selected)
                    or (line == "limit" and moves < limit - int(discovering))):
                raise ProbeError("tabs_unverified")
            return line
        match = re.fullmatch(r"(expand|select) ([1-8])", line)
        if not match or moves >= limit or selected:
            raise ProbeError("tabs_unverified")
        depth = int(match[2])
        selected = match[1] == "select"
        if discovering:
            if depth != moves + 1 or (depth == limit and not selected):
                raise ProbeError("tabs_unverified")
        elif not last < depth <= len(labels) or selected != (depth == len(labels)):
            raise ProbeError("tabs_unverified")
        if progress:
            progress(depth, None if discovering else len(labels),
                     "Selecting page" if selected else "Expanding category")
        verify()
        _send(child, "go")
        last = depth
        moves += 1


def navigate(work, goal, boundary, stop, progress):
    if (os.name != "nt" or not boundary or stop is None or work.writable is not True
            or type(work.pid) is not int or work.pid <= 0 or type(work.handle) is not int or work.handle <= 0):
        raise ProbeError("tabs_window")
    work._verify(stop)
    if not _valid(goal):
        raise ProbeError("tabs_invalid_request")
    lease, pid, handle = work.check, work.pid, work.handle
    image = lease.image_name()
    if not tree_goals.eligible(image):
        raise ProbeError("tabs_window")
    limit = min(8, work.session.config["safety"]["max_batch"])
    desktop = named_window.Desktop()
    app = image.lower()[:-4]
    kicad = app in ("pcbnew", "eeschema")
    with ExitStack() as stack:
        extra = ()
        if kicad:
            from .preference_window import PreferencesGuard
            path = stack.enter_context(launch.executable(app, desktop))
            if Path(lease.image_path() or "") != path:
                raise ProbeError("named_changed")
            monitor = PreferencesGuard(boundary, stop, desktop, pid, handle)
            if monitor.needs_menu and limit <= monitor.menu_cost(app):
                return "budget"
            extra = ("preferences",)
        else:
            monitor = DispatchGuard(boundary, stop, target_focus=handle)
        guard = stack.enter_context(monitor)

        def verify():
            guard.check()
            work._verify(stop)
            if (work.check is not lease or work.pid != pid or work.handle != handle or work.writable is not True
                    or lease.image_name() != image):
                raise ProbeError("tabs_stale")
            if kicad and guard.destination != guard.editor and not guard.valid(guard.destination):
                raise ProbeError("tabs_stale")
            guard.check()

        program = stack.enter_context(compiled_helper(work.session.run, "TreeNav"))
        verify()
        picked = guard.destination if kicad else handle
        named_window.focus_window(desktop, picked, stop, guard)
        verify()
        if guard.boundary[1] != picked:
            raise ProbeError("named_focus")
        try:
            if kicad and guard.needs_menu:
                status, limit = guard.enter_preferences(work.session.run, app, limit, verify)
                if status:
                    return status
                picked = guard.destination
                verify()
                if guard.boundary[1] != picked:
                    raise ProbeError("named_focus")
            with helper_process(program, str(pid), str(picked), guard.signal.key, *extra,
                                run=work.session.run) as (child, receive):
                result = exchange(child, receive, goal, limit, verify, stop, progress)
                receive(cancelled=stop, eof=True)
            verify()
            return result
        except (ProbeError, OSError, TimeoutExpired):
            return "interrupted" if stop.is_set() else "uncertain"
