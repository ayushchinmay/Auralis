"""One bounded, metadata-only selection in a Windows known folder."""
from base64 import b64encode
from contextlib import ExitStack, contextmanager
import ctypes as c
from datetime import date, timedelta
import os
from pathlib import Path
import stat
from subprocess import TimeoutExpired
from uuid import UUID

from . import launch, named_window, target
from .explorer_goals import Goal, RANKS, safe_name
from .interruption import DispatchGuard, HandoffStop
from .ollama import ProbeError
from .photo_store import Folder
from .windows import compiled_helper, helper_process


_IDS = {
    "screenshots": "B7BEDE81-DF94-4682-A7D8-57A52620B86F",
    "camera roll": "AB5FB87B-7CE2-4F83-915D-550846C9537B",
    "saved pictures": "3B193882-D3AD-4EAB-965A-69829D1FB59F",
    "downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
    "music": "4BD8D571-6D19-48D3-BE97-422220080E43",
    "videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
    "desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
}
_LIMIT = 4096
# Hidden, system, reparse point, offline, recall on open or data access.
_EXCLUDE = 0x1406 | 0x40000 | 0x400000


def preview(goal, automatic):
    place = goal.location
    folder_only = goal.order == "folder"
    action = "Open folder" if folder_only else "Show file"
    how = "Enter or voice can continue." if automatic else f"Choose {action} to continue."
    if folder_only:
        return f"Open {place} in File Explorer. {how}"
    what = "one matching file" if goal.name else f"the {goal.order} eligible {goal.kind}"
    if goal.order == "matching":
        what = f"one {goal.kind}"
    if goal.fragment:
        what += " with the quoted text in its filename"
    by = " by modified time" if goal.order.endswith(("newest", "oldest")) else ""
    if goal.day:
        by = f" modified {goal.day} (local time)"
    where = "across" if goal.second_folder else "in"
    return f"Select {what}{by} {where} {place}. Explorer may show previews. {how}"


def outcome(goal, state):
    if state == "verified":
        if goal.order == "folder":
            return "Folder confirmed", f"{goal.location} is open in File Explorer."
        if goal.second_folder:
            return "File selected", f"Compared {goal.location} and selected one file without opening it."
        return "File selected", f"One file selected in {goal.location}. I didn’t open the file."
    if state == "accepted":
        return "Check File Explorer", "Windows accepted the request. I couldn’t confirm the result."
    if state == "uncertain":
        return "Check File Explorer", "The folder may have opened. I won’t retry automatically."
    if state == "cancelled":
        return "Stopped", "Cancelled before the Explorer handoff."
    if state == "changed":
        return "Folder changed", "The folder or matching file changed. Review the request and try again."
    if state == "ambiguous":
        return "Several matches", "Specify one filename including its extension, or narrow the search."
    if state == "too_many":
        return "Folder too large", f"I stopped after {_LIMIT:,} entries. Use File Explorer to narrow the search."
    if state == "missing":
        position = RANKS.get(goal.order, (1, None))[0]
        if position > 1:
            return "File unavailable", f"Fewer than {position} eligible files matched in {goal.location}."
        if goal.second_folder:
            return "File unavailable", f"No eligible file matched across {goal.location}. Subfolders aren't searched."
        return "File unavailable", "No eligible local file matched in this folder. Subfolders aren’t searched."
    return "File unavailable", "I couldn’t safely access the local folder or start File Explorer."


def _folder(key):
    """Resolve the configured location without creating or verifying a redirected path."""
    shell = c.WinDLL("shell32")
    lookup = shell.SHGetKnownFolderPath
    lookup.argtypes = (c.c_void_p, c.c_uint32, c.c_void_p, c.POINTER(c.c_wchar_p))
    lookup.restype = c.c_long
    free = c.WinDLL("ole32").CoTaskMemFree
    free.argtypes, free.restype = (c.c_void_p,), None
    identifier = c.create_string_buffer(UUID(_IDS[key]).bytes_le)
    value = c.c_wchar_p()
    try:
        if lookup(identifier, 0x4000, None, c.byref(value)) != 0 or not value.value:
            raise ProbeError("unavailable")
        return Path(value.value)
    finally:
        if value:
            free(value)


def _stamp(info):
    if (not stat.S_ISREG(info.st_mode) or not info.st_ino or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & _EXCLUDE):
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _select(folder, goal, stop, second=None):
    if bool(goal.second_folder) != (second is not None) or folder == second:
        raise ProbeError("unavailable")
    if goal.order == "folder":
        return None
    position, metric = RANKS.get(goal.order, (1, goal.order))
    # Recompute on the final scan so a midnight rollover invalidates a stale
    # selection. Local calendar days can be shorter or longer than 24 hours.
    day = date.today() - timedelta(days=int(goal.day == "yesterday")) if goal.day else None
    # Keep one extra neighbor to detect ties on either side of the requested file.
    ranked = []
    index = 0
    for folder in (folder, second) if second else (folder,):
        if stop.is_set():
            raise ProbeError("cancelled")
        with os.scandir(folder) as entries:
            for entry in entries:
                if stop.is_set():
                    raise ProbeError("cancelled")
                if index >= _LIMIT:
                    raise ProbeError("too_many")
                index += 1
                if goal.name and entry.name.lower() != goal.name.lower():
                    continue
                if goal.fragment and goal.fragment.lower() not in entry.name.partition(".")[0].lower():
                    continue
                if not safe_name(entry.name, goal.kind):
                    continue
                # Don't open cloud placeholders to get identity or link count.
                info = entry.stat(follow_symlinks=False)
                if getattr(info, "st_file_attributes", 0) & _EXCLUDE or not stat.S_ISREG(info.st_mode):
                    continue
                path = folder / entry.name
                stamp = _stamp(path.lstat())
                if stamp is None or len(str(path)) >= 260:
                    continue
                _, _, size, modified = stamp
                if day:
                    try:
                        if date.fromtimestamp(modified // 1_000_000_000) != day:
                            continue
                    except (OverflowError, OSError, ValueError):
                        continue
                rank = {"exact": 0, "matching": 0, "newest": modified, "oldest": -modified,
                        "largest": size, "smallest": -size}[metric]
                if len(ranked) <= position or rank > ranked[-1][0]:
                    ranked.append((rank, entry.name, stamp, folder))
                    ranked.sort(reverse=True)
                    del ranked[position+1:]
    if len(ranked) < position:
        raise ProbeError("missing")
    score, name, stamp, source = ranked[position-1]
    if sum(row[0] == score for row in ranked) > 1:
        raise ProbeError("ambiguous")
    return name, stamp, source


@contextmanager
def _pin(path, stamp):
    # FILE_READ_DATA is necessary for sharing to exclude writers and renames.
    # Do not issue reads. Keep only a read-only handle until the helper exits.
    import _winapi
    handle = _winapi.CreateFile(str(path), 0x81, 1, 0, _winapi.OPEN_EXISTING, 0x00200000, 0)
    try:
        if _stamp(path.lstat()) != stamp:
            raise ProbeError("changed")
        yield
    finally:
        _winapi.CloseHandle(handle)


def _prepared(folder, selected):
    # Only paths on the private pipe. Nothing in argv, audit, or model context.
    def token(text):
        return b64encode(text.encode("utf-8"))
    return token(str(folder)) + b" " + (token(selected.name) if selected else b"-") + b"\n"


def _launch(run, folder, selected, stop, boundary, verify):
    sent = False
    try:
        desktop = named_window.Desktop()
        with (launch.executable("explorer", desktop) as image,
              compiled_helper(run, "FolderNav") as program,
              helper_process(program, run=run) as (child, receive)):
            pid = launch._shell_pid(desktop, image)
            child.stdin.write(_prepared(folder, selected))
            child.stdin.flush()
            if receive(cancelled=stop) != "ready" or launch._shell_pid(desktop, image) != pid:
                return "unavailable"
            verify()
            if stop.is_set():
                return "cancelled"
            sent = True
            child.stdin.write(f"go {boundary[0]} {boundary[1]}\n".encode("ascii"))
            child.stdin.flush()
            waiting = HandoffStop(stop, boundary[0])
            result = receive(cancelled=waiting)
            receive(cancelled=waiting, eof=True)
            return result if result in ("verified", "accepted", "cancelled", "failed") else "uncertain"
    except (ProbeError, OSError, TimeoutExpired):
        if sent:
            return "uncertain"
        raise


@contextmanager
def _pinned_selection(goal, stop, check):
    """Keep the folder and file identities stable until the caller finishes."""
    goal.__post_init__()
    with ExitStack() as locks:
        check()
        keys = (goal.folder, goal.second_folder) if goal.second_folder else (goal.folder,)
        folders, pins = [], []
        for key in keys:
            check()
            path = _folder(key)
            if ".{" in str(path) or path in folders:
                raise ProbeError("unavailable")
            pin = locks.enter_context(Folder(path))
            if path.lstat().st_file_attributes & _EXCLUDE:
                raise ProbeError("unavailable")
            folders.append(path)
            pins.append(pin)
        check()
        first, second = folders[0], folders[1] if goal.second_folder else None
        selection = _select(first, goal, stop, second)
        folder = selection[2] if selection else first
        selected = folder / selection[0] if selection else None
        if selected:
            locks.enter_context(_pin(selected, selection[1]))
        check()

        def recheck():
            try:
                for key, path, pin in zip(keys, folders, pins):
                    pin.verify()
                    if str(_folder(key)) != str(path) or path.lstat().st_file_attributes & _EXCLUDE:
                        raise ProbeError("changed")
                if _select(first, goal, stop, second) != selection:
                    raise ProbeError("changed")
            except (OSError, ProbeError):
                raise ProbeError("changed") from None

        yield folder, selected, recheck


@contextmanager
def conversion_source(goal, stop):
    """Keep the selected original pinned while preparing a review, never during user input."""
    def check():
        if stop.is_set():
            raise ProbeError("cancelled")

    if not (goal.kind in ("pdf", "powerpoint presentation") or goal.name.lower().endswith((".pdf", ".pptx"))):
        raise ProbeError("unavailable")
    with _pinned_selection(goal, stop, check) as (_, path, recheck):
        yield path
        check()
        recheck()


@contextmanager
def latest_screenshot(stop):
    """Read only the newest eligible screenshot. Never search older images for a board."""
    def check():
        if stop.is_set():
            raise ProbeError("cancelled")

    with _pinned_selection(Goal("screenshots", "newest", "image"), stop, check) as (_, path, recheck):
        if path.suffix.lower() != ".png":
            raise ProbeError("format")
        yield path
        check()
        recheck()


@contextmanager
def reserve(goal, stop, guard):
    """Pin a metadata-only choice across preceding actions without reading its contents."""
    with _pinned_selection(goal, stop, guard.check) as (folder, selected, recheck):
        def send(run, boundary, caller, monitor, active):
            def verify():
                recheck()
                caller()
                active.check()
                # The helper checks foreground and input again before the OS handoff.
                monitor.close()

            active.check()
            return _launch(run, folder, selected, stop, boundary, verify)

        yield send


def failure(exc, stop):
    if stop.is_set():
        return "cancelled"
    if isinstance(exc, ProbeError) and str(exc) in ("missing", "ambiguous", "changed", "too_many"):
        return str(exc)
    return "unavailable"


@contextmanager
def reserve_last(goal, boundary, stop):
    """Preflight Explorer before any other app gets focus. The final source must be a verified app."""
    with ExitStack() as leases:
        with DispatchGuard(boundary, stop) as guard:
            panel = leases.enter_context(target.caller(boundary[1]))
            panel()
            desktop = named_window.Desktop()
            image = leases.enter_context(launch.executable("explorer", desktop))
            shell = launch._shell_pid(desktop, image)
            send = leases.enter_context(reserve(goal, stop, guard))
            guard.check()

        def finish(run, current, previous):
            if not previous or current != (boundary[0], previous[1]):
                raise ProbeError("named_focus")

            def source():
                panel()
                previous[2](stop)
                if launch._shell_pid(desktop, image) != shell:
                    raise ProbeError("named_changed")

            with ExitStack() as monitor:
                active = monitor.enter_context(DispatchGuard(current, stop))
                source()
                active.check()
                return send(run, current, source, monitor, active)

        yield finish


def navigate(run, goal, stop, boundary):
    if (os.name != "nt" or type(goal) is not Goal or type(boundary) is not tuple or len(boundary) != 2
            or type(boundary[0]) is not int or not 0 <= boundary[0] < 2**32
            or type(boundary[1]) is not int or not 0 < boundary[1] < 2**63 or stop is None):
        raise ProbeError("tabs_window")
    if stop.is_set():
        return "cancelled"
    try:
        with (target.caller(boundary[1]) as caller, ExitStack() as monitor):
            guard = monitor.enter_context(DispatchGuard(boundary, stop))
            caller()
            with reserve(goal, stop, guard) as send:
                return send(run, boundary, caller, monitor, guard)
    except (OSError, ValueError, ProbeError, TimeoutExpired) as exc:
        return failure(exc, stop)
