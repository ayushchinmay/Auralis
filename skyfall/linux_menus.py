"""Read paths from an exposed AT-SPI menu bar without expanding or invoking anything."""
import re
import time

from .finder import eligible_label
from .grounding import normalize
from .ollama import ProbeError


_PRIVATE = re.compile(r"\b(?:recent|history|account|instructions?|ignore|bookmarks|favorites|"
                      r"configuration files|open documents|sessions|windows list)\b", re.I)


def allowed(label, *, parent=False):
    # Parent captions are plain text in the breadcrumb only. Accept punctuation
    # used for grouped commands, quoted options and placeholders. Check the
    # words separately so punctuation cannot hide a protected label.
    if parent:
        if (len(label) > 40 or not re.fullmatch(r"""[\w][\w '+()"<>…&,-]*""", label.replace("...", "…"))
                or label.count('"') % 2 or label.count("(") != label.count(")")
                or label.count("<") != label.count(">")):
            return False
        label = " ".join(re.sub(r"""[()"<>…&,]""", " ", label.replace("...", "…")).split())
    return (eligible_label(label) and len(label) <= 40 and not _PRIVATE.search(label)
            and re.fullmatch(r"[\w][\w '+-]*", label))


def discover(backend, name, check=lambda: None, *, prefix=(), chain=False):
    """Return (status, breadcrumb, visible root). Unsupported apps retain visible-item lookup."""
    try:
        return _discover(backend, name, check, prefix, chain)
    except ProbeError:
        raise
    except Exception:
        raise ProbeError("control_provider") from None


def _discover(backend, name, check, prefix, chain):
    role, state = backend.api.Role, backend.api.StateType
    target = normalize(name)
    if len(prefix) > 5 or not allowed(target) or not all(allowed(s) for s in prefix):
        return "missing", (), None
    prefix = tuple(normalize(s) for s in prefix)
    matched = set()
    if backend._application() != backend.app:
        return "stale", (), None
    deadline = time.monotonic() + 1.5
    budget = 1200
    containers = (role.APPLICATION, role.FRAME, role.PANEL, role.FILLER, role.ROOT_PANE,
                  role.LAYERED_PANE, role.WINDOW, role.DIALOG)
    items = (role.MENU, role.MENU_ITEM, role.CHECK_MENU_ITEM, role.RADIO_MENU_ITEM)
    stack = [(backend.app, None, ())]
    bar = hit = None
    visited = set()
    while stack:
        check()
        if time.monotonic() >= deadline:
            raise ProbeError("control_budget")
        node, path, nodes = stack.pop()
        # The application was matched to the selected PID above. Compare AT-SPI
        # application objects before reading a label, avoiding a bus call per item.
        if node.app != backend.app.app:
            continue
        kind = node.get_role()
        if path is None and kind not in containers and kind != role.MENU_BAR:
            continue
        if path is not None and kind not in items:
            continue
        flags = node.get_state_set()
        if flags.contains(state.EDITABLE) or flags.contains(state.DEFUNCT):
            continue
        if path is not None or kind == role.MENU_BAR:
            if not (flags.contains(state.ENABLED) and flags.contains(state.VISIBLE)):
                continue
            if not path and not flags.contains(state.SHOWING):
                continue
        if kind == role.MENU_BAR:
            if bar is not None:
                return "ambiguous", (), None
            bar, path = node, ()
        elif path is not None:
            title = node.get_name()
            if not isinstance(title, str) or not title.isprintable():
                continue
            title = title.removesuffix("...").removesuffix("…").strip()
            if not allowed(title, parent=kind == role.MENU and bool(path)):
                continue
            scoped = len(path) < len(prefix)
            if scoped:
                if kind != role.MENU or normalize(title) != prefix[len(path)]:
                    continue
                if len(path) in matched:
                    return "ambiguous", (), None
                matched.add(len(path))
            if len(path) >= 6:
                raise ProbeError("control_budget")
            nodes = (*nodes, node)
            top = nodes[0]
            path = (*path, title)
            if not scoped and normalize(title) == target:
                if node.get_process_id() != backend.pid or top.get_process_id() != backend.pid:
                    return "stale", (), None
                if hit is not None:
                    return "ambiguous", (), None
                hit = ("found", path, nodes if chain else top)
            if kind != role.MENU:
                continue
        if node.path in visited:
            raise ProbeError("control_budget")
        visited.add(node.path)
        count = node.get_child_count()
        if not 0 <= count <= budget:
            raise ProbeError("control_budget")
        budget -= count
        for i in range(count):
            check()
            if time.monotonic() >= deadline:
                raise ProbeError("control_budget")
            stack.append((node.get_child_at_index(i), path, nodes))
    check()
    if time.monotonic() >= deadline:
        raise ProbeError("control_budget")
    return hit or ("missing" if bar is not None else "unsupported", (), None)


def hint(backend, name, tool, check, prefix=(), *, follow=False):
    backend.clear()
    result = discover(backend, name, check, prefix=prefix)
    status, path, top = result
    if status == "unsupported":
        return None
    if status != "found":
        return dict(result=status, menu_lookup=True)
    if follow and path != (*prefix, name):
        return dict(result="stale", menu_lookup=True)
    check()
    outcome = backend._hint(top, tool, kind="menu", role="menu", name=path[0], menu_path=path,
                            menu_prefix=prefix, follow=follow)
    try:
        check()
    except ProbeError:
        backend.clear()
        raise
    if outcome == "stale":
        return dict(result=outcome)
    # The guide resolves the complete path on its own bus before scheduling.
    # Preview-only and hidden results need an independent repeat here instead.
    if outcome != "scheduled" and discover(backend, name, check, prefix=prefix) != result:
        return dict(result="stale")
    return dict(result=outcome, kind="menu", menu_path=path, shortcut="")
