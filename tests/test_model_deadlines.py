"""Exercise actual HTTP framing and stalled reads without a daemon or GPU."""
from contextlib import ExitStack
import http.client
import socket
from threading import Thread
import time
import unittest
from unittest.mock import patch

from skyfall.ollama import ModelStop, Ollama, ProbeError, exclusive_turn, generate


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

    def test_short_probe_limit_is_local_to_one_request(self):
        request = {"model": "fixture", "keep_alive": "30s"}
        self.peer()
        with self.assertRaisesRegex(ProbeError, "latency_budget"):
            generate(self.client, request, max_ms=50)
        self.peer(b'{"done":true}')
        self.assertTrue(generate(self.client, request)["done"])
        self.assertEqual(self.timeouts, [.05, 3])

    def test_daemon_timeout_is_not_a_candidate_latency_failure(self):
        self.client.settings["timeout_s"] = .05
        self.peer()
        with self.assertRaisesRegex(ProbeError, "unavailable"):
            generate(self.client, {"keep_alive": "30s"}, max_ms=1000)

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

    def connected(self):
        peer = self.peer()
        peer.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 13\r\n\r\n{"models":[]}')
        self.assertEqual(self.client.models("tags"), {})
        self.assertTrue(peer.recv(4096).startswith(b"GET /api/tags "))
        self.assertIsNotNone(self.client._idle)
        return peer

    def test_serial_reuse_including_chunked_and_new_cancellation_token(self):
        with self.client.turn_connection():
            with ModelStop() as old:
                peer = self.connected()
                old.stop()
            paths = []
            def respond():
                with peer.makefile("rb") as stream:
                    for _ in range(2):
                        paths.append(stream.readline().split()[1])
                        headers = http.client.parse_headers(stream)
                        stream.read(int(headers.get("Content-Length", 0)))
                        peer.sendall(b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n'
                                     b'd\r\n{"done":true}\r\n0\r\n\r\n')
            worker = Thread(target=respond)
            worker.start()
            with ModelStop():
                self.assertTrue(generate(self.client, {"keep_alive": "30s"})["done"])
                self.assertTrue(self.client.call("ps")["done"])
            worker.join(2)
            self.assertEqual(paths, [b"/api/generate", b"/api/ps"])
        self.assertEqual(self.timeouts, [3])
        self.assertIsNone(self.client._idle)
        self.assertEqual(peer.recv(1), b"")

    def test_no_retry_after_body_sent_or_cancelled(self):
        for cancelled in (False, True):
            with self.subTest(cancelled=cancelled), self.client.turn_connection(), ModelStop() as job:
                peer = self.connected()
                sent = []
                def respond():
                    with peer.makefile("rb") as stream:
                        stream.readline()
                        headers = http.client.parse_headers(stream)
                        sent.append(stream.read(int(headers["Content-Length"])))
                        if cancelled:
                            job.stop()
                        else:
                            peer.shutdown(socket.SHUT_WR)
                worker = Thread(target=respond)
                worker.start()
                with self.assertRaisesRegex(ProbeError, "control_cancelled" if cancelled else "unavailable"):
                    generate(self.client, {"prompt": "fixture", "keep_alive": "30s"})
                worker.join(2)
                self.assertEqual(len(sent), 1)
                self.assertIn(b"fixture", sent[0])
                self.assertIsNone(self.client._idle)
        self.assertEqual(self.timeouts, [3, 3])

    def test_unexpected_idle_data_or_eof_never_receives_prompt(self):
        for payload in (b"", b"unexpected"):
            with self.client.turn_connection():
                peer = self.connected()
                if payload:
                    peer.sendall(payload)
                else:
                    peer.shutdown(socket.SHUT_WR)
                import select
                self.assertTrue(select.select([self.client._idle], [], [], 1)[0])
                with self.assertRaisesRegex(ProbeError, "unavailable"):
                    generate(self.client, {"prompt": "fixture", "keep_alive": "30s"})
                self.assertIsNone(self.client._idle)
        self.assertEqual(self.timeouts, [3, 3])

    def test_conflicting_framing_and_invalid_json_close_socket(self):
        for extra in (b"Content-Length: 2\r\n", b"Transfer-Encoding: chunked\r\n", b""):
            with self.client.turn_connection():
                peer = self.peer()
                peer.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n" + extra + b"\r\n" +
                             (b"{}" if extra else b"[]"))
                with self.assertRaisesRegex(ProbeError, "bad_reply"):
                    self.client.call("tags")
                self.assertIsNone(self.client._idle)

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

    def test_same_clock_tick_never_extends_cleanup_or_request_limit(self):
        # At 1024 s, (now + .2) - now rounds above .2. Consecutive
        # monotonic samples can legitimately return the same value.
        for request_limit, eviction_limit in ((3, .2), (.2, 1)):
            with self.subTest(request_limit=request_limit), patch("skyfall.ollama.time", wraps=time) as clock:
                clock.monotonic.return_value = 1024.
                self.client.settings.update(timeout_s=request_limit, eviction_timeout_s=eviction_limit)
                self.peer(self.active)
                self.peer(b'{"models":[]}')
                self.peer(b'{"models":[]}')
                with exclusive_turn(self.client, "fixture", {"num_ctx": 2048}, "30s", digest=self.digest):
                    pass
                self.assertEqual(self.timeouts[-1], min(request_limit, eviction_limit))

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
