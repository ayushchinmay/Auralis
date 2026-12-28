"""Optional local ordering hints. Never store an action, a window or a permission."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re

from . import records


HEADINGS = ("tools", "edit", "settings", "file")


def _key(lease):
    path = lease.image_path()
    if (type(path) is not str or not path.isprintable() or
            not re.fullmatch(r"[A-Za-z]:\\[^:]+\.exe", path, re.I)):
        raise ValueError("Unavailable executable path")
    return sha256(path.encode("utf8")).hexdigest()


def _load(folder):
    active = {}
    revision = 0
    for record in records.records(folder):
        if type(record) is not dict or set(record) != {"app", "heading", "action"}:
            raise ValueError("Unexpected menu hint")
        key, heading = record["app"], record["heading"]
        if type(key) is not str or not re.fullmatch("[a-f0-9]{64}", key) or heading not in HEADINGS:
            raise ValueError("Invalid menu hint")
        if record["action"] == "save" and key not in active:
            active[key] = heading
        elif record["action"] == "archive" and active.get(key) == heading:
            del active[key]
        else:
            raise ValueError("Stale menu hint")
        revision += 1
    return revision, tuple(active.items())


@dataclass(frozen=True, repr=False)
class MenuHints:
    folder: Path
    app: str
    snapshot: tuple

    @classmethod
    def read(cls, data, lease):
        folder = data / "menu_hints"
        return cls(folder, _key(lease), records.read(folder, _load))

    @property
    def saved(self):
        return dict(self.snapshot[1]).get(self.app)

    def change(self, work, heading, *, archive, approved):
        if (approved is not True or type(archive) is not bool or heading not in HEADINGS
                or work.menu_hints is not self or work.writable is not True):
            raise ValueError("Review the menu hint")
        work._verify(None)
        if _key(work.check) != self.app:
            raise ValueError("Changed application")
        active = dict(self.snapshot[1])
        if archive and self.saved == heading:
            del active[self.app]
        elif not archive and not self.saved and heading == work.preference_heading:
            active[self.app] = heading
        else:
            raise ValueError("Changed menu hint")
        record = dict(app=self.app, heading=heading, action="archive" if archive else "save")
        result = records.append(self.folder, _load, self.snapshot, None, record, expected=tuple(active.items()))
        work.menu_hints = MenuHints(self.folder, self.app, result)
        if archive and work.preference_heading == heading:
            work.preference_heading = None
