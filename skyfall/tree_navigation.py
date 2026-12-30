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
from .tree_standby import prepare as prepare_standby, take as _take_standby


OUTCOMES = {
    "opened": ("Page selected", "Verified the requested settings page."),
    "present": ("Already selected", "Verified the requested settings page is selected."),
    "returned_missing": ("Page not found", "Checked related categories and returned to the starting page."),
    "returned_ambiguous": ("Several matches", "Returned to the starting category without choosing a page."),
    "returned_limit": ("Move limit reached", "Returned to the starting page within the move limit."),
    "missing": ("Page not found", "Check each label and start at the top level. Expanded categories stay open."),
    "ambiguous": ("Several matches", "Specify the parent, for example “Open the Colors page under Display”."),
    "limit": ("Move limit reached", "Expanded categories stay open. Check the path before continuing."),
    "changed": ("Settings layout changed", "Check the selected page. No more moves will run."),
    "budget": ("Move limit", "Opening preferences and selecting a page requires at least three steps."),
    "path_budget": ("Move limit reached", "The full settings path exceeds the remaining moves. No category selected."),
    "dialog_missing": ("Preferences no longer connected", "Open preferences and find a page first. No menu opened."),
    "menu_missing": ("No settings command", "Open the app’s settings dialog and pick that window to continue."),
    "menu_limit": ("Move limit reached", "No more menu steps are available. Check the current menu before continuing."),
    "menu_exhausted": ("No settings command", "Closed the checked menus. Pick the app’s settings dialog to continue."),
    "unreadable": ("Audio values unavailable", "Use numeric sliders labeled in Hz or kHz and samples. No values changed."),
    "unavailable": ("Settings unavailable", "Pick a trusted settings window with a tree, labeled tabs or a settings sidebar."),
    "interrupted": ("Stopped", "Check the last category. No more moves will run."),
    "uncertain": ("Check the selection", "A move may have taken effect. Nothing will be retried automatically."),
}


def _send(child, command):
    child.stdin.write((command + "\n").encode("ascii"))
    child.stdin.flush()


def _valid(goal):
    return type(goal) in (tree_goals.Goal, page_goals.Search) and tree_goals.request(goal.command()) == goal


@dataclass(frozen=True, repr=False)
class AudioReading:
    status: str
    hz: int
    samples: int


@dataclass(frozen=True, repr=False)
class AudacityTiming:
    project: int
    default: int
    buffer_ms: int


@dataclass
class CategoryHint:
    preferred: int = 0
    verified: int = 0
    preferred_tab: int = 0
    verified_tab: int = 0


def _hint_key(goal):
    # A collision can only reorder the fixed public categories. No arbitrary
    # setting names or automation IDs are retained in the route hints.
    if not goal.control:
        return goal.labels[0]
    # The native navigator ranks categories and tabs from the union of
    # these exact aliases. Order and wording do not change those indexes.
    # Keep value reads, single controls and paired searches independent.
    # Per-label hashes let a later request use overlapping evidence without
    # keeping the original words, or persisting anything across connections.
    groups = tuple(sorted(hash(tuple(sorted(page_goals.control_names(label)))) for label in goal.labels))
    kind = "audio" if goal.read_audio else "pair" if goal.pair else "control"
    return kind, _control_domain(goal), groups


# Ranks refer to the ordered lists in PreferenceTabs.ControlCategories.
# Include aliases and use the same precedence as the Windows helper.
_CONTROL_DOMAINS = tuple(frozenset(group.split()) for group in (
    "audio sound playback recording midi buffer latency volume microphone sample output input",
    "mouse scroll wheel keyboard touchpad pointer shortcut",
    "video graphics render renderer resolution quality frame",
    "font color colour text theme contrast",
))


def _control_domain(goal):
    words = {word for label in goal.labels for name in page_goals.control_names(label)
             for word in name.replace("-", " ").split()}
    if "line spacing" in goal.labels:
        words.add("text")
    return next((index for index, group in enumerate(_CONTROL_DOMAINS) if words & group), None)


def _route_hint(cache, goal, key):
    if key in cache:
        return cache.pop(key)
    if not goal.control or goal.read_audio:
        return 0, 0
    # An overlapping request may try a previously verified category first.
    # The same rank means different things across domains. Even within one
    # domain the tab order can change (e.g. Playback vs Recording), so only
    # an exact request may reuse a tab. Never promote this guess to a hit.
    _, domain, labels = key
    requested = set(labels)
    candidates = set()
    for prior, (outer, _) in cache.items():
        if isinstance(prior, str):  # page topic
            continue
        kind, previous_domain, previous_labels = prior
        if (kind != "audio" and domain == previous_domain
                and not requested.isdisjoint(previous_labels)):
            candidates.add(outer)
    return (candidates.pop(), 0) if len(candidates) == 1 else (0, 0)


def _remember(cache, key, hint):
    cache[key] = (hint.verified, hint.verified_tab)
    if len(cache) > 32:
        cache.pop(next(iter(cache)))


def exchange(child, receive, goal, limit, verify, stop, progress, *, allow_tabs=True, category=None, timing=None):
    """Exact routes count path depth. Discovery counts individual approved moves."""
    discovering = type(goal) is page_goals.Search
    if not _valid(goal) or type(limit) is not int or not 1 <= limit <= 8:
        raise ProbeError("tabs_invalid_request")
    if timing is not None and (allow_tabs or goal != tree_goals.Goal(("audio settings",))
                               or type(timing) is not list or timing):
        raise ProbeError("tabs_invalid_request")
    control = discovering and goal.control
    labels = []
    for label in goal.labels:
        names = page_goals.control_names(label) if control else (label,)
        labels.append(":".join(b64encode(name.encode("ascii")).decode("ascii") for name in names))
    last = moves = 0
    selected = visiting = returning = False
    inside = back = False
    if control and not allow_tabs:
        raise ProbeError("tabs_invalid_request")
    nested_ok = discovering and allow_tabs and (len(labels) > 1 or control)
    verify()
    mode = "control" if control else "discover" if discovering else "tree"
    if control and goal.pair:
        mode = "audio" if goal.read_audio else "pair"
    max_rank = 6 if control and goal.pair and _control_domain(goal) is not None else 15
    if category is not None:
        if (not nested_ok or type(category) is not CategoryHint
                or type(category.preferred) is not int or not 0 <= category.preferred <= max_rank
                or type(category.preferred_tab) is not int or not 0 <= category.preferred_tab <= 5
                or (category.preferred_tab and not category.preferred)):
            raise ProbeError("tabs_invalid_request")
        category.verified = category.verified_tab = 0
        mode += f"-{category.preferred}"
        if category.preferred_tab:
            mode += f"-{category.preferred_tab}"
    _send(child, f"{mode} {limit} " + " ".join(labels))
    while True:
        line = receive(cancelled=stop)
        verify()
        rank = tab = 0
        reading = None
        sample = None
        if timing is not None and line.startswith(("opened", "present")):
            sample = re.fullmatch(r"(opened|present) timing ([1-9][0-9]{3,5}) ([1-9][0-9]{3,5}) ([1-9][0-9]{0,3})", line)
            if not sample or not all(8000 <= int(rate) <= 768000 for rate in sample.groups()[1:3]):
                raise ProbeError("tabs_unverified")
            line = sample[1]
        if control and goal.read_audio:
            if match := re.fullmatch(r"((?:present|reached)(?: [1-6](?: [1-5])?)?) audio ([1-9][0-9]{3,5}) ([1-9][0-9]{0,4})", line):
                line, hz, samples = match[1], int(match[2]), int(match[3])
                if not 8000 <= hz <= 768000 or samples > 65536:
                    raise ProbeError("tabs_unverified")
                reading = AudioReading("present" if line.startswith("present") else "opened", hz, samples)
            elif line.startswith(("present", "opened", "reached")):
                raise ProbeError("tabs_unverified")
        if match := re.fullmatch(r"(opened|reached|present) ([1-9]|1[0-5])(?: ([1-5]))?", line):
            if category is None or (moves and not (visiting or inside or selected)):
                raise ProbeError("tabs_unverified")
            line, rank, tab = match[1], int(match[2]), int(match[3] or 0)
            if (tab and selected) or rank > max_rank:
                raise ProbeError("tabs_unverified")
        if line == "reached":
            # The newly selected category opened on the requested page.
            if not (visiting or inside) or selected or returning or back:
                raise ProbeError("tabs_unverified")
            if rank:
                category.verified, category.verified_tab = rank, tab
            return reading or "opened"
        if line in OUTCOMES:
            if line == "unreadable" and not (control and goal.read_audio):
                raise ProbeError("tabs_unverified")
            restored = returning or (back and not visiting)
            # There may be one unused move if visiting an inner tab
            # would have required reserving two moves for the return.
            if (line.startswith("returned_") != restored or
                    (line == "returned_limit" and moves < limit - int(nested_ok and visiting)) or
                    ((visiting or inside) and line in ("present", "missing", "ambiguous", "limit"))):
                raise ProbeError("tabs_unverified")
            if (line in ("budget", "menu_missing", "menu_limit", "menu_exhausted")
                    or (line == "opened" and not selected) or (line == "present" and selected)
                    or (line == "limit" and moves < limit - int(discovering))):
                raise ProbeError("tabs_unverified")
            if rank:
                category.verified, category.verified_tab = rank, tab
            if sample is not None:
                timing.append(AudacityTiming(*map(int, sample.groups()[1:])))
            return reading or line
        match = re.fullmatch(r"(expand|select|visit|return|inspect|back) ([1-8])", line)
        if not match or moves >= limit or selected or returning:
            raise ProbeError("tabs_unverified")
        depth = int(match[2])
        action = match[1]
        selected = action == "select"
        if control and action in ("select", "expand"):
            raise ProbeError("tabs_unverified")
        returning = action == "return"
        if (inside and action not in ("inspect", "back")) or (back and action not in ("visit", "return")):
            raise ProbeError("tabs_unverified")
        if action == "visit":
            if not discovering or not allow_tabs or (moves and not (visiting or back)):
                raise ProbeError("tabs_unverified")
            visiting, back = True, False
        elif action == "inspect":
            if (not nested_ok or (moves and not (inside or visiting))
                    or limit - depth < 1 + int(visiting)):
                raise ProbeError("tabs_unverified")
            inside = True
        elif action == "back":
            if not inside or limit - depth < int(visiting):
                raise ProbeError("tabs_unverified")
            inside, back = False, True
        if (returning and not visiting) or (visiting and action == "expand"):
            raise ProbeError("tabs_unverified")
        if discovering:
            if depth != moves + 1 or (depth == limit and not (selected or returning or back)):
                raise ProbeError("tabs_unverified")
        elif not last < depth <= len(labels) or selected != (depth == len(labels)):
            raise ProbeError("tabs_unverified")
        if progress:
            caption = {"select": "Selecting page", "expand": "Expanding category",
                       "inspect": "Checking related tab", "back": "Restoring the previous tab",
                       "visit": "Checking settings category", "return": "Returning to the starting category"}
            progress(depth, None if discovering else len(labels), caption[match[1]])
        verify()
        _send(child, "go")
        last = depth
        moves += 1


def dialog_available(work, boundary, stop):
    """Reject a closed or replaced popup before loading a model. Dispatch rechecks it."""
    from .menu_preferences import DialogRef, MenuGuard
    previous = work.settings_dialog
    if (type(previous) is not DialogRef or not boundary or stop is None or work.writable is not True
            or previous.lease is not work.check or previous.pid != work.pid or previous.editor != work.handle):
        return False
    work._verify(stop)
    monitor = MenuGuard(boundary, stop, named_window.Desktop(), work.pid, work.handle)
    return previous.matches(monitor, work.check)


def navigate(work, goal, boundary, stop, progress, *, via_menu=False, continuing=False):
    if (os.name != "nt" or not boundary or stop is None or work.writable is not True
            or type(work.pid) is not int or work.pid <= 0 or type(work.handle) is not int or work.handle <= 0):
        raise ProbeError("tabs_window")
    work._verify(stop)
    dialog = type(goal) is tree_goals.Dialog
    if (dialog and via_menu is not True) or (not dialog and not _valid(goal)):
        raise ProbeError("tabs_invalid_request")
    lease, pid, handle = work.check, work.pid, work.handle
    image = lease.image_name()
    if not tree_goals.eligible(image):
        raise ProbeError("tabs_window")
    if type(goal) is page_goals.Search and goal.control and tree_goals.request(goal.command(), image) != goal:
        raise ProbeError("tabs_invalid_request")
    if via_menu and (via_menu is not True or
                     tree_goals.request(tree_goals.menu_command(goal), image) != goal):
        raise ProbeError("tabs_invalid_request")
    if type(continuing) is not bool or (continuing and (via_menu or image.lower() in
            ("audacity.exe", "pcbnew.exe", "eeschema.exe"))):
        raise ProbeError("tabs_invalid_request")
    previous = work.settings_dialog if continuing else None
    work.settings_dialog = None
    if continuing and previous is None:
        return "dialog_missing"
    limit = min(8, work.session.config["safety"]["max_batch"])

    def verify_workspace(_):
        work._verify(stop)
        if (work.check is not lease or work.pid != pid or work.handle != handle or work.writable is not True
                or lease.image_name() != image):
            raise ProbeError("tabs_stale")

    # Retire an unused helper even if dispatch fails or takes a different path.
    pending = work.tree_standby
    try:
        if pending is not None:
            pending.cancel_if_deferred()
        return _navigate(work.session.run, image.lower()[:-4], pid, handle, lease, None if dialog else goal,
                         limit, boundary, stop, verify_workspace, None, progress, via_menu=via_menu,
                         workspace=work, previous=previous)
    finally:
        if pending is not None and pending is work.tree_standby:
            work.tree_standby = None
            pending.close()


def navigate_preference(run, app, page, pid, handle, boundary, stop, verify, focus, *, timing=None):
    """Reuse the same verified modal handoff without granting a standing connection."""
    from . import editors, target
    dialog_only = app == "audacity" and page is editors.AUDACITY["audprefs"]
    if (os.name != "nt" or not boundary or stop is None or app not in ("pcbnew", "eeschema", "audacity")
            or page not in editors.DESTINATIONS[app].values() or not (page.preference_path or dialog_only)):
        raise ProbeError("tabs_window")
    goal = None if dialog_only else tree_goals.Goal(page.preference_path)
    if (not dialog_only and not _valid(goal)) or page.cost != len(page.preference_path) + 2:
        raise ProbeError("tabs_invalid_request")
    if (timing is not None) != (app == "audacity" and page is editors.AUDACITY["audtiming"]):
        raise ProbeError("tabs_invalid_request")
    with target.bind(pid, handle) as lease:
        return _navigate(run, app, pid, handle, lease, goal, page.cost, boundary, stop, verify, focus, None,
                         timing=timing)


def _navigate(run, app, pid, handle, lease, goal, limit, boundary, stop, verify_source, focus, progress,
              *, via_menu=False, workspace=None, previous=None, timing=None):
    desktop = named_window.Desktop()
    kicad = app in ("pcbnew", "eeschema")
    audacity = app == "audacity"
    # Only a catalog topic in a picked app can imply entry through an app
    # menu. Literal tree paths, single page names and owned windows stay local.
    locate = (previous is None and not via_menu and not kicad and not audacity
              and type(goal) is page_goals.Search and goal.can_locate and not desktop.owner(handle, 4))
    menu = via_menu or audacity or locate or previous is not None
    explicit_dialog = via_menu is True and workspace is not None and previous is None and not (kicad or audacity)
    if goal is None and not (explicit_dialog or (audacity and limit == 2)):
        raise ProbeError("tabs_invalid_request")
    depth = len(goal.labels) if type(goal) is tree_goals.Goal else 1
    with ExitStack() as stack:
        extra = ()
        if kicad or audacity:
            path = stack.enter_context(launch.executable(app, desktop))
            if Path(lease.image_path() or "") != path:
                raise ProbeError("named_changed")
            extra = ("audtiming" if timing is not None else "audacity" if audacity else "preferences",)
        if menu:
            from .menu_preferences import DialogRef, MenuGuard
            monitor = MenuGuard(boundary, stop, desktop, pid, handle, audacity=audacity)
            if previous is not None and (type(previous) is not DialogRef or
                                         not previous.matches(monitor, lease)):
                return "dialog_missing"
            if (via_menu or previous is not None) and limit < depth + (2 if monitor.destination == monitor.editor else 0):
                return "path_budget" if depth > 1 else "budget"
            if audacity and monitor.destination == monitor.editor and limit < (2 if goal is None else 3):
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
                if previous is None:
                    guard.check_dialog()
                elif not previous.matches(guard, lease):
                    raise ProbeError("tabs_stale")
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
        channel = None
        helpers = stack.enter_context(ExitStack())
        try:
            if menu:
                if opening_settings:
                    if workspace is not None:
                        guard.preferred = workspace.preference_heading
                        workspace.preference_heading = None
                        guard.order_menus(lease, workspace.preference_trail)
                        workspace.preference_trail = None
                    if (locate or explicit_dialog) and workspace is not None:
                        channel = _take_standby(workspace, helpers, program, run, stop)
                    if channel is not None:
                        verify()
                        mode = "locate" if locate else "menu"
                        _send(channel[0], f"{mode} {pid} {handle} {guard.signal.key}")
                    elif not audacity:
                        channel = helpers.enter_context(helper_process(
                            program, str(pid), str(handle), guard.signal.key, "settings", run=run))
                    status, left = guard.enter(program, run, limit, verify, progress, locate=locate, channel=channel)
                    if status == "menu_missing" and locate and guard.command is None:
                        # No action occurred. The picked window can itself be
                        # the settings surface. Never retry after a dispatch.
                        opening_settings = False
                    elif status:
                        return status
                    else:
                        if via_menu and left < depth:
                            return "path_budget"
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
                    type(goal) is page_goals.Search and (goal.control or len(goal.labels) > 1)):
                key = _hint_key(goal)
                saved = workspace.category_hints
                hint = saved.take(workspace, goal) if saved and key not in workspace.page_categories else None
                outer, inner = hint or _route_hint(workspace.page_categories, goal, key)
                category = CategoryHint(preferred=outer, preferred_tab=inner)
            # A directly picked top-level settings surface can use a prepared
            # helper only for the approved passive search, never a menu or read.
            direct = (not menu and category is not None and goal.control and not goal.read_audio
                      and not desktop.owner(picked, 4))
            if channel is not None:
                verify()
                _send(channel[0], f"bind {picked}")
            else:
                if direct or (in_dialog and workspace is not None and not (audacity or opening_settings)):
                    channel = _take_standby(workspace, helpers, program, run, stop)
                verify()
                if channel is not None:
                    mode = ("pair " if goal.pair else "control ") if direct else ""
                    _send(channel[0], f"{mode}{pid} {picked} {guard.signal.key}")
                else:
                    channel = helpers.enter_context(helper_process(
                        program, str(pid), str(picked), guard.signal.key, *extra, run=run))
            child, receive = channel
            if goal is None:
                # Inspect the navigator but leave the user's current page intact.
                verify()
                _send(child, "dialog")
                if receive(cancelled=stop) != "verified":
                    raise ProbeError("tabs_unverified")
                result = "present"
            else:
                result = exchange(child, receive, goal, limit, verify, stop, progress,
                                  allow_tabs=not (kicad or audacity), category=category, timing=timing)
            reading = result if isinstance(result, AudioReading) else None
            if reading:
                result = reading.status
            receive(cancelled=stop, eof=True)
            helpers.close()  # Require a clean helper exit before caching either hint.
            verify()
            if workspace is not None and in_dialog and not audacity and result in ("opened", "present"):
                workspace.settings_dialog = DialogRef.capture(guard, lease)
            if category and category.verified and result in ("opened", "present"):
                _remember(workspace.page_categories, key, category)
            if workspace is not None and opening_settings and result in ("opened", "present"):
                # A hint only. Re-read every identity and menu item next time.
                workspace.preference_heading = guard.heading
                workspace.preference_trail = guard.verified_trail(lease)
            if (workspace is not None and (direct or locate or workspace.settings_dialog is not None)
                    and result in ("opened", "present") and not stop.is_set() and workspace.tree_standby is None):
                prepare_standby(workspace)
            status = "opened" if opening_settings and result == "present" else result
            return AudioReading(status, reading.hz, reading.samples) if reading else status
        except (ProbeError, OSError, TimeoutExpired):
            return "interrupted" if stop.is_set() else "uncertain"
