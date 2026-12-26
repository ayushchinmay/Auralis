"""On-demand, process-local Ollama startup for the Windows panel."""

from contextlib import contextmanager
import errno
import os
from pathlib import Path
import socket
import subprocess
import time

from .ollama import Ollama, ProbeError, check_model_stop


def offline(port):
    # Only refusal is evidence for starting a server. Timeouts fail closed.
    with socket.socket() as sock:
        sock.settimeout(4)
        return sock.connect_ex(("127.0.0.1", port)) in (errno.ECONNREFUSED, 10061)


@contextmanager
def private_server(settings, executable):
    """Use a private loopback port and stop only the process we spawned."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = dict(os.environ, OLLAMA_HOST=f"127.0.0.1:{port}", OLLAMA_NO_CLOUD="1",
               OLLAMA_MAX_LOADED_MODELS="1", OLLAMA_NUM_PARALLEL="1",
               OLLAMA_NOPRUNE="1", OLLAMA_NOHISTORY="1")
    try:
        child = subprocess.Popen(
            [str(executable), "serve"], cwd=str(executable.parent), env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        raise ProbeError("unavailable") from None
    try:
        check = Ollama(dict(settings, url=url, timeout_s=2))
        deadline = time.monotonic() + 45
        while child.poll() is None and time.monotonic() < deadline:
            check_model_stop()
            try:
                ready = check.call("version")
            except ProbeError:
                time.sleep(.25)
                continue
            if child.poll() is None and isinstance(ready.get("version"), str):
                yield Ollama(dict(settings, url=url))
                return
            break
        raise ProbeError("unavailable")
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)


@contextmanager
def panel_client(settings):
    check_model_stop()
    client = Ollama(settings)
    if os.name != "nt" or client.port != 11434 or not offline(client.port):
        yield client
        return
    # Never search the working directory or PATH for binaries.
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    exe = local / "Programs/Ollama/ollama.exe"
    if not local.is_absolute() or not exe.is_file():
        raise ProbeError("unavailable")
    check_model_stop()
    with private_server(settings, exe) as private:
        yield private
