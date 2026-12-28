"""Find a page in one picked settings window, one acknowledged move at a time."""

from base64 import b64encode
from contextlib import ExitStack
from dataclasses import dataclass
import os
from pathlib import Path
import re
from subprocess import TimeoutExpired

from . import launch, named_window, page_goals, tree_goals
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import compiled_helper, helper_process


OUTCOMES = {
    "opened": ("Page selected", "Verified the requested settings page."),
    "present": ("Already selected", "Verified the requested settings page is selected."),
    "returned_missing": ("Page not found", "Checked related categories and returned to the starting page."),
    "returned_ambiguous": ("Several matches", "Returned to the starting category without choosing a page."),
    "returned_limit": ("Move limit reached", "Used the last move to return to the starting category."),
    "missing": ("Page not found", "Check each label and start at the top level. Expanded categories stay open."),
    "ambiguous": ("Several matches", "Specify the parent, for example “Open the Colors page under Display”."),
    "limit": ("Move limit reached", "Expanded categories stay open. Check the path before continuing."),
    "changed": ("Settings layout changed", "Check the selected page. No more moves will run."),
    "budget": ("Move limit", "Opening preferences and selecting a page requires at least three steps."),
    "menu_missing": ("No settings command", "Open the app’s settings dialog and pick that window to continue."),
    "menu_limit": ("Move limit reached", "No more menu steps are available. Check the current menu before continuing."),
    "menu_exhausted": ("No settings command", "Closed the checked menus. Pick the app’s settings dialog to continue."),
    "unavailable": ("Settings unavailable", "Pick a trusted settings window with a tree, labeled tabs or a settings sidebar."),
    "interrupted": ("Stopped", "Check the last category. No more moves will run."),
    "uncertain": ("Check the selection", "A move may have taken effect. Nothing will be retried automatically."),
}


def _send(child, command):
    child.stdin.write((command + "\n").encode("ascii"))
    child.stdin.flush()


def _valid(goal):
    return type(goal) in (tree_goals.Goal, page_goals.Search) and tree_goals.request(goal.command()) == goal


@dataclass
class CategoryHint:
    preferred: int = 0
    verified: int = 0


def exchange(child, receive, goal, limit, verify, stop, progress, *, allow_tabs=True, category=None):
    """Exact routes count path depth. Discovery counts individual approved moves."""
    discovering = type(goal) is page_goals.Search
    if not _valid(goal) or type(limit) is not int or not 1 <= limit <= 8:
        raise ProbeError("tabs_invalid_request")
    labels = [b64encode(label.encode("ascii")).decode("ascii") for label in goal.labels]
    last = moves = 0
    selected = visiting = returning = False
    verify()
    mode = "discover" if discovering else "tree"
    if category is not None:
        if (not discovering or not allow_tabs or len(labels) < 2 or type(category) is not CategoryHint
                or type(category.preferred) is not int or not 0 <= category.preferred <= 15):
            raise ProbeError("tabs_invalid_request")
        category.verified = 0
        mode += f"-{category.preferred}"
    _send(child, f"{mode} {limit} " + " ".join(labels))
    while True:
        line = receive(cancelled=stop)
        verify()
        rank = 0
        if match := re.fullmatch(r"(opened|reached|present) ([1-9]|1[0-5])", line):
            if category is None or (moves and not (visiting or selected)):
                raise ProbeError("tabs_unverified")
            line, rank = match[1], int(match[2])
        if line == "reached":
            # The newly selected category opened on the requested page.
            if not visiting or selected or returning:
                raise ProbeError("tabs_unverified")
            if rank:
                category.verified = rank
            return "opened"
        if line in OUTCOMES:
            if (line.startswith("returned_") != returning or
                    (line == "returned_limit" and moves != limit) or
                    (visiting and line in ("present", "missing", "ambiguous", "limit"))):
                raise ProbeError("tabs_unverified")
            if (line in ("budget", "menu_missing", "menu_limit", "menu_exhausted")
                    or (line == "opened" and not selected) or (line == "present" and selected)
                    or (line == "limit" and moves < limit - int(discovering))):
                raise ProbeError("tabs_unverified")
            if rank:
                category.verified = rank
            return line
        match = re.fullmatch(r"(expand|select|visit|return) ([1-8])", line)
        if not match or moves >= limit or selected or returning:
            raise ProbeError("tabs_unverified")
        depth = int(match[2])
        selected = match[1] == "select"
        returning = match[1] == "return"
        if match[1] == "visit":
            if not discovering or not allow_tabs or (moves and not visiting):
                raise ProbeError("tabs_unverified")
            visiting = True
        if (returning and not visiting) or (visiting and match[1] == "expand"):
            raise ProbeError("tabs_unverified")
        if discovering:
            if depth != moves + 1 or (depth == limit and not (selected or returning)):
                raise ProbeError("tabs_unverified")
        elif not last < depth <= len(labels) or selected != (depth == len(labels)):
            raise ProbeError("tabs_unverified")
        if progress:
            caption = {"select": "Selecting page", "expand": "Expanding category",
                       "visit": "Checking settings category", "return": "Returning to the starting category"}
            progress(depth, None if discovering else len(labels), caption[match[1]])
        verify()
        _send(child, "go")
        last = depth
        moves += 1


def navigate(work, goal, boundary, stop, progress, *, via_menu=False):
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
    if via_menu and (via_menu is not True or type(goal) is not page_goals.Search or
                     tree_goals.request(tree_goals.menu_command(goal), image) != goal):
        raise ProbeError("tabs_invalid_request")
    limit = min(8, work.session.config["safety"]["max_batch"])

    def verify_workspace(_):
        work._verify(stop)
        if (work.check is not lease or work.pid != pid or work.handle != handle or work.writable is not True
                or lease.image_name() != image):
            raise ProbeError("tabs_stale")

    return _navigate(work.session.run, image.lower()[:-4], pid, handle, lease, goal, limit, boundary,
                     stop, verify_workspace, None, progress, via_menu=via_menu, workspace=work)


def navigate_preference(run, app, page, pid, handle, boundary, stop, verify, focus):
    """Reuse the same verified modal handoff without granting a standing connection."""
    from . import editors, target
    dialog_only = app == "audacity" and page is editors.AUDACITY["audprefs"]
    if (os.name != "nt" or not boundary or stop is None or app not in ("pcbnew", "eeschema", "audacity")
            or page not in editors.DESTINATIONS[app].values() or not (page.preference_path or dialog_only)):
        raise ProbeError("tabs_window")
    goal = None if dialog_only else tree_goals.Goal(page.preference_path)
    if (not dialog_only and not _valid(goal)) or page.cost != len(page.preference_path) + 2:
        raise ProbeError("tabs_invalid_request")
    with target.bind(pid, handle) as lease:
        return _navigate(run, app, pid, handle, lease, goal, page.cost, boundary, stop, verify, focus, None)


def _navigate(run, app, pid, handle, lease, goal, limit, boundary, stop, verify_source, focus, progress,
              *, via_menu=False, workspace=None):
    desktop = named_window.Desktop()
    kicad = app in ("pcbnew", "eeschema")
    audacity = app == "audacity"
    # Only a catalog topic in a picked app can imply entry through an app
    # menu. Literal tree paths, single page names and owned windows stay local.
    locate = (not via_menu and not kicad and not audacity and type(goal) is page_goals.Search
              and len(goal.labels) > 1 and not desktop.owner(handle, 4))
    menu = via_menu or audacity or locate
    if goal is None and not (audacity and limit == 2):
        raise ProbeError("tabs_invalid_request")
    with ExitStack() as stack:
        extra = ()
        if kicad or audacity:
            path = stack.enter_context(launch.executable(app, desktop))
            if Path(lease.image_path() or "") != path:
                raise ProbeError("named_changed")
            extra = ("audacity" if audacity else "preferences",)
        if menu:
            from .menu_preferences import MenuGuard
            monitor = MenuGuard(boundary, stop, desktop, pid, handle, audacity=audacity)
            if not locate and monitor.destination == monitor.editor and limit < (2 if goal is None else 3):
                return "budget"
        elif kicad:
            from .preference_window import PreferencesGuard
            monitor = PreferencesGuard(boundary, stop, desktop, pid, handle)
            if monitor.needs_menu and limit <= monitor.menu_cost(app):
                return "budget"
        else:
            monitor = DispatchGuard(boundary, stop, target_focus=handle)
        guard = stack.enter_context(monitor)
        in_dialog = menu and guard.destination != guard.editor
        opening_settings = menu and not in_dialog

        def verify():
            guard.check()
            # Opening a modal disables its editor. After that transition
            # retain the original process lease and check the owned dialog.
            opening = kicad and guard.needs_menu and (guard.opening or guard.destination != guard.editor)
            if audacity and opening_settings and guard.command:
                opening = True
            verify_source(None if opening else stop)
            if kicad and guard.destination != guard.editor and not guard.valid(guard.destination):
                raise ProbeError("tabs_stale")
            if in_dialog:
                guard.check_dialog()
            guard.check()

        program = stack.enter_context(compiled_helper(run, "TreeNav"))
        verify()
        picked = guard.destination if kicad or menu else handle
        if focus is None:
            named_window.focus_window(desktop, picked, stop, guard)
        else:
            if picked != handle:
                raise ProbeError("named_changed")
            focus(guard)
        verify()
        if guard.boundary[1] != picked:
            raise ProbeError("named_focus")
        try:
            if menu:
                if opening_settings:
                    if workspace is not None:
                        guard.preferred = workspace.preference_heading
                        workspace.preference_heading = None
                    status, left = guard.enter(program, run, limit, verify, progress, locate=locate)
                    if status == "menu_missing" and locate and guard.command is None:
                        # No action occurred. The picked window can itself be
                        # the settings surface. Never retry after a dispatch.
                        opening_settings = False
                    elif status:
                        return status
                    else:
                        picked, limit = guard.destination, left
                        in_dialog = True
                verify()
                if guard.boundary[1] != picked or (in_dialog and picked == guard.editor):
                    raise ProbeError("named_focus")
            elif kicad and guard.needs_menu:
                status, limit = guard.enter_preferences(run, app, limit, verify)
                if status:
                    return status
                picked = guard.destination
                verify()
                if guard.boundary[1] != picked:
                    raise ProbeError("named_focus")
            category = None
            if (workspace is not None and not (kicad or audacity) and
                    type(goal) is page_goals.Search and len(goal.labels) > 1):
                category = CategoryHint(workspace.page_categories.pop(goal.labels[0], 0))
            with helper_process(program, str(pid), str(picked), guard.signal.key, *extra,
                                run=run) as (child, receive):
                if goal is None:
                    # Inspect the navigator but leave the user's current page intact.
                    verify()
                    _send(child, "dialog")
                    if receive(cancelled=stop) != "verified":
                        raise ProbeError("tabs_unverified")
                    result = "present"
                else:
                    result = exchange(child, receive, goal, limit, verify, stop, progress,
                                      allow_tabs=not (kicad or audacity), category=category)
                receive(cancelled=stop, eof=True)
            verify()
            if category and category.verified and result in ("opened", "present"):
                workspace.page_categories[goal.labels[0]] = category.verified
            if workspace is not None and opening_settings and result in ("opened", "present"):
                # A hint only. Re-read every identity and menu item next time.
                workspace.preference_heading = guard.heading
            return "opened" if opening_settings and result == "present" else result
        except (ProbeError, OSError, TimeoutExpired):
            return "interrupted" if stop.is_set() else "uncertain"
