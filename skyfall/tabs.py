"""Navigate one explicit app by tab position. No tab names, content or keystrokes."""

from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
import json
import os
import re
import sys
import time

from .audit import branch
from .ollama import Ollama, ProbeError
from .router import elapsed, router_session
from .safety import BargeIn
from .windows import compiled_helper, helper_process


@dataclass(frozen=True)
class Strip:
    count: int
    active: int

    def __post_init__(self):
        if (type(self.count) is not int or type(self.active) is not int
                or not 1 <= self.active <= self.count <= 64):
            raise ProbeError("tabs_unverified")


def intent(text):
    """A full match prevents compound instructions from authorizing partial actions."""
    if not text.isprintable():
        return None
    text = " ".join(text.casefold().strip().rstrip(".!?").split())
    text = re.sub(r"^(?:(?:please|can you|could you) )+", "", text)
    text = re.sub(r",? please$", "", text)
    if text in ("status", "tabs", "list tabs", "how many tabs", "which tab"):
        return "status"
    if text == "undo":
        return "undo"
    verb = r"(?:(?:go|switch|move) to |select |show |activate )?(?:the )?"
    match = re.fullmatch(verb + r"(next|prev|previous|first|last)(?: tab)?", text)
    if match:
        return "previous" if match[1] == "prev" else match[1]
    match = re.fullmatch(verb + r"tab (?:number )?([1-9][0-9]?)", text)
    if match:
        return int(match[1])
    words = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")
    match = re.fullmatch(verb + r"([a-z]+) tab", text)
    if match and match[1] in words:
        return words.index(match[1]) + 1
    return None


def position(view, operation):
    if type(operation) is int:
        return operation if 1 <= operation <= view.count else None
    return {"next": view.active % view.count + 1,
            "previous": (view.active - 2) % view.count + 1,
            "first": 1, "last": view.count}.get(operation)


class WinTabs:
    def __init__(self, process, receive):
        self.process, self.receive = process, receive

    def _ask(self, command):
        self.process.stdin.write((command + "\n").encode("ascii"))
        self.process.stdin.flush()
        line = self.receive()
        if line.startswith("error "):
            code = line[6:]
            if code in {"cancelled", "stale", "stale_after", "postcondition", "window",
                        "ambiguous_strip", "protected", "provider", "input_unavailable"}:
                raise ProbeError("tabs_" + code)
            raise ProbeError("tabs_unverified")
        return line

    def read(self):
        match = re.fullmatch(r"view ([0-9]{1,2}) ([0-9]{1,2})", self._ask("read"))
        if not match:
            raise ProbeError("tabs_unverified")
        return Strip(int(match[1]), int(match[2]))

    def select(self, target):
        if target == "undo":
            command = "undo"
        elif type(target) is int and 1 <= target <= 64:
            command = f"select {target}"
        else:
            raise ProbeError("tabs_unverified")
        match = re.fullmatch(r"selected ([0-9]{1,2})", self._ask(command))
        if not match or not 1 <= int(match[1]) <= 64 or (target != "undo" and int(match[1]) != target):
            raise ProbeError("tabs_postcondition")
        return int(match[1])


@contextmanager
def windows_tabs(run, pid, *, apply=False, fixture=False):
    if fixture:
        if pid is not None or not branch().startswith("lab/"):
            raise ProbeError("native_blocked")
    elif type(pid) is not int or not 0 < pid < 2**31:
        raise ProbeError("tabs_window")
    with compiled_helper(run, "TabBridge") as program, ExitStack() as stack:
        if fixture:
            app, ready = stack.enter_context(helper_process(program, "fixture"))
            if ready() != "ready":
                raise ProbeError("native_failed")
            pid = app.pid
        bridge = stack.enter_context(helper_process(program, str(pid), "apply" if apply else "preview"))
        yield WinTabs(*bridge)


def execute(backend, text, *, apply=False, suggest=None):
    if not isinstance(text, str) or not 0 < len(text) <= 240 or not text.isprintable():
        raise ProbeError("tabs_invalid_request")
    operation = intent(text)
    inferred = operation is None
    if inferred and suggest is not None:
        operation = suggest(text)
    if operation in (None, "abstain") or (inferred and operation not in ("next", "previous", "first", "last")):
        return {"result": "abstain"}
    view = backend.read()
    output = dict(count=view.count, active=view.active)
    if operation == "status":
        return dict(output, result="observed")
    target = "undo" if operation == "undo" else position(view, operation)
    if target is None:
        return dict(output, result="out_of_range")
    if inferred or apply is not True:
        return dict(output, result="suggestion" if inferred else "preview", target=target)
    if target == view.active:
        return dict(output, result="unchanged")
    selected = backend.select(target)
    if selected != target and target != "undo":
        raise ProbeError("tabs_postcondition")
    return dict(output, result="verified", target=selected)


def command(args, config, run):
    """Only explicit grammar can dispatch. An AI suggestion always needs a new command."""
    with ExitStack() as stack:
        if os.name == "nt":
            backend = stack.enter_context(windows_tabs(run, args.pid, apply=args.apply))
        elif sys.platform == "linux" and not args.apply:
            from .atspi import LinuxTabs

            backend = LinuxTabs(args.pid)
        else:
            raise ProbeError("tabs_preview_only")
        router = None

        def suggest(text):
            nonlocal router
            if router is None:
                stop = BargeIn(config["safety"]["double_esc_ms"])
                router = stack.enter_context(router_session(
                    Ollama(config["ollama"]), config, run.directory.parent, run.emit, stop))
            label, _ = router.choose(
                "Choose one tab navigation direction. Only navigation requests are supported. "
                "If unrelated, ambiguous or unsafe choose abstain. Request: " + json.dumps(text),
                ["next", "previous", "first", "last", "abstain"])
            return label

        interactive = args.task is None
        if interactive:
            if not sys.stdin.isatty():
                raise ProbeError("tabs_invalid_request")
            print("Tab session (" + ("apply" if args.apply else "preview") +
                  "). Try status, next tab, tab 3, last tab, undo or exit.")
        while True:
            try:
                text = input("SkyFall > ") if interactive else args.task
            except EOFError:
                break
            if interactive and text.strip().casefold() in ("exit", "quit"):
                break
            if not text and interactive:
                continue
            start = time.perf_counter_ns()
            result = execute(backend, text, apply=args.apply, suggest=suggest if args.ai else None)
            took = elapsed(start)
            run.emit(dict(event="tabs", status=result["result"], tab_ms=took))
            print(json.dumps({**result, "elapsed_ms": took}))
            if not interactive:
                break
    return router.row["candidate"] if router else None


def lab_tabs(cycles, run):
    """Exercise the production bridge against a separate child with no real app access."""
    with windows_tabs(run, None, apply=True, fixture=True) as backend:
        for _ in range(cycles):
            for text, expected in (("next tab", 2), ("switch to tab 4", 4), ("undo", 2),
                                   ("previous tab", 1), ("last tab", 5), ("first tab", 1)):
                start = time.perf_counter_ns()
                result = execute(backend, text, apply=True)
                took = elapsed(start)
                if result["result"] != "verified" or result["target"] != expected:
                    raise ProbeError("tabs_postcondition")
                run.emit(dict(event="tabs", status="verified", tab_ms=took))
