"""Bounded local reasoning over synthetic puzzle text. No page content is needed."""
from calendar import isleap
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from itertools import combinations_with_replacement, product
from math import prod, radians, sin
import re


_ENTRY = re.compile(r"[A-Za-z0-9!]{1,64}")
_RUNS = re.compile(r"[IVXLCDM]+")
_GLYPHS = dict(I=1, V=5, X=10, L=50, C=100, D=500, M=1000)
_NUMERALS = ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
             (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
             (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))
_MONTHS = tuple("january february march april may june july august september october november december".split())
_SPONSORS = ("pepsi", "shell", "starbucks")
_ELEMENTS = {symbol: number for number, symbol in enumerate((
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr "
    "Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu "
    "Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg "
    "Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og").split(), 1)}


@dataclass(frozen=True)
class Constraints:
    """At least one exact alternative from each token group must occur."""
    min_length: int = 1
    digit: bool = False
    uppercase: bool = False
    punctuation: bool = False
    digit_sum: int | None = None
    tokens: tuple[tuple[str, ...], ...] = ()
    roman: bool = False
    roman_product: int | None = None

    def __post_init__(self):
        if (type(self.min_length) is not int or not 1 <= self.min_length <= 64
                or any(type(x) is not bool for x in (self.digit, self.uppercase, self.punctuation, self.roman))):
            raise ValueError("Invalid shape constraints")
        for target, low, high in ((self.digit_sum, 0, 9 * 64), (self.roman_product, 1, 3999)):
            if target is not None and (type(target) is not int or not low <= target <= high):
                raise ValueError("Invalid arithmetic target")
        if type(self.tokens) is not tuple or len(self.tokens) > 12:
            raise ValueError("Invalid token groups")
        choices = 1
        for group in self.tokens:
            if type(group) is not tuple or not group or len(group) * choices > 512:
                raise ValueError("Invalid or excessive token choices")
            if any(type(token) is not str or not _ENTRY.fullmatch(token) for token in group):
                raise ValueError("Invalid puzzle token")
            choices *= len(group)


def _encode(value):
    parts = []
    for amount, symbols in _NUMERALS:
        count, value = divmod(value, amount)
        parts.append(symbols * count)
    return "".join(parts)


def _value(run):
    values = [_GLYPHS[ch] for ch in run]
    number = sum(-v if v < following else v for v, following in zip(values, values[1:] + [0]))
    # Refuse ambiguous or noncanonical runs instead of guessing how they are grouped.
    return number if 1 <= number <= 3999 and _encode(number) == run else 0


def _append(text, token):
    # Adjacent Roman numerals would become a different number.
    gap = "a" if text and text[-1] in _GLYPHS and token[0] in _GLYPHS else ""
    return text + gap + token


def satisfies(text: str, rules: Constraints) -> bool:
    """Recheck the entire entry, including unintended digits and numeral runs."""
    if (type(rules) is not Constraints or type(text) is not str or not _ENTRY.fullmatch(text)
            or len(text) < rules.min_length):
        return False
    digits = [int(ch) for ch in text if ch.isdigit()]
    runs = _RUNS.findall(text)
    return (
        (bool(digits) or (not rules.digit and rules.digit_sum is None))
        and (not rules.uppercase or any(c.isupper() for c in text))
        and (not rules.punctuation or "!" in text)
        and (rules.digit_sum is None or sum(digits) == rules.digit_sum)
        and all(any(token in text for token in group) for group in rules.tokens)
        and (not rules.roman or bool(runs))
        and (rules.roman_product is None or (bool(runs) and prod(map(_value, runs)) == rules.roman_product))
    )


def solve(rules: Constraints, seed: str = "") -> str:
    """Extend a synthetic seed with compatible tokens and the remaining arithmetic amounts."""
    if type(rules) is not Constraints or type(seed) is not str or (seed and not _ENTRY.fullmatch(seed)):
        raise ValueError("Invalid seed")
    for choices in product(*(sorted(group, key=len) for group in rules.tokens)):
        text = seed
        # A longer requirement may already contain another token and its digits.
        for token in sorted(choices, key=len, reverse=True):
            if token not in text:
                text = _append(text, token)
        if len(text) > 64:
            continue
        digits = [int(ch) for ch in text if ch.isdigit()]
        if rules.digit_sum is not None:
            remaining = rules.digit_sum - sum(digits)
            if remaining < 0:
                continue
            nines, units = divmod(remaining, 9)
            text += "9" * nines
            if units or not (digits or nines):
                text += str(units)
        elif rules.digit and not digits:
            text += "1"
        runs = _RUNS.findall(text)
        if rules.roman_product is not None:
            current = prod(map(_value, runs))
            if not current or rules.roman_product % current:
                continue
            missing = rules.roman_product // current
            if not runs or missing != 1:
                text = _append(text, _encode(missing))
        elif rules.roman and not runs:
            text += "V"
        if rules.uppercase and not any(c.isupper() for c in text):
            text += "A"
        if rules.punctuation and "!" not in text:
            text += "!"
        text = text.ljust(rules.min_length, "a")
        if satisfies(text, rules):
            return text
    raise ValueError("No compatible extension within the puzzle limits")


def _year(text: str, target: int) -> str:
    """Use the remaining digit budget for one independent leap year."""
    remaining = target - sum(int(c) for c in text if c.isdigit())
    for year in range(2096, 1899, -4):
        if isleap(year) and sum(map(int, str(year))) == remaining:
            return str(year)
    raise ValueError("No leap year fits this digit budget")


def atomic_total(text: str) -> int:
    """Greedily match element symbols, including repeats in uppercase Roman runs."""
    total = 0
    i = 0
    while i < len(text):
        if i + 1 < len(text) and text[i:i+2] in _ELEMENTS:
            total += _ELEMENTS[text[i:i+2]]
            i += 2
        else:
            total += _ELEMENTS.get(text[i], 0)
            i += 1
    return total


def _balance(prefix: str, ending: str, target: int) -> str:
    """Include a two-letter element without introducing more Roman characters."""
    choices = [s for s in _ELEMENTS if len(s) == 2 and not _RUNS.search(s) and s[0] not in _ELEMENTS]
    missing = target - atomic_total(prefix + ending)
    for count in (1, 2):
        for parts in combinations_with_replacement(choices, count):
            if sum(_ELEMENTS[s] for s in parts) != missing:
                continue
            extension = "".join(parts)
            if atomic_total(prefix + extension + ending) == target:
                return extension
    raise ValueError("No compatible element combination")


def moon_phase(when: datetime) -> int:
    """Nearest eighth of the lunation from a short solar/lunar longitude series.

    The epoch is J2000.0. Near a boundary a game using a different
    approximation, time zone or day cutoff can choose a neighboring icon.
    """
    if type(when) is not datetime or when.utcoffset() is None:
        raise ValueError("An absolute time is required")
    days = (when - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400
    mean = 297.850192 + 12.19074912 * days
    d = radians(mean)
    solar = radians(357.529109 + 0.98560028 * days)
    lunar = radians(134.963396 + 13.06499295 * days)
    latitude = radians(93.272095 + 13.22935024 * days)
    angle = (mean + 6.289 * sin(lunar) - 2.101 * sin(solar) + 1.274 * sin(2*d - lunar)
             + 0.658 * sin(2*d) + 0.214 * sin(2*lunar) - 0.114 * sin(2*latitude))
    return int((angle % 360 + 22.5) / 45) % 8


def candidate(rule: int) -> str:
    """Build through the observed rule while reserving pieces for later constraints."""
    if type(rule) is not int or not 0 <= rule <= 9:
        raise ValueError("Unsupported puzzle rule")
    return _candidate(rule)


@lru_cache(maxsize=10)
def _candidate(rule: int) -> str:
    # Only ten fixed synthetic strings, never page data or a time-dependent phase.
    entry = "play"
    for stage in range(rule + 1):
        groups = tuple(group for threshold, group in ((6, _MONTHS), (8, _SPONSORS)) if stage >= threshold)
        if stage == 5:
            groups += ((_year(entry, 25),),)
        rules = Constraints(min_length=5, digit=True, uppercase=stage >= 3, punctuation=stage >= 4,
                            digit_sum=25 if stage >= 5 else None, tokens=groups, roman=stage >= 7,
                            roman_product=35 if stage >= 9 else None)
        entry = solve(rules, entry)
        if stage == 8:
            # Reserve the atomic cost of the closing Roman factor. Do not
            # finish that factor until all planned pieces are in place.
            ending = solve(Constraints(roman_product=35), entry)[len(entry):]
            entry += _balance(entry, ending, 200)
            if not satisfies(entry, rules):
                raise ValueError("Incompatible puzzle plan")
    return entry


@lru_cache(maxsize=1)
def compact() -> str:
    """Pack a complete one-shot opening, independent of the incremental prefixes."""
    year = _year("", 25)
    # Let the year supply all digits. The punctuation separates the first
    # Roman factor from any letters in the month and sponsor. The second
    # factor must be last, even after inserting the two game symbols.
    rules = Constraints(min_length=5, digit=True, uppercase=True, punctuation=True,
                        digit_sum=25, roman_product=35)
    left, right = _encode(5), _encode(7)
    prefix = year + left + "!"
    fillers = {number: symbol for symbol, number in _ELEMENTS.items() if not _RUNS.search(symbol)}
    fillers[0] = ""
    best = None
    for month, sponsor in product(sorted(_MONTHS, key=len), sorted(_SPONSORS, key=len)):
        # Longer words cannot improve the number of required input events.
        if best and len(prefix + month + sponsor + right) >= len(best):
            continue
        # Explore casing only on the short words. A capital can carry
        # element weight without requiring another editor operation.
        word = month + sponsor
        if len(word) > 8:
            continue
        for letters in product(*((ch, ch.upper()) for ch in word)):
            stem = prefix + "".join(letters)
            if _RUNS.search(stem[len(prefix):]):
                continue
            missing = 200 - atomic_total(stem + right)
            extra = fillers.get(missing)
            if extra is None:
                continue
            text = stem + extra + right
            if best and len(text) >= len(best):
                continue
            if (satisfies(text, rules) and atomic_total(text) == 200
                    and any(text[i:i+2] in _ELEMENTS for i in range(len(text)-1))):
                best = text
    if not best:
        raise ValueError("No compact game entry")
    return best


def planned(when: datetime) -> str:
    """An ASCII wire token. The native writer expands only two fixed game symbols."""
    return f"{compact()}~{moon_phase(when)}"


def extended(when: datetime) -> str:
    """Keep the verified Rule 8 prefix. The writer adds the symbols and final factor."""
    return f"{candidate(8)}~{moon_phase(when)}VII"


def complete(token: str) -> bool:
    if type(token) is not str:
        return False
    if token == candidate(9):
        return True
    base, marker, phase = token.partition("~")
    return bool(marker and ((base == compact() and re.fullmatch("[0-7]", phase))
                            or (base == candidate(8) and re.fullmatch("[0-7]VII", phase))))
