"""Pass a verified number to an explicitly named, pre-bound blank document."""
from dataclasses import dataclass
from decimal import Decimal
import re

from .operations import expected


@dataclass(frozen=True)
class Document:
    hwnd: int
    pid: int
    tab: str
    editor: str


def safe(view):
    return (view.get("status") == "ok" and view.get("revision") and view.get("hwnd")
            and view.get("pid") and not any(view.get(k) for k in
                                            ("browser", "protectedContent", "fileDialog")))


def document(view, value=""):
    if not safe(view):
        return None
    tabs = [e for e in view["elements"] if e["role"] == "tabitem" and e.get("state") == "selected"]
    fields = [e for e in view["elements"] if e["role"] == "document"]
    if len(tabs) != 1 or len(fields) != 1:
        return None
    tab, field = tabs[0], fields[0]
    if (not tab.get("runtime") or not field.get("runtime") or field.get("value") != value
            or (not value and re.fullmatch(r"Untitled[.,] Unmodified\.?", tab["label"]) is None)):
        return None
    return Document(view["hwnd"], view["pid"], tab["runtime"], field["runtime"])


def prepare(host, name):
    if name.casefold() != "notepad":
        return None
    return document(host.request("inspect", value=name))


def read_number(view, expression):
    if not safe(view):
        return None
    numbers = []
    for e in view["elements"]:
        if e["role"] != "text":
            continue
        match = re.fullmatch(r"Display is (-?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?)",
                             e["label"].replace("−", "-"))
        if match:
            numbers.append(match[1].replace(",", ""))
    if len(numbers) == 1 and Decimal(numbers[0]) == expected(expression):
        return numbers[0]
    return None


def finish(agent, source, expression, destination, job, progress):
    host = agent.desktop
    job.check()
    current = host.snapshot()
    number = read_number(current, expression)
    if number is None or any(current[k] != source[k] for k in ("hwnd", "pid")):
        return False, "I couldn't verify the result in the original window. Nothing typed."
    progress("Checking the destination document…")
    job.check()
    switched = host.request("switch", value="Notepad", hwnd=str(destination.hwnd))
    if switched.get("status") != "ok" or switched.get("hwnd") != destination.hwnd:
        return False, "Notepad is no longer available. Nothing typed."
    view = host.snapshot()
    if document(view) != destination:
        return False, "The destination changed. Nothing typed."
    field = next(e for e in view["elements"] if e["role"] == "document")
    agent.point(field, job)
    job.check()
    view = host.snapshot()
    if document(view) != destination:
        return False, "The destination changed. Nothing typed."
    field = next(e for e in view["elements"] if e["role"] == "document")
    job.check()
    result = host.act(view, "type", field["id"], number)
    job.check()
    if (result.get("status") != "ok" or not result.get("verified")
            or document(host.snapshot(), number) != destination):
        return False, "I couldn't verify the insertion in Notepad. I won't type it again."
    return True, f"Verified {number} in Notepad."
