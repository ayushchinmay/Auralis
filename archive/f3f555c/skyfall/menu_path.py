"""Find and open WPF menu branches in a single picked window."""

from base64 import b64encode
from contextlib import ExitStack
from dataclasses import dataclass, replace
from time import monotonic
import os
import re
import secrets

from . import menu_intent, named_window, tree_goals, tree_standby
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import compiled_helper, helper_process


OUTCOMES = {
    "unclear": ("Name the option", "Try an exact label such as Which menu has Word Wrap? No menu was opened."),
    "opened": ("Menu opened", "Verified the open menu. Choose a command yourself or press Esc."),
    "present": ("Already open", "Verified the same menu is visible."),
    "located": ("Option found", "Verified the option in its open menu. No command was selected."),
    "unreadable": ("Checkmark unavailable", "The menu item has no clear on or off state. Nothing was selected."),
    "expired": ("Name the menu path", "Open the parent menu in the same app first. Follow-ups last two minutes."),
    "no_option": ("Which setting?", "First ask about a display option in this window, such as “Is Word Wrap on?”"),
    "budget": ("Move limit reached", "The menu needs more steps. Try a shorter path or press Esc to dismiss it."),
    "not_branch": ("Command left untouched", "The item is not an expandable menu."),
    "ambiguous": ("Several matches", "More than one item has the requested name."),
    "missing": ("Menu not found", "Try an exact path such as Open menu View > Appearance."),
    "changed": ("Menu changed", "Stopped because a menu item could not be verified."),
    "unavailable": ("Menu unavailable", "Pick a trusted Windows app with an accessible WPF menu bar."),
    "uncertain": ("Check the menu", "The menu may have opened. No action will be retried."),
}
_BLOCK = re.compile(r"\b(?:menu|submenu|containing|and|or|then|instead|not|never|except|delete|erase|send|run|execute|"
                    r"install|download|buy|pay|format disk|recent|passwords?|vaults?|billing|payments?)\b")

# Prioritize relevant families, then custom submenus, then unrelated
# standard groups. The provider supplies the actual nesting.
_TAG = re.compile(r"~[0-9a-f]{32}")
# Keep in sync with AutomationMenu.cs. Inference never supplies a write target.
EDITABLE = ("Word Wrap", "Soft Wrap", "Line Numbers", "Grid Lines", "Dark Mode",
            "Status Bar", "Minimap", "Ruler", "Guides", "Toolbar", "Sidebar", "Indent Guides")
PANELS = ("Layers", "Properties", "History", "Navigator", "Toolbox", "Output",
          "Solution Explorer", "Project Explorer", "Error List", "Timeline")
VISIBLE_ITEMS = ("Line Numbers", "Grid Lines", "Status Bar", "Minimap", "Ruler", "Guides",
                 "Toolbar", "Sidebar", "Indent Guides") + PANELS
_ALTERNATIVES = {name.lower(): ("show " + name.lower(),) for name in VISIBLE_ITEMS}
for _label in ("word wrap", "line numbers", "grid lines", "guides", "sidebar", "indent guides"):
    _ALTERNATIVES[_label] = tuple(dict.fromkeys((*_ALTERNATIVES.get(_label, ()),
                                                *menu_intent.display_names(_label)[1:])))
_EXACT = frozenset(name.lower() for name in EDITABLE).union(
    *(labels for name, labels in _ALTERNATIVES.items() if name.title() not in PANELS))
_EDITABLE = _EXACT.union(_ALTERNATIVES, *_ALTERNATIVES.values())
DISPLAY_OPTIONS = EDITABLE + ("Light Mode", "Snap to Grid", "Full Screen", "Presentation Mode", "High Contrast")
_OPTION_NAMES = {name.lower(): name for name in (*DISPLAY_OPTIONS, *("Show " + x for x in VISIBLE_ITEMS))}
_OPTION_NAMES.update({name: name.title() for name in _EXACT})
_GROUPS = (
    ("view display appearance layout workspace panels window interface toolbars themes style colors fonts zoom",
     "theme colour colours color font sizes styles panes panel toolbar workspaces contrast grid dark light screen"),
    ("tools options settings preferences editor customize controls advanced utilities extensions plugins",
     "keyboard shortcuts language input"),
    ("audio playback devices sound transport effects mixer", "midi recording output outputs volume speakers"),
    ("format insert arrange design image layers text paragraph rendering graphics", "layer draw drawing object"),
    ("file project", "export import"),
)
_SUBMENUS = ("color themes", "color theme", "color scheme", "theme mode", "font size",
             "text size", "screen mode", "audio devices", "input devices", "output devices",
             "playback devices", "audio output", "audio input", "panel layout", "tool windows")


@dataclass(frozen=True, repr=False)
class Discovery:
    target: str
    containing: bool = False
    read: bool = False

    def ranked(self, previous=None):
        words = set(self.target.replace("-", " ").split())
        primary = [group for group, hints in _GROUPS if words.intersection((group + " " + hints).split())]
        categories = [word for group, _ in _GROUPS for word in group.split()]
        categories.extend(_SUBMENUS)
        preferred = [self.target]
        if previous and previous[-1] == self.target:
            preferred.extend(word for word in previous[:-1] if word in categories or _TAG.fullmatch(word))
        preferred.extend(word for group in primary or [_GROUPS[0][0]] for word in group.split())
        preferred.extend(name for name in _SUBMENUS if words.intersection(name.split()))
        return tuple(dict.fromkeys(preferred + categories)), len(set(preferred))

    def choices(self, previous=None):
        return self.ranked(previous)[0]


@dataclass(frozen=True, repr=False)
class Checkmark:
    """One live result. Never retained in the navigation trail or audit."""
    option: str
    checked: bool


@dataclass(frozen=True, repr=False)
class Trail:
    lease: object
    pid: int
    handle: int
    labels: tuple[str, ...]
    created: float
    item: str | None = None
    scope: str | None = None
    meaning: tuple[bytes, tuple[str, ...]] | None = None
    reference: str | None = None

    def current(self, work):
        return (work.check is self.lease and work.pid == self.pid and work.handle == self.handle
                and work.writable is True and 0 <= monotonic() - self.created < 120)


@dataclass(frozen=True, repr=False)
class Edit:
    option: str | None
    desired: bool
    alternatives: tuple[str, ...] = ()

    def panel_title(self):
        return self.option.removesuffix(" panel").title() + " panel"


@dataclass(frozen=True, repr=False)
class Snapshot:
    trail: Trail
    stamp: str
    before: bool
    undo: bool = False
    requested: Edit | None = None

    def matches(self, work, task):
        """Bind a review to the request and the single live row it resolved."""
        if type(task) is not Edit or task != self.requested or not self.trail.current(work):
            return False
        if task.option is None:
            return follow_option(work) is self.trail
        return self.trail.item in (task.option, *task.alternatives)

    def accepts(self, work, task):
        if (not self.trail.current(work) or not _editable_mark(self.trail.item) or type(self.before) is not bool
                or not _route(self.trail.labels) or not re.fullmatch("[0-9a-f]{32}", self.trail.scope or "")
                or not re.fullmatch("[0-9a-f]{64}", self.stamp)):
            return False
        if self.undo:
            return task == "undo" and work.menu_receipt is self
        return (work.menu_offer is self and self.matches(work, task)
                and task.desired is not self.before)


def follow_option(work):
    """Only a verified display row in this same live session can resolve 'it'."""
    trail = work.last_menu
    if (type(trail) is Trail and trail.item in _EDITABLE and trail.current(work)
            and _route(trail.labels) and trail.item not in trail.labels
            and re.fullmatch("[0-9a-f]{32}", trail.scope or "")
            and re.fullmatch("[0-9a-f]{64}", trail.reference or "")):
        return trail


def _custom_panel(name):
    # Four short words leave space for both "show " and " panel" in a
    # six-word native label. A custom panel must identify itself as such.
    return (len(name) <= 37 and re.fullmatch(r"[a-z]+(?: [a-z]+){0,3}", name)
            and not re.search(r"\b(?:panels?|panes?|control|admin|terminal|shell|macros?|favorites|profiles?)\b", name)
            and _valid((name,)))


def _editable_mark(label):
    if label in _EDITABLE:
        return True
    if type(label) is str and label.endswith((" panel", " pane")):
        stem = label.removeprefix("show ").rsplit(" ", 1)[0]
        return stem.title() in PANELS or _custom_panel(stem)
    return False


def panel_command(text):
    """Parse a visibility request without granting access to a window."""
    if (type(text) is not str or len(text) > 100
            or not text.isascii() or not text.isprintable()):
        return None
    match = re.fullmatch(r"(?:please )?(open|show|hide) (?:the )?([a-z ]+) (?:panel|pane)\.?",
                         " ".join(text.lower().split()))
    if match:
        name = match[2]
        variants = (name + " panel", "show " + name + " panel", name + " pane", "show " + name + " pane")
        if name.title() in PANELS:
            return Edit(name, match[1] != "hide", ("show " + name, *variants))
        if _custom_panel(name):
            return Edit(variants[0], match[1] != "hide", variants[1:])


def panel_request(text, image):
    if tree_goals.eligible(image):
        return panel_command(text)


def edit_request(text, image):
    if panel := panel_request(text, image):
        return panel
    if (not tree_goals.eligible(image) or type(text) is not str or len(text) > 100
            or not text.isascii() or not text.isprintable()):
        return None
    command = " ".join(text.lower().split()).removesuffix(".")
    if command == "undo menu change":
        return "undo"
    if follow := re.fullmatch(r"(?:please |now )?turn (?:it|that) (on|off)", command):
        return Edit(None, follow[1] == "on")
    # These phrases describe display behavior in the picked window. The
    # existing exact-label syntax below never expands to another name.
    if wrap := re.fullmatch(r"(?:please )?(wrap|stop wrapping) long lines(?: in this (?:window|editor))?", command):
        return Edit("word wrap", wrap[1] == "wrap", _ALTERNATIVES["word wrap"])
    visible = re.fullmatch(r"(?:please )?(show|hide) (?:the )?([a-z ]+) in this (?:window|editor)", command)
    if visible and visible[2] in _ALTERNATIVES and visible[2] != "word wrap":
        return Edit(visible[2], visible[1] == "show", _ALTERNATIVES[visible[2]])
    match = re.fullmatch(r"(?:please )?(turn on|turn off|enable|disable) (?:the )?([a-z ]+?) "
                         r"(?:in the menu|menu option)", command)
    if match and match[2] in _EXACT:
        return Edit(match[2], match[1] in ("enable", "turn on"))


def _valid(labels):
    return (1 <= len(labels) <= 4 and len(set(labels)) == len(labels)
            and all(tree_goals._label(label) and not _BLOCK.search(label) for label in labels))


def _route(labels):
    # Only helper replies and verified trails may contain opaque segments.
    # The request parser always requires literal labels.
    return (1 <= len(labels) <= 4 and len(set(labels)) == len(labels)
            and all(_TAG.fullmatch(label) or _valid((label,)) for label in labels))


def display_path(labels):
    return " → ".join(("App menu" if i == 0 else "Submenu") if _TAG.fullmatch(label)
                      else label.title() for i, label in enumerate(labels))


def display_option(label):
    return _OPTION_NAMES.get(label, label.title())


def request(text, image):
    """Return a discovery, an explicit path or a path relative to the last menu."""
    if (not tree_goals.eligible(image) or type(text) is not str or not text.isascii()
            or not text.isprintable() or len(text) > 180):
        return None
    command = " ".join(text.lower().split()).removesuffix(".")
    if command in ("reopen that menu", "open that menu again"):
        return ("",)
    if purpose := menu_intent.request(command):
        return purpose
    state = re.fullmatch(r"(?:please )?(?:is|are) (?:the )?(.+?)( menu option)? (?:checked|unchecked|on|off|enabled)\??", command)
    if state:
        # Only exact display names can include a routing word such as "to".
        # Keep the stricter path grammar for arbitrary user-supplied labels.
        if state[1] in _OPTION_NAMES or (state[2] and _valid((state[1],))):
            return Discovery(state[1], containing=True, read=True)
        return None
    inside = (re.fullmatch(r"(?:please )?(?:(?:where is|find(?: and open)?|open) (?:the )?menu "
                           r"(?:containing|with)|which menu (?:has|contains)) (?:the )?(.+?)\??", command)
              or re.fullmatch(r"(?:please )?(?:where is|where (?:can|do) i find|find|show me) "
                              r"(?:the )?(.+?) (?:menu )?option\??", command)
              or re.fullmatch(r"which menu is (?:the )?(.+?) in\??", command))
    if inside:
        if inside[1] in _OPTION_NAMES or _valid((inside[1],)):
            return Discovery(inside[1], containing=True)
        return None
    follow = re.fullmatch(r"(?:please )?open (?:the )?(.+) submenu\??", command)
    if follow and _valid((follow[1],)):
        return ("", follow[1])
    query = re.fullmatch(r"(?:please )?(?:where is|find(?: and open)?|open) (?:the )?(.+) (?:sub)?menu\??", command)
    if query and _valid((query[1],)):
        return Discovery(query[1])
    match = re.fullmatch(r"(?:please )?open (?:the )?(?:menu (.+)|(.+) submenu (?:of|under) (?:the )?(.+)|(.+>.+) menu)", command)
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
    return labels if _route(labels) else None


def _step(reply, count, choices, labels, *, containing=False):
    """Mirror the helper's stack. Slot zero is the target, never a move for an option."""
    if not labels or labels[-1] != choices[0]:
        if reply == f"back {count}" and labels:
            return labels[:-1]
        match = re.fullmatch(rf"seek {count} (0|[1-9][0-9]?)", reply)
        unknown = re.fullmatch(rf"explore {count} (~[0-9a-f]{{32}})", reply)
        if unknown or (match and int(match[1]) < len(choices)):
            segment = unknown[1] if unknown else choices[int(match[1])]
            path = labels + (segment,)
            target = segment == choices[0]
            permitted = not target if containing else (target or len(path) < 4)
            if permitted and _route(path):
                return path
    raise ProbeError("native_incomplete")


def _meaning_route(work, purpose, *, consume=False):
    key = purpose.key()
    # A failed live check must evict the old suggestion. Preview never consumes it.
    saved = work.menu_meanings.pop(key, None) if consume else work.menu_meanings.get(key)
    for trail in (work.last_menu, saved):
        if (type(trail) is Trail and trail.current(work) and trail.meaning
                and trail.meaning[0] == key and trail.item in trail.meaning[1]):
            return trail


def remembered(work, purpose):
    route = _meaning_route(work, purpose)
    return route.meaning[1] if route else ()


def prune_meanings(work):
    for key, trail in tuple(work.menu_meanings.items()):
        if not trail.current(work):
            del work.menu_meanings[key]


def navigate(work, text, boundary, stop, progress=None, *, ai=False, inspect=False):
    if (os.name != "nt" or not boundary or stop is None or work.writable is not True
            or type(work.pid) is not int or work.pid <= 0 or type(work.handle) is not int or work.handle <= 0):
        raise ProbeError("tabs_window")
    work._verify(stop)
    lease, pid, handle = work.check, work.pid, work.handle
    image = lease.image_name()
    follow = None
    if inspect:
        task = edit_request(text, image)
        if type(task) is not Edit:
            raise ProbeError("tabs_invalid_request")
        if task.option is None:
            follow = follow_option(work)
            if follow is None:
                work.last_menu = None
                return "no_option"
        path = Discovery(follow.item if follow else task.option, containing=True, read=True)
    else:
        path = request(text, image)
    if not path:
        raise ProbeError("tabs_invalid_request")
    meaning = None
    route = None
    options = ()
    if inspect and task.alternatives:
        options = (task.option, *task.alternatives)
    if isinstance(path, menu_intent.Purpose):
        route = _meaning_route(work, path, consume=True)
        options = route.meaning[1] if route else ()
        if not options and ai is True:
            # Finish inference before focusing the app or giving the helper
            # any target. Only the user's question reaches the local model.
            with DispatchGuard(boundary, stop) as thinking:
                if progress:
                    progress(1, None, "Finding a menu label")
                thinking.check()
                options = menu_intent.resolve(work.session, path, thinking.check)
                work._verify(stop)
                if (work.check is not lease or work.pid != pid or work.handle != handle or
                        work.writable is not True or lease.image_name() != image):
                    raise ProbeError("tabs_stale")
                thinking.check()
        if not options or (len(options) == 1 and not _valid(options)):
            work.last_menu = None
            return "unclear"
        meaning = path.key(), options
        path = Discovery(options[0], containing=True, read=path.read)
    containing = isinstance(path, Discovery) and path.containing
    reading = containing and path.read
    if isinstance(path, Discovery):
        prior = route or work.last_menu
        if containing and not options:
            # Follow-ups and edits must retain the exact inspected identity.
            options = (path.target,) if inspect else menu_intent.display_names(path.target)
        if (not isinstance(prior, Trail) or not prior.current(work)
                or (prior.item not in options if containing else prior.labels[-1] != path.target)):
            prior = None
        previous = prior.labels if prior else ()
        if prior and containing:
            previous += (path.target,)
        if follow:
            # No rediscovery or inference. Check every proposed step below,
            # even if an unrelated heading has the same name.
            choices = (follow.item, *follow.labels)
            preferred = len(choices)
        else:
            choices, preferred = path.ranked(previous)
        if len(options) > 1:
            # Only the first slot denotes an option. Its alternative labels
            # cannot double as navigable headings.
            preferred -= sum(label in options[1:] for label in choices[:preferred])
            choices = tuple(label for label in choices if label not in options[1:])
        labels = ()
    else:
        choices = ()
        prior = work.last_menu if not path[0] else None
        labels = resolve(work, path)
    work.last_menu = None
    if labels is None:
        return "expired"
    limit = work.session.config["safety"]["max_batch"]
    if len(labels) > limit or (follow and len(follow.labels) > limit):
        return "budget"
    desktop = named_window.Desktop()
    run = work.session.run
    if work.tree_standby is not None:
        work.tree_standby.cancel_if_deferred()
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
        mode = ("inspectmark" if inspect else "checkmenu" if reading else
                "containing" if containing else "seek" if choices else "branches")
        with ExitStack() as helpers:
            channel = tree_standby.take(work, helpers, program, run, stop)
            verify()
            if channel is None:
                channel = helpers.enter_context(helper_process(program, str(pid), str(handle), guard.signal.key,
                                                               mode, run=run))
                verify()
            else:
                # The standby process has never seen a target. Bind it once,
                # after the image, motion setting, lease and focus checks.
                channel[0].stdin.write(f"{mode} {pid} {handle} {guard.signal.key}\n".encode("ascii"))
            child, receive = channel
            prefix = f"{mode} {limit} " if choices else "branches "
            scope = prior.scope if prior else None
            if choices and not scope:
                scope = secrets.token_hex(16)
            if scope:
                prefix += f"@{scope} "
            if len(options) > 1:
                prefix += "+" + ",".join(b64encode(name.encode("ascii")).decode("ascii") for name in options[1:]) + " "
            if choices:
                prefix += f"{preferred} "
            child.stdin.write(prefix.encode() + b" ".join(
                label.encode("ascii") if _TAG.fullmatch(label) else b64encode(label.encode("ascii"))
                for label in choices or labels) + b"\n")
            child.stdin.flush()
            count = 0
            verifying = False
            matched = None
            reference = None
            while True:
                reply = receive(cancelled=stop)
                if reply == "interrupted":
                    raise ProbeError("tabs_cancelled")
                mark = None
                stamp = None
                if inspect and (found := re.fullmatch(r"(checked|unchecked) ([0-9a-f]{64})", reply)):
                    reply, stamp = found.groups()
                if reply in ("checked", "unchecked", "unreadable"):
                    if not reading or not verifying:
                        raise ProbeError("native_incomplete")
                    if reply != "unreadable":
                        if inspect and stamp is None:
                            raise ProbeError("native_incomplete")
                        mark = Checkmark(matched, reply == "checked")
                        reply = "located"
                if reply in OUTCOMES:
                    if reply == "located" and (not verifying or (reading and mark is None)):
                        raise ProbeError("native_incomplete")
                    if reply in ("opened", "present"):
                        complete = labels[-1:] == choices[:1] if choices else count == len(labels)
                        if containing or not complete:
                            raise ProbeError("native_incomplete")
                    receive(cancelled=stop, eof=True)
                    helpers.close()
                    verify()
                    if reply in ("opened", "present", "located"):
                        keep_scope = inspect or reference or any(_TAG.fullmatch(s) for s in labels)
                        work.last_menu = Trail(lease, pid, handle, labels, monotonic(), matched,
                                               scope if keep_scope else None, meaning, reference)
                        if meaning and ai is True:
                            # Keep the route and aliases only. A later "turn it on"
                            # must refer to a freshly verified conversational target.
                            prune_meanings(work)
                            work.menu_meanings[meaning[0]] = replace(work.last_menu, reference=None)
                            if len(work.menu_meanings) > 8:
                                del work.menu_meanings[next(iter(work.menu_meanings))]
                        if inspect:
                            return Snapshot(work.last_menu, stamp, mark.checked, requested=task)
                    return mark or reply
                if verifying:
                    raise ProbeError("native_incomplete")
                receipt = "state" if reading else "row"
                index = 0
                if containing and reply.startswith(receipt + " ") and " #" in reply:
                    reply, reference = reply.split(" #", 1)
                    if not re.fullmatch("[0-9a-f]{64}", reference):
                        raise ProbeError("native_incomplete")
                if len(options) > 1 and reply.startswith(receipt + " "):
                    answer = re.fullmatch(rf"{receipt} {len(labels)} ([0-5])", reply)
                    if not answer or int(answer[1]) >= len(options):
                        raise ProbeError("native_incomplete")
                    index = int(answer[1])
                    reply = f"{receipt} {len(labels)}"
                if containing and labels and reply == f"{receipt} {len(labels)}":
                    matched = options[index]
                    if reference and not _editable_mark(matched):
                        raise ProbeError("native_incomplete")
                    if follow and (labels != follow.labels or reference != follow.reference):
                        return "changed"
                    if progress:
                        progress(count, count, "Reading checkmark" if reading else "Checking option")
                    verify()
                    verifying = True
                    child.stdin.write(b"read\n" if reading else b"verify\n")
                    child.stdin.flush()
                    continue
                count += 1
                if count > limit:
                    raise ProbeError("native_incomplete")
                if choices:
                    labels = _step(reply, count, choices, labels, containing=containing)
                    if follow and (len(labels) != count or labels != follow.labels[:count]):
                        return "changed"
                elif count > len(labels) or reply != f"branch {count}":
                    raise ProbeError("native_incomplete")
                if progress:
                    progress(count, None if choices else len(labels), "Searching menus" if choices else "Menu")
                verify()
                child.stdin.write(b"go\n")
                child.stdin.flush()


def apply_mark(work, text, snapshot, boundary, stop):
    """Consume one manual approval. No discovery or model is permitted on this path."""
    if os.name != "nt" or not boundary or stop is None or type(snapshot) is not Snapshot:
        raise ProbeError("tabs_invalid_request")
    work._verify(stop)
    task = edit_request(text, work.check.image_name())
    if not snapshot.accepts(work, task):
        return "stale"
    trail = snapshot.trail
    work.menu_offer = None
    work.last_menu = None
    limit = work.session.config["safety"]["max_batch"]
    if len(trail.labels) + 1 > limit:
        return "budget"
    if snapshot.undo:
        # A restore attempt consumes the receipt, even on identity drift.
        work.menu_receipt = None
    desktop = named_window.Desktop()
    run = work.session.run
    if work.tree_standby is not None:
        work.tree_standby.cancel_if_deferred()
    sent = False
    try:
        with DispatchGuard(boundary, stop, target_focus=trail.handle) as guard, compiled_helper(run, "TreeNav") as program:
            def verify():
                guard.check()
                work._verify(stop)
                if (not trail.current(work) or edit_request(text, work.check.image_name()) != task
                        or desktop.owner(trail.handle, 4) or not desktop.enabled(trail.handle)):
                    raise ProbeError("tabs_stale")
                guard.check()

            verify()
            named_window.focus_window(desktop, trail.handle, stop, guard)
            verify()
            if guard.boundary[1] != trail.handle:
                raise ProbeError("named_focus")
            with helper_process(program, str(trail.pid), str(trail.handle), guard.signal.key, "setmark", run=run) as channel:
                child, receive = channel
                before, after = ("checked", "unchecked") if snapshot.before else ("unchecked", "checked")
                fields = [b"setmark", b"off" if snapshot.before else b"on", snapshot.stamp.encode("ascii"),
                          b64encode(trail.item.encode("ascii")), b"@" + trail.scope.encode("ascii")]
                fields.extend(s.encode("ascii") if _TAG.fullmatch(s) else b64encode(s.encode("ascii")) for s in trail.labels)
                child.stdin.write(b" ".join(fields) + b"\n")
                child.stdin.flush()
                for step in range(1, len(trail.labels) + 2):
                    reply = receive(cancelled=stop)
                    if reply == "interrupted":
                        raise ProbeError("tabs_cancelled")
                    if reply in ("missing", "unavailable", "ambiguous", "not_branch", "changed", "uncertain"):
                        receive(cancelled=stop, eof=True)
                        return "stale"
                    final = step > len(trail.labels)
                    expected = f"ready {before} {snapshot.stamp}" if final else f"branch {step}"
                    if reply != expected:
                        raise ProbeError("native_incomplete")
                    verify()
                    if final:
                        work.menu_receipt = None
                        sent = True
                    child.stdin.write(b"toggle\n" if final else b"go\n")
                    child.stdin.flush()
                result = receive(cancelled=stop)
                if result == "recheck 1":
                    # Only the original path may be reopened, once. Reserve
                    # all levels before granting the first readback step.
                    if 2 * len(trail.labels) + 1 > limit:
                        return "uncertain"
                    for step in range(1, len(trail.labels) + 1):
                        if result != f"recheck {step}":
                            return "uncertain"
                        verify()
                        child.stdin.write(b"go\n")
                        child.stdin.flush()
                        result = receive(cancelled=stop)
                receive(cancelled=stop, eof=True)
                if result != "verified " + after:
                    return "uncertain"
            verify()
    except (OSError, ProbeError):
        if sent:
            return "uncertain"
        raise
    if snapshot.undo:
        return "undone"
    restored = Trail(trail.lease, trail.pid, trail.handle, trail.labels, monotonic(), trail.item, trail.scope)
    work.menu_receipt = Snapshot(restored, snapshot.stamp, not snapshot.before, undo=True)
    return "changed"
