"""Reviewed local reminders. Append only, no OS scheduler, no command execution."""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import re

from .advice import SENSITIVE
from .records import append, read, records


TASK = re.compile(r"(?:(?:add|create|set) (?:a )?reminder(?: to)?|remind me to) ", re.I)
WHEN = re.compile(
    r"(.{1,98}?) (?:for )?(today|tomorrow|\d{4}-\d\d-\d\d) at (\d{1,2})(?::(\d\d))? *(am|pm)?[.!]?", re.I)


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


def _load(folder):
    items = {}
    count = 0
    for record in records(folder):
        count += 1
        if type(record) is not dict or set(record) != {"title", "due", "done"} or type(record["due"]) is not str:
            raise ValueError("Invalid record")
        item = Item(record["title"], datetime.fromisoformat(record["due"]), record["done"]).validate()
        key = item.title.casefold(), item.due
        prior = items.get(key)
        if item.done != (prior is not None and not prior.done) or prior and prior.title != item.title:
            raise ValueError("Inconsistent reminder history")
        items[key] = item
    return count, tuple(sorted(items.values(), key=lambda i: (i.done, i.due, i.title)))


class Reminders:
    def __init__(self, data):
        self.path = data / "reminders"

    def read(self):
        return read(self.path, _load)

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
        record = dict(title=item.title, due=item.due.isoformat(timespec="minutes"), done=item.done)
        return append(self.path, _load, reviewed, item, record)
