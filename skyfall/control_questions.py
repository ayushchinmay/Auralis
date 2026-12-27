"""Read-only state questions. Only the control's exact name goes to the finder."""
from dataclasses import dataclass
import re

from .advice import SENSITIVE

STATES = {"checkbox": ("Checked", "Unchecked", "Mixed"), "tab": ("Selected", "Not selected"),
          "radio": ("Selected", "Not selected")}
DISPLAY = {"grid", "gridlines", "show gridlines", "show ruler", "show rulers", "show guides",
           "dark mode", "snap to grid", "show line numbers", "word wrap", "show toolbar"}
BLOCK = re.compile(r"\b(?:and|then|or|if|unless|ignore|never|do not|not|click|type|press|submit|"
                   r"delete|reset|send|buy|pay|run|install|execute|activate|change|turn|toggle)\b", re.I)


@dataclass(frozen=True, repr=False)
class Question:
    role: str
    name: str
    goal: str


def starts(text):
    return bool(re.match(r"^(?:is |how (?:do|can) i (?:un)?check )", text.strip(), re.I))


def parse(text):
    if type(text) is not str or not text.isprintable() or len(text) > 180 or SENSITIVE.search(text):
        return None
    text = " ".join(text.split()).removesuffix("?").strip()
    how = re.fullmatch(r"how (?:do|can) i (check|uncheck) (?:the )?(.+?) (?:checkbox|check box)", text, re.I)
    if how:
        goal, name = how.groups()
        if name.casefold() not in DISPLAY:
            return None
        return Question("checkbox", name, goal.lower())
    match = re.fullmatch(r"is (?:the )?(.+?) (checked|unchecked|on|off|selected|not selected|active)", text, re.I)
    if not match:
        return None
    name, goal = match.groups()
    goal = {"on": "checked", "off": "unchecked", "active": "selected",
            "not selected": "unselected"}.get(goal.lower(), goal.lower())
    role = "checkbox"
    suffix = re.search(r" (tab|radio button|checkbox|check box)$", name, re.I)
    if suffix:
        name = name[:suffix.start()]
        role = {"tab": "tab", "radio button": "radio"}.get(suffix[1].lower(), "checkbox")
    if (not re.fullmatch(r"[\w][\w '+.-]{0,47}", name) or BLOCK.search(name)
            or re.search(r"\d{4}", name) or (role == "checkbox") != (goal in ("checked", "unchecked"))):
        return None
    return Question(role, name, goal)


def answer(goal, state):
    if state == "Mixed":
        return "Partly checked."
    if goal in ("check", "uncheck"):
        if (goal == "check") == (state == "Checked"):
            return "Already " + state.lower() + "."
        return "Check this box." if goal == "check" else "Clear this box."
    yes = state == {"checked": "Checked", "unchecked": "Unchecked", "selected": "Selected",
                    "unselected": "Not selected"}[goal]
    return ("Yes, it's " if yes else "No, it's ") + state.lower() + "."


def summary(result):
    if "answer" in result:
        return result["answer"], "At preview · " + result["indicator"] + ". No change made."
    note = {"ambiguous": "More than one matching control.", "missing": "No exact match in this app.",
            "hidden": "The control is covered or offscreen.", "stale": "The app changed. Ask again."}
    return "I couldn't verify that", note.get(result["result"], "The app didn't report a usable state.")
