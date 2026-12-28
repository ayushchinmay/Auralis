"""Bounded local reasoning over synthetic puzzle text. No page content is needed."""
from dataclasses import dataclass
from itertools import product
from math import prod
import re


_ENTRY = re.compile(r"[A-Za-z0-9!]{1,64}")
_RUNS = re.compile(r"[IVXLCDM]+")
_GLYPHS = dict(I=1, V=5, X=10, L=50, C=100, D=500, M=1000)
_NUMERALS = ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
             (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
             (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))
_MONTHS = tuple("january february march april may june july august september october november december".split())
_SPONSORS = ("pepsi", "shell", "starbucks")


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


def candidate(rule: int) -> str:
    """Build through the observed opening rule. Stop before any external challenge."""
    if type(rule) is not int or not 0 <= rule <= 9:
        raise ValueError("Unsupported puzzle rule")
    entry = "play"
    for stage in range(rule + 1):
        groups = tuple(group for threshold, group in ((6, _MONTHS), (8, _SPONSORS)) if stage >= threshold)
        rules = Constraints(min_length=5, digit=True, uppercase=stage >= 3, punctuation=stage >= 4,
                            digit_sum=25 if stage >= 5 else None, tokens=groups, roman=stage >= 7,
                            roman_product=35 if stage >= 9 else None)
        entry = solve(rules, entry)
    return entry
