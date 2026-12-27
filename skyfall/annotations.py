"""Pipe to the owned Windows ink process. No text is written to the run log."""

from base64 import b64encode
from contextlib import ExitStack
import os

from .ollama import ProbeError
from .windows import compiled_helper, helper_process


GUIDES = ("point", "ring", "arrow", "pen")
TOOLS = (*GUIDES, "text")
COLORS = ("blue", "coral", "mint")


def encode_stroke(tool, color, caption):
    if tool not in TOOLS or color not in COLORS:
        raise ProbeError("ink_invalid")
    if not isinstance(caption, str) or len(caption) > 60 or not caption.isprintable():
        raise ProbeError("ink_caption")
    if tool == "text" and not caption.strip():
        raise ProbeError("ink_empty")
    payload = b64encode(caption.strip().encode("utf-8")).decode("ascii") or "-"
    return f"{tool} {color} {payload}"


class Annotations:
    def __init__(self, run):
        self.run = run
        self.stack = ExitStack()
        self.pipe = None

    def open(self):
        if self.pipe is None:
            with ExitStack() as start:
                path = start.enter_context(compiled_helper(self.run, "Annotations"))
                pipe = start.enter_context(helper_process(path, str(os.getpid()), run=self.run))
                if pipe[1]() != "ready":
                    raise ProbeError("ink_unavailable")
                self.stack = start.pop_all()
                self.pipe = pipe

    def close(self):
        self.pipe = None
        self.stack.close()

    def _send(self, command):
        if self.pipe is None:
            return
        child, receive = self.pipe
        try:
            child.stdin.write((command + "\n").encode("ascii"))
            child.stdin.flush()
            result = receive()
            if command.startswith(("guide ", "confirm ")) and result == "skipped":
                return False
            if result != "ok":
                raise ProbeError("ink_unavailable")
            return True
        except (OSError, ProbeError):
            self.close()
            raise ProbeError("ink_unavailable") from None

    def draw(self, tool, color, caption):
        command = encode_stroke(tool, color, caption)
        self.open()
        if os.name == "nt":
            # Delegate foreground activation to our child for this explicit stroke only.
            import ctypes
            if not ctypes.WinDLL("user32").AllowSetForegroundWindow(self.pipe[0].pid):
                raise ProbeError("ink_unavailable")
        self._send(command)

    def guide(self, handle, target, tool):
        if (type(handle) is not int or not 0 < handle < 2**63 or
                type(target) is not int or not 1 <= target <= 5 or tool not in GUIDES):
            raise ProbeError("ink_invalid")
        self.open()
        return self._send(f"guide {handle} {target} {tool}")

    def confirm(self, pid, handle, tick, action, state):
        from .navigation import LABELS
        if (type(pid) is not int or not 0 < pid < 2**31 or type(handle) is not int or not 0 < handle < 2**63
                or type(tick) is not int or not 0 <= tick < 2**32 or action not in LABELS
                or state not in ("opened", "present")):
            raise ProbeError("ink_invalid")
        self.open()
        return self._send(f"confirm {pid} {handle} {tick} {state} {LABELS[action]}")

    def dismiss(self):
        self._send("dismiss")

    def undo(self):
        self._send("undo")

    def clear(self):
        self._send("clear")
