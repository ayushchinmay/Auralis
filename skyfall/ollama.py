"""Local transport and the one-model-at-a-time lifecycle."""

from contextlib import contextmanager, nullcontext
import http.client
import io
import json
import os
from pathlib import Path
import re
import select
import socket
import sys
from threading import Event, local
import time

from .config import unique_keys
from .startup import vram_monitor


class ProbeError(Exception):
    """Only fixed internal reason codes can enter diagnostics."""


_active = local()


class ModelStop:
    """Interrupt inventory and task reads. Loading and eviction own their cleanup."""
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


class _TurnConnection(http.client.HTTPConnection):
    """Send the HTTP parser's byte buffers under one cancellable deadline."""

    def __init__(self, port, timeout, signal, deadline):
        super().__init__("127.0.0.1", port, timeout=timeout)
        self.signal = signal
        self.deadline = deadline

    def send(self, data):
        # The local client supplies only JSON bytes and standard HTTP headers.
        # Never retry a partly delivered request, including on a reused socket.
        view = memoryview(data)
        if self.signal is not None:
            self.signal.check()
        if self.sock is None:
            # Bound the loopback handshake independently of model runtime.
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            self.timeout = min(self.timeout, remaining, .25) if self.signal is not None else min(self.timeout, remaining)
            self.connect()
        sys.audit("http.client.send", self, data)
        self.sock.setblocking(False)
        while view:
            if self.signal is not None:
                self.signal.check()
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            try:
                count = self.sock.send(view[:65536])
            except BlockingIOError:
                select.select([], [self.sock], [self.sock], min(.010, remaining))
                continue
            if not count:
                raise ConnectionError
            view = view[count:]


class _ResponseInput(io.RawIOBase):
    """Read on the socket's own thread. A peer need not send any bytes for a stop to work."""
    def __init__(self, sock, signal, deadline):
        self.sock = sock
        self.signal = signal
        self.deadline = deadline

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
            if self.signal is not None:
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


def check_model_stop(*, wait=0):
    job = getattr(_active, "job", None)
    if job is not None:
        if wait:
            job.cancelled.wait(wait)
        job.check()
    elif wait:
        time.sleep(wait)


def generate(client, request, *, max_ms=None):
    """Allow interruption only for already resident inference and warm probes."""
    check_model_stop()
    _active.request = request
    _active.max_ms = max_ms
    try:
        return client.call("generate", request)
    finally:
        del _active.request, _active.max_ms


def _free_ram():
    from .system_status import read
    memory = read("ram")
    return memory.available if memory is not None else None


class Ollama:
    read_free_ram = staticmethod(_free_ram) if os.name == "nt" else None
    private_cuda = None
    restart_cuda = None
    memory_source = staticmethod(vram_monitor)

    def __init__(self, settings):
        self.port = int(settings["url"].rsplit(":", 1)[1])
        self.settings = settings
        self._reuse = False
        self._idle = None

    @contextmanager
    def turn_connection(self):
        """One serial model turn. Only a fully consumed reply can donate its socket."""
        if self._reuse:
            raise ProbeError("probe_busy")
        self._reuse = True
        try:
            yield
        finally:
            self._reuse = False
            idle, self._idle = self._idle, None
            if idle is not None:
                idle.close()

    def call(self, endpoint, body=None):
        cleanup = getattr(_active, "evict_by", None)
        readiness = endpoint == "version" and body is None
        max_ms = None
        interrupt = getattr(_active, "job", None) if readiness or endpoint in ("tags", "show", "ps", "chat") else None
        if (endpoint == "generate" and body is not None and body is getattr(_active, "request", None)
                and body.get("keep_alive") != 0):
            interrupt = getattr(_active, "job", None)
            if cleanup is None:
                max_ms = _active.max_ms
        timeout = self.settings["pull_timeout_s" if endpoint == "pull" else "timeout_s"]
        limited = max_ms is not None and max_ms / 1000 < timeout
        if limited:
            timeout = max_ms / 1000
        deadline = time.monotonic() + timeout
        if cleanup is not None:
            # A cancellation must never suppress unload or the empty-residency check.
            interrupt = None
            deadline = min(deadline, cleanup)
            # Subtracting timestamps can round up when both clock samples
            # land on the same tick. Keep both original caps as upper bounds.
            timeout = min(timeout, self.settings["eviction_timeout_s"], deadline - time.monotonic())
            if timeout <= 0:
                raise ProbeError("eviction_timeout")
        # Do not follow redirects, honor proxy variables or resolve arbitrary hostnames.
        if interrupt is not None or limited:
            connection = _TurnConnection(self.port, timeout, interrupt, deadline)
        else:
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        reuse = self._reuse and cleanup is None and endpoint in ("tags", "ps", "generate")
        try:
            if interrupt is not None:
                interrupt.check()
            if reuse and self._idle is not None:
                # HTTP idle lifetime can be shorter than model keep_alive.
                # Only a clean FIN before the first inventory GET can start
                # a new connection. Never replay a request or skip admission.
                connection.sock, self._idle = self._idle, None
                sock = connection.sock
                readable, _, errors = select.select([sock], [], [sock], 0)
                if errors:
                    raise ProbeError("unavailable")
                if readable:
                    sock.setblocking(False)
                    if endpoint != "tags" or body is not None or sock.recv(1, socket.MSG_PEEK):
                        raise ProbeError("unavailable")
                    connection.close()
                    if interrupt is not None:
                        interrupt.check()
                else:
                    sock.settimeout(timeout)
            if readiness:
                # The private process may still be binding. Bound just the handshake
                # so Windows TCP retries don't hide the moment the server is ready.
                connection.timeout = min(timeout, .05)
                connection.connect()
                connection.sock.settimeout(timeout)
            if limited or reuse or interrupt is not None or cleanup is not None or readiness:
                def response_class(sock, *args, **kwargs):
                    return http.client.HTTPResponse(_ResponseInput(sock, interrupt, deadline), *args, **kwargs)
                connection.response_class = response_class
            connection.request("GET" if body is None else "POST", "/api/" + endpoint,
                               None if body is None else json.dumps(body),
                               {"Content-Type": "application/json"})
            with connection.getresponse() as response:
                if response.status != 200:
                    raise ProbeError("http_error")
                if reuse:
                    lengths = response.headers.get_all("Content-Length", [])
                    encodings = response.headers.get_all("Transfer-Encoding", [])
                    if ((lengths and (len(lengths) != 1 or not lengths[0].isascii()
                                     or not lengths[0].isdecimal()))
                            or (encodings and (lengths or len(encodings) != 1 or not response.chunked))):
                        raise ProbeError("bad_reply")
                raw = response.read(4_194_305)
                if len(raw) <= 4_194_304 and response.length not in (None, 0):
                    raise ProbeError("bad_reply")
                reusable = (reuse and not response.will_close and response.isclosed()
                            and (response.length == 0 or response.chunked))
            if interrupt is not None:
                interrupt.check()
            if len(raw) > 4_194_304:
                raise ProbeError("oversize_reply")
            result = json.loads(raw, object_pairs_hook=unique_keys)
            if not isinstance(result, dict) or "error" in result:
                raise ProbeError("bad_reply")
            if reusable:
                self._idle, connection.sock = connection.sock, None
            return result
        except (OSError, http.client.HTTPException, ValueError, RecursionError) as exc:
            if interrupt is not None:
                interrupt.check()
            if limited and isinstance(exc, TimeoutError) and time.monotonic() >= deadline:
                raise ProbeError("latency_budget") from None
            raise ProbeError("unavailable") from None
        finally:
            connection.close()

    def models(self, endpoint):
        rows = self.call(endpoint).get("models")
        if not isinstance(rows, list) or any(
            not isinstance(row, dict) or not isinstance(row.get("name"), str) for row in rows
        ):
            raise ProbeError("bad_inventory")
        result = {row["name"]: row for row in rows}
        if len(result) != len(rows) or "" in result:
            raise ProbeError("bad_inventory")
        return result


@contextmanager
def _model_slot():
    """Fail immediately on contention. Handles can be closed from a different thread."""
    if os.name == "nt":
        import ctypes as c

        api = c.WinDLL("kernel32.dll", use_last_error=True, winmode=0x800)
        create = api.CreateEventW
        create.argtypes = (c.c_void_p, c.c_int, c.c_int, c.c_wchar_p)
        create.restype = c.c_void_p
        api.CloseHandle.argtypes = (c.c_void_p,)
        c.set_last_error(0)
        handle = create(None, True, False, "Global\\SkyFall-Model-Slot-v1")
        if not handle:
            raise ProbeError("probe_busy")
        try:
            # CreateEvent also succeeds when it opens an existing event.
            if c.get_last_error() != 0:
                raise ProbeError("probe_busy")
            yield
        finally:
            api.CloseHandle(handle)
    elif sys.platform == "linux":
        try:
            slot = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        except OSError:
            raise ProbeError("probe_busy") from None
        with slot:
            try:
                slot.bind(b"\0skyfall-model-slot-v1")
            except OSError:
                raise ProbeError("probe_busy") from None
            yield
    else:
        raise ProbeError("probe_busy")


def _lock_file(directory):
    try:
        return (directory / "probe.lock").open("a+b")
    except OSError:
        raise ProbeError("probe_busy") from None


@contextmanager
def probe_lock(directory: Path):
    """Reserve the host first, then interoperate with earlier builds in this checkout."""
    with _model_slot(), _lock_file(directory) as handle:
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
def admitted(client, directory, source=None):
    """Delay entering a private server context until the full turn is reserved."""
    if (client is None) == (source is None):
        raise ProbeError("unavailable")
    with probe_lock(directory):
        check_model_stop()
        with (source if source is not None else nullcontext(client)) as active:
            check_model_stop()
            yield active


def require_identity(model, digest):
    """Compare Ollama's local manifest IDs. A mutable tag alone cannot identify a turn."""
    if (not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
            or not model or model.get("digest") != digest
            or model.get("remote_host") or model.get("remote_model")):
        raise ProbeError("model_changed")


def record_residency(row, model):
    """Record only validated byte counts. This alone never admits a model."""
    size, gpu = model.get("size"), model.get("size_vram")
    if type(size) is not int or type(gpu) is not int or not 0 <= gpu <= size or size == 0:
        return False
    row["vram_spill"] = row.get("vram_spill") is True or gpu < size
    row["resident_bytes"] = size
    row["vram_bytes"] = gpu
    return True


@contextmanager
def exclusive_turn(client, tag, options, keep_alive, *, digest, evidence=None, before_load=None):
    """Start only from empty /ps. A failed cleanup aborts the whole sweep."""
    require_identity(client.models("tags").get(tag), digest)
    if client.models("ps"):
        raise ProbeError("daemon_busy")
    if before_load is not None:
        before_load()
    request = {"model": tag, "stream": False, "options": options, "keep_alive": keep_alive}
    try:
        with client.turn_connection():
            yield request
    finally:
        # The turn may be closed by a different worker. Scope the deadline to
        # the closing thread and share it across the unload and all polls.
        started = time.monotonic()
        deadline = started + client.settings["eviction_timeout_s"]
        if evidence is not None:
            evidence["evicted"] = False
        _active.evict_by = deadline
        try:
            # Unloading by name after a replacement could target someone else's
            # model. An already empty server needs no generate request at all.
            running = client.models("ps")
            if running:
                if set(running) != {tag} or (evidence is not None and evidence.get("load_started") is False):
                    raise ProbeError("unexpected_residency")
                require_identity(running.get(tag), digest)
                context = running[tag].get("context_length")
                # A failed first load may have negotiated the wrong context.
                # Once the expected context was verified, a change means we
                # can no longer safely attribute this runner to our turn.
                if (evidence is not None and evidence.get("context_verified") is True
                        and (type(context) is not int or context != options["num_ctx"])):
                    raise ProbeError("unexpected_residency")
                require_identity(client.models("tags").get(tag), digest)
                # Stop may have interrupted the first post-load inventory.
                # Reuse the verified cleanup snapshot without another request
                # or changing the decision to unload.
                if (evidence is not None and evidence.get("vram_spill") is None
                        and type(context) is int and context > 0
                        and context == options.get("num_ctx") == evidence.get("num_ctx")
                        and record_residency(evidence, running[tag])):
                    evidence["residency_at_unload"] = True
                client.call("generate", {**request, "prompt": "", "keep_alive": 0})
                running = client.models("ps")
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ProbeError("eviction_timeout")
                if not running:
                    if evidence is not None:
                        evidence["evicted"] = True
                        evidence["eviction_ms"] = round((time.monotonic() - started)*1000, 3)
                    break
                if set(running) != {tag}:
                    raise ProbeError("unexpected_residency")
                require_identity(running.get(tag), digest)
                time.sleep(min(0.1, remaining))
                running = client.models("ps")
        except ProbeError:
            raise ProbeError("eviction_failed") from None
        finally:
            del _active.evict_by
