"""Interruptible waits for one-shot Windows navigation helpers."""
import subprocess
from time import monotonic

from .ollama import ProbeError


def run(args, *, stop, timeout, stream=None, env=None):
    """The guard signals the helper immediately. Bound cleanup if UIA stalls."""
    if stop.is_set():
        raise ProbeError("tabs_cancelled")
    with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=stream if stream is not None else subprocess.DEVNULL,
                          env=env, creationflags=subprocess.CREATE_NO_WINDOW) as child:
        deadline = monotonic() + timeout
        try:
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
