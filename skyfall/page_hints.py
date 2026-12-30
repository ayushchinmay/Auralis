"""Opt-in settings topic shortcuts. No user words, UI labels or grants on disk."""
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
import re

from . import records
from .menu_hints import _key
from .page_goals import _CONTROL_TARGETS
from .page_intent import Purpose, _DESCRIPTIONS


def _load(folder):
    active = {}
    revision = 0
    for row in records.records(folder):
        if type(row) is not dict or set(row) != {"key", "topic", "action"}:
            raise ValueError("Unexpected topic hint")
        key, topic = row["key"], row["topic"]
        if (type(key) is not str or not re.fullmatch("[a-f0-9]{64}", key)
                or type(topic) is not str or (topic not in _DESCRIPTIONS and topic not in _CONTROL_TARGETS)):
            raise ValueError("Unknown settings topic")
        if row["action"] == "save" and key not in active:
            active[key] = topic
        elif row["action"] == "archive" and active.get(key) == topic:
            del active[key]
        else:
            raise ValueError("Stale topic hint")
        revision += 1
    return revision, tuple(active.items())


@dataclass(frozen=True, repr=False)
class PageHints:
    folder: Path
    app: str
    snapshot: tuple

    @classmethod
    def read(cls, data, lease):
        folder = data / "page_hints"
        return cls(folder, _key(lease), records.read(folder, _load))

    def key(self, purpose, via_menu):
        if (type(purpose) is not Purpose or type(via_menu) is not bool
                or not purpose.valid()):
            raise ValueError("Invalid question")
        return sha256(bytes.fromhex(self.app) + bytes([via_menu]) + purpose.key(via_menu)[2]).hexdigest()

    def saved(self, purpose, via_menu):
        topic = dict(self.snapshot[1]).get(self.key(purpose, via_menu))
        return topic if topic in purpose.choices else None

    def verify(self, work):
        work._verify(None)
        if (work.page_hints is not self or work.writable is not True or _key(work.check) != self.app
                or records.read(self.folder, _load) != self.snapshot):
            raise ValueError("Reconnect to refresh topic shortcuts")

    def change(self, work, purpose, via_menu, topic, *, archive, approved):
        if (approved is not True or type(archive) is not bool or type(purpose) is not Purpose
                or type(topic) is not str or topic not in purpose.choices):
            raise ValueError("Review the topic first")
        self.verify(work)
        key = self.key(purpose, via_menu)
        active = dict(self.snapshot[1])
        session_key = purpose.key(via_menu)
        if archive and active.get(key) == topic:
            del active[key]
        elif not archive and key not in active:
            verified = work.session_page(purpose, via_menu)
            if not verified or verified.labels[0] != topic:
                raise ValueError("Verify the page first")
            active[key] = topic
        else:
            raise ValueError("Changed topic")
        row = dict(key=key, topic=topic, action="archive" if archive else "save")
        updated = records.append(self.folder, _load, self.snapshot, None, row, expected=tuple(active.items()))
        work.page_hints = replace(self, snapshot=updated)
        work.skipped_pages.discard(session_key)
        if archive:
            work.page_meanings.pop(session_key, None)
