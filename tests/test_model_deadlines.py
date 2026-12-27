"""Exercise actual HTTP framing and stalled reads without a daemon or GPU."""
from contextlib import ExitStack
import http.client
import socket
from threading import Thread
import time
import unittest
from unittest.mock import patch

from skyfall.ollama import ModelStop, Ollama, ProbeError, exclusive_turn


class ModelDeadlines(unittest.TestCase):
    digest = "a" * 64
    active = b'{"models":[{"name":"fixture","digest":"' + digest.encode() + b'"}]}'

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.client = Ollama(dict(url="http://127.0.0.1:11434", timeout_s=3, eviction_timeout_s=.2))
        self.sockets = []
        self.timeouts = []

        def connect(conn):
            self.timeouts.append(conn.timeout)
            conn.sock = self.sockets.pop(0)
            conn.sock.settimeout(conn.timeout)
        self.stack.enter_context(patch.object(http.client.HTTPConnection, "connect", connect))

    def peer(self, payload=None):
        local, remote = socket.socketpair()
        self.stack.enter_context(local)
        self.stack.enter_context(remote)
        self.sockets.append(local)
        remote.settimeout(2)
        if payload is not None:
            remote.sendall(b"HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: %d\r\n\r\n" %
                           len(payload) + payload)
        return remote

    def test_stalled_inventory_can_be_cancelled_mid_response(self):
        for endpoint in ("show", "ps", "tags", "version"):
            with self.subTest(endpoint=endpoint), ModelStop() as job:
                remote = self.peer()
                def cancel():
                    remote.recv(4096)
                    remote.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 20\r\n\r\n{")
                    time.sleep(.025)
                    job.stop()
                timer = Thread(target=cancel)
                timer.start()
                start = time.monotonic()
                with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                    self.client.call(endpoint, {"model": "fixture"} if endpoint == "show" else None)
                timer.join(1)
                self.assertFalse(timer.is_alive())
                self.assertLess(time.monotonic() - start, 1)

    def test_version_connect_limit_does_not_shorten_read_or_inventory(self):
        remote = self.peer()
        def respond():
            remote.recv(4096)
            time.sleep(.12)
            remote.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 16\r\n\r\n{"version":"ok"}')
        worker = Thread(target=respond)
        worker.start()
        with ModelStop():
            self.assertEqual(self.client.call("version"), {"version": "ok"})
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.peer(b'{"models":[]}')
        self.assertEqual(self.client.models("tags"), {})
        self.assertEqual(self.timeouts, [.05, 3])

    def test_cancelled_job_still_unloads_and_checks_residency(self):
        self.peer(self.active)
        self.peer(b'{"models":[]}')
        self.peer(self.active)
        self.peer(self.active)
        unload = self.peer(b'{"done":true}')
        verify = self.peer(b'{"models":[]}')
        with ModelStop() as job:
            with exclusive_turn(self.client, "fixture", {"num_ctx": 2048}, "30s", digest=self.digest):
                job.stop()
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                self.client.models("ps")
        with unload.makefile("rb") as request:
            self.assertIn(b'"keep_alive": 0', request.read())
        self.assertIn(b"GET /api/ps ", verify.recv(4096))
        self.assertEqual(len(self.timeouts), 6)
        self.assertEqual(self.timeouts[2:], sorted(self.timeouts[2:], reverse=True))
        self.assertLessEqual(self.timeouts[2], .2)

    def test_silent_unload_or_stalled_verification_fails_closed(self):
        for phase in ("resident", "inventory", "unload", "verify"):
            with self.subTest(phase=phase):
                self.peer(self.active)
                self.peer(b'{"models":[]}')
                if phase != "resident":
                    self.peer(self.active)
                if phase in ("unload", "verify"):
                    self.peer(self.active)
                if phase == "verify":
                    self.peer(b'{"done":true}')
                self.peer()
                start = time.monotonic()
                with self.assertRaisesRegex(ProbeError, "eviction_failed"):
                    with exclusive_turn(self.client, "fixture", {"num_ctx": 2048}, "30s", digest=self.digest):
                        pass
                self.assertLess(time.monotonic() - start, 1)
                self.peer(b'{"models":[]}')
                self.assertEqual(self.client.models("ps"), {})
                self.assertEqual(self.timeouts[-1], 3)
