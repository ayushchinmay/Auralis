"""Reviewed, local Ask routines. Store fixed app and route IDs, never request text or startup grants."""
from dataclasses import dataclass
import re

from . import app_sequence, chrome_status, launch, navigation, records
from .advice import SENSITIVE


MAX_ROUTINES = 12


def _name(name):
    return (type(name) is str and len(name) <= 32 and re.fullmatch(r"[A-Za-z]+(?: [A-Za-z]+){0,3}", name)
            and not SENSITIVE.search(name))


def lookup(items, name):
    if _name(name):
        matches = [item for item in items if item.name.casefold() == name.casefold()]
        if len(matches) == 1:
            return matches[0]
    return None


@dataclass(frozen=True, repr=False)
class Routine:
    name: str
    steps: tuple

    def command(self):
        if not _name(self.name):
            raise ValueError("Invalid routine name")
        return app_sequence.fixed_command(self.steps)

    def describe(self, startup=False):
        if type(startup) is not bool:
            raise ValueError("Invalid startup setting")
        self.command()
        lines = []
        visited = set()
        for app, explicit, keys in self.steps:
            verb = "Switch back to " if app in visited else "Open " if startup or explicit else "Use running "
            visited.add(app)
            if keys and keys[0] in chrome_status.CHECKS:
                lines.append(verb + "Chrome - " + chrome_status.preview(keys))
                continue
            if keys and keys[0] in app_sequence.DEVICE_CHECKS:
                device = " and ".join(app_sequence.DEVICE_CHECKS[key] for key in keys)
                what = "default" if len(keys) == 1 else "defaults"
                lines.append(verb + f"Chrome - Read {device} {what}. The page may show site names.")
                continue
            labels = [launch.CATALOG[app].title] + [navigation.LABELS[key] for key in keys]
            lines.append(verb + " → ".join(labels))
        if startup or any(explicit for _, explicit, _ in self.steps):
            lines.append("Starting apps can restore work or use the network.")
        return "\n".join(lines)


def from_command(name, command):
    item = Routine(name, app_sequence.fixed_steps(command))
    item.command()
    return item


def _restore(record):
    if (type(record) is not dict or set(record) != {"action", "name", "steps"}
            or type(record["steps"]) is not list):
        raise ValueError("Invalid routine record")
    steps = []
    for step in record["steps"]:
        if type(step) is not list or len(step) != 3 or type(step[2]) is not list:
            raise ValueError("Invalid routine step")
        steps.append((step[0], step[1], tuple(step[2])))
    item = Routine(record["name"], tuple(steps))
    item.command()
    return item


def _change(items, item, action):
    if action not in ("save", "archive"):
        raise ValueError("Unknown routine operation")
    old = lookup(items, item.name)
    if action == "archive":
        if old != item:
            raise ValueError("Routine changed")
        return tuple(prior for prior in items if prior != item)
    if old or len(items) >= MAX_ROUTINES:
        raise ValueError("Name in use or routine limit reached")
    return items + (item,)


def _load(folder):
    revision, items = 0, ()
    for record in records.records(folder):
        items = _change(items, _restore(record), record["action"])
        revision += 1
    return revision, items


class Routines:
    def __init__(self, data):
        self.path = data / "routines"

    def read(self):
        return records.read(self.path, _load)

    def save(self, item, reviewed, *, approved):
        return self._write(item, reviewed, approved, "save")

    def archive(self, item, reviewed, *, approved):
        return self._write(item, reviewed, approved, "archive")

    def _write(self, item, reviewed, approved, action):
        if (approved is not True or type(item) is not Routine or type(reviewed) is not tuple or len(reviewed) != 2
                or type(reviewed[0]) is not int or type(reviewed[1]) is not tuple or len(reviewed[1]) > MAX_ROUTINES
                or any(type(prior) is not Routine for prior in reviewed[1])):
            raise ValueError("Review required")
        item.command()
        for prior in reviewed[1]:
            prior.command()
        expected = _change(reviewed[1], item, action)
        record = dict(action=action, name=item.name, steps=item.steps)
        return records.append(self.path, _load, reviewed, item, record, expected=expected)
