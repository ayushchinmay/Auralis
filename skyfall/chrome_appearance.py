"""Explicit changes to four non-security Chrome preferences in one picked window."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess

from . import launch, named_window
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import compiled_helper


OPTIONS = {
    "bar": ("Bookmarks bar", ("Always show", "New tabs only", "Always hide")),
    "home": ("Home button", ("Hide Home", "Show Home")),
    "groups": ("Tab groups in bookmarks bar", ("Hide groups", "Show groups")),
    "recent": ("Ctrl+Tab switches recent tabs", ("Turn off", "Turn on")),
}
COMMANDS = {
    "show bookmarks bar": ("bar", 0),
    "show bookmarks bar on new tabs only": ("bar", 1),
    "hide bookmarks bar": ("bar", 2),
    "show home button": ("home", 1),
    "hide home button": ("home", 0),
    "show tab groups in bookmarks bar": ("groups", 1),
    "hide tab groups in bookmarks bar": ("groups", 0),
    "turn on recent tab switching": ("recent", 1),
    "turn off recent tab switching": ("recent", 0),
    "undo chrome change": ("undo", None),
}


def request(text, image):
    if (type(text) is not str or not text.isascii() or not text.isprintable() or len(text) > 120
            or type(image) is not str or image.lower() != "chrome.exe"):
        return None
    phrase = " ".join(text.lower().split()).removeprefix("please ").removesuffix(".")
    if phrase == "undo chrome change":
        return COMMANDS[phrase]
    phrase = phrase.removesuffix(" in chrome").replace(" the ", " ")
    phrase = phrase.replace("bookmark bar", "bookmarks bar").replace(" on bookmarks bar", " in bookmarks bar")
    return COMMANDS.get(phrase) if phrase != "undo chrome change" else None


@dataclass(frozen=True, repr=False)
class Receipt:
    key: str
    before: int
    after: int
    identity: str


def result(task, receipt, code, output):
    key, target = task
    undo = key == "undo"
    if undo:
        if not receipt:
            return "stale", None
        key, target = receipt.key, receipt.before
    lines = output.splitlines()
    if not undo and code == 0 and lines == [b"present"]:
        return "present", receipt
    if code == 1 and lines == [b"stale"]:
        return "stale", None if undo else receipt
    if code == 1 and lines in ([b"control"], [b"section"], [b"toolbar"], [b"menu"], [b"window"], [b"verify"]):
        return "unavailable", receipt
    if code == 0 and len(lines) == 2 and lines[1] == b"verified":
        match = re.fullmatch(rb"ready ([a-f0-9]{64}) ([012])", lines[0])
        if match and int(match[2]) != target and int(match[2]) < len(OPTIONS[key][1]):
            before, identity = int(match[2]), match[1].decode("ascii")
            if not undo:
                return "changed", Receipt(key, before, target, identity)
            if receipt.identity == identity and before == receipt.after:
                return "undone", None
    # Do not retry or undo an unverified write, including a late interruption.
    return "uncertain", None


def run_option(work, task, boundary, stop):
    work._verify(stop)
    if (os.name != "nt" or not work.writable or not work.handle or not boundary or stop is None
            or task not in COMMANDS.values()):
        raise ProbeError("tabs_window")
    key, target = task
    receipt = work.chrome_receipt
    if key == "undo":
        if not receipt:
            return "stale"
        command = f"undo {receipt.key} {receipt.before} {receipt.after} {receipt.identity}"
    else:
        command = f"set {key} {target}"
    # Reserve both expansion and safe collapse for the three-way dropdown.
    option = receipt.key if key == "undo" else key
    steps = (3 if option == "bar" else 1) + (0 if key == "undo" else 4)
    if steps > work.session.config["safety"]["max_batch"]:
        return "limit"
    run = work.session.run
    with (DispatchGuard(boundary, stop, target_focus=work.handle) as guard,
          launch.executable("chrome", named_window.Desktop()) as image,
          compiled_helper(run, "BrowserNav") as program):
        work._verify(stop)
        if Path(work.check.image_path() or "") != image:
            raise ProbeError("launch_untrusted")
        args = [program, str(work.pid), str(work.handle), "chrome", "chromeoption", guard.signal.key]
        guard.check()
        try:
            proc = subprocess.run(args, input=(command+"\n").encode("ascii"), stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, timeout=14)
        except subprocess.TimeoutExpired:
            status, work.chrome_receipt = "uncertain", None
        else:
            status, work.chrome_receipt = result(task, receipt, proc.returncode, proc.stdout)
        work._verify(None)
        run.emit(dict(event="chrome_appearance", status=status))
        return status
