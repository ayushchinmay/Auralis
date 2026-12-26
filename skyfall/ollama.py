"""Local transport and the one-model-at-a-time lifecycle."""

from contextlib import contextmanager
import http.client
import json
import os
from pathlib import Path
import time


class ProbeError(Exception):
    """Only fixed internal reason codes can enter diagnostics."""


class Ollama:
    def __init__(self, settings):
        self.port = int(settings["url"].rsplit(":", 1)[1])
        self.settings = settings

    def call(self, endpoint, body=None):
        timeout = self.settings["pull_timeout_s" if endpoint == "pull" else "timeout_s"]
        # Do not follow redirects, honor proxy variables or resolve arbitrary hostnames.
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            connection.request("GET" if body is None else "POST", "/api/" + endpoint,
                               None if body is None else json.dumps(body),
                               {"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                raise ProbeError("http_error")
            raw = response.read(4_194_305)
            if len(raw) > 4_194_304:
                raise ProbeError("oversize_reply")
            result = json.loads(raw)
            if not isinstance(result, dict) or "error" in result:
                raise ProbeError("bad_reply")
            return result
        except (OSError, http.client.HTTPException, ValueError, RecursionError):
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
