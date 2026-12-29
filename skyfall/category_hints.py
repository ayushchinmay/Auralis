"""Opt-in ordering of existing settings candidates, never a dispatch path."""
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
import re

from . import page_goals, records
from .menu_hints import _key
from .ollama import ProbeError


def _topic(goal):
    if type(goal) is not page_goals.Search or goal.read_audio:
        return None
    if not goal.control:
        return "page:" + goal.labels[0] if goal.labels in page_goals._GROUPS else None
    names = tuple(sorted(page_goals._CONTROL_NAMES.get(label, (label,))[0] for label in goal.labels))
    if goal.pair:
        if not page_goals._known_pair(names):
            return None
    elif names[0] not in page_goals._CONTROL_NAMES:
        return None
    return "control:" + "|".join(names)


def _valid(order):
    outer, inner = order
    return type(outer) is int and type(inner) is int and 1 <= outer <= 15 and 0 <= inner <= 5


def _load(folder):
    active = {}
    revision = 0
    for row in records.records(folder):
        if type(row) is not dict or set(row) != {"key", "category", "tab", "action"}:
            raise ValueError("Unexpected settings order")
        key, order = row["key"], (row["category"], row["tab"])
        if type(key) is not str or not re.fullmatch("[a-f0-9]{64}", key) or not _valid(order):
            raise ValueError("Invalid settings order")
        if row["action"] == "save" and key not in active:
            active[key] = order
        elif row["action"] == "archive" and active.get(key) == order:
            del active[key]
        else:
            raise ValueError("Stale settings order")
        revision += 1
    return revision, tuple(active.items())


@dataclass(frozen=True, repr=False)
class CategoryHints:
    folder: Path
    app: str
    snapshot: tuple

    @classmethod
    def read(cls, data, lease):
        folder = data / "category_hints"
        return cls(folder, _key(lease), records.read(folder, _load))

    def key(self, goal):
        topic = _topic(goal)
        if topic:
            return sha256(bytes.fromhex(self.app) + topic.encode("ascii")).hexdigest()

    def offer(self, work, goal):
        from .tree_navigation import _hint_key
        key = self.key(goal)
        if not key or work.category_hints is not self or work.writable is not True:
            return None
        saved = dict(self.snapshot[1]).get(key)
        order = saved or work.page_categories.get(_hint_key(goal))
        if order and _valid(order) and (not goal.pair or order[0] <= 6):
            return self, goal, order, bool(saved)

    def verify(self, work):
        work._verify(None)
        if (work.category_hints is not self or work.writable is not True or _key(work.check) != self.app
                or records.read(self.folder, _load) != self.snapshot):
            raise ValueError("Reconnect to refresh settings order")

    def take(self, work, goal):
        # Try once per connection. Only live verification can earn another use.
        key = self.key(goal)
        if not key or key in work.tried_categories:
            return None
        work.tried_categories.add(key)
        order = dict(self.snapshot[1]).get(key)
        if order and (not goal.pair or order[0] <= 6):
            try:
                self.verify(work)
            except (OSError, ValueError, ProbeError, RecursionError):
                return None
            return order

    def change(self, work, goal, order, *, archive, approved):
        if (approved is not True or type(archive) is not bool or type(order) is not tuple
                or len(order) != 2 or not _valid(order) or self.offer(work, goal) != (self, goal, order, archive)):
            raise ValueError("Review settings order")
        self.verify(work)
        key = self.key(goal)
        active = dict(self.snapshot[1])
        if archive:
            del active[key]
        else:
            active[key] = order
        row = dict(key=key, category=order[0], tab=order[1], action="archive" if archive else "save")
        result = records.append(self.folder, _load, self.snapshot, None, row, expected=tuple(active.items()))
        work.category_hints = replace(self, snapshot=result)
        work.tried_categories.add(key)
