"""Exercise actual HTTP framing and stalled reads without a daemon or GPU."""
from contextlib import ExitStack
import http.client
import json
import select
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
        self.assertEqual(len(self.timeouts), 2)
        self.assertTrue(0 < self.timeouts[0] <= .05)
        self.assertEqual(self.timeouts[1], 3)

    def test_daemon_timeout_is_not_a_candidate_latency_failure(self):
        self.client.settings["timeout_s"] = .05
        self.peer()
        with self.assertRaisesRegex(ProbeError, "unavailable"):
            generate(self.client, {"keep_alive": "30s"}, max_ms=1000)

    def test_cancel_stalled_crop_upload_drops_the_connection_and_allows_next_turn(self):
        request = {"images": ["x" * 2_000_000], "keep_alive": "30s"}
        with self.client.turn_connection(), ModelStop() as job:
            peer = self.connected()
            self.client._idle.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
            peer.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            observed = []
            # Windows can queue an entire multi-MB send even when the
            # receive window is tiny. Record what was handed to Winsock.
            offered, accepted = [], []
            sock = self.client._idle

            class RecordingSocket:
                def __getattr__(self, key):
                    return getattr(sock, key)

                def sendall(self, data):
                    offered.append(len(data))
                    return sock.sendall(data)

                def send(self, data):
                    offered.append(len(data))
                    count = sock.send(data)
                    accepted.append(count)
                    return count

            self.client._idle = RecordingSocket()

            def stop_during_upload():
                with peer.makefile("rb") as stream:
                    observed.append(stream.readline())
                    http.client.parse_headers(stream)
                    observed.append(stream.read(1))
                    job.stop()

            worker = Thread(target=stop_during_upload)
            worker.start()
            start = time.monotonic()
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                generate(self.client, request)
            worker.join(1)
            self.assertLess(time.monotonic() - start, 1)
            self.assertEqual(observed, [b"POST /api/generate HTTP/1.1\r\n", b"{"])
            self.assertIsNone(self.client._idle)
            self.assertLessEqual(max(offered), 65536)
            self.assertLess(sum(accepted), len(request["images"][0]))
        with ModelStop():
            self.peer(b'{"done":true}')
            self.assertTrue(generate(self.client, {"keep_alive": "30s"})["done"])
        self.assertEqual(len(self.timeouts), 2)

    def test_large_request_is_complete_once_and_reply_can_outlast_connect_limit(self):
        request = {"images": ["abc" * 100_000], "keep_alive": "30s"}
        peer = self.peer()
        received = []

        def respond():
            with peer.makefile("rb") as stream:
                stream.readline()
                headers = http.client.parse_headers(stream)
                received.append(json.loads(stream.read(int(headers["Content-Length"]))))
                time.sleep(.32)
                peer.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 13\r\n\r\n{"done":true}')

        worker = Thread(target=respond)
        worker.start()
        with ModelStop():
            self.assertTrue(generate(self.client, request)["done"])
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(received, [request])
        self.assertEqual(self.timeouts, [.25])

    def test_expired_budget_prevents_connect_after_serialization(self):
        with patch("skyfall.ollama.time", wraps=time) as clock:
            clock.monotonic.side_effect = (1.0, 1.2, 1.2)
            with self.assertRaisesRegex(ProbeError, "latency_budget"):
                generate(self.client, {"keep_alive": "30s"}, max_ms=100)
        self.assertFalse(self.timeouts)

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
        self.assertEqual(self.timeouts, [.25])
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
        self.assertEqual(self.timeouts, [.25, .25])

    def test_idle_close_rechecks_residency_before_one_warm_request(self):
        from skyfall.router import ViewerRouter
        from skyfall.safety import BargeIn

        config = {"hardware": {"vram_mib": 6144, "vram_reserve_mib": 512}}
        self.client.read_free_vram = lambda: 4096 * 1024**2
        row = {"candidate": "fixture", "role": "reflex_router", "num_ctx": 2048}
        request = {"model": "fixture", "options": {"num_ctx": 2048}, "keep_alive": "30s"}
        model = dict(name="fixture", digest=self.digest, size=1024, size_vram=1024, context_length=2048)
        cases = (({}, None), ({"digest": "b"*64}, "model_changed"),
                 ({"context_length": 4096}, "context_unverified"), ({"size_vram": 0}, "spill"))
        for changes, reason in cases:
            with self.subTest(reason=reason), self.client.turn_connection(), ModelStop():
                router = ViewerRouter(self.client, config, row, request, BargeIn(350), digest=self.digest)
                old = self.connected()
                old.shutdown(socket.SHUT_WR)
                self.assertTrue(select.select([self.client._idle], [], [], 1)[0])
                peer = self.peer()
                inventory = {"models": [model]}
                responses = [inventory, {"models": [{**model, **changes}]}]
                if not reason:
                    responses.extend([{"done": True, "response": '{"target":"next"}'}, inventory, inventory])
                received = []

                def respond():
                    with peer.makefile("rb") as stream:
                        for reply in responses:
                            line = stream.readline()
                            if not line:
                                return
                            headers = http.client.parse_headers(stream)
                            body = stream.read(int(headers.get("Content-Length", 0)))
                            received.append((line.split()[1], body))
                            raw = json.dumps(reply).encode()
                            peer.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(raw) + raw)

                worker = Thread(target=respond)
                worker.start()
                try:
                    if reason:
                        with self.assertRaisesRegex(ProbeError, reason):
                            router.choose("fixture question", ["next"])
                    else:
                        self.assertEqual(router.choose("fixture question", ["next"])[0], "next")
                finally:
                    worker.join(3)
                self.assertFalse(worker.is_alive())
                self.assertEqual(old.recv(1), b"")
                checks = [b"/api/tags", b"/api/ps"]
                self.assertEqual([path for path, _ in received],
                                 checks if reason else checks + [b"/api/generate"] + checks)
                if not reason:
                    sent = json.loads(received[2][1])
                    self.assertEqual(sent["prompt"], "fixture question")
                    self.assertEqual(sent["keep_alive"], "30s")
                    self.assertEqual(sent["options"]["num_ctx"], 2048)

    def test_cancel_between_idle_close_and_reconnect_stops_before_inventory(self):
        with self.client.turn_connection(), ModelStop() as job:
            peer = self.connected()
            peer.shutdown(socket.SHUT_WR)
            sock = self.client._idle
            self.assertTrue(select.select([sock], [], [], 1)[0])

            class CancelOnEOF:
                def __getattr__(self, name):
                    return getattr(sock, name)

                def recv(self, *args):
                    data = sock.recv(*args)
                    job.stop()
                    return data

            self.client._idle = CancelOnEOF()
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                self.client.models("tags")
            self.assertIsNone(self.client._idle)
            self.assertEqual(len(self.timeouts), 1)

    def test_only_clean_idle_close_before_inventory_can_reconnect(self):
        for path, payload in (("tags", b"unexpected"), ("ps", b""), ("tags", b"extra\r\n")):
            with self.subTest(path=path), self.client.turn_connection():
                peer = self.connected()
                if payload:
                    peer.sendall(payload)
                peer.shutdown(socket.SHUT_WR)
                self.assertTrue(select.select([self.client._idle], [], [], 1)[0])
                with self.assertRaisesRegex(ProbeError, "unavailable"):
                    self.client.models(path)
                self.assertIsNone(self.client._idle)
        self.assertEqual(self.timeouts, [3, 3, 3])

    def test_unexpected_idle_data_or_eof_never_receives_prompt(self):
        for payload in (b"", b"unexpected"):
            with self.client.turn_connection():
                peer = self.connected()
                if payload:
                    peer.sendall(payload)
                else:
                    peer.shutdown(socket.SHUT_WR)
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
        self.assertEqual(len(self.timeouts), 2)
        self.assertTrue(0 < self.timeouts[0] <= .05)
        self.assertEqual(self.timeouts[1], 3)

    def test_cleanup_snapshot_is_scoped_and_never_replaces_admission_or_suppresses_unload(self):
        for ctx, gpu, expected in ((2048, 100, False), (2048, 80, True), (4096, 100, None),
                                   (2048, True, None), (2048, 101, None)):
            with self.subTest(ctx=ctx, gpu=gpu):
                evidence = dict(num_ctx=2048, selected_model=None, vram_spill=None)
                self.peer(self.active)
                self.peer(b'{"models":[]}')
                current = dict(name="fixture", digest=self.digest, size=100, size_vram=gpu, context_length=ctx)
                self.peer(json.dumps({"models": [current]}).encode())
                self.peer(self.active)
                unload = self.peer(b'{"done":true}')
                self.peer(b'{"models":[]}')
                with ModelStop() as job, self.assertRaisesRegex(ProbeError, "control_cancelled"):
                    with exclusive_turn(self.client, "fixture", {"num_ctx": 2048}, "30s",
                                        digest=self.digest, evidence=evidence):
                        job.stop()
                        job.check()
                self.assertIs(evidence["vram_spill"], expected)
                self.assertEqual("residency_at_unload" in evidence, expected is not None)
                self.assertTrue(evidence["evicted"])
                self.assertIsNone(evidence["selected_model"])
                from skyfall.audit import packet
                report = packet([dict(evidence, event="probe", status="control_cancelled", candidate="private")])
                self.assertEqual("(at unload)" in report, expected is not None)
                self.assertNotIn("private", report)
                with unload.makefile("rb") as request:
                    self.assertIn(b'"keep_alive": 0', request.read())
                self.assertFalse(self.sockets)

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
