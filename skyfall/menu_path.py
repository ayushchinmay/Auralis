"""Open explicitly named WPF menu branches in a single picked window."""

from base64 import b64encode
from dataclasses import dataclass
from time import monotonic
import os
import re

from . import named_window, tree_goals
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import compiled_helper, helper_process


OUTCOMES = {
    "opened": ("Menu opened", "Verified the open menu. Choose a command yourself or press Esc."),
    "present": ("Already open", "Verified the same menu is visible."),
    "expired": ("Name the menu path", "Open the parent menu in the same app first. Follow-ups last two minutes."),
    "budget": ("Move limit reached", "The requested menu path exceeds the current action limit."),
    "not_branch": ("Command left untouched", "The item is not an expandable menu."),
    "ambiguous": ("Several matches", "More than one item has the requested name."),
    "missing": ("Menu not found", "Check the exact labels and their order."),
    "changed": ("Menu changed", "Stopped because a menu item could not be verified."),
    "unavailable": ("Menu unavailable", "Pick a trusted Windows app with an accessible WPF menu bar."),
    "uncertain": ("Check the menu", "The menu may have opened. No action will be retried."),
}
_BLOCK = re.compile(r"\b(?:menu|submenu|and|or|then|instead|not|never|except|delete|erase|send|run|execute|"
                    r"install|download|buy|pay|format disk|recent|passwords?)\b")


@dataclass(frozen=True, repr=False)
class Trail:
    lease: object
    pid: int
    handle: int
    labels: tuple[str, ...]
    created: float

    def current(self, work):
        return (work.check is self.lease and work.pid == self.pid and work.handle == self.handle
                and work.writable is True and 0 <= monotonic() - self.created < 120)


def _valid(labels):
    return (1 <= len(labels) <= 4 and len(set(labels)) == len(labels)
            and all(tree_goals._label(label) and not _BLOCK.search(label) for label in labels))


def request(text, image):
    """Return an explicit path or a relative one with an empty first segment."""
    if (not tree_goals.eligible(image) or type(text) is not str or not text.isascii()
            or not text.isprintable() or len(text) > 180):
        return None
    command = " ".join(text.lower().split()).removesuffix(".")
    if command in ("reopen that menu", "open that menu again"):
        return ("",)
    follow = re.fullmatch(r"(?:please )?open (?:the )?(.+) submenu", command)
    if follow and _valid((follow[1],)):
        return ("", follow[1])
    match = re.fullmatch(r"(?:please )?open (?:the )?(?:menu (.+)|(.+) submenu (?:of|under) (?:the )?(.+)|(.+) menu)", command)
    if not match:
        return None
    path, child, parent, heading = match.groups()
    labels = tuple(part.strip() for part in (path or parent or heading).split(">"))
    if child:
        labels += (child,)
    return labels if _valid(labels) else None


def resolve(work, path):
    if path[0]:
        return path
    prior = work.last_menu
    if type(prior) is not Trail or not prior.current(work):
        return None
    labels = prior.labels + path[1:]
    return labels if _valid(labels) else None


def navigate(work, text, boundary, stop, progress=None):
    if (os.name != "nt" or not boundary or stop is None or work.writable is not True
            or type(work.pid) is not int or work.pid <= 0 or type(work.handle) is not int or work.handle <= 0):
        raise ProbeError("tabs_window")
    work._verify(stop)
    lease, pid, handle = work.check, work.pid, work.handle
    image = lease.image_name()
    path = request(text, image)
    if not path:
        raise ProbeError("tabs_invalid_request")
    prior = work.last_menu if not path[0] else None
    labels = resolve(work, path)
    work.last_menu = None
    if not labels:
        return "expired"
    limit = work.session.config["safety"]["max_batch"]
    if len(labels) > limit:
        return "budget"
    desktop = named_window.Desktop()
    run = work.session.run
    with DispatchGuard(boundary, stop, target_focus=handle) as guard, compiled_helper(run, "TreeNav") as program:
        def verify():
            guard.check()
            work._verify(stop)
            if prior is not None and not prior.current(work):
                raise ProbeError("tabs_stale")
            if (work.check is not lease or work.pid != pid or work.handle != handle or work.writable is not True
                    or lease.image_name() != image or desktop.owner(handle, 4) or not desktop.enabled(handle)):
                raise ProbeError("tabs_stale")
            guard.check()

        verify()
        named_window.focus_window(desktop, handle, stop, guard)
        verify()
        if guard.boundary[1] != handle:
            raise ProbeError("named_focus")
        with helper_process(program, str(pid), str(handle), guard.signal.key, "branches", run=run) as channel:
            child, receive = channel
            child.stdin.write(b"branches " + b" ".join(b64encode(label.encode("ascii")) for label in labels) + b"\n")
            child.stdin.flush()
            count = 0
            while True:
                reply = receive(cancelled=stop)
                if reply == "interrupted":
                    raise ProbeError("tabs_cancelled")
                if reply in OUTCOMES:
                    if reply in ("opened", "present") and count != len(labels):
                        raise ProbeError("native_incomplete")
                    receive(cancelled=stop, eof=True)
                    verify()
                    if reply in ("opened", "present"):
                        work.last_menu = Trail(lease, pid, handle, labels, monotonic())
                    return reply
                if count >= len(labels) or reply != f"branch {count+1}":
                    raise ProbeError("native_incomplete")
                count += 1
                if progress:
                    progress(count, len(labels), "Menu")
                verify()
                child.stdin.write(b"go\n")
                child.stdin.flush()
