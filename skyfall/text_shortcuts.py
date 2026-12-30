"""One replayable action, display literal text inside the app. No scripting or OS hooks."""
from dataclasses import dataclass
import re

from .advice import SENSITIVE
from .records import append, read, records


TASK = re.compile(r"(?:create|make|add|save) (?:a )?(?:text )?shortcut\b", re.I)
BODY = re.compile(r""" (?:named|called) (['"])(.+?)\1 (?:that shows|that displays|to show|to display) """
                  r"""(?:(?:the )?(?:text|message) |(?=['"]))(.+)""", re.I)


@dataclass(frozen=True, repr=False)
class Shortcut:
    name: str
    text: str

    def validate(self):
        for value, limit in ((self.name, 40), (self.text, 60)):
            if (type(value) is not str or not 1 <= len(value) <= limit or not value.isprintable()
                    or value != value.strip() or SENSITIVE.search(value) or not any(c.isalnum() for c in value)):
                raise ValueError("Invalid shortcut")
        if not re.fullmatch(r"[\w][\w .+-]*", self.name):
            raise ValueError("Invalid name")
        return self


def parse(request):
    if type(request) is not str or not request.isprintable() or len(request) > 200:
        raise ValueError("Invalid request")
    request = request.strip().removesuffix(".")
    start = TASK.match(request)
    match = BODY.fullmatch(request[start.end():]) if start else None
    if not match:
        raise ValueError("Specify a shortcut name and message")
    _, name, text = match.groups()
    if text.startswith(("'", '"')):
        if len(text) < 3 or text[-1] != text[0] or text[0] in text[1:-1]:
            raise ValueError("Unmatched quotes")
        text = text[1:-1]
    return Shortcut(name, text).validate()


def _load(folder):
    items = {}
    for record in records(folder):
        if type(record) is not dict or set(record) != {"name", "action", "text"} or record["action"] != "show":
            raise ValueError("Unknown action")
        item = Shortcut(record["name"], record["text"]).validate()
        key = item.name.casefold()
        if key in items:
            raise ValueError("Duplicate shortcut")
        items[key] = item
    return len(items), tuple(items.values())


class Shortcuts:
    def __init__(self, data):
        self.path = data / "text-shortcuts"

    def read(self):
        return read(self.path, _load)

    def save(self, item, reviewed, *, approved):
        if approved is not True or type(item) is not Shortcut:
            raise ValueError("Review required")
        item.validate()
        if any(item.name.casefold() == prior.name.casefold() for prior in reviewed[1]):
            raise ValueError("Name in use")
        return append(self.path, _load, reviewed, item, dict(name=item.name, action="show", text=item.text))
