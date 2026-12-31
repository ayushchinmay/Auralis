"""One explicitly approved compact Ollama pull. No retries or controller thread."""
import http.client
import json
import re
import time

from .config import local_tag, unique_keys
from .ollama import ProbeError, _ResponseInput, _TurnConnection, _active, check_model_stop


COMPACT_TAGS = frozenset(("ahmadwaqar/holo-3.1:4b-q4", "qwen3.5:4b", "qwen3.5:2b", "qwen3-vl:4b", "qwen3-vl:4b-instruct", "gemma4:e4b"))
_MAX_LINE = 4096
_MAX_LINES = 100_000
_MAX_BODY = 16 * 1024 * 1024
_MAX_WIRE = _MAX_BODY + 4 * 1024 * 1024
_INTERVAL = .1


class _PullInput(_ResponseInput):
    """Also bound bytes consumed by the HTTP parser, e.g. chunk extensions and trailers."""
    received = 0

    def readinto(self, buffer):
        count = super().readinto(buffer)
        self.received += count
        if self.received > _MAX_WIRE:
            raise ProbeError("pull_failed")
        return count


def _check(deadline):
    check_model_stop()
    now = time.monotonic()
    if now >= deadline:
        raise TimeoutError
    return now


def _invalid_number(value):
    # json.loads otherwise accepts NaN and infinities outside the JSON grammar.
    raise ValueError


def _stream(response, deadline, progress):
    lengths = response.headers.get_all("Content-Length", [])
    encodings = response.headers.get_all("Transfer-Encoding", [])
    if (response.status != 200 or response.headers.get("Content-Encoding", "identity") != "identity"
            or (lengths and (len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal()
                             or int(lengths[0]) > _MAX_BODY))
            or (encodings and (lengths or len(encodings) != 1 or not response.chunked))):
        raise ProbeError("pull_failed")
    count = size = 0
    success = False
    pending = sent = None
    next_update = 0
    while True:
        _check(deadline)
        line = response.readline(_MAX_LINE + 1)
        if not line:
            break
        count += 1
        size += len(line)
        if success or count > _MAX_LINES or size > _MAX_BODY or len(line) > _MAX_LINE:
            raise ProbeError("pull_failed")
        row = json.loads(line.decode("utf-8"), object_pairs_hook=unique_keys, parse_constant=_invalid_number)
        if (type(row) is not dict or "error" in row or type(row.get("status")) is not str
                or not row["status"].strip()):
            raise ProbeError("pull_failed")
        success = row["status"] == "success"
        if "total" in row or "completed" in row:
            # A new layer may reset the counters. Ollama omits zero completed bytes.
            completed, total = row.get("completed", 0), row.get("total")
            if (type(completed) is not int or type(total) is not int
                    or not 0 < total < 2**63 or not 0 <= completed <= total):
                raise ProbeError("pull_failed")
            pending = completed, total
            now = _check(deadline)
            if now >= next_update and pending != sent:
                progress(*pending)
                sent, next_update = pending, now + _INTERVAL
    _check(deadline)
    if not success or response.length not in (None, 0):
        raise ProbeError("pull_failed")
    if pending and pending != sent:
        progress(*pending)
        _check(deadline)


def pull_model(client, tag, progress):
    """Stream a single layer's numeric progress at a time under the caller's ModelStop."""
    check_model_stop()
    try:
        port = client.port
        address = re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):([0-9]{1,5})", client.settings["url"])
        timeout = client.settings["pull_timeout_s"]
        if (type(tag) is not str or not local_tag(tag) or tag not in COMPACT_TAGS
                or type(port) is not int or not 0 < port <= 65535 or not address or int(address[1]) != port
                or type(timeout) not in (int, float) or not 0 < timeout <= 7200 or not callable(progress)):
            raise ProbeError("pull_failed")
        deadline = time.monotonic() + timeout
        signal = getattr(_active, "job", None)
        conn = _TurnConnection(port, min(.25, timeout), signal, deadline)

        def response_class(sock, *args, **kwargs):
            return http.client.HTTPResponse(_PullInput(sock, signal, deadline), *args, **kwargs)

        try:
            conn.response_class = response_class
            conn.request("POST", "/api/pull", json.dumps({"model": tag, "stream": True}),
                         {"Content-Type": "application/json", "Connection": "close"})
            with conn.getresponse() as response:
                _stream(response, deadline, progress)
        finally:
            conn.close()
        check_model_stop()
        return
    except Exception as error:
        # Malformed responses, network failures and callbacks can contain private text.
        # Preserve only the caller's cancellation, never a server-supplied reason.
        if isinstance(error, ProbeError) and error.args in (("control_cancelled",), ("disk_unknown",), ("disk_budget",)):
            raise
        check_model_stop()
    raise ProbeError("pull_failed")
