"""Select one bounded preview from user words. No window or application data here."""

from dataclasses import dataclass
import re

from . import control_questions, filtering, grounding, views
from .advice import SENSITIVE
from .directions import check_meaning, interpret, tab_sequence
from .finder import eligible_label, menu_request, parse_target, shortcut, within_request
from .ollama import ProbeError
from .session import guidance
from .tabs import direction, intent, position_only


@dataclass(frozen=True, repr=False)
class Request:
    kind: str
    text: str
    inferred: bool = False
    query: str = ""
    position: int | None = None
    expression: tuple | None = None
    steps: tuple = ()


_FILTER = re.compile(
    r'filter(?: (?:the )?(?:list|items|results))?(?: (?:by|for|to))? "([^"]{1,48})"'
    r'(?:,? (?:and then|then|and) |, )((?:pick|choose|select) .+)', re.I)
_COMPOUND = re.compile(r'[,;:&|"]|\b(?:then|also|and|or|afterwards|before that|unless|if|instead)\b', re.I)
_UNSAFE = re.compile(
    r"\b(?:ignore|instructions?|execute|script|shell|run|admin|sudo|registry|powershell|command prompt|"
    r"password|debug|send|buy|purchase|pay|order|delete|erase|trash|wipe|install|download|upload|share|"
    r"post|submit|publish|launch|rename|replace|export|import|sync|log out|sign out|"
    r"don't|don’t|do not|never|not|cancel|avoid|skip|except|without)\b", re.I)
_LOCATE = re.compile(r"^(?:where (?:is|are|can|do|would)|locate|find|which (?:button|control)|"
                     r"how (?:can|do|would) I|show me)\b", re.I)
_TAB = re.compile(r"\btabs?\b", re.I)
_CHANGE = re.compile(r"\b(?:move|go|switch|jump|take|select|activate|bring|navigate|change|return|"
                     r"advance|back|forward|visit|head|shift|want|need)\b", re.I)
_POSITION = re.compile(r"\b(?:first|last|next|previous|prior|before|after|start|beginning|end|"
                       r"left|right|leftmost|rightmost|ahead|forward|back|backward|backwards|"
                       r"following|preceding|final|initial|advance)\b", re.I)
_EDIT = re.compile(r"\b(?:open|close|create|new|pin|save|type|paste|write|cut|copy|print|press|"
                   r"click|drag|reorder|rearrange|refresh|duplicate|mute|sort|clear|reload)\b", re.I)
# "bottom", "bar", "information", "fit" etc. alone are poor evidence for an app setting.
_DISPLAY = re.compile(r"\b(?:cells?|gridlines?|spreadsheet|workbook|grid|lattice|graph paper|rulers?|"
                      r"measuring scale|guides?|alignment|editor|program text|code|line numbers?|"
                      r"lines?|gutter|wrap\w*|status bar|status strip|toolbar|tool icons?|ribbon|"
                      r"sidebar|side panel|pane|mini(?:ature)? map|minimap|document outline|"
                      r"syntax|keywords?|whitespace|spaces?|nonprinting|columns?|rows?|"
                      r"headings?|headers?|page breaks?|pagination|scroll\w*)\b", re.I)
_SETTING_VERB = re.compile(r"\b(?:show|hide|make|enable|disable|turn|switch|put|bring|remove|"
                           r"stop|start|add|display|restore|let|lose|get rid of|take away|"
                           r"want|need|off|on|visible|invisible|fit|wrap|color|number)\b", re.I)


_STEP = re.compile(
    r"(?:go|move|shift|navigate|jump) (?:(back|backward|backwards|ahead|forward) (?:by )?(?:one|a single) tab"
    r"|(?:one|a single) tab towards? (?:the )?(start|beginning|end|left|right))")
_DISPLAY_NAMES = {
    "drawing lattice": "grid", "a drawing lattice": "grid", "panel on the side": "sidebar",
    "panel at the side": "sidebar", "numbers in the gutter": "line numbers",
    "line numbers in the gutter": "line numbers", "strip of tool icons": "toolbar",
    "status strip": "status bar", "miniature map in the editor": "minimap",
    "pagination marks": "page breaks", "page break indicators": "page breaks",
    "alignment aids": "guides", "alignment guides": "guides", "measuring scale": "ruler",
    "document outline": "navigation pane", "document outline panel": "navigation pane",
    "panel containing the document outline": "navigation pane",
    "invisible spaces": "whitespace", "marks for invisible spaces": "whitespace",
    "whitespace marks": "whitespace", "whitespace markers": "whitespace",
    "column letters": "column headings", "letters above the columns": "column headings",
    "row numbers": "row headings", "numbers beside the rows": "row headings",
    "spreadsheet gridlines": "gridlines", "cell boundaries": "gridlines",
    "spreadsheet cell boundaries": "gridlines", "miniature map of the document": "minimap",
    "editor minimap": "minimap", "keyword coloring": "syntax highlighting",
}
# Only this complete, fixed editor command can use the otherwise sensitive
# word "code". No substring replacement or untrusted text reaches inference.
_CODE_MAP = re.compile(
    r"(?:(?:please|could you|can you) )?(show|hide|enable|disable|turn on|turn off|switch on|switch off) "
    r"(?:the )?(?:little |small )?(vs )?code minimap(?: on the (?:right|left))?[.!?]?", re.I | re.ASCII)


_DESTINATION = re.compile(
    r"(?:(?:go|jump|switch|navigate|take me|bring me) to|i want|i need|select) (?:the )?"
    r"(?:tab (?:(?:directly|immediately|just) )?(before|after) (?:the )?(?:active|current|selected) (?:one|tab)"
    r"|tab one (?:place|position) to (?:my|the) (left|right)"
    r"|tab (?:at|on) (?:the )?far (left|right) (?:edge|end)"
    r"|(leftmost|rightmost) of (?:my|the) tabs"
    r"|(?:very )?(next|previous|preceding|following|first|last) tab in (?:the|this) (?:strip|window|row))")


def _plain_request(text, windows):
    if dest := _DESTINATION.fullmatch(text):
        if dest[1] or dest[2]:
            operation = "previous" if (dest[1] or dest[2]) in ("before", "left") else "next"
        elif dest[3] or dest[4]:
            operation = "first" if (dest[3] or dest[4]).startswith("left") else "last"
        else:
            operation = {"preceding": "previous", "following": "next"}.get(dest[5], dest[5])
        return Request("tabs", operation + " tab")
    if step := _STEP.fullmatch(text):
        forward = (step[1] or step[2]) in ("ahead", "forward", "end", "right")
        return Request("tabs", "next tab" if forward else "previous tab")
    if not windows:
        return
    if re.fullmatch(r"(?:bring back|show|restore) (?:the )?numbers (?:down|along) (?:the )?side of (?:the )?rows", text):
        return Request("views", "show row headings")
    if re.fullmatch(r"(?:i want|i need|make) (?:each|every) line numbered in (?:the )?gutter", text):
        return Request("views", "show line numbers")
    if re.fullmatch(r"(?:stop|start) wrapping (?:my |the )?(?:long )?lines in (?:the )?editor", text):
        return Request("views", ("hide" if text.startswith("stop") else "show") + " word wrap")
    if re.fullmatch(r"let (?:the editor wrap long (?:lines|sentences)|long lines wrap at the window edge)"
                    r"|make long lines fit (?:(?:across|inside|in) the (?:editor )?window|in (?:the|this|my) editor)", text):
        return Request("views", "show word wrap")
    if re.fullmatch(r"(?:start|stop) coloring (?:the )?keywords(?: in the editor)?"
                    r"|make (?:the )?keywords appear in color(?: again)?", text):
        return Request("views", ("hide" if text.startswith("stop") else "show") + " syntax highlighting")
    if re.fullmatch(r"get rid of (?:the )?(?:miniature map of the document|editor minimap)", text):
        return Request("views", "hide minimap")
    if verb := re.fullmatch(r"(show|display|hide|enable|disable|restore|turn on|turn off|bring back|"
                             r"i no longer want|take away|i (?:want|need)(?: to see)?) (?:the |my )?([a-z ]+)", text):
        name, enabled = verb[2], verb[1] not in ("hide", "disable", "turn off", "i no longer want", "take away")
    elif visible := re.fullmatch(r"make (?:the )?([a-z ]+?) (visible|invisible)(?: again)?"
                                  r"(?: in (?:my|the) spreadsheet)?", text):
        name, enabled = visible[1], visible[2] == "visible"
    elif re.fullmatch(r"remove (?:the )?(?:marks for invisible spaces|whitespace (?:marks|markers))", text):
        return Request("views", "hide whitespace")
    elif suffix := re.fullmatch(r"(?:turn|switch|put) (?:the )?([a-z ]+?) (on|off|back|back on)", text):
        name, enabled = suffix[1], suffix[2] != "off"
    else:
        return
    canonical = views.concept(name)
    concept = canonical if canonical in views.PREFERENCES else _DISPLAY_NAMES.get(name)
    if re.fullmatch(r"numbers (?:alongside|next to|beside) (?:every|each) line", name):
        concept = "line numbers"
    if concept:
        return Request("views", ("show " if enabled else "hide ") + concept)


def _filter(match, infer):
    query, phrase = match.groups()
    try:
        filtering.validate(query, phrase)
    except ProbeError:
        return None
    if _UNSAFE.search(phrase) or _COMPOUND.search(phrase) or _EDIT.search(phrase):
        return None
    phrase = re.sub(r"\b(?:match|entry|hit)\b", "result", phrase, flags=re.I)
    phrase = re.sub(r"\b(?:initial|leading)\b", "first", phrase, flags=re.I)
    phrase = re.sub(r"\bfollowing\b", "after", phrase, flags=re.I)
    number = filtering.ordinal(phrase)
    expression = None if number else filtering.relative(phrase)
    inferred = not number and not expression
    if inferred and infer and re.fullmatch(r"[a-z -]{5,96}", phrase, re.I):
        number = infer(lambda router: filtering.ordinal(phrase, router))
    if number or expression:
        return Request("filter", phrase, inferred, query, number, expression)


def display_candidate(text):
    """Screen a single indirect display request before starting local inference."""
    return bool(re.fullmatch(r"[a-z' -]{4,120}", text, re.I)
                and _DISPLAY.search(text) and _SETTING_VERB.search(text)
                and not any(rule.search(text) for rule in
                            (SENSITIVE, _COMPOUND, _UNSAFE, _EDIT, _TAB, views.BLOCKED))
                and not re.match(r"^(?:is|does|why|when|which|what|how|where)\b", text, re.I)
                and any(re.search(r"\b(?:" + terms + r")\b", text, re.I) for terms in views.EVIDENCE.values()))


def resolve(text, *, windows, limit, infer=None, image_name=None):
    """Reject the entire request if it does not map to one supported intent."""
    if type(text) is not str or not 1 <= len(text) <= 240 or not text.isprintable():
        return None
    if windows and (mapped := _CODE_MAP.fullmatch(text.strip())):
        if mapped[2]:
            # A named app is an additional restriction on the existing grant.
            # A match never replaces UIA verification or permission to apply.
            binary = image_name() if callable(image_name) else None
            if type(binary) is not str or binary.casefold() not in ("code.exe", "code - insiders.exe"):
                return None
        return Request("views", ("show" if mapped[1].lower() in views.ON else "hide") + " minimap")
    if SENSITIVE.search(text):
        return None
    text = re.sub(r"^(?:(?:please|could you|can you) )+", "", text.strip(), flags=re.I).rstrip(".!? ")
    if not text:
        return None
    if control_questions.starts(text):
        return Request("find", text) if control_questions.parse(text) else None
    if match := _FILTER.fullmatch(text):
        return _filter(match, infer) if windows and limit >= 2 else None
    tool, target = guidance(text)
    branch = menu_request(target)
    if branch is not None:
        return Request("find", text) if branch and not _COMPOUND.search(text) else None
    if within_request(target):
        return Request("find", text) if not _COMPOUND.search(text) else None
    if re.search(r'\bfilter\b|"', text, re.I):
        return None
    if text.casefold() in ("undo", "replay"):
        return Request("history", text.casefold())
    if tool or _LOCATE.search(text) or re.fullmatch(r"(?:the )?search (?:field|box|bar)", text, re.I):
        if _COMPOUND.search(text) or re.search(r"\b(?:ignore|instructions?|do not|don't|never)\b", text, re.I):
            return None
        if grounding.parse(target):
            return Request("find", text)
        if tool and intent(target) not in (None, "undo", "status"):
            return Request("tabs", text)
        try:
            parse_target(target)
        except ProbeError:
            return None
        return Request("find", text)
    if _UNSAFE.search(text):
        return None
    if pattern := interpret(text, limit):
        checked = infer is not None and len(pattern.cycle) > 1 and pattern.repeats > 1
        if checked and infer(lambda router: check_meaning(router, text, pattern)) is not True:
            return None
        return Request("tabs", tab_sequence(pattern), inferred=checked)
    if shortcut(text):
        return Request("find", text)
    if intent(text) is not None:
        return Request("tabs", text)
    parts = re.split(r"\s+then\s+", text, flags=re.I)
    if 2 <= len(parts) <= min(limit, 16) and all(intent(p) not in (None, "undo", "status") for p in parts):
        return Request("tabs", text)
    if windows and views.parse(text, limit)[0]:
        return Request("views", text)
    if _COMPOUND.search(text) or _EDIT.search(text):
        return None
    if direct := _plain_request(text.lower(), windows):
        return direct
    if re.fullmatch(r"[\w .'+-]{1,64} (?:button|link|menu|checkbox|radio)", text, re.I):
        return Request("find", text)
    if not infer or not re.fullmatch(r"[a-z' -]{4,120}", text, re.I):
        return None
    if _TAB.search(text):
        if not _CHANGE.search(text) or not _POSITION.search(text) or not position_only(text):
            return None
        choice = infer(lambda router: direction(router, text))
        if choice in ("next", "previous", "first", "last"):
            return Request("tabs", choice + " tab", inferred=True)
        return None
    if windows and display_candidate(text):
        def suggest(phrase):
            return infer(lambda router: views.infer(phrase, router))
        changes, used = views.parse(text, limit, suggest)
        if used and len(changes) == 1:
            name, enabled = changes[0]
            return Request("views", ("show " if enabled else "hide ") + name, inferred=True)
    return None


def plan(text, *, windows, limit, infer=None, image_name=None):
    """Compile all clauses before opening a helper. A final annotation has no write path."""
    from .tours import parse
    if steps := parse(text, limit):
        return Request("find", text, steps=steps)
    direct = resolve(text, windows=windows, limit=limit, infer=infer, image_name=image_name)
    if direct is not None:
        return direct
    if (type(text) is not str or not text.isprintable() or not 1 <= len(text) <= 240
            or SENSITIVE.search(text) or _UNSAFE.search(text) or re.search(r'\bfilter\b|[";:&|]', text, re.I)):
        return None
    parts = re.split(r",?\s+(?:and\s+)?then\s+", text.strip(), flags=re.I)
    if not 2 <= len(parts) <= min(limit, 16):
        return None
    hint = None
    if guidance(parts[-1])[0]:
        hint = resolve(parts.pop(), windows=windows, limit=1)
        if hint is None or hint.kind != "find":
            return None
        _, label = parse_target(guidance(hint.text)[1])
        if not eligible_label(label):
            return None
    if any(not p.strip() or guidance(p)[0] or (_EDIT.search(p) and not interpret(p, limit)) for p in parts):
        return None
    groups = []
    count = int(hint is not None)
    for phrase in parts:
        item = resolve(phrase, windows=windows, limit=limit, infer=infer)
        if item is None or item.kind not in ("tabs", "views"):
            return None
        if item.kind == "tabs":
            moves = item.text.split(" then ")
            if any(intent(move) in (None, "undo", "status") for move in moves):
                return None
            count += len(moves)
        else:
            count += len(views.parse(item.text, limit)[0])
        if count > limit:
            return None
        if groups and groups[-1].kind == item.kind:
            earlier = groups.pop()
            item = Request(item.kind, earlier.text + " then " + item.text, earlier.inferred or item.inferred)
        if (any(previous.kind == item.kind for previous in groups)
                or (item.kind == "views" and not views.parse(item.text, limit)[0])):
            return None
        groups.append(item)
    if hint:
        groups.append(hint)
    if len(groups) == 1:
        return groups[0]
    return Request("workflow", "", any(step.inferred for step in groups), steps=tuple(groups))
