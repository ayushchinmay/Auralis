"""A single Windows helper per session. No command interpreter or network IPC."""
from contextlib import ExitStack
import ctypes
import json
import os
from queue import Queue, Empty
import subprocess
import uuid
from threading import Thread, Lock

from .windows import compiled_helper


class Desktop:
    def __init__(self):
        self.stack = ExitStack()
        self.proc = None
        self.replies = Queue()
        self.lock = Lock()
        self.ticket = self.dispatching = None

    def __enter__(self):
        try:
            program = self.stack.enter_context(compiled_helper(None, "DesktopHost"))
            from ctypes import wintypes as w
            self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            self.kernel.CreateEventW.restype = w.HANDLE
            self.kernel.CreateEventW.argtypes = (w.LPVOID, w.BOOL, w.BOOL, w.LPCWSTR)
            event = "Local\\OCU-" + uuid.uuid4().hex
            self.stop_event = w.HANDLE(self.kernel.CreateEventW(None, True, False, event))
            if not self.stop_event.value:
                raise ctypes.WinError()
            self.stack.callback(self.kernel.CloseHandle, self.stop_event)
            self.proc = self.stack.enter_context(subprocess.Popen(
                [program, str(os.getpid()), event], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW))
            Thread(target=self._read, daemon=True).start()
            return self
        except BaseException:
            self.stack.close()
            raise

    def _read(self):
        try:
            for line in self.proc.stdout:
                self.replies.put(json.loads(line))
        finally:
            self.replies.put(None)

    def request(self, op, **params):
        with self.lock:
            ticket = self.ticket
            if op in ("stroke", "drag", "typeAny", "typeFocused"):
                self.kernel.ResetEvent(self.stop_event)
                self.drawing = ticket
            if op in ("open", "press", "setCheck", "select", "type", "undoTyping", "close", "search",
                      "pageSearch", "pageSubmit", "pageLink", "pageHistory", "refocus", "switch", "scroll", "tabAction", "clickPoint", "keys"):
                self.dispatching = ticket
            try:
                if ticket is not None and ticket.is_set():
                    raise InterruptedError("Task stopped.")
                return self._exchange(op, params)
            finally:
                self.dispatching = self.drawing = None

    def interrupt(self, ticket):
        # Leave a warm helper alone if inference or a read was cancelled. A new ticket
        # cannot dispatch here until the single worker has drained the previous request.
        if getattr(self, "drawing", None) is ticket:
            self.kernel.SetEvent(self.stop_event)
            return
        if self.dispatching is ticket and self.proc.poll() is None:
            try:
                self.proc.kill()
            except ProcessLookupError:
                pass

    def _exchange(self, op, params):
        if self.proc.poll() is not None:
            raise RuntimeError("Desktop helper stopped.")
        if op in ("open", "refocus", "switch"):
            ctypes.WinDLL("user32").AllowSetForegroundWindow(self.proc.pid)
        line = json.dumps(dict(op=op, **params), ensure_ascii=False)
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        try:
            # Browser providers can stall while publishing a new accessibility tree.
            # Allow a longer read without extending the deadline for sending input.
            result = self.replies.get(timeout=30 if op in ("typeAny", "typeFocused", "snapshot") else 14)
        except Empty:
            self.proc.kill()
            raise TimeoutError("Windows stopped responding. No action was retried.") from None
        if result is None:
            raise RuntimeError("Desktop helper disconnected.")
        return result

    def snapshot(self, *, links=False):
        return self.request("snapshot", value="links") if links else self.request("snapshot")

    def act(self, snapshot, op, index, text=""):
        if op not in ("press", "type", "equals", "undoTyping"):
            raise ValueError("Unknown accessibility action")
        return self.request(op, revision=snapshot["revision"], id=str(index), value=text)

    def __exit__(self, *exc):
        try:
            if self.proc.poll() is None:
                self.proc.stdin.close()
                try:
                    self.proc.wait(.35)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
        finally:
            self.stack.close()
