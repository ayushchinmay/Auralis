"""One reviewed, reversible photo numbering operation. Receipts never specify paths."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import time
from uuid import uuid4

from .config import unique_keys
from .ollama import ProbeError
from .photo_store import Folder, MAX_RECEIPT, check_name, require


_WORDS = ("one", "two", "three", "four", "five", "six", "seven", "eight",
          "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen")
_REQUEST = re.compile(
    r"(?:please )?rename (?:the )?(?P<count>[1-9]|1[0-6]|" + "|".join(_WORDS) + r") "
    r"(?:photos|files|images)(?: in (?P<scope>[a-z0-9][a-z0-9_-]*(?:/[a-z0-9][a-z0-9_-]*)*))? "
    r"to (?P<prefix>[a-z][a-z0-9_-]{0,30}[-_])(?P<first>[0-9]{1,4}) "
    r"(?:to|through) (?-i:(?P=prefix))(?P<last>[0-9]{1,4})"
    r",? (?:keeping|keep|preserving|preserve) (?:their |the |original )?extensions\.?",
    re.ASCII | re.I)


@dataclass(frozen=True, repr=False)
class Numbering:
    count: int
    first: int
    prefix: str
    width: int
    masked: str

    def name(self, index, old):
        return f"{self.prefix}{self.first+index:0{self.width}d}{Path(old).suffix}"


def parse(text, folder, limit):
    if type(text) is not str or not 1 <= len(text) <= 240 or not text.isascii() or not text.isprintable():
        return None
    match = _REQUEST.fullmatch(" ".join(text.split()))
    if not match:
        return None
    if scope := match["scope"]:
        parts = tuple(scope.split("/"))
        if Path(folder).parts[-len(parts):] != parts:
            return None
    word = match["count"].lower()
    count = int(word) if word.isdigit() else _WORDS.index(word) + 1
    first, last = match["first"], match["last"]
    width = len(first) if first.startswith("0") else 1
    if (not 1 <= count <= limit or int(first) < 1 or int(last) - int(first) + 1 != count
            or last != f"{int(last):0{width}d}"):
        return None
    # Keep the literal number words and endpoints. No user names, prefixes or paths.
    masked = f"Rename {word} photos to item-{first} through item-{last}, keeping extensions."
    return Numbering(count, int(first), match["prefix"], width, masked)


def check_count(router, numbering):
    choices = [str(i) for i in range(1, 17)] + ["abstain"]
    answer, _ = router.choose(
        "How many photos are explicitly requested? Count an inclusive range and compare with "
        "the stated count. If they disagree or the task would change extensions, abstain. "
        "Return the count as a decimal string in target. Request: " + numbering.masked, choices)
    return answer == str(numbering.count)


@dataclass(frozen=True, repr=False)
class Move:
    source: str
    dest: str
    fingerprint: tuple


@dataclass(frozen=True, repr=False)
class Review:
    folder: Path
    receipt: str
    payload: bytes
    moves: tuple[Move, ...]
    initial: tuple
    key: tuple
    undo: bool
    expires: float
    risk = "file_write"


def _state(folder, limit, guard=None):
    return {name: folder.fingerprint(name, guard) for name in folder.names(limit)}


def _disjoint(moves):
    names = set()
    for move in moves:
        for name in (move.source, move.dest):
            check_name(name)
            require(name.lower() not in names)
            names.add(name.lower())


def _restore(payload, key, state):
    require(len(payload) <= MAX_RECEIPT)
    obj = json.loads(payload.decode("ascii"), object_pairs_hook=unique_keys)
    require(type(obj) is dict and set(obj) == {"version", "folder", "moves"} and obj["version"] == 1
            and obj["folder"] == list(key) and type(obj["moves"]) is list
            and len(obj["moves"]) == len(state))
    moves = []
    for row in obj["moves"]:
        require(type(row) is list and len(row) == 3 and type(row[2]) is list)
        old, new, stamp = row
        check_name(old)
        check_name(new)
        require(Path(old).suffix == Path(new).suffix)
        moves.append(Move(new, old, tuple(stamp)))
    _disjoint(moves)
    undone = []
    for move in moves:
        if move.source in state:
            require(move.fingerprint == state[move.source])
            undone.append(move)
        else:
            require(state.get(move.dest) == move.fingerprint)
    if not undone:
        raise ProbeError("photo_restored")
    return tuple(reversed(undone))


class PhotoSession:
    def __init__(self, safety):
        self.limit = safety["max_batch"]
        self.pause = safety.get("step_pause_ms", 800) / 1000
        self.pending = None
        self.completed = 0

    def preview(self, folder, task=None, *, receipt=None, check=None, guard=None):
        self.pending = None
        self.completed = 0
        path = Path(folder)
        if receipt is None:
            numbering = parse(task, path, self.limit)
            if not numbering:
                raise ProbeError("photo_request")
        else:
            require(task is None and check is None and Path(receipt).parent == path.parent)
        try:
            with Folder(path) as store:
                state = _state(store, self.limit, guard)
                key = (*store.parent_key, *store.key)
                if receipt is None:
                    if len(state) != numbering.count:
                        raise ProbeError("photo_count")
                    moves = tuple(Move(name, numbering.name(i, name), stamp)
                                  for i, (name, stamp) in enumerate(state.items()))
                    _disjoint(moves)
                    filename = f"Open-Computer-Use-undo-{uuid4().hex}.json"
                    payload = json.dumps({"version": 1, "folder": key,
                                          "moves": [[m.source, m.dest, m.fingerprint] for m in moves]},
                                         separators=(",", ":")).encode("ascii")
                else:
                    filename = Path(receipt).name
                    payload = store.read_receipt(filename)
                    moves = _restore(payload, key, state)
        except (OSError, ValueError, TypeError, RecursionError, OverflowError):
            raise ProbeError("photo_changed") from None
        if check is not None and check(numbering) is not True:
            raise ProbeError("photo_declined")
        self.pending = Review(path, filename, payload, moves, tuple(state.items()), key,
                              receipt is not None, time.monotonic()+60)
        return self.pending

    def confirm(self, review, guard, *, progress=None):
        pending, self.pending = self.pending, None
        self.completed = 0
        if pending is None or pending is not review or guard is None:
            raise ProbeError("photo_stale")

        class Deadline:
            def check(self):
                guard.check()
                if time.monotonic() >= review.expires:
                    raise ProbeError("photo_stale")

        active = Deadline()
        active.check()
        try:
            with Folder(review.folder) as store:
                require((*store.parent_key, *store.key) == review.key)
                state = dict(review.initial)
                require(_state(store, self.limit, active) == state)
                active.check()
                if not review.undo:
                    store.save_receipt(review.receipt, review.payload, active)
                for i, move in enumerate(review.moves):
                    if i:
                        guard.dwell(self.pause)
                    active.check()
                    require(store.read_receipt(review.receipt) == review.payload)
                    require({n: store.info(n) for n in store.names(self.limit)}
                            == {n: stamp[:-1] for n, stamp in state.items()})
                    active.check()
                    store.fingerprint(move.source, active, dest=move.dest, expected=move.fingerprint)
                    state[move.dest] = state.pop(move.source)
                    require(store.info(move.dest) == move.fingerprint[:-1])
                    self.completed += 1
                    if progress:
                        progress(self.completed, len(review.moves))
                require(_state(store, self.limit, active) == state
                        and store.read_receipt(review.receipt) == review.payload)
                active.check()
                return self.completed
        except (OSError, ValueError, TypeError, OverflowError):
            raise ProbeError("photo_changed") from None
