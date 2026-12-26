"""Derive one exact alternate label from a small, explicit English grammar."""

import re

_SPELLINGS = {
    "colour": "color", "colours": "colors", "grey": "gray", "centre": "center",
    "centred": "centered", "favourite": "favorite", "favourites": "favorites",
    "customise": "customize", "normalise": "normalize", "normalisation": "normalization",
    "organise": "organize", "optimise": "optimize", "optimisation": "optimization",
    "synchronise": "synchronize", "behaviour": "behavior", "catalogue": "catalog",
    "analyse": "analyze", "minimise": "minimize", "maximise": "maximize",
}
_REVERSE = {v: k for k, v in _SPELLINGS.items()}
_PALETTE = re.compile(
    r"(?:an? |the )?((?:(?:very |extra )?(?:light|dark|pale|deep|bright|soft) )?"
    r"(?:blue|green|yellow|orange|red|purple|brown|black|white|gray|grey|pink|violet|teal|"
    r"cyan|magenta|indigo|navy|turquoise|lime|gold|silver|beige|maroon|olive|coral)) "
    r"(?:swatch|square|sample|color|colour)")
_PROPERTY = re.compile(
    r"(width|height|size|length|speed|volume|level|brightness|contrast|opacity|saturation|"
    r"alignment|balance|layout|resolution|orientation|quality|duration|position|zoom|pitch|"
    r"tempo|gain|pan|rate|spacing|scale|thickness|weight|format|style|color|colour) "
    r"(?:of|for) (?:(?:the|this|my) )?([a-z]+(?: [a-z]+){0,2})")
_SPEED = re.compile(r"how fast (?:the )?([a-z]+(?: [a-z]+)?) (?:goes|runs|plays|moves|scrolls)")
_PREVIEW = re.compile(r"(?:a )?preview before (printing|exporting|saving|rendering|scanning|recording)")
_VERB = {"printing": "print", "exporting": "export", "saving": "save", "rendering": "render",
         "scanning": "scan", "recording": "record"}
_STOP = frozenset("and or if of for how an a the with from in into this that it my you on off "
                  "only without instead unless not do is to as by no dont any".split())


def structured(phrase):
    """Keep all qualifiers. A recognized phrase cannot fall back to a looser command."""
    color = _PALETTE.fullmatch(phrase)
    if color:
        return color[1].replace("grey", "gray")
    preview = _PREVIEW.fullmatch(phrase)
    if preview:
        return _VERB[preview[1]] + " preview"
    prop = _PROPERTY.fullmatch(phrase)
    speed = _SPEED.fullmatch(phrase)
    if prop or speed:
        subject, field = (prop[2], prop[1]) if prop else (speed[1], "speed")
        tokens = subject.split()
        if len(subject) < 3 or field in tokens or set(tokens) & _STOP:
            return None
        return " ".join(_SPELLINGS.get(t, t) for t in (*tokens, field))
    return None


def alternate(phrase):
    """Input is already normalized and screened. Never use the result for fuzzy lookup."""
    title = structured(phrase)
    if title:
        return title
    tokens = phrase.split()
    if set(tokens) & _STOP:
        return None
    # Avoid mixing spelling conventions in a single guess.
    british, american = bool(set(tokens) & _SPELLINGS.keys()), bool(set(tokens) & _REVERSE.keys())
    if british != american:
        table = _SPELLINGS if british else _REVERSE
        return " ".join(table.get(t, t) for t in tokens)
    return None
