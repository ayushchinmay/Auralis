"""Read-only matching of named controls using labels and accessibility geometry."""

from dataclasses import dataclass
from functools import cached_property
import re
import unicodedata

from .advice import SENSITIVE
from .ollama import ProbeError
from .phrasing import alternate, command

ROLES = ("button", "checkbox", "radio", "link", "menu", "tab")
LIMIT = 32
_NUMBERS = {s: i for i, s in enumerate(
    ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"), 1)}
_NUMBERS.update({f"{i}{suffix}": i for i, suffix in enumerate(
    ("st", "nd", "rd", "th", "th", "th", "th", "th", "th", "th"), 1)})
_NUMBERS["last"] = -1
_EDGES = ("leftmost", "rightmost", "topmost", "bottommost")
_CORNER = r"(?:top|bottom|upper|lower)[ -](?:left|right)"
_CORNERS = {"top left", "top right", "bottom left", "bottom right"}
_RELATIVE = re.compile(rf" (?:to the |to the immediate |directly |immediately )?({_CORNER} of|left of|right of|above|below) ", re.I)
_BAD = re.compile(r"\b(?:or|and|unless|then|except|if|click|activate|press|type|ignore|instructions?|never|do not)\b", re.I)


def normalize(label):
    if type(label) is not str or len(label) > 160 or not label.isprintable():
        return ""
    label = " ".join(unicodedata.normalize("NFC", label).split())
    return label.removesuffix("...").removesuffix("…").rstrip().casefold()


# Keep word boundaries and excluded target labels in sync with ControlBridge.ShortMatch.
_WORDS = re.compile(r"[a-z]+(?: [a-z]+){0,5}")
_EXCLUDED = re.compile(
    r"\b(?:and|or|then|if|not|never|ignore|command|instructions?|click|activate|press|type|"
    r"private|key|auth|clipboard|account|payment|buy|pay|order|checkout|purchase|subscribe|"
    r"delete|remove|erase|empty|trash|discard|destroy|wipe|send|reply|forward|share|publish|post|"
    r"submit|invite|upload|install|run|launch|execute|terminal|sudo|admin|grant|allow|confirm|"
    r"disable|enable|reset|overwrite|replace|log out|sign out)\b")
_RESERVED = frozenset("save open close new print copy paste cut undo redo cancel exit stop play show hide "
                      "start next previous first last yes all off more back done apply".split())


def button_initials(kind, name):
    """Two letters require deliberate capitalization and an explicit button role."""
    return (kind == "button" and type(name) is str and re.fullmatch("[A-Z]{2}", name) is not None
            and name not in ("OK", "NO", "GO", "ON", "UP", "DO", "IF", "OR"))


def shortened(kind, name):
    """Role-free phrases only get an exact alternate. Partial words always require a role."""
    if kind not in ("any", *ROLES) or type(name) is not str or not name.isascii():
        return None
    label = normalize(name)
    if button_initials(kind, name):
        return ShortLabel(kind, label, initials=True)
    if kind in ("any", "button", "menu") and command(label) and not SENSITIVE.search(label):
        return ShortLabel(kind, label, description=True)
    if (not 3 <= len(label) <= 40 or not _WORDS.fullmatch(label) or len(label.split()[-1]) < 3
            or label in _RESERVED or _EXCLUDED.search(label) or SENSITIVE.search(label)
            or label.split()[0] in (*_NUMBERS, *_EDGES)):
        return None
    query = ShortLabel(kind, label)
    return query if kind != "any" or query.alternate else None


def spelling_slip(request, title):
    """One adjacent swap or missing interior letter in exactly one word."""
    parts, words = request.split(), title.split()
    if len(words) != len(parts) or abs(len(request)-len(title)) > 1:
        return False
    changed = [(a, b) for a, b in zip(parts, words) if a != b]
    if len(changed) != 1:
        return False
    source, target = changed[0]
    anchored = any(a == b and len(a) >= 3 for a, b in zip(parts, words))
    if len(source) < (4 if anchored else 5):
        return False
    if len(source) == len(target):
        i = next(i for i, (a, b) in enumerate(zip(source, target)) if a != b)
        return i+1 < len(target) and source == target[:i] + target[i:i+2][::-1] + target[i+2:]
    return len(source)+1 == len(target) and any(
        target[:i] + target[i+1:] == source for i in range(1, len(target)-1))


@dataclass(frozen=True, repr=False)
class ShortLabel:
    kind: str
    name: str
    description: bool = False
    initials: bool = False

    @property
    def original(self):
        return self.name.upper() if self.initials else self.name

    @cached_property
    def alternate(self):
        if self.description:
            return command(self.name)
        other = alternate(self.name)
        if (other and other != self.name and len(other) <= 48 and _WORDS.fullmatch(other)
                and not _EXCLUDED.search(other) and not SENSITIVE.search(other) and other not in _RESERVED):
            return other
        return None

    def grade(self, role, label):
        """All plausible completions have equal weight. Two candidates always stop the hint."""
        if role not in ROLES or self.kind not in ("any", role) or type(label) is not str or not label.isascii():
            return 0
        title = normalize(label)
        if title == self.name:
            return 2
        if self.description:
            return int(role in ("button", "menu") and title == self.alternate)
        if len(title) > 48 or not _WORDS.fullmatch(title) or _EXCLUDED.search(title) or SENSITIVE.search(title):
            return 0
        if self.initials:
            words = title.split()
            return int(len(words) == 2 and all(len(word) >= 3 for word in words)
                       and "".join(word[0] for word in words) == self.name)
        if title == self.alternate:
            return 1
        if self.kind == "any":
            return 0
        if (" " + self.name) in (" " + title):
            return 1
        if " " in title and "".join(word[0] for word in title.split()) == self.name:
            return 1
        if " " in self.name:
            parts, words = self.name.split(), title.split()
            if len(parts) == len(words) and all(len(p) >= 3 and w.startswith(p) for p, w in zip(parts, words)):
                return 1
        return int(spelling_slip(self.name, title))


@dataclass(frozen=True, repr=False)
class Position:
    kind: str
    name: str
    order: int | str
    anchor_kind: str = "any"
    anchor: str = ""

    def grade(self, role, label):
        """2 for exact, 1 for an ordinal within a phrase, 4 for the reference."""
        name = normalize(label)
        if not name or SENSITIVE.search(name):
            return 0
        if self.anchor == name and self.anchor_kind in ("any", role):
            return 4
        if self.kind not in ("any", role):
            return 0
        if self.name == name:
            return 2
        if type(self.order) is int and re.search(r"(?<!\w)" + re.escape(self.name) + r"(?!\w)", name):
            return 1
        return 0


def _corner(words):
    return words.lower().replace("-", " ").replace("upper", "top").replace("lower", "bottom")


def parse(text):
    """Parse only explicitly positional labels. Leave bare tab ordinals to navigation."""
    from .finder import eligible_label, parse_target
    if (type(text) is not str or not text.isprintable() or not 1 <= len(text) <= 240
            or '"' in text or _BAD.search(text) or SENSITIVE.search(text)):
        return None
    phrase = " ".join(text.split()).rstrip("?.! ")
    parts = _RELATIVE.split(phrase)
    try:
        if len(parts) == 3:
            kind, name = parse_target(parts[0])
            ref, reference = parse_target(parts[2])
            if "searchbox" in (kind, ref):
                return None
            name, reference = normalize(name), normalize(reference)
            if not eligible_label(name) or not eligible_label(reference) or name == reference:
                return None
            direction = parts[1].casefold().removesuffix(" of")
            return Position(kind, name, _corner(direction), ref, reference)
        if len(parts) != 1:
            return None
        suffix = re.fullmatch(rf"(.+?) (?:at|in|on) (?:the )?({_CORNER})(?: corner)?", phrase, re.I)
        if suffix:
            kind, name = parse_target(suffix[1])
            name = normalize(name)
            if kind in ROLES and eligible_label(name):
                return Position(kind, name, _corner(suffix[2]))
            return None
        kind, title = parse_target(re.sub(r" in (?:the )?list$", "", phrase, flags=re.I))
    except ProbeError:
        return None
    corner = re.fullmatch(rf"({_CORNER}) (.+)", normalize(title))
    if corner:
        if kind in ROLES and eligible_label(corner[2]):
            return Position(kind, corner[2], _corner(corner[1]))
        return None
    word, _, label = normalize(title).partition(" ")
    if not eligible_label(label):
        return None
    if word in _EDGES:
        return Position(kind, label, word)
    if word in _NUMBERS:
        return Position(kind, label, _NUMBERS[word])
    return None


@dataclass(frozen=True, repr=False)
class Candidate:
    role: str
    grade: int
    box: tuple[int, int, int, int]

    def span(self, axis):
        return self.box[axis], self.box[axis] + self.box[axis+2]


def aligned(a, b, axis):
    start, end = a.span(axis)
    other, far = b.span(axis)
    return 2 * (min(end, far) - max(start, other)) >= min(end-start, far-other)


def reading_order(entries):
    """Do not break ties with provider order or rank controls that overlap."""
    rows = []
    for item in sorted(entries, key=lambda t: t[1].box[1]):
        prior = rows[-1] if rows else []
        if not prior or all(p.span(1)[1] <= item[1].box[1] for _, p in prior):
            rows.append([item])
        elif all(aligned(p, item[1], 1) for _, p in prior):
            prior.append(item)
        else:
            return None
    ordered = []
    for row in rows:
        row.sort(key=lambda t: t[1].box[0])
        if any(a.span(0)[1] > b.box[0] for (_, a), (_, b) in zip(row, row[1:])):
            return None
        ordered.extend(row)
    return ordered


def _choose_corner(order, entries, refs):
    # Compare rectangles, never their provider indices or distances to the screen.
    left, top = order.endswith("left"), order.startswith("top")
    if refs:
        # Relative corners must be wholly beyond both edges of a unique
        # reference. Two matches in the quadrant are ambiguous.
        anchor, = refs
        hits = [i for i, c in entries
                if (c.span(0)[1] <= anchor.box[0] if left else c.box[0] >= anchor.span(0)[1])
                and (c.span(1)[1] <= anchor.box[1] if top else c.box[1] >= anchor.span(1)[1])]
    else:
        # A grid corner needs both a row peer and a column peer. Refuse
        # sparse diagonals and staggered or overlapping controls.
        def corner(candidate, index):
            row_peer = column_peer = False
            for j, other in entries:
                if j == index:
                    continue
                row = aligned(candidate, other, 1)
                column = aligned(candidate, other, 0)
                if row and column:
                    return False
                for axis, low, aligned_axis in ((0, left, column), (1, top, row)):
                    a, b = candidate.span(axis)
                    x, y = other.span(axis)
                    if not aligned_axis and not (b <= x if low else y <= a):
                        return False
                row_peer |= row
                column_peer |= column
            return row_peer and column_peer

        hits = [i for i, c in entries if corner(c, i)]
    if len(hits) == 1:
        return "found", hits[0]
    return ("ambiguous" if hits or not refs else "missing"), None


def choose(query, candidates):
    """Return the status and index within the exact supplied snapshot. Never activate a target."""
    if len(candidates) > LIMIT:
        return "ambiguous", None
    for item in candidates:
        if (item.role not in ROLES or type(item.grade) is not int or item.grade not in (1, 2, 4)
                or (query.anchor_kind if item.grade == 4 else query.kind) not in ("any", item.role)
                or (item.grade == 4 and not query.anchor)
                or (item.grade == 1 and type(query.order) is not int)
                or len(item.box) != 4 or not all(type(d) is int and abs(d) <= 100000 for d in item.box)
                or not 6 <= item.box[2] <= 1600 or not 6 <= item.box[3] <= 480):
            return "hidden", None
    refs = [c for c in candidates if c.grade == 4]
    if query.anchor and len(refs) != 1:
        return ("ambiguous" if refs else "missing"), None
    grade = 2 if any(c.grade == 2 for c in candidates) else 1
    entries = [(i, c) for i, c in enumerate(candidates) if c.grade == grade]
    if not entries:
        return "missing", None
    if len({c.role for _, c in entries}) != 1:
        return "ambiguous", None
    order = query.order
    if type(order) is int:
        if query.anchor or order not in _NUMBERS.values():
            return "missing", None
        ordered = reading_order(entries)
        if not ordered:
            return "ambiguous", None
        if not 1 <= order <= len(ordered) and order != -1:
            return "missing", None
        return "found", ordered[order-1 if order > 0 else -1][0]

    if order in _CORNERS:
        return _choose_corner(order, entries, refs)
    axis = 0 if order in ("left", "right", "leftmost", "rightmost") else 1
    forward = order in ("right", "below", "leftmost", "topmost")
    if query.anchor:
        if order not in ("left", "right", "below", "above"):
            return "missing", None
        reference = refs[0]
        lo, hi = reference.span(axis)
        entries = [(i, c) for i, c in entries if aligned(c, reference, 1-axis)
                   and (c.span(axis)[0] >= hi if forward else c.span(axis)[1] <= lo)]
    elif order not in _EDGES:
        return "missing", None
    if not entries:
        return "missing", None
    entries.sort(key=lambda e: e[1].span(axis)[0 if forward else 1], reverse=not forward)
    idx, best = entries[0]
    if len(entries) > 1:
        other = entries[1][1]
        if (best.span(axis)[1] > other.span(axis)[0] if forward
                else best.span(axis)[0] < other.span(axis)[1]):
            return "ambiguous", None
    return "found", idx
