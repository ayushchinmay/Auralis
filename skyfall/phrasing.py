"""Derive one exact alternate label from a small, explicit English grammar."""

import re


_INTRO = re.compile(
    r"^(?:where (?:i can|can i|to)|how (?:can|do) i|which (?:button|control) lets me|"
    r"(?:command|control|option|tool|button) (?:for|to)) ")
_DOCUMENT = r"(?:this|the|my) (?:document|page|view)"
_COMMANDS = (
    ("zoom in", rf"(?:magnify|enlarge) {_DOCUMENT}|make {_DOCUMENT} (?:bigger|larger)"),
    ("zoom out", rf"shrink {_DOCUMENT}|make {_DOCUMENT} smaller"),
    ("undo", r"(?:reverse|undo|revert) (?:the|my) (?:last|previous) (?:change|action|edit)"),
    ("redo", r"(?:repeat|restore|reapply) the (?:change|action|edit) i (?:undid|backed out of)"),
    ("print", rf"(?:sending (?:this|{_DOCUMENT}) to (?:the|my) printer|make a hard copy of {_DOCUMENT})"),
    ("save", r"(?:store|save|preserve) (?:my|the|these) (?:edits|changes)(?: to disk)?"),
    ("settings", r"(?:app|application|program) preferences|configure (?:this|the) (?:app|application|program)"),
    ("help", r"get (?:help|assistance)|consult the (?:manual|documentation)"),
    ("search", r"(?:look for|locate|find) a (?:word|phrase)(?: in (?:this|the) document)?"),
    ("reverse audio", r"(?:play (?:the |this )?audio backwards|reverse (?:the|this) audio)"),
    ("freeze track", r"freeze (?:this|the|my) track"),
    ("export preview", r"(?:listen to|hear|audition|preview) (?:the|my|this) mix before (?:i export|exporting)"),
    ("render preview", r"(?:listen to|hear|audition|preview) (?:the|my|this) mix before (?:i render|rendering)"),
)
_PREFERENCES = re.compile(r"(?:where do i )?(?:(?:change|adjust|configure) (?:the |my )?)?"
                          r"(audio|video|midi|playback|recording) preferences")


def command(phrase):
    """One conventional label for a complete request. No substring or token scoring."""
    if len(phrase) <= 80 and re.fullmatch(r"[a-z]+(?: [a-z]+){1,12}", phrase):
        body = _INTRO.sub("", phrase)
        preferences = _PREFERENCES.fullmatch(body)
        if preferences:
            return preferences[1] + " settings"
        for label, pattern in _COMMANDS:
            if re.fullmatch(pattern, body):
                return label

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
    snap = re.fullmatch(r"snap to the (grid|beat)", phrase)
    if snap:
        return "snap to " + snap[1]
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
