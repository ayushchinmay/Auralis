"""Explicit changes to four non-security Chrome preferences in one picked window."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess

from . import launch, named_window
from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import compiled_helper, helper_process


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


UNDO = (("undo", None),)


def plan(text, image):
    """Preserve the requested order. Reject the entire request if any step is unknown."""
    if task := request(text, image):
        return (task,)
    if (type(image) is not str or image.lower() != "chrome.exe" or type(text) is not str
            or not text.isascii() or not text.isprintable() or len(text) > 200):
        return None
    phrase = " ".join(text.lower().split()).removeprefix("please ").removesuffix(".").removesuffix(" in chrome")
    parts = re.split(r",? (?:and then|and|then) ", phrase)
    if not 2 <= len(parts) <= len(OPTIONS):
        return None
    targets = {}
    shared = re.fullmatch(r"(show|hide) .+ and .+", phrase) if len(parts) == 2 else None
    for index, part in enumerate(parts):
        if part.endswith((" in chrome", ".")) or part.startswith("please "):
            return None
        task = request(part, image)
        if task is None and index == 1 and shared:
            task = request(shared[1] + " " + part, image)
        if not task or task[0] not in OPTIONS or task[0] in targets:
            return None
        targets[task[0]] = task[1]
    return tuple(targets.items())


def paired_phrases():
    for first, (a, _) in COMMANDS.items():
        for second, (b, _) in COMMANDS.items():
            if a in OPTIONS and b in OPTIONS and a != b:
                yield first + " and " + second
                verb = first.split()[0]
                if verb in ("show", "hide") and second.startswith(verb + " "):
                    yield first + " and " + second[len(verb)+1:]


@dataclass(frozen=True, repr=False)
class Receipt:
    key: str
    before: int
    after: int
    identity: str

    def valid(self):
        return (type(self.key) is str and self.key in OPTIONS and self.before != self.after
                and all(type(v) is int and 0 <= v < len(OPTIONS[self.key][1]) for v in (self.before, self.after))
                and type(self.identity) is str and bool(re.fullmatch("[a-f0-9]{64}", self.identity)))


def targets_for(tasks, receipt):
    if tasks == UNDO:
        if (type(receipt) is not tuple or not receipt or len(receipt) > len(OPTIONS)
                or not all(type(row) is Receipt and row.valid() for row in receipt)):
            return None
        tasks = tuple((row.key, row.before) for row in receipt)
    if (not tasks or len(tasks) > len(OPTIONS) or len({key for key, _ in tasks}) != len(tasks)
            or any(key not in OPTIONS or type(value) is not int or not 0 <= value < len(OPTIONS[key][1])
                   for key, value in tasks)):
        return None
    return tasks


def describe(targets):
    return " • ".join(f"{OPTIONS[key][0]} → {OPTIONS[key][1][value]}" for key, value in targets)


def _send(child, line):
    child.stdin.write((line + "\n").encode("ascii"))
    child.stdin.flush()


class Refused(Exception):
    pass


def _snapshots(reply, targets, undo):
    fields = reply.split(" ")
    if fields[0] != "ready" or len(fields) != len(targets)+1:
        raise Refused()
    changes = []
    for i, (key, target) in enumerate(targets):
        match = re.fullmatch(key + r":([0-9a-f]{64}):([012])", fields[i+1])
        if not match or int(match[2]) >= len(OPTIONS[key][1]):
            raise Refused()
        identity, before = match[1], int(match[2])
        if undo and (undo[i].identity != identity or undo[i].after != before):
            raise Refused()
        if before != target:
            changes.append((i, Receipt(key, before, target, identity)))
    return changes


def run_plan(work, tasks, boundary, stop, progress=None, *, reference=None):
    work._verify(stop)
    if (os.name != "nt" or work.writable is not True or not work.handle or not boundary or stop is None
            or (work.check.image_name() or "").lower() != "chrome.exe"):
        raise ProbeError("tabs_window")
    undo = tasks == UNDO
    prior = work.chrome_receipt
    targets = targets_for(tasks, prior)
    if not targets:
        return "stale"
    if reference is not None and (undo or len(targets) != 1 or reference.key != targets[0][0]
                                  or not reference.current(work, "chrome.exe")):
        return "stale"
    # Reserve one navigation and the worst case for every control. The
    # dropdown can need an explicit collapse after the selection.
    steps = (0 if undo or reference is not None else 4) + sum(3 if key == "bar" else 1 for key, _ in targets)
    budget = work.session.config["safety"]["max_batch"]
    if steps > budget:
        return "limit"
    if reference is not None:
        command = f"follow {reference.key} {targets[0][1]} {reference.value} {reference.identity}"
    elif undo:
        command = "undo " + " ".join(f"{r.key} {r.before} {r.after} {r.identity}" for r in prior)
    else:
        command = "set " + " ".join(f"{key} {value}" for key, value in targets)
    lease, pid, handle = work.check, work.pid, work.handle
    run = work.session.run
    with (DispatchGuard(boundary, stop, target_focus=handle) as guard,
          launch.executable("chrome", named_window.Desktop()) as image,
          compiled_helper(run, "BrowserNav") as program):
        def verify():
            guard.check()
            work._verify(stop)
            if (work.check is not lease or work.pid != pid or work.handle != handle or work.writable is not True
                    or work.chrome_receipt is not prior or budget > work.session.config["safety"]["max_batch"]):
                raise Refused()
            if Path(lease.image_path() or "") != image:
                raise ProbeError("launch_untrusted")
            guard.check()

        done = []
        pending = False
        args = (str(pid), str(handle), "chrome", "chromeoption", guard.signal.key, str(budget))
        try:
            verify()
            with helper_process(program, *args, run=run) as (child, receive):
                verify()
                _send(child, command)
                reply = receive(cancelled=stop)
                if reference is not None and reply != f"ready {reference.key}:{reference.identity}:{reference.value}":
                    raise Refused()
                snapshots = _snapshots(reply, targets, prior if undo else None)
                for index, row in snapshots:
                    if progress:
                        progress(len(done), len(snapshots), OPTIONS[row.key][0])
                    verify()
                    if reference is not None and not reference.current(work, "chrome.exe"):
                        raise Refused()
                    pending = True
                    _send(child, f"apply {index}")
                    reply = receive(cancelled=stop)
                    if reply != f"verified {index}":
                        # "stale" is emitted before entering the write stage.
                        pending = reply != "stale"
                        raise Refused()
                    done.append(row)
                    pending = False
                if receive(cancelled=stop) != "complete":
                    raise Refused()
                receive(cancelled=stop, eof=True)
            verify()
        except (Refused, OSError, ProbeError, subprocess.TimeoutExpired) as error:
            if not done and not pending and str(error) == "launch_untrusted":
                raise
            status = ("uncertain" if pending else "partial" if done else "interrupted" if stop.is_set()
                      else "stale" if undo or reference is not None else "unavailable")
        else:
            status = "undone" if undo else "changed" if done else "present"

        # Never repeat an unconfirmed toggle. Keep an undo only for verified
        # edits, in reverse order. Interrupted restores keep untouched entries.
        if work.check is lease and work.pid == pid and work.handle == handle and work.chrome_receipt is prior:
            if undo:
                work.chrome_receipt = None if status == "stale" else prior[len(done)+int(pending):] or None
            elif done or pending:
                work.chrome_receipt = tuple(reversed(done)) or None
        run.emit(dict(event="chrome_appearance", status=status))
        return status
