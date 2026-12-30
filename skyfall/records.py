"""Bounded, append-only local records in a verified profile folder."""
import json
import os
import re

from .config import unique_keys
from .photo_store import Folder, regular


LIMIT = 1024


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


def records(folder):
    with os.scandir(folder.path if folder.directory is None else folder.directory) as entries:
        names = []
        for entry in entries:
            if len(names) >= LIMIT or not re.fullmatch(r"[0-9]{4}\.json", entry.name):
                raise ValueError("Unexpected record")
            names.append(entry.name)
    for index, name in enumerate(sorted(names), 1):
        if name != f"{index:04}.json":
            raise ValueError("Missing record")
        record = json.loads(_read(folder, name).decode("utf8"), object_pairs_hook=unique_keys)
        yield record
    folder.verify()


def read(path, load):
    if not os.path.lexists(path):
        return 0, ()
    with Folder(path) as folder:
        return load(folder)


def append(path, load, reviewed, item, record, *, expected=None):
    payload = json.dumps(record, ensure_ascii=False).encode("utf8")
    if len(payload) > 1024:
        raise ValueError("Record too large")
    if not os.path.lexists(path):
        if reviewed != (0, ()):
            raise ValueError("Missing records")
        with Folder(path.parent) as parent:
            os.mkdir(_path(parent, path.name), 0o700, dir_fd=parent.directory)
    with Folder(path) as folder:
        if load(folder) != reviewed or reviewed[0] >= LIMIT:
            raise ValueError("Review changed")
        name = f"{reviewed[0]+1:04}.json"
        flags = os.O_WRONLY | os.O_EXCL | os.O_CREAT | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(_path(folder, name), flags, 0o600, dir_fd=folder.directory), "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if folder.directory is not None:
            os.fsync(folder.directory)
        result = load(folder)
        # Archiving removes the item from the active list. Verify the entire resulting list instead.
        matched = item in result[1] if expected is None else result[1] == expected
        if result[0] != reviewed[0] + 1 or not matched:
            raise ValueError("Unverified write")
        return result
