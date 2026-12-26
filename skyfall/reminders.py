"""Reviewed local reminders. Append only, no OS scheduler, no command execution."""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import json
import os
import re

from .advice import SENSITIVE
from .config import unique_keys
from .photo_store import Folder, regular


TASK = re.compile(r"(?:(?:add|create|set) (?:a )?reminder(?: to)?|remind me to) ", re.I)
WHEN = re.compile(
    r"(.{1,98}?) (?:for )?(today|tomorrow|\d{4}-\d\d-\d\d) at (\d{1,2})(?::(\d\d))? *(am|pm)?[.!]?", re.I)
LIMIT = 1024


@dataclass(frozen=True, repr=False)
class Item:
    title: str
    due: datetime
    done: bool = False

    def validate(self):
        if (type(self.title) is not str or not self.title.isprintable() or SENSITIVE.search(self.title)
                or not 1 <= len(self.title) <= 96 or self.title.strip() != self.title
                or not any(c.isalnum() for c in self.title) or type(self.done) is not bool
                or type(self.due) is not datetime or self.due.tzinfo or self.due.second or self.due.microsecond):
            raise ValueError("Invalid reminder")
        return self


def parse(text, now):
    """Local wall time. Require a clock suffix or an explicit 24-hour HH:MM."""
    if type(text) is not str or len(text) > 200 or not text.isprintable():
        raise ValueError("Invalid request")
    text = " ".join(text.split())
    start = TASK.match(text)
    parts = WHEN.fullmatch(text[start.end():]) if start else None
    if not parts:
        raise ValueError("Specify a reminder, date and time")
    title, day, hour, minute, suffix = parts.groups()
    if title[0] in "'\"“":
        if title[-1] != {"'": "'", '"': '"', "“": "”"}[title[0]]:
            raise ValueError("Incomplete title")
        title = title[1:-1]
    if re.search(r"""["“”]|\b(?:today|tomorrow|yesterday|every|daily|weekly)\b|\d:\d\d""", title, re.I):
        raise ValueError("Use a single due time")
    day = day.lower()
    date = (now.date() + timedelta(days=day == "tomorrow") if day in ("today", "tomorrow")
            else datetime.strptime(day, "%Y-%m-%d").date())
    if suffix:
        if not 1 <= int(hour) <= 12:
            raise ValueError("Invalid hour")
        hour = int(hour) % 12 + (12 if suffix.lower() == "pm" else 0)
    elif not minute or len(hour) != 2:
        raise ValueError("Use AM, PM or HH:MM")
    due = datetime(date.year, date.month, date.day, int(hour), int(minute or 0))
    if due <= now:
        raise ValueError("Choose a future time")
    return Item(title, due).validate()


def _path(folder, name):
    return folder.path / name if folder.directory is None else name


def _read(folder, name):
    path = _path(folder, name)
    before = regular(os.stat(path, dir_fd=folder.directory, follow_symlinks=False), 1024)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags, dir_fd=folder.directory), "rb") as stream:
        if regular(os.fstat(stream.fileno()), 1024) != before:
            raise ValueError("Changed record")
        return stream.read(1025)


def _load(folder):
    with os.scandir(folder.path if folder.directory is None else folder.directory) as entries:
        names = []
        for entry in entries:
            if len(names) >= LIMIT or not re.fullmatch(r"[0-9]{4}\.json", entry.name):
                raise ValueError("Unexpected record")
            names.append(entry.name)
    items = {}
    for index, name in enumerate(sorted(names), 1):
        if name != f"{index:04}.json":
            raise ValueError("Missing record")
        record = json.loads(_read(folder, name).decode("utf8"), object_pairs_hook=unique_keys)
        if type(record) is not dict or set(record) != {"title", "due", "done"} or type(record["due"]) is not str:
            raise ValueError("Invalid record")
        item = Item(record["title"], datetime.fromisoformat(record["due"]), record["done"]).validate()
        key = item.title.casefold(), item.due
        prior = items.get(key)
        if item.done != (prior is not None and not prior.done) or prior and prior.title != item.title:
            raise ValueError("Inconsistent reminder history")
        items[key] = item
    folder.verify()
    return len(names), tuple(sorted(items.values(), key=lambda i: (i.done, i.due, i.title)))


class Reminders:
    def __init__(self, data):
        self.data = data
        self.path = data / "reminders"

    def read(self):
        if not os.path.lexists(self.path):
            return 0, ()
        with Folder(self.path) as folder:
            return _load(folder)

    def save(self, item, reviewed, *, approved, now):
        if approved is not True or type(item) is not Item:
            raise ValueError("Review required")
        item.validate()
        old = next((r for r in reviewed[1] if r.title.casefold() == item.title.casefold() and r.due == item.due), None)
        if old is None:
            if item.done or item.due <= now:
                raise ValueError("Review due time")
        elif replace(old, done=not old.done) != item:
            raise ValueError("Duplicate reminder")
        if not os.path.lexists(self.path):
            if reviewed != (0, ()):
                raise ValueError("Missing records")
            with Folder(self.data) as parent:
                os.mkdir(_path(parent, "reminders"), 0o700, dir_fd=parent.directory)
        with Folder(self.path) as folder:
            if _load(folder) != reviewed or reviewed[0] >= LIMIT:
                raise ValueError("Review changed")
            payload = json.dumps(dict(title=item.title, due=item.due.isoformat(timespec="minutes"),
                                      done=item.done), ensure_ascii=False).encode("utf8")
            name = f"{reviewed[0]+1:04}.json"
            flags = os.O_WRONLY | os.O_EXCL | os.O_CREAT | getattr(os, "O_BINARY", 0)
            with os.fdopen(os.open(_path(folder, name), flags, 0o600, dir_fd=folder.directory), "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            if folder.directory is not None:
                os.fsync(folder.directory)
            result = _load(folder)
            if result[0] != reviewed[0] + 1 or item not in result[1]:
                raise ValueError("Unverified write")
            return result
