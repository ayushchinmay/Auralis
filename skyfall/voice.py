"""One local CPU recognizer per conversation. Ignore results from revoked capture sessions."""
from contextlib import contextmanager
import os
from pathlib import Path
from queue import Full, Queue
import subprocess
from threading import Event, Thread
import time

from . import parakeet_cpu
from .windows import compiled_helper


@contextmanager
def child(program, args, stop, seconds, *, isolated=False):
    """Watch the private pipe in both directions, including a stalled read or write."""
    if stop.is_set():
        raise InterruptedError()
    options = {}
    if isolated:
        root = os.environ["SystemRoot"]
        options.update(cwd=Path(program).parent, env=dict(SystemRoot=root, WINDIR=root,
                       PATH=str(Path(root) / "System32"), OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1"))
    with subprocess.Popen([program, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, **options) as proc:
        done = Event()
        deadline = time.monotonic() + seconds

        def watch():
            while not done.wait(.015):
                if stop.is_set() or time.monotonic() >= deadline:
                    if proc.poll() is None:
                        proc.kill()
                    return

        thread = Thread(target=watch, daemon=True, name="voice-watch")
        thread.start()
        try:
            yield proc
        finally:
            done.set()
            thread.join()
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=2)


def listen(device, focus, stop, emit, decode):
    pending = Queue(maxsize=3)

    def capture():
        try:
            for pcm in parakeet_cpu.hear(device, focus, stop, emit):
                if stop.is_set():
                    break
                try:
                    pending.put_nowait(pcm)
                except Full:
                    emit("overflow")
        except Exception:
            if not stop.is_set():
                emit("device")
        finally:
            while not stop.is_set():
                try:
                    pending.put(None, timeout=.1)
                    break
                except Full:
                    continue
            if stop.is_set() and pending.empty():
                pending.put_nowait(None)

    reader = Thread(target=capture, daemon=True)
    reader.start()
    try:
        while not stop.is_set():
            pcm = pending.get()
            if pcm is None or stop.is_set():
                break
            emit("processing")
            words = decode(pcm)
            if not stop.is_set():
                emit("text", words)
    except Exception:
        stop.set()
        raise
    finally:
        reader.join(timeout=1)


def speech_loop(pack, lifetime, requests, events):
    try:
        with compiled_helper(None, "VoiceInput") as device, parakeet_cpu.recognizer(pack, lifetime) as decode:
            while not lifetime.is_set():
                ticket = requests.get()
                if ticket is None:
                    return
                focus, stop = ticket
                def emit(stage, value=None):
                    events.put((stop, stage, value))
                if not stop.is_set():
                    listen(device, focus, stop, emit, decode)
                emit("end")
    except Exception:
        if not lifetime.is_set():
            events.put((None, "failed", None))
