"""Interruptible waits for one-shot Windows navigation helpers."""
import re
import subprocess
from threading import Event, Thread
from time import monotonic

from .ollama import ProbeError


def _handshake(child, stop, deadline, timeout, on_ready, on_task):
    """A private pipe gates the read on classification and a fresh focus check."""
    ready = Event()
    line = []

    def receive():
        try:
            line.append(child.stdout.readline(32))
        finally:
            ready.set()

    reader = Thread(target=receive, daemon=True)
    reader.start()
    try:
        while not ready.wait(.01):
            if stop.is_set():
                raise ProbeError("tabs_cancelled")
            if monotonic() >= deadline:
                raise subprocess.TimeoutExpired(child.args, timeout)
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        if len(line) != 1 or child.poll() is not None:
            raise ProbeError("named_changed")
        if monotonic() >= deadline:
            raise subprocess.TimeoutExpired(child.args, timeout)
        if on_task is not None:
            if not re.fullmatch(rb"(?:(?:opened|manager) [1-9][0-9]{0,18}|present)\r\n", line[0]):
                raise ProbeError("named_changed")
            on_task(line[0][:-2].decode("ascii"))
        elif line == [b"ready\r\n"]:
            on_ready()
        else:
            raise ProbeError("named_changed")
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        if monotonic() >= deadline:
            raise subprocess.TimeoutExpired(child.args, timeout)
        try:
            child.stdin.write(b"1")
            child.stdin.flush()
        except BrokenPipeError:
            raise ProbeError("named_changed") from None
    finally:
        # Do not let communicate() race a pending read on the same pipe.
        if not ready.is_set() and child.poll() is None:
            child.kill()
        reader.join()


def run(args, *, stop, timeout, stream=None, env=None, on_ready=None, on_task=None):
    """The guard signals the helper immediately. Bound cleanup if UIA stalls."""
    if stop.is_set():
        raise ProbeError("tabs_cancelled")
    if on_ready is not None and on_task is not None:
        raise ProbeError("tabs_invalid_request")
    gate = on_ready is not None or on_task is not None
    with subprocess.Popen(args, stdin=subprocess.PIPE if gate else subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=stream if stream is not None else subprocess.DEVNULL,
                          env=env, creationflags=subprocess.CREATE_NO_WINDOW) as child:
        deadline = monotonic() + timeout
        try:
            if gate:
                _handshake(child, stop, deadline, timeout, on_ready, on_task)
            while True:
                if stop.is_set():
                    # Give the native helper a short chance to close its overlay.
                    # Neither a partial response nor a late success authorizes another step.
                    try:
                        child.communicate(timeout=.05)
                    except subprocess.TimeoutExpired:
                        pass
                    raise ProbeError("tabs_cancelled")
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(args, timeout)
                try:
                    output, _ = child.communicate(timeout=min(.04, remaining))
                except subprocess.TimeoutExpired:
                    continue
                if stop.is_set():
                    raise ProbeError("tabs_cancelled")
                return subprocess.CompletedProcess(args, child.returncode, output)
        finally:
            if child.poll() is None:
                # Only this Popen handle, never the target PID carried in args.
                child.kill()
                child.communicate()
