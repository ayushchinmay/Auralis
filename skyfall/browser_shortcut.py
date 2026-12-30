"""One-window tab and text requests. Only an opted-in topic description goes to local AI."""
from dataclasses import dataclass
import re
import time

from . import page_text, tab_titles


_NAMES = {"chrome": "Chrome", "msedge": "Edge"}
_LABELS = {
    "switch": "Switch to matching tab",
    "undo_tab": "Undo tab switch · restore the previous tab",
    "find": "Find on this page",
    "find_tab": "Switch tabs and find text",
    "topic": "Find section with local AI",
    "topic_tab": "Switch tabs and find section with local AI",
    "next": "Find next match",
    "previous": "Find previous match",
}
# A malformed title or phrase must not become a tool suggestion. Keep tool
# questions like "Which tab is taking all the memory?" available to the router.
_RESERVED = re.compile(
    r'"|^(?:go to|find) .+ under |\b(?:section about|on (?:this|the) page|in (?:the )?.+ tab\b|tab (?:called|titled|containing|named|with)\b|'
    r'undo tab switch|find (?:the )?(?:next|previous) (?:one|match)\b)|'
    r'^(?:please )?(?:tab\b|(?:open|show|find|go to|switch to|bring up) .+ tab(?:$|[.!?]| in | across | then ))',
    re.ASCII | re.I)


def reserved(app, query):
    if type(app) is not str or type(query) is not str:
        return False
    words = " ".join(query.lower().split())
    return (app in _NAMES and words.removeprefix("open ") != "find on this page"
            and bool(_RESERVED.search(words)))


@dataclass(frozen=True, repr=False)
class Action:
    task: str
    command: str
    refinement: page_text.AmbiguousSection | None = None
    metric: str = ""

    @property
    def topic(self):
        return self.task in ("topic", "topic_tab")

    def row(self):
        if self.task == "measure":
            from .here_commands import MEASURE_LABELS
            return self.task, "Task Manager · " + MEASURE_LABELS[self.metric], False
        if self.refinement:
            return self.task, "Narrow previous section search", False
        if self.topic and page_text.topic_text(self.command):
            label = "Switch tabs and find text by topic" if self.task == "topic_tab" else "Find text by topic"
            return self.task, label + " · local AI", False
        return self.task, _LABELS[self.task], self.task == "undo_tab"

    def detail(self, app):
        """Show the recognized request without copying any live browser content."""
        if self.task in ("next", "previous"):
            return _LABELS[self.task]
        text = self.command.removesuffix(" in " + _NAMES[app])
        if self.topic:
            return re.sub(r"^(?:please )?(?:go to|jump to|take me to|find|locate) (?:the )?section about ",
                          "", text, flags=re.I)
        if self.task == "switch":
            return text.removeprefix("Switch to ").removeprefix("the ")
        return (text.removeprefix("Find ").removeprefix("Go to the ")
                .replace("the last occurrence of ", "Last ").replace(" in the ", " in "))

    def notice(self, state):
        """Static result codes only, never forward titles or search terms to the overlay."""
        if self.task in ("undo_tab", "switch"):
            state = "tab_" + state
        if self.task == "next" and state == "missing":
            return "last"
        if self.task == "previous" and state == "missing":
            return "first"
        return {
            "tab_missing": "notab", "tab_ambiguous": "manytabs", "tab_stale": "changed",
            "tab_uncertain": "changed", "tab_unavailable": "unavailable", "ambiguous": "manyheadings",
            "missing": "notext", "first": "first", "limit": "limited", "changed": "changed",
            "stale": "expired", "unavailable": "unavailable",
        }.get(state)


def parse(app, query, *, ai=False):
    """Expand short typed forms only inside the bar. Reparse in the worker."""
    if (type(app) is not str or app not in _NAMES or type(query) is not str or not 1 <= len(query) <= 120
            or not query.isascii() or not query.isprintable()):
        return None
    text = query.strip()
    words = " ".join(text.lower().split())
    if words.startswith("tab "):
        text = "Switch to the " + words[4:] + " tab"
    elif words.startswith("find ") and re.search(r" in (?:the )?section about ", words):
        if not ai or re.search(r"\b(?:page|tab) and (?:chrome|edge)$", words):
            return None
        if not re.search(r"\b(?:page|tab)\b", words):
            text += " on this page"
        if '"' not in text:
            text = page_text.spoken_request(text.lower(), app + ".exe")
            if not text:
                return None
    elif (scoped := re.fullmatch(r"go to (?:the )?([a-z -]{3,64}?) under (?:the )?([a-z -]{3,64})", words)):
        if not re.search(r"\b(?:section|heading|tab|page|in|on)\b", words):
            text = f'Go to the "{scoped[1]}" heading under "{scoped[2]}" on this page'
    elif re.fullmatch(r'(?:find|locate|highlight) (?:the (?:first|second|third|fourth|fifth|last) occurrence of )?'
                      r'"[^"]+"(?:(?: after| under) "[^"]+"| under (?:the )?[a-z -]+ (?:heading|section))?', words):
        text += " on this page"
    elif scoped := re.fullmatch(r'(find "[^"]+") under (?:the )?([a-z -]{3,64})', words):
        if not re.search(r"\b(?:section|heading|tab|page|in|on)\b", scoped[2]):
            text = f'{scoped[1]} under "{scoped[2]}" on this page'
    elif ('"' not in words and words.startswith("find ")
          and (" under " in words or re.search(r"\b(?:on this page|in the .+ tab)\b", words))):
        # spoken_request can repair an ASR error in a browser suffix.
        # Typed commands never get that repair.
        if re.search(r"\b(?:page|tab) and (?:chrome|edge)$", words):
            return None
        if " under " in words and not re.search(r"\b(?:page|tab|in|on)\b", words):
            words += " on this page"
        text = page_text.spoken_request(words, app + ".exe")
        if not text:
            return None
    task = page_text.browser_task(app, text, ai=ai)
    return Action(task, text) if task else None


def reviewed_topic(app, text):
    """Require a matching spoken browser, including for a single-page search."""
    if app not in _NAMES or type(text) is not str:
        return None
    suffix = " in " + _NAMES[app]
    if not text.lower().endswith(suffix.lower()):
        return None
    command = text[:-len(suffix)] + suffix
    task = page_text.browser_task(app, command, ai=True)
    return Action(task, command) if task in ("topic", "topic_tab") else None


def voice_action(app, text):
    """Only a named browser or an existing scoped continuation can use the lease."""
    if type(app) is not str or app not in _NAMES or type(text) is not str:
        return None
    if not (text.endswith(" in " + _NAMES[app]) or page_text.direction(text)):
        return None
    task = page_text.browser_task(app, text)
    return Action(task, text) if task and task != "undo_tab" else None


class Turn:
    """Bind the approval to the history present when the prompt opened."""
    def __init__(self, work, target):
        self.target = target
        self.receipt = work.title_receipt
        # Retain no search phrase in a pending approval.
        self.passage_id = id(work.passage)
        self.expires = getattr(work.passage, "expires", None)

    def eligible(self, work, action, limit):
        if type(limit) is not int or limit < (2 if action.task in ("find_tab", "topic_tab") else 1):
            return False
        target = self.target
        if action.task == "measure":
            from .navigation import cost
            return limit >= cost(((target.app, "tasks"),))
        window = target.app, target.pid, target.handle
        if action.task == "undo_tab":
            r = self.receipt
            return (type(r) is tab_titles.Receipt and work.title_receipt is r and not r.grouped
                    and (r.app, r.pid, r.handle) == window)
        if action.task in ("next", "previous"):
            p = work.passage
            return (type(p) is page_text.Passage and type(p.task) is page_text.PageSearch
                    and id(p) == self.passage_id and self.expires == p.expires and time.monotonic() < p.expires
                    and (p.task.app, p.pid, p.handle) == window)
        return True

    def resolve(self, work, query, *, ai=False):
        from .here_commands import measurement
        app = self.target.app
        if metric := measurement(app, query, typed=True):
            text = query.strip().removesuffix("?")
            if not measurement(app, text):
                text += " here"
            return Action("measure", text, metric=metric)
        if type(query) is not str or not query.lower().startswith("under "):
            return parse(app, query, ai=ai)
        saved = work.passage
        if (type(saved) is not page_text.AmbiguousSection or id(saved) != self.passage_id
                or saved.expires != self.expires or time.monotonic() >= saved.expires
                or (saved.task.app, saved.pid, saved.handle) != (app, self.target.pid, self.target.handle)
                or not re.fullmatch(r"under [a-z][a-z -]{1,62}[a-z]", query, re.I | re.ASCII)):
            return None
        prefix = ("Find the section about " + saved.task.phrase if saved.task.ordinal == "topic"
                  else f'Go to the "{saved.task.phrase}" heading')
        command = f'{prefix} under "{query[6:]}" on this page'
        task = page_text.browser_task(app, command, ai=ai)
        if task in ("topic", "find"):
            return Action(task, command, saved)

    def choice(self, work, query, limit, *, ai=False):
        app = self.target.app
        action = self.resolve(work, query, ai=ai)
        if action:
            return action.row() if self.eligible(work, action, limit) else ()
        if type(query) is str and query.lower().startswith("under "):
            return ()
        return () if type(query) is str and reserved(app, query) else None
