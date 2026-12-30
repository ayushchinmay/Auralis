"""Time stop to worker reuse with a delayed local metadata peer. No daemon or model."""
import http.client
import json
import socket
from statistics import median
from threading import Event, Thread
from time import perf_counter, sleep
from unittest.mock import patch

from skyfall.audit import branch
from skyfall.inference import ModelWait
from skyfall.ollama import Ollama, ProbeError


def trial(endpoint):
    gate = ModelWait()
    client = Ollama(dict(url="http://127.0.0.1:11434", timeout_s=2))
    sent, released = Event(), Event()
    local, remote = socket.socketpair()
    with local, remote:
        remote.settimeout(2)
        local.settimeout(2)

        def peer():
            with remote.makefile("rb") as reader:
                reader.readline()
                headers = http.client.parse_headers(reader)
                reader.read(int(headers.get("Content-Length", 0)))
                sent.set()
                sleep(.25)
                try:
                    remote.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 13\r\n\r\n{"models":[]}')
                except OSError:
                    pass  # Cancellation may have closed the client already.

        def check():
            nonlocal start
            if sent.is_set():
                start = perf_counter()
                raise ProbeError("control_cancelled")

        start = None
        worker = Thread(target=peer)
        worker.start()
        body = {"model": "fixture"} if endpoint == "show" else None
        with patch.object(http.client.HTTPConnection, "connect", lambda conn: setattr(conn, "sock", local)):
            try:
                gate.call(lambda: client.call(endpoint, body), check, released.set)
            except ProbeError as exc:
                if str(exc) != "control_cancelled" or start is None:
                    raise
            else:
                raise AssertionError("Cancellation lost")
            gate.join()
            gate.available()
            elapsed = round((perf_counter() - start) * 1000, 3)
        worker.join(3)
        if worker.is_alive() or not released.is_set():
            raise AssertionError("Worker or peer still active")
        return elapsed


if __name__ == "__main__":
    if not branch().startswith("lab/"):
        raise SystemExit("Use an isolated lab branch.")
    for endpoint in ("show", "ps", "tags"):
        samples = [trial(endpoint) for _ in range(10)]
        print(json.dumps(dict(endpoint=endpoint, median_ms=median(samples), samples_ms=samples)))
