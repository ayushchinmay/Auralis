"""Local transport and the one-model-at-a-time lifecycle."""

from contextlib import contextmanager
import http.client
import io
import json
import os
from pathlib import Path
import select
from threading import Event, local
import time


class ProbeError(Exception):
    """Only fixed internal reason codes can enter diagnostics."""


_active = local()


class ModelStop:
    """A one-way signal for one model job. Only its generation socket can be interrupted."""
    def __init__(self):
        self.cancelled = Event()

    def __enter__(self):
        _active.job = self
        return self

    def __exit__(self, *_):
        del _active.job

    def check(self):
        if self.cancelled.is_set():
            raise ProbeError("control_cancelled")

    def stop(self):
        self.cancelled.set()


class _ResponseInput(io.RawIOBase):
    """Read on the socket's own thread. A peer need not send any bytes for a stop to work."""
    def __init__(self, sock, signal, timeout):
        self.sock = sock
        self.signal = signal
        self.deadline = time.monotonic() + timeout

    def makefile(self, mode):
        # HTTPResponse owns this reference even for Connection: close. The standard
        # parser retains responsibility for headers, chunked framing and lengths.
        self.sock.setblocking(False)
        self.source = self.sock.makefile(mode, buffering=0)
        return io.BufferedReader(self)

    def readable(self):
        return True

    def readinto(self, buffer):
        while True:
            self.signal.check()
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            size = self.source.readinto(buffer)
            if size is not None:
                return size
            select.select([self.sock], [], [], min(.010, remaining))

    def close(self):
        if hasattr(self, "source"):
            self.source.close()
        super().close()


def check_model_stop():
    job = getattr(_active, "job", None)
    if job is not None:
        job.check()


def generate(client, request):
    """Explicitly distinguish user inference from load probes and mandatory eviction."""
    check_model_stop()
    _active.request = request
    try:
        return client.call("generate", request)
    finally:
        del _active.request


class Ollama:
    def __init__(self, settings):
        self.port = int(settings["url"].rsplit(":", 1)[1])
        self.settings = settings

    def call(self, endpoint, body=None):
        interrupt = None
        if (endpoint == "generate" and body is not None and body is getattr(_active, "request", None)
                and body.get("keep_alive") != 0):
            interrupt = getattr(_active, "job", None)
        timeout = self.settings["pull_timeout_s" if endpoint == "pull" else "timeout_s"]
        # Do not follow redirects, honor proxy variables or resolve arbitrary hostnames.
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            if interrupt is not None:
                interrupt.check()
                def response_class(sock, *args, **kwargs):
                    return http.client.HTTPResponse(_ResponseInput(sock, interrupt, timeout), *args, **kwargs)
                connection.response_class = response_class
            connection.request("GET" if body is None else "POST", "/api/" + endpoint,
                               None if body is None else json.dumps(body),
                               {"Content-Type": "application/json"})
            with connection.getresponse() as response:
                if response.status != 200:
                    raise ProbeError("http_error")
                raw = response.read(4_194_305)
                if len(raw) <= 4_194_304 and response.length not in (None, 0):
                    raise ProbeError("bad_reply")
            if interrupt is not None:
                interrupt.check()
            if len(raw) > 4_194_304:
                raise ProbeError("oversize_reply")
            result = json.loads(raw)
            if not isinstance(result, dict) or "error" in result:
                raise ProbeError("bad_reply")
            return result
        except (OSError, http.client.HTTPException, ValueError, RecursionError):
            if interrupt is not None:
                interrupt.check()
            raise ProbeError("unavailable") from None
        finally:
            connection.close()

    def models(self, endpoint):
        rows = self.call(endpoint).get("models")
        if not isinstance(rows, list) or any(
            not isinstance(row, dict) or not isinstance(row.get("name"), str) for row in rows
        ):
            raise ProbeError("bad_inventory")
        return {row["name"]: row for row in rows}


@contextmanager
def probe_lock(directory: Path):
    """An OS lock survives file reuse and is released if a process dies."""
    with (directory / "probe.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ProbeError("probe_busy") from None
        yield


@contextmanager
def exclusive_turn(client, tag, options, keep_alive):
    """Start only from empty /ps. A failed cleanup aborts the whole sweep."""
    if client.models("ps"):
        raise ProbeError("daemon_busy")
    request = {"model": tag, "stream": False, "options": options, "keep_alive": keep_alive}
    try:
        yield request
    finally:
        try:
            # The empty prompt plus keep_alive=0 is Ollama's explicit unload hook.
            client.call("generate", {**request, "prompt": "", "keep_alive": 0})
            deadline = time.monotonic() + client.settings["eviction_timeout_s"]
            while client.models("ps"):
                if time.monotonic() >= deadline:
                    raise ProbeError("eviction_timeout")
                time.sleep(0.1)
        except ProbeError:
            raise ProbeError("eviction_failed") from None
